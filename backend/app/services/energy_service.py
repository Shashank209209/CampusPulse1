"""Dataset-backed simulation, CP-SAT optimization, savings and recommendations."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
from collections import OrderedDict, defaultdict
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from threading import Lock
from typing import Any, Awaitable, Callable, Sequence

from app.core.errors import CampusPulseError, RecordNotFound
from app.schemas.common import (
    AnomaliesResponse,
    EstimatedImpact,
    EquipmentSchedule,
    ForecastResponse,
    OptimizationResponse,
    OptimizeRequest,
    Recommendation,
    RecommendationsQuery,
    RecommendationsResponse,
    SavingsQuery,
    SavingsResponse,
    SimulateRequest,
    SimulationResponse,
    ScenarioComparison,
)
from app.services.dataset_aggregation import DatasetSnapshot, PeriodKey
from app.services.dataset_repository import CAMPUS_TIMEZONE, CampusDatasetRecord
from app.services.energy_optimizer import RoomOptimization, optimize_room
from app.services.energy_simulation import (
    DEVICE_GROUPS,
    INTERVAL_MINUTES,
    baseline_energy_kwh,
    number,
    required_units,
    scheduled_energy_kwh,
    simulate_temperature,
)


DayProvider = Callable[[int, date | None], Awaitable[tuple[PeriodKey, date, list[CampusDatasetRecord]]]]
SnapshotProvider = Callable[[], Awaitable[DatasetSnapshot]]
ForecastProvider = Callable[[str], Awaitable[ForecastResponse]]
AnomalyProvider = Callable[[str | None], Awaitable[AnomaliesResponse]]

_OPTIMIZATION_KEYS = {
    "tariff_inr_per_kwh",
    "emission_factor_kg_per_kwh",
    "comfort_min_c",
    "comfort_max_c",
    "max_runtime_seconds",
    "day_offset",
}
_SIMULATION_KEYS = {
    "room_id",
    "date",
    "day_offset",
    "occupancy_multiplier",
    "operating_hours",
    "hours",
    "outdoor_temp_offset_c",
    "ac_scheduling",
    "equipment_scheduling",
    "tariff_inr_per_kwh",
    "emission_factor_kg_per_kwh",
}
_ENERGY_GROUPS = tuple(DEVICE_GROUPS)


class CampusEnergyPlanningService:
    """Reusable service consuming one complete day from one source period at a time."""

    def __init__(
        self,
        day_provider: DayProvider,
        snapshot_provider: SnapshotProvider,
        *,
        tariff_per_kwh: float | None,
        emission_factor_kg_per_kwh: float | None,
        max_runtime_seconds: float = 5.0,
        advisor: Any = None,
    ):
        self._day_provider = day_provider
        self._snapshot_provider = snapshot_provider
        self.tariff_per_kwh = tariff_per_kwh
        self.emission_factor_kg_per_kwh = emission_factor_kg_per_kwh
        self.max_runtime_seconds = max_runtime_seconds
        self._advisor = advisor
        self._last_scenario_savings: SavingsResponse | None = None
        self._optimization_cache: OrderedDict[str, OptimizationResponse] = OrderedDict()
        self._optimization_cache_lock = Lock()
        self._optimization_cache_limit = 16

    async def optimize(self, request: OptimizeRequest) -> OptimizationResponse:
        cache_key = json.dumps(request.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        with self._optimization_cache_lock:
            cached = self._optimization_cache.get(cache_key)
            if cached is not None:
                self._optimization_cache.move_to_end(cache_key)
                if cached.optimization_status == "completed":
                    tariff = request.constraints.get("tariff_inr_per_kwh", self.tariff_per_kwh)
                    emissions = request.constraints.get("emission_factor_kg_per_kwh", self.emission_factor_kg_per_kwh)
                    self._last_scenario_savings = _savings_response(
                        cached.baseline_energy_kwh or 0.0,
                        cached.optimized_energy_kwh or 0.0,
                        tariff,
                        emissions,
                        "Savings are simulated schedule estimates; no devices are controlled.",
                    )
                return cached.model_copy(deep=True)
        constraints = request.constraints
        _reject_unknown(set(constraints), _OPTIMIZATION_KEYS, "optimization constraint")
        day_offset = _integer_parameter(constraints, "day_offset", 0, 0, 60)
        target_date = None
        records, period, day = await self._get_day(day_offset, target_date)
        records_by_room: dict[str, list[CampusDatasetRecord]] = defaultdict(list)
        for record in records:
            records_by_room[record.room_id].append(record)
        requested_rooms = request.room_ids or sorted(records_by_room)
        missing_rooms = sorted(set(requested_rooms) - set(records_by_room))
        if missing_rooms:
            raise RecordNotFound("Room")
        tariff = constraints.get("tariff_inr_per_kwh", self.tariff_per_kwh)
        emissions = constraints.get("emission_factor_kg_per_kwh", self.emission_factor_kg_per_kwh)
        if request.objective == "cost_savings" and tariff is None:
            return _optimization_unavailable("Electricity tariff is not configured; cost optimization cannot be calculated.")
        if request.objective == "carbon_reduction" and emissions is None:
            return _optimization_unavailable("Grid emission factor is not configured; carbon optimization cannot be calculated.")
        comfort_min = constraints.get("comfort_min_c")
        comfort_max = constraints.get("comfort_max_c")
        if (comfort_min is None) != (comfort_max is None):
            raise CampusPulseError("validation_error", "comfort_min_c and comfort_max_c must be provided together.", 422)
        if comfort_min is not None and comfort_min >= comfort_max:
            raise CampusPulseError("validation_error", "comfort_min_c must be below comfort_max_c.", 422)
        runtime = constraints.get("max_runtime_seconds", self.max_runtime_seconds)
        if not 0.1 <= runtime <= 30:
            raise CampusPulseError("validation_error", "max_runtime_seconds must be between 0.1 and 30.", 422)

        from time import monotonic

        deadline = monotonic() + runtime
        baseline_total = 0.0
        optimized_total = 0.0
        schedules: list[EquipmentSchedule] = []
        results: list[RoomOptimization] = []
        for room_id in requested_rooms:
            room_records = records_by_room[room_id]
            remaining = deadline - monotonic()
            if remaining <= 0:
                results.append(RoomOptimization("unknown", "Optimization time limit reached before this room was solved."))
                continue
            result = await asyncio.to_thread(
                optimize_room,
                room_records,
                comfort_min_c=comfort_min,
                comfort_max_c=comfort_max,
                tariff_per_kwh=tariff,
                objective=request.objective,
                max_runtime_seconds=remaining,
            )
            results.append(result)
            if result.baseline_energy_kwh is not None:
                baseline_total += result.baseline_energy_kwh
            if result.status not in {"optimal", "feasible"} or result.optimized_energy_kwh is None:
                continue
            optimized_total += result.optimized_energy_kwh
            schedules.extend(_equipment_schedules(room_id, day, room_records, result.schedules or []))

        failures = [result for result in results if result.status not in {"optimal", "feasible"}]
        message_pieces = [
            f"Simulated equipment schedule for {day.isoformat()} from source period {period.source_dataset}.",
            "Class timetable and expected occupancy come from the dataset; class-essential equipment is kept on (fans/lights, plus computers for labs or projectors for teaching rooms).",
            "Comfort uses dataset thermal capacity, heat transfer, AC COP, initial indoor temperature, outdoor temperature and comfort limits.",
            "No unavailable equipment power or thermal parameters are replaced with zero or defaults.",
        ]
        if failures:
            statuses = sorted({result.status for result in failures})
            message_pieces.append("No complete campus total is returned because one or more rooms failed: " + "; ".join(result.message for result in failures[:3]))
            status = "infeasible" if "infeasible" in statuses else "unavailable"
            response = OptimizationResponse(
                data_status="simulated",
                message=" ".join(message_pieces),
                recommended_schedules=schedules,
                baseline_energy_kwh=round(baseline_total, 6) if baseline_total > 0 else None,
                optimized_energy_kwh=None,
                optimization_status=status,
            )
            if status == "infeasible":
                self._cache_optimization(cache_key, response)
            return response
        optimality = (
            "CP-SAT status OPTIMAL for every room; all schedules are proven optimal."
            if all(item.status == "optimal" for item in results)
            else "CP-SAT status FEASIBLE for at least one room; a schedule was found but optimality was not proven."
        )
        message_pieces.append(optimality)
        if tariff is None:
            message_pieces.append("Tariff is not configured; financial savings are unavailable.")
        if emissions is None:
            message_pieces.append("Grid emission factor is not configured; CO2 savings are unavailable.")
        baseline_total = round(baseline_total, 6)
        optimized_total = round(optimized_total, 6)
        self._last_scenario_savings = _savings_response(
            baseline_total, optimized_total, tariff, emissions,
            "Savings are simulated schedule estimates; no devices are controlled.",
        )
        response = OptimizationResponse(
            data_status="simulated",
            message=" ".join(message_pieces),
            recommended_schedules=schedules,
            baseline_energy_kwh=baseline_total,
            optimized_energy_kwh=optimized_total,
            optimization_status="completed",
        )
        if "CP-SAT status OPTIMAL for every room" in response.message:
            self._cache_optimization(cache_key, response)
        return response

    def _cache_optimization(self, key: str, response: OptimizationResponse) -> None:
        with self._optimization_cache_lock:
            self._optimization_cache[key] = response.model_copy(deep=True)
            self._optimization_cache.move_to_end(key)
            while len(self._optimization_cache) > self._optimization_cache_limit:
                self._optimization_cache.popitem(last=False)

    async def simulate(self, request: SimulateRequest) -> SimulationResponse:
        parameters = request.parameters
        _reject_unknown(set(parameters), _SIMULATION_KEYS, "simulation parameter")
        room_id = parameters.get("room_id")
        if room_id is not None and (not isinstance(room_id, str) or not room_id.strip()):
            raise CampusPulseError("validation_error", "room_id must be a non-empty string.", 422)
        day_offset = _integer_parameter(parameters, "day_offset", 0, 0, 60)
        target_date = None
        if "date" in parameters:
            try:
                target_date = date.fromisoformat(str(parameters["date"]))
            except ValueError as exc:
                raise CampusPulseError("validation_error", "date must use ISO format YYYY-MM-DD.", 422) from exc
        occupancy_multiplier = _numeric_parameter(parameters, "occupancy_multiplier", 1.0)
        if occupancy_multiplier < 0:
            raise CampusPulseError("validation_error", "occupancy_multiplier must be non-negative.", 422)
        if "hours" in parameters and "operating_hours" in parameters:
            raise CampusPulseError("validation_error", "Use either hours or operating_hours, not both.", 422)
        # `hours` is retained as a concise alias used by the existing API guide.
        operating_hours = parameters.get("operating_hours", parameters.get("hours"))
        if operating_hours is not None and (
            isinstance(operating_hours, bool) or not isinstance(operating_hours, (int, float))
            or not math.isfinite(operating_hours) or not 0 <= operating_hours <= 24
        ):
            raise CampusPulseError("validation_error", "operating_hours must be between 0 and 24.", 422)
        outdoor_offset = _numeric_parameter(parameters, "outdoor_temp_offset_c", 0.0)
        ac_mode = parameters.get("ac_scheduling", "baseline")
        equipment_mode = parameters.get("equipment_scheduling", "baseline")
        if ac_mode not in {"baseline", "off_when_unoccupied", "class_only", "always_on"}:
            raise CampusPulseError("validation_error", "ac_scheduling must be baseline, off_when_unoccupied, class_only, or always_on.", 422)
        if equipment_mode not in {"baseline", "occupied_only", "all_on"}:
            raise CampusPulseError("validation_error", "equipment_scheduling must be baseline, occupied_only, or all_on.", 422)

        records, period, day = await self._get_day(day_offset, target_date)
        if room_id is not None:
            records = [record for record in records if record.room_id == room_id]
            if not records:
                raise RecordNotFound("Room")
        by_room: dict[str, list[CampusDatasetRecord]] = defaultdict(list)
        for record in records:
            by_room[record.room_id].append(record)
        if any(not _complete_day(room_records) for room_records in by_room.values()):
            return SimulationResponse(
                data_status="simulated",
                message="A complete 48-slot dataset day is required; incomplete room data was not converted into zero energy.",
                input_assumptions={**parameters, "source_dataset": period.source_dataset, "selected_date": day.isoformat()},
            )
        baseline_total = 0.0
        simulated_total = 0.0
        completeness = True
        comfort_violations = 0
        thermal_complete = True
        scenario_records: list[CampusDatasetRecord] = []
        for room_records in by_room.values():
            adjusted = _apply_scenario(room_records, occupancy_multiplier, operating_hours, outdoor_offset)
            scenario_records.extend(adjusted)
            for record, scenario_record in zip(room_records, adjusted):
                baseline = baseline_energy_kwh(record)
                if baseline is None:
                    completeness = False
                else:
                    baseline_total += baseline
            schedule = _scenario_schedules(adjusted, equipment_mode, ac_mode, occupancy_multiplier)
            for record, units in zip(adjusted, schedule):
                if any(value < 0 for value in units.values()):
                    completeness = False
                    continue
                unchanged_schedule = (
                    equipment_mode == "baseline"
                    and ac_mode == "baseline"
                    and operating_hours is None
                    and occupancy_multiplier == 1
                )
                runtime_by_group = _scenario_runtimes(record, units, equipment_mode, ac_mode)
                energy = baseline_energy_kwh(record) if unchanged_schedule else (
                    scheduled_energy_kwh(record, units, runtime_minutes_by_group=runtime_by_group)
                    if runtime_by_group is not None else None
                )
                if energy is None:
                    completeness = False
                else:
                    simulated_total += energy
            temps = simulate_temperature(adjusted, [units["ac"] for units in schedule])
            if temps is None:
                thermal_complete = False
            else:
                comfort_violations += sum(
                    1 for record, temp_value in zip(adjusted, temps)
                    if _occupied(record) and not (
                        (number(record, "comfort_min_temperature_c") is None or temp_value >= number(record, "comfort_min_temperature_c"))
                        and (number(record, "comfort_max_temperature_c") is None or temp_value <= number(record, "comfort_max_temperature_c"))
                    )
                )

        tariff = _optional_request_factor(parameters, "tariff_inr_per_kwh", self.tariff_per_kwh)
        emissions = _optional_request_factor(parameters, "emission_factor_kg_per_kwh", self.emission_factor_kg_per_kwh)
        assumptions = {key: value for key, value in parameters.items()}
        assumptions.update({"source_dataset": period.source_dataset, "selected_date": day.isoformat(), "interval_minutes": INTERVAL_MINUTES})
        assumptions["tariff_inr_per_kwh"] = tariff if tariff is not None else "not configured"
        assumptions["emission_factor_kg_per_kwh"] = emissions if emissions is not None else "not configured"
        message = (
            "Simulated what-if energy from dataset equipment power, units and 30-minute runtime. "
            "Thermal predictions use supplied thermal parameters only; occupant heat gain is unavailable and omitted. "
            + (
                f" Modeled occupied-slot comfort violations: {comfort_violations}."
                if thermal_complete else " Thermal comfort could not be evaluated because one or more inputs are missing."
            )
            + " Results are not measured savings."
        )
        if not completeness:
            message += " One or more equipment powers, operating units, runtimes or standby values were missing; complete energy totals are unavailable."
        baseline_value = round(baseline_total, 6) if completeness else None
        simulated_value = round(simulated_total, 6) if completeness else None
        comparison = None
        if baseline_value is not None and simulated_value is not None:
            difference = round(simulated_value - baseline_value, 6)
            difference_pct = round(difference / baseline_value * 100.0, 4) if baseline_value else 0.0
            comparison = ScenarioComparison(
                baseline_energy_kwh=baseline_value,
                energy_difference_kwh=difference,
                difference_percent=difference_pct,
            )
            self._last_scenario_savings = _savings_response(
                baseline_value, simulated_value, tariff, emissions,
                "What-if savings are calculated from the simulated schedule and configured factors only.",
            )
        digest = hashlib.sha256(f"{request.scenario_name}|{day.isoformat()}|{sorted(parameters.items())}".encode()).hexdigest()[:20]
        return SimulationResponse(
            data_status="simulated",
            message=message,
            scenario_id=f"scenario-{digest}",
            input_assumptions=assumptions,
            simulated_energy_kwh=simulated_value,
            comparison=comparison,
        )

    async def savings(self, query: SavingsQuery) -> SavingsResponse:
        if query.period is None and self._last_scenario_savings is not None:
            return self._last_scenario_savings
        period = (query.period or "latest_day").casefold()
        if period in {"scenario", "latest_scenario"}:
            if self._last_scenario_savings is not None:
                return self._last_scenario_savings
            return SavingsResponse(
                data_status="simulated",
                message="No optimization or what-if run has been calculated in this process yet.",
            )
        day_counts = {"day": 1, "latest_day": 1, "week": 7, "month": 30}
        if period not in day_counts:
            raise CampusPulseError("validation_error", "period must be day, week, month, or scenario.", 422)
        snapshot = await self._snapshot_provider()
        latest = snapshot.latest_period()
        if latest is None:
            return SavingsResponse(data_status="simulated", message="No dataset period is available for savings.")
        daily = sorted(
            ((day, aggregate) for (key, day), aggregate in snapshot.daily_energy.items() if key == latest),
            key=lambda item: item[0],
        )
        if not daily:
            return SavingsResponse(data_status="simulated", message="No daily dataset values are available for savings.")
        count = day_counts[period]
        last_day = daily[-1][0]
        first_day = last_day - timedelta(days=count - 1)
        selected = [(day, aggregate) for day, aggregate in daily if first_day <= day <= last_day]
        expected_days = (last_day - first_day).days + 1
        complete_days = len(selected) == expected_days
        complete_avoidable = complete_days and all(
            aggregate.avoidable_record_count == aggregate.record_count for _, aggregate in selected
        )
        baseline = sum(aggregate.observed_energy_kwh for _, aggregate in selected)
        saved = sum(aggregate.avoidable_energy_kwh for _, aggregate in selected) if complete_avoidable else None
        if saved is not None and saved > baseline:
            saved = None
        pct = (saved / baseline * 100.0) if saved is not None and baseline > 0 else (0.0 if saved == 0 else None)
        tariff = self.tariff_per_kwh
        emissions = self.emission_factor_kg_per_kwh
        return SavingsResponse(
            data_status="simulated",
            message=(
                f"Source-provided simulated avoidable-energy estimates for {len(selected)} day(s) of {latest.source_dataset}. "
                + ("Currency savings require a configured tariff." if tariff is None else "Money saved uses the configured INR/kWh tariff.")
                + (" CO2 avoided requires a configured emission factor." if emissions is None else "CO2 avoided uses the configured kg/kWh factor.")
            ),
            energy_saved_kwh=round(saved, 6) if saved is not None else None,
            money_saved=round(saved * tariff, 2) if saved is not None and tariff is not None else None,
            co2_avoided_kg=round(saved * emissions, 6) if saved is not None and emissions is not None else None,
            savings_percentage=round(pct, 4) if pct is not None else None,
        )

    async def recommendations(
        self,
        query: RecommendationsQuery,
        *,
        anomaly_provider: AnomalyProvider,
        forecast_provider: ForecastProvider,
    ) -> RecommendationsResponse:
        anomalies = await anomaly_provider(query.room_id)
        latest_anomalies = sorted(anomalies.anomalies, key=lambda item: item.timestamp, reverse=True)
        selected_rooms: list[str] = []
        if query.room_id:
            selected_rooms = [query.room_id]
        else:
            for anomaly in latest_anomalies:
                if anomaly.room_id not in selected_rooms:
                    selected_rooms.append(anomaly.room_id)
                if len(selected_rooms) == 3:
                    break
        if not selected_rooms:
            records, _, _ = await self._get_day(0, None)
            selected_rooms = sorted({record.room_id for record in records})[:3]

        used_llm_any = False
        recommendations: list[Recommendation] = []
        for room in selected_rooms:
            forecast = await forecast_provider(room)
            forecast_kwh = sum(point.predicted_energy_kwh for point in forecast.forecasts) if forecast.forecasts else None
            result = await self.optimize(OptimizeRequest(room_ids=[room]))
            saved = None
            impact = None
            if result.optimization_status == "completed" and result.baseline_energy_kwh is not None and result.optimized_energy_kwh is not None:
                computed_savings = _savings_response(
                    result.baseline_energy_kwh,
                    result.optimized_energy_kwh,
                    self.tariff_per_kwh,
                    self.emission_factor_kg_per_kwh,
                    "Recommendation impact from the schedule optimizer.",
                )
                saved = computed_savings.energy_saved_kwh
                impact = EstimatedImpact(
                    energy_saved_kwh=computed_savings.energy_saved_kwh,
                    money_saved=computed_savings.money_saved,
                    co2_avoided_kg=computed_savings.co2_avoided_kg,
                    savings_percentage=computed_savings.savings_percentage,
                )
            related = next((item for item in latest_anomalies if item.room_id == room), None)
            digest = hashlib.sha256(f"{room}|{related.timestamp.isoformat() if related else 'schedule-review'}".encode()).hexdigest()[:16]
            if related:
                reason = f"Isolation Forest flagged a simulated record at {related.timestamp.isoformat()}; this label does not identify a cause."
            else:
                reason = "Recommendation is based on the room dataset and schedule simulation; no anomaly was available for the selected room."
            if forecast_kwh is not None:
                reason += f" LightGBM forecasts {forecast_kwh:.3f} kWh of normal energy over the returned forecast horizon."
            reason += " " + result.message
            recommendation_text = "Review the modeled equipment schedule with facilities staff; no device control is performed."
            if saved is not None:
                recommendation_text = f"Review the modeled schedule, which estimates up to {saved:.3f} kWh lower energy for the selected day under the stated simulator assumptions."

            used_llm_for_item = False
            if self._advisor is not None:
                facts = {
                    "room_id": room,
                    "data_status": "simulated",
                    "optimization_status": result.optimization_status,
                    "baseline_energy_kwh": result.baseline_energy_kwh,
                    "optimized_energy_kwh": result.optimized_energy_kwh,
                    "estimated_savings": {
                        "energy_saved_kwh": impact.energy_saved_kwh if impact else saved,
                        "money_saved_inr": impact.money_saved if impact else None,
                        "co2_avoided_kg": impact.co2_avoided_kg if impact else None,
                        "savings_percentage": impact.savings_percentage if impact else None,
                    },
                    "forecast_horizon_24h_kwh": round(forecast_kwh, 3) if forecast_kwh is not None else None,
                    "latest_anomaly_flag": {
                        "timestamp": related.timestamp.isoformat(),
                        "anomaly_type": related.anomaly_type,
                        "estimated_avoidable_energy_kwh": related.estimated_avoidable_energy_kwh,
                    } if related else None,
                    "physical_control": False,
                }
                llm_output = await self._advisor.advise(facts)
                if llm_output is not None:
                    recommendation_text, reason = llm_output
                    used_llm_for_item = True

            recommendations.append(Recommendation(
                recommendation_id=f"rec-{digest}",
                room_id=room,
                recommendation_text=recommendation_text,
                reason=reason,
                estimated_impact=impact,
            ))
            used_llm_any = used_llm_any or used_llm_for_item

        response_message = (
            "Recommendations combine simulated dataset records, anomaly detections, forecasts and CP-SAT schedules, phrased via DeepSeek advisory AI using computed metrics only; no device control is performed."
            if used_llm_any
            else "Recommendations combine simulated dataset records, anomaly detections, forecasts and equipment schedule estimates; they are advisory and make no causal claim."
        )
        return RecommendationsResponse(
            data_status="simulated",
            message=response_message,
            recommendations=recommendations,
        )

    async def _get_day(self, day_offset: int, target_date: date | None):
        period, selected_day, records = await self._day_provider(day_offset, target_date)
        return records, period, selected_day


def _optimization_unavailable(message: str) -> OptimizationResponse:
    return OptimizationResponse(
        data_status="simulated", message=message, optimization_status="unavailable"
    )


def _equipment_schedules(room_id: str, selected_day: date, records, plan: list[dict]) -> list[EquipmentSchedule]:
    if not records:
        return []
    schedules: list[EquipmentSchedule] = []
    for group in _ENERGY_GROUPS:
        counts = next((entry["units"] for entry in plan if entry["group"] == group), [])
        start_index: int | None = None
        for index in range(len(records) + 1):
            on = index < len(records) and index < len(counts) and counts[index] > 0
            if on and start_index is None:
                start_index = index
            if not on and start_index is not None:
                start_time = records[start_index].timestamp.timetz().replace(tzinfo=None)
                end_dt = records[index - 1].timestamp + timedelta(minutes=INTERVAL_MINUTES)
                end_time = end_dt.timetz().replace(tzinfo=None)
                schedules.append(EquipmentSchedule(
                    equipment_id=f"{room_id}:{group}",
                    room_id=room_id,
                    start_time=start_time,
                    end_time=end_time,
                    weekdays=[selected_day.isoweekday()],
                ))
                start_index = None
    return schedules


def _savings_response(baseline: float, optimized: float, tariff: float | None, emissions: float | None, message: str) -> SavingsResponse:
    saved = max(0.0, baseline - optimized)
    percentage = saved / baseline * 100.0 if baseline > 0 else 0.0
    return SavingsResponse(
        data_status="simulated",
        message=message + " Energy, financial and carbon figures are modeled estimates.",
        energy_saved_kwh=round(saved, 6),
        money_saved=round(saved * tariff, 2) if tariff is not None else None,
        co2_avoided_kg=round(saved * emissions, 6) if emissions is not None else None,
        savings_percentage=round(min(100.0, percentage), 4),
    )


def _reject_unknown(keys: set[str], allowed: set[str], label: str) -> None:
    unknown = sorted(keys - allowed)
    if unknown:
        raise CampusPulseError("validation_error", f"Unsupported {label}: {', '.join(unknown)}.", 422)


def _numeric_parameter(parameters, key: str, default: float) -> float:
    value = parameters.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise CampusPulseError("validation_error", f"{key} must be a finite number.", 422)
    return float(value)


def _integer_parameter(parameters, key: str, default: int, minimum: int, maximum: int) -> int:
    value = _numeric_parameter(parameters, key, default)
    if not value.is_integer() or not minimum <= value <= maximum:
        raise CampusPulseError("validation_error", f"{key} must be a whole number between {minimum} and {maximum}.", 422)
    return int(value)


def _optional_request_factor(parameters, key: str, configured: float | None) -> float | None:
    value = parameters.get(key, configured)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise CampusPulseError("validation_error", f"{key} must be a finite non-negative number.", 422)
    return float(value)


def _occupied(record: CampusDatasetRecord) -> bool:
    flag = record.extras.get("class_scheduled")
    scheduled = flag is not None and flag.casefold() in {"1", "true", "yes"}
    return scheduled or (record.expected_occupancy or 0) > 0


def _complete_day(records: Sequence[CampusDatasetRecord]) -> bool:
    if len(records) != 48:
        return False
    ordered = sorted(records, key=lambda record: record.timestamp)
    return all(
        (right.timestamp - left.timestamp).total_seconds() == INTERVAL_MINUTES * 60
        for left, right in zip(ordered, ordered[1:])
    ) and all(record.timestamp.date() == ordered[0].timestamp.date() for record in ordered)


def _apply_scenario(records, occupancy_multiplier: float, operating_hours: float | None, outdoor_offset: float):
    rows = list(records)
    schedule_start = None
    if operating_hours is not None:
        schedule_start = next((record.timestamp for record in rows if _occupied(record)), None)
        if schedule_start is None:
            raise CampusPulseError("validation_error", "operating_hours cannot be applied because this room/day has no scheduled activity.", 422)
    active_slots = int(round(operating_hours * 60 / INTERVAL_MINUTES)) if operating_hours is not None else None
    adjusted = []
    for record in rows:
        expected = record.expected_occupancy
        if expected is not None:
            expected = min(record.capacity, round(expected * occupancy_multiplier)) if record.capacity is not None else round(expected * occupancy_multiplier)
        extras = dict(record.extras)
        if outdoor_offset:
            outdoor = number(record, "outdoor_temperature_c")
            extras["outdoor_temperature_c"] = str(outdoor + outdoor_offset) if outdoor is not None else None
        if active_slots is not None:
            slot_index = int((record.timestamp - schedule_start).total_seconds() // (INTERVAL_MINUTES * 60))
            extras["class_scheduled"] = "1" if 0 <= slot_index < active_slots else "0"
        adjusted.append(replace(record, expected_occupancy=expected, extras=extras))
    return adjusted


def _scenario_schedules(
    records, equipment_mode: str, ac_mode: str, occupancy_multiplier: float
) -> list[dict[str, int]]:
    result = []
    for record in records:
        occupied = _occupied(record)
        current = {group: required_units(record, group) for group in _ENERGY_GROUPS}
        if equipment_mode == "baseline" and any(value is None for value in current.values()):
            return [{group: -1 for group in _ENERGY_GROUPS} for _ in records]
        chosen: dict[str, int] = {}
        for group in _ENERGY_GROUPS:
            count_key = DEVICE_GROUPS[group][0]
            installed = record.equipment_counts.get(count_key)
            if installed is None:
                chosen[group] = -1
            elif equipment_mode == "all_on":
                chosen[group] = installed
            elif equipment_mode == "occupied_only":
                chosen[group] = installed if occupied else 0
            else:
                chosen[group] = current[group] if current[group] is not None else -1
                if occupancy_multiplier != 1 and current[group] is not None:
                    chosen[group] = min(installed, max(0, math.ceil(current[group] * occupancy_multiplier)))
        ac_count = record.equipment_counts.get(DEVICE_GROUPS["ac"][0])
        if ac_mode == "always_on" and ac_count is not None:
            chosen["ac"] = ac_count
        elif ac_mode in {"off_when_unoccupied", "class_only"} and not occupied:
            chosen["ac"] = 0
        elif ac_mode in {"off_when_unoccupied", "class_only"} and ac_count is not None:
            chosen["ac"] = current["ac"] if current["ac"] is not None else -1
        result.append(chosen)
    return result


def _scenario_runtimes(record, units, equipment_mode: str, ac_mode: str):
    result: dict[str, float] = {}
    for group, (_, _, _, runtime_key) in DEVICE_GROUPS.items():
        if units[group] < 0:
            return None
        if units[group] == 0:
            result[group] = 0.0
        elif equipment_mode != "baseline" or (group == "ac" and ac_mode == "always_on"):
            result[group] = float(INTERVAL_MINUTES)
        else:
            runtime = number(record, runtime_key)
            if runtime is None:
                return None
            result[group] = runtime
    return result
