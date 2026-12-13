"""Typed API contracts shared by the CampusPulse routes and service adapters.

Assumptions made for this contract: identifiers are 1-64 characters using
letters, digits, dot, underscore, or hyphen; supported optimization objectives
are energy savings, cost savings, and carbon reduction. Numeric optimization
constraints are finite, non-negative quantities. Simulation parameters accept
finite numbers, booleans, or short strings; fields whose names imply energy,
cost, tariff, power, or duration must be non-negative.
"""

import math
import re
from datetime import datetime, time
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, field_validator, model_validator

RoomIdentifier = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]
BuildingIdentifier = RoomIdentifier
NonNegativeFloat = Annotated[float, Field(ge=0, allow_inf_nan=False)]
NonEmptyName = Annotated[str, Field(min_length=1, max_length=120)]


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServiceResponse(APIModel):
    """Shared metadata; data_status makes placeholder adapters explicit."""

    data_status: Literal["simulated", "placeholder", "available"] = "placeholder"
    message: str = "Data is not available yet."


class EnergyTrendPoint(APIModel):
    timestamp: datetime | None = None
    energy_kwh: NonNegativeFloat | None = None


class CampusOverviewResponse(ServiceResponse):
    total_buildings: int | None = Field(default=None, ge=0)
    total_rooms: int | None = Field(default=None, ge=0)
    total_energy_consumption_kwh: NonNegativeFloat | None = None
    energy_cost: NonNegativeFloat | None = None
    energy_trends: list[EnergyTrendPoint] = Field(default_factory=list)


class EquipmentInfo(APIModel):
    equipment_id: str | None = None
    equipment_type: str | None = None
    name: str | None = None
    rated_power_kw: NonNegativeFloat | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class RoomRecord(APIModel):
    room_id: RoomIdentifier
    building_id: BuildingIdentifier | None = None
    room_type: str | None = None
    capacity: int | None = Field(default=None, ge=0)
    equipment: list[EquipmentInfo] = Field(default_factory=list)
    energy_consumption_kwh: NonNegativeFloat | None = None


class RoomsResponse(ServiceResponse):
    rooms: list[RoomRecord] = Field(default_factory=list)


class WeatherResponse(ServiceResponse):
    location: str | None = None
    timestamp: datetime | None = None
    outdoor_temperature_c: float | None = Field(default=None, allow_inf_nan=False)
    humidity_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)


class ForecastPoint(APIModel):
    room_id: RoomIdentifier
    forecast_timestamp: datetime
    predicted_energy_kwh: NonNegativeFloat
    uncertainty_lower_kwh: NonNegativeFloat | None = None
    uncertainty_upper_kwh: NonNegativeFloat | None = None
    uncertainty_level: float | None = Field(default=None, gt=0, lt=1, allow_inf_nan=False)
    outdoor_temperature_c: float | None = Field(default=None, allow_inf_nan=False)

    @model_validator(mode="after")
    def ordered_uncertainty_bounds(self) -> "ForecastPoint":
        if (self.uncertainty_lower_kwh is not None and self.uncertainty_upper_kwh is not None
                and self.uncertainty_lower_kwh > self.uncertainty_upper_kwh):
            raise ValueError("uncertainty lower bound must not exceed upper bound")
        return self


class ForecastResponse(ServiceResponse):
    room_id: RoomIdentifier | None = None
    forecasts: list[ForecastPoint] = Field(default_factory=list)
    campus_forecasts: list[ForecastPoint] = Field(default_factory=list)


class AnomalyEvidence(APIModel):
    description: str
    observed_value: float | str | None = None
    expected_value: float | str | None = None
    unit: str | None = None


class AnomalyRecord(APIModel):
    incident_id: str
    room_id: RoomIdentifier
    timestamp: datetime
    anomaly_type: str
    evidence: list[AnomalyEvidence] = Field(default_factory=list)
    estimated_avoidable_energy_kwh: NonNegativeFloat | None = None


class AnomaliesResponse(ServiceResponse):
    anomalies: list[AnomalyRecord] = Field(default_factory=list)


class FeatureImportance(APIModel):
    feature: str
    value: float | str | None = None
    contribution: float | None = Field(default=None, allow_inf_nan=False)


class ExplanationResponse(ServiceResponse):
    explanation_id: str
    related_incident_id: str | None = None
    related_prediction_id: str | None = None
    important_features: list[FeatureImportance] = Field(default_factory=list)
    explanation_text: str | None = None


class EquipmentSchedule(APIModel):
    equipment_id: str
    room_id: RoomIdentifier
    start_time: time
    end_time: time
    weekdays: list[int] = Field(default_factory=list, description="ISO weekday values, Monday=1 through Sunday=7")

    @field_validator("weekdays")
    @classmethod
    def valid_weekdays(cls, values: list[int]) -> list[int]:
        if any(day < 1 or day > 7 for day in values):
            raise ValueError("weekdays must be between 1 and 7")
        return values


class OptimizationResponse(ServiceResponse):
    recommended_schedules: list[EquipmentSchedule] = Field(default_factory=list)
    baseline_energy_kwh: NonNegativeFloat | None = None
    optimized_energy_kwh: NonNegativeFloat | None = None
    optimization_status: Literal["pending", "completed", "infeasible", "unavailable"] = "pending"


class ScenarioComparison(APIModel):
    baseline_energy_kwh: NonNegativeFloat | None = None
    energy_difference_kwh: float | None = Field(default=None, allow_inf_nan=False)
    difference_percent: float | None = Field(default=None, allow_inf_nan=False)


SimulationValue = str | bool | FiniteFloat


class SimulationResponse(ServiceResponse):
    scenario_id: str | None = None
    input_assumptions: dict[str, SimulationValue] = Field(default_factory=dict)
    simulated_energy_kwh: NonNegativeFloat | None = None
    comparison: ScenarioComparison | None = None


class SavingsResponse(ServiceResponse):
    energy_saved_kwh: NonNegativeFloat | None = None
    money_saved: NonNegativeFloat | None = None
    co2_avoided_kg: NonNegativeFloat | None = None
    savings_percentage: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)


class EstimatedImpact(APIModel):
    energy_saved_kwh: NonNegativeFloat | None = None
    money_saved: NonNegativeFloat | None = None
    co2_avoided_kg: NonNegativeFloat | None = None
    savings_percentage: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)


class Recommendation(APIModel):
    recommendation_id: str
    room_id: RoomIdentifier | None = None
    recommendation_text: str
    reason: str | None = None
    estimated_impact: EstimatedImpact | None = None


class RecommendationsResponse(ServiceResponse):
    recommendations: list[Recommendation] = Field(default_factory=list)


class AnomalyDetectionMetrics(APIModel):
    precision: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    recall: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    f1_score: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    false_positive_rate: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)


class ModelMetricsResponse(ServiceResponse):
    model_name: str | None = None
    mae: NonNegativeFloat | None = None
    rmse: NonNegativeFloat | None = None
    wape: NonNegativeFloat | None = None
    r2: float | None = Field(default=None, allow_inf_nan=False)
    anomaly_detection_metrics: AnomalyDetectionMetrics | None = None
    baseline_metrics: dict[str, dict[str, float]] | None = None
    prediction_interval_level: float | None = Field(default=None, gt=0, lt=1, allow_inf_nan=False)
    prediction_interval_halfwidth_kwh: NonNegativeFloat | None = None


class RoomsQuery(APIModel):
    room_id: RoomIdentifier | None = None
    building: BuildingIdentifier | None = None


class WeatherQuery(APIModel):
    location: Annotated[str, Field(min_length=1, max_length=120)] | None = None

    @field_validator("location")
    @classmethod
    def non_blank_location(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("location must not be blank")
        return value.strip() if value is not None else None


class ForecastQuery(APIModel):
    room_id: RoomIdentifier | None = None
    horizon_hours: int = Field(default=24, ge=1, le=720)


class AnomaliesQuery(APIModel):
    room_id: RoomIdentifier | None = None


class SavingsQuery(APIModel):
    period: Annotated[str, Field(min_length=1, max_length=32)] | None = None

    @field_validator("period")
    @classmethod
    def non_blank_period(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("period must not be blank")
        return value.strip() if value is not None else None


class RecommendationsQuery(APIModel):
    room_id: RoomIdentifier | None = None


class OptimizeRequest(APIModel):
    room_ids: list[RoomIdentifier] = Field(default_factory=list, max_length=500)
    objective: Literal["energy_savings", "cost_savings", "carbon_reduction"] = "energy_savings"
    constraints: dict[str, FiniteFloat] = Field(default_factory=dict, max_length=50)

    @field_validator("constraints", mode="before")
    @classmethod
    def numeric_constraints(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            raise ValueError("constraints must be an object of numeric values")
        for key, value in values.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("constraint names must not be blank")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("constraint values must be finite JSON numbers")
            if value < 0:
                raise ValueError("constraint values, including tariffs and energy limits, must be non-negative")
        return values


class SimulateRequest(APIModel):
    scenario_name: NonEmptyName
    parameters: dict[str, SimulationValue] = Field(default_factory=dict, max_length=100)

    @field_validator("scenario_name")
    @classmethod
    def non_blank_scenario(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("scenario_name must not be blank")
        return value

    @field_validator("parameters", mode="before")
    @classmethod
    def valid_parameters(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            raise ValueError("parameters must be an object")
        non_negative_name = re.compile(r"(?:energy|consumption|tariff|price|cost|power|duration|hours|kwh|kw)", re.I)
        for key, value in values.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("parameter names must not be blank")
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                if not math.isfinite(value):
                    raise ValueError("numeric parameters must be finite")
                if non_negative_name.search(key) and value < 0:
                    raise ValueError(f"{key} must be non-negative")
                continue
            if isinstance(value, str) and len(value) <= 200:
                continue
            raise ValueError("parameters must contain finite numbers, booleans, or strings up to 200 characters")
        return values
