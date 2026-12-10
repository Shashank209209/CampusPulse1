from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import get_services
from app.schemas.common import (
    AnomaliesQuery,
    AnomaliesResponse,
    BuildingIdentifier,
    CampusOverviewResponse,
    ExplanationResponse,
    ForecastQuery,
    ForecastResponse,
    ModelMetricsResponse,
    OptimizationResponse,
    OptimizeRequest,
    RecommendationsQuery,
    RecommendationsResponse,
    RoomIdentifier,
    RoomsQuery,
    RoomsResponse,
    SavingsQuery,
    SavingsResponse,
    SimulateRequest,
    SimulationResponse,
    WeatherQuery,
    WeatherResponse,
)
from app.services.interfaces import CampusPulseBackend

api_router = APIRouter()

BoundedText = Annotated[str | None, Query(min_length=1, max_length=120, pattern=r"^.*\S.*$")]
PeriodText = Annotated[str | None, Query(min_length=1, max_length=32, pattern=r"^.*\S.*$")]


@api_router.get("/api/campus/overview", response_model=CampusOverviewResponse, tags=["campus"])
async def campus_overview(services: CampusPulseBackend = Depends(get_services)) -> CampusOverviewResponse:
    return await services.overview()


@api_router.get("/api/rooms", response_model=RoomsResponse, tags=["campus"])
async def rooms(
    room_id: RoomIdentifier | None = None,
    building: BuildingIdentifier | None = None,
    services: CampusPulseBackend = Depends(get_services),
) -> RoomsResponse:
    return await services.rooms(RoomsQuery(room_id=room_id, building=building))


@api_router.get("/api/weather", response_model=WeatherResponse, tags=["weather"])
async def weather(
    location: BoundedText = None,
    services: CampusPulseBackend = Depends(get_services),
) -> WeatherResponse:
    return await services.weather(WeatherQuery(location=location))


@api_router.get("/api/forecast", response_model=ForecastResponse, tags=["forecast"])
async def forecast(
    room_id: RoomIdentifier | None = None,
    horizon_hours: Annotated[int, Query(ge=1, le=720)] = 24,
    services: CampusPulseBackend = Depends(get_services),
) -> ForecastResponse:
    return await services.forecast(ForecastQuery(room_id=room_id, horizon_hours=horizon_hours))


@api_router.get("/api/anomalies", response_model=AnomaliesResponse, tags=["anomalies"])
async def anomalies(
    room_id: RoomIdentifier | None = None,
    services: CampusPulseBackend = Depends(get_services),
) -> AnomaliesResponse:
    return await services.anomalies(AnomaliesQuery(room_id=room_id))


@api_router.get("/api/explanations/{id}", response_model=ExplanationResponse, tags=["explainability"])
async def explanation(
    id: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")],
    services: CampusPulseBackend = Depends(get_services),
) -> ExplanationResponse:
    return await services.explanation(id)


@api_router.post("/api/optimize", response_model=OptimizationResponse, tags=["optimization"])
async def optimize(
    payload: OptimizeRequest,
    services: CampusPulseBackend = Depends(get_services),
) -> OptimizationResponse:
    return await services.optimize(payload)


@api_router.post("/api/simulate", response_model=SimulationResponse, tags=["simulation"])
async def simulate(
    payload: SimulateRequest,
    services: CampusPulseBackend = Depends(get_services),
) -> SimulationResponse:
    return await services.simulate(payload)


@api_router.get("/api/savings", response_model=SavingsResponse, tags=["savings"])
async def savings(
    period: PeriodText = None,
    services: CampusPulseBackend = Depends(get_services),
) -> SavingsResponse:
    return await services.savings(SavingsQuery(period=period))


@api_router.get("/api/recommendations", response_model=RecommendationsResponse, tags=["recommendations"])
async def recommendations(
    room_id: RoomIdentifier | None = None,
    services: CampusPulseBackend = Depends(get_services),
) -> RecommendationsResponse:
    return await services.recommendations(RecommendationsQuery(room_id=room_id))


@api_router.get("/api/model/metrics", response_model=ModelMetricsResponse, tags=["model"])
async def model_metrics(services: CampusPulseBackend = Depends(get_services)) -> ModelMetricsResponse:
    return await services.model_metrics()
