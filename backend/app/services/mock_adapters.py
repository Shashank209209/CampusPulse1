"""Clearly labelled simulated adapters; these contain no domain algorithms."""

from app.schemas.common import (
    AnomaliesQuery,
    AnomaliesResponse,
    CampusOverviewResponse,
    ExplanationResponse,
    ForecastQuery,
    ForecastResponse,
    ModelMetricsResponse,
    OptimizationResponse,
    OptimizeRequest,
    RecommendationsQuery,
    RecommendationsResponse,
    RoomsQuery,
    RoomsResponse,
    SavingsQuery,
    SavingsResponse,
    SimulateRequest,
    SimulationResponse,
    WeatherQuery,
    WeatherResponse,
)
from app.core.errors import RecordNotFound


class MockCampusPulseServices:
    """Return schema-valid empty/unavailable values until integrations exist."""

    @staticmethod
    def _message() -> dict[str, str]:
        return {
            "data_status": "simulated",
            "message": "Simulated placeholder; no campus integration is connected.",
        }

    async def overview(self) -> CampusOverviewResponse:
        return CampusOverviewResponse(**self._message())

    async def rooms(self, query: RoomsQuery) -> RoomsResponse:
        return RoomsResponse(**self._message())

    async def weather(self, query: WeatherQuery) -> WeatherResponse:
        return WeatherResponse(location=query.location, **self._message())

    async def forecast(self, query: ForecastQuery) -> ForecastResponse:
        return ForecastResponse(room_id=query.room_id, **self._message())

    async def anomalies(self, query: AnomaliesQuery) -> AnomaliesResponse:
        return AnomaliesResponse(**self._message())

    async def explanation(self, explanation_id: str) -> ExplanationResponse:
        # Keep the existing demo fixture route working; other IDs have no mock record.
        if explanation_id != "demo-id":
            raise RecordNotFound("Explanation")
        return ExplanationResponse(explanation_id=explanation_id, **self._message())

    async def optimize(self, request: OptimizeRequest) -> OptimizationResponse:
        return OptimizationResponse(optimization_status="pending", **self._message())

    async def simulate(self, request: SimulateRequest) -> SimulationResponse:
        return SimulationResponse(input_assumptions=request.parameters, **self._message())

    async def savings(self, query: SavingsQuery) -> SavingsResponse:
        return SavingsResponse(**self._message())

    async def recommendations(self, query: RecommendationsQuery) -> RecommendationsResponse:
        return RecommendationsResponse(**self._message())

    async def model_metrics(self) -> ModelMetricsResponse:
        return ModelMetricsResponse(**self._message())
