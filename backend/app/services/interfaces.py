"""Typed asynchronous contracts implemented by real or placeholder services."""

from typing import Protocol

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


class ForecastingService(Protocol):
    async def forecast(self, query: ForecastQuery) -> ForecastResponse: ...


class WeatherService(Protocol):
    async def weather(self, query: WeatherQuery) -> WeatherResponse: ...


class AnomalyDetectionService(Protocol):
    async def anomalies(self, query: AnomaliesQuery) -> AnomaliesResponse: ...


class ExplainabilityService(Protocol):
    async def explanation(self, explanation_id: str) -> ExplanationResponse: ...


class EnergyOptimizationService(Protocol):
    async def optimize(self, request: OptimizeRequest) -> OptimizationResponse: ...


class ScenarioSimulationService(Protocol):
    async def simulate(self, request: SimulateRequest) -> SimulationResponse: ...


class SavingsService(Protocol):
    async def savings(self, query: SavingsQuery) -> SavingsResponse: ...


class RecommendationService(Protocol):
    async def recommendations(self, query: RecommendationsQuery) -> RecommendationsResponse: ...


class CampusReadService(Protocol):
    async def overview(self) -> CampusOverviewResponse: ...

    async def rooms(self, query: RoomsQuery) -> RoomsResponse: ...

    async def model_metrics(self) -> ModelMetricsResponse: ...


class CampusPulseBackend(
    ForecastingService,
    WeatherService,
    AnomalyDetectionService,
    ExplainabilityService,
    EnergyOptimizationService,
    ScenarioSimulationService,
    SavingsService,
    RecommendationService,
    CampusReadService,
    Protocol,
):
    """Application-facing contract implemented by mock or real adapters."""
