"""FastAPI routes for the VTU Student Sustainability Contributions & 100-Activity-Point module."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Path as PathParam, Query
from fastapi.responses import Response

from app.core.config import get_settings
from app.schemas.contributions import (
    ClaimContributionRequest,
    ContributionActionResponse,
    ContributionsOverviewResponse,
    ContributionSubmitRequest,
    StudentLoginRequest,
    StudentLoginResponse,
)
from app.services.recommendation_llm import DeepSeekContributionReviewer
from app.services.student_contributions import StudentContributionsService


contributions_router = APIRouter(tags=["student-contributions"])


@lru_cache
def get_contributions_service() -> StudentContributionsService:
    settings = get_settings()
    backend_dir = Path(__file__).resolve().parents[2]
    room_profiles = {}
    meta_path = backend_dir / "models" / "model_metadata.json"
    if meta_path.is_file():
        try:
            room_profiles = json.loads(meta_path.read_text(encoding="utf-8")).get("room_profiles", {})
        except Exception:
            room_profiles = {}
    reviewer = DeepSeekContributionReviewer(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        model=settings.deepseek_model,
        timeout_seconds=max(settings.deepseek_timeout_seconds, 10.0),
    )
    vtu_base_dir = Path(settings.vtu_storage_dir) if settings.vtu_storage_dir else (backend_dir / "data")
    return StudentContributionsService(
        storage_path=vtu_base_dir / "student_contributions.json",
        uploads_dir=vtu_base_dir / "student_uploads",
        reviewer=reviewer,
        room_profiles=room_profiles,
    )


@contributions_router.get("/api/contributions", response_model=ContributionsOverviewResponse)
async def list_contributions(
    usn: Annotated[str | None, Query(min_length=6, max_length=20, pattern=r"^[0-9A-Za-z]+$")] = None,
    service: StudentContributionsService = Depends(get_contributions_service),
) -> ContributionsOverviewResponse:
    return await service.overview(usn=usn)


@contributions_router.post("/api/contributions/login", response_model=StudentLoginResponse)
async def login_student_portal(
    payload: StudentLoginRequest,
    service: StudentContributionsService = Depends(get_contributions_service),
) -> StudentLoginResponse:
    settings = get_settings()
    return await service.authenticate(payload, settings.vtu_portal_password)


@contributions_router.post("/api/contributions", response_model=ContributionActionResponse)
async def submit_contribution(
    payload: ContributionSubmitRequest,
    service: StudentContributionsService = Depends(get_contributions_service),
) -> ContributionActionResponse:
    return await service.submit(payload)


@contributions_router.post(
    "/api/contributions/{contribution_id}/claim",
    response_model=ContributionActionResponse,
)
async def claim_contribution_points(
    contribution_id: Annotated[str, PathParam(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
    payload: ClaimContributionRequest,
    service: StudentContributionsService = Depends(get_contributions_service),
) -> ContributionActionResponse:
    return await service.claim(contribution_id, payload)


@contributions_router.post(
    "/api/contributions/{contribution_id}/approve",
    response_model=ContributionActionResponse,
)
async def approve_college_contribution(
    contribution_id: Annotated[str, PathParam(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
    service: StudentContributionsService = Depends(get_contributions_service),
) -> ContributionActionResponse:
    return await service.approve_college(contribution_id)


@contributions_router.get("/api/contributions/{contribution_id}/attachments/{attachment_id}")
async def download_attachment(
    contribution_id: Annotated[str, PathParam(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
    attachment_id: Annotated[str, PathParam(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
    service: StudentContributionsService = Depends(get_contributions_service),
) -> Response:
    path, content_type, filename = service.get_attachment(contribution_id, attachment_id)
    disposition = "inline" if content_type.startswith(("image/", "text/", "application/pdf")) else "attachment"
    return Response(
        content=path.read_bytes(),
        media_type=content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
