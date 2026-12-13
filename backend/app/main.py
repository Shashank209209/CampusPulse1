from contextlib import asynccontextmanager
import logging
from pathlib import Path
import re
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from app.api.contributions_router import contributions_router
from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import CampusPulseError


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)
    logger.info("application_start environment=%s", settings.app_env)
    try:
        yield
    finally:
        logger.info("application_stop environment=%s", settings.app_env)


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description="Backend API foundation for CampusPulse Smart Campus Energy Management.",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    supplied_id = request.headers.get("X-Request-ID", "")
    request_id = supplied_id if _REQUEST_ID_PATTERN.fullmatch(supplied_id) else uuid4().hex
    request.state.request_id = request_id
    started_at = perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    duration_ms = (perf_counter() - started_at) * 1000
    logging.getLogger(__name__).info(
        "request_complete request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.exception_handler(CampusPulseError)
async def campus_pulse_error_handler(_: Request, exc: CampusPulseError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "details": [
                    {"location": list(error["loc"]), "message": error["msg"], "type": error["type"]}
                    for error in exc.errors()
                ],
            }
        },
    )


@app.exception_handler(HTTPException)
async def http_error_handler(_: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 404:
        code, message = "not_found", "The requested resource was not found."
    elif exc.status_code == 405:
        code, message = "method_not_allowed", "The method is not allowed for this resource."
    elif exc.status_code == 503:
        code, message = "service_unavailable", "The requested service is temporarily unavailable."
    elif exc.status_code >= 500:
        code, message = "internal_error", "An unexpected error occurred."
    else:
        code, message = "http_error", "The request could not be processed."
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": code, "message": message}})


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", uuid4().hex)
    logging.getLogger(__name__).exception(
        "unhandled_request request_id=%s method=%s path=%s",
        request_id,
        request.method,
        request.url.path,
        exc_info=exc,
    )
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "An unexpected error occurred"}},
        headers={"X-Request-ID": request_id},
    )


@app.get("/health", tags=["system"], summary="Health check")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "campuspulse-api"}


app.include_router(api_router, prefix=settings.api_prefix)
app.include_router(contributions_router, prefix=settings.api_prefix)


def _resolve_static_dirs(app_settings) -> tuple[Path | None, Path | None]:
    backend_dir = Path(__file__).resolve().parents[1]
    project_root = backend_dir.parent

    main_dir: Path | None = None
    if app_settings.static_main_dir:
        cand = Path(app_settings.static_main_dir).resolve()
        if (cand / "index.html").is_file():
            main_dir = cand
    elif (backend_dir / "static" / "main" / "index.html").is_file():
        main_dir = (backend_dir / "static" / "main").resolve()
    elif app_settings.serve_static and (project_root / "frontend" / "dist" / "index.html").is_file():
        main_dir = (project_root / "frontend" / "dist").resolve()

    vtu_dir: Path | None = None
    if app_settings.static_vtu_dir:
        cand = Path(app_settings.static_vtu_dir).resolve()
        if (cand / "index.html").is_file():
            vtu_dir = cand
    elif (backend_dir / "static" / "vtu" / "index.html").is_file():
        vtu_dir = (backend_dir / "static" / "vtu").resolve()
    elif app_settings.serve_static and (project_root / "frontend" / "dist-vtu-sub" / "index.html").is_file():
        vtu_dir = (project_root / "frontend" / "dist-vtu-sub").resolve()

    return main_dir, vtu_dir


def _serve_spa_file(base_dir: Path, rel_path: str) -> FileResponse:
    cleaned = rel_path.lstrip("/")
    if cleaned:
        candidate = (base_dir / cleaned).resolve()
        if candidate.is_relative_to(base_dir) and candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(base_dir / "index.html")


def _mount_static_frontends(fastapi_app: FastAPI, app_settings) -> None:
    main_dir, vtu_dir = _resolve_static_dirs(app_settings)
    if not main_dir and not vtu_dir:
        return

    if vtu_dir:
        @fastapi_app.get("/vtu", include_in_schema=False)
        async def redirect_vtu_slash() -> RedirectResponse:
            return RedirectResponse(url="/vtu/", status_code=307)

        @fastapi_app.get("/vtu/{full_path:path}", include_in_schema=False)
        async def serve_vtu_spa(full_path: str) -> FileResponse:
            return _serve_spa_file(vtu_dir, full_path)

    if main_dir:
        @fastapi_app.get("/{full_path:path}", include_in_schema=False)
        async def serve_main_spa(full_path: str) -> FileResponse:
            if (
                full_path == "api"
                or full_path.startswith("api/")
                or full_path in {"docs", "redoc", "openapi.json", "health"}
            ):
                raise HTTPException(status_code=404, detail="Not found")
            return _serve_spa_file(main_dir, full_path)


_mount_static_frontends(app, settings)
