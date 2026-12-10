"""30-minute CP-SAT scheduling constrained by available campus dataset inputs."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from app.services.dataset_repository import CampusDatasetRecord
from app.services.energy_simulation import (
    DEVICE_GROUPS,
    INTERVAL_MINUTES,
    baseline_energy_kwh,
    number,
    required_units,
    scheduled_energy_kwh,
    thermal_model,
)


ESSENTIAL_GROUPS = {
    "classroom": ("fan", "light", "projector"),
    "laboratory": ("fan", "light", "computer"),
    "seminar_hall": ("fan", "light", "projector"),
}


@dataclass(slots=True)
class RoomOptimization:
    status: str
    message: str
    baseline_energy_kwh: float | None = None
    optimized_energy_kwh: float | None = None
    schedules: list[dict] | None = None
    indoor_temperatures_c: list[float] | None = None


def optimize_room(
    records: Sequence[CampusDatasetRecord],
    *,
    comfort_min_c: float | None,
    comfort_max_c: float | None,
    tariff_per_kwh: float | None,
    objective: str,
    max_runtime_seconds: float,
) -> RoomOptimization:
    if not records:
        return RoomOptimization("unavailable", "No room intervals are available for the selected date.")
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return RoomOptimization("unavailable", "OR-Tools CP-SAT is not installed.")

    room_id = records[0].room_id
    if any(record.room_id != room_id for record in records):
        return RoomOptimization("unavailable", "Optimization must receive intervals for one room.")
    if len(records) != 48 or any(
        (right.timestamp - left.timestamp).total_seconds() != INTERVAL_MINUTES * 60
        for left, right in zip(records, records[1:])
    ):
        return RoomOptimization("unavailable", "A complete, ordered 48-slot day at 30-minute intervals is required.")
    baseline = [baseline_energy_kwh(record) for record in records]
    if any(value is None for value in baseline):
        return RoomOptimization(
            "unavailable",
            "Required equipment counts, rated watts, operating units, runtime, or standby power are missing.",
        )
    thermal = thermal_model(records[0], comfort_min_c=comfort_min_c, comfort_max_c=comfort_max_c)
    if thermal is None or number(records[0], "ac_power_watts") is None:
        return RoomOptimization(
            "unavailable", "Dataset thermal capacity, heat transfer, AC performance, initial temperature, or comfort limits are missing."
        )
    if any(number(record, "outdoor_temperature_c") is None for record in records):
        return RoomOptimization("unavailable", "Outdoor temperature is missing for one or more selected intervals.")

    count_by_group: dict[str, list[int]] = {}
    power_by_group: dict[str, list[float]] = {}
    for group, (count_key, power_key, _, _) in DEVICE_GROUPS.items():
        counts = [record.equipment_counts.get(count_key) for record in records]
        powers = [number(record, power_key) for record in records]
        if any(value is None for value in counts) or any(value is None for value in powers):
            return RoomOptimization("unavailable", f"Installed units or rated power for {group} equipment are missing.")
        if any(value < 0 for value in counts) or any(value is None or value < 0 for value in powers):
            return RoomOptimization("unavailable", f"Invalid equipment inventory or power for {group} equipment.")
        count_by_group[group] = [int(value) for value in counts]
        power_by_group[group] = [float(value) for value in powers]

    model = cp_model.CpModel()
    slots = len(records)
    units = {
        group: [model.NewIntVar(0, count_by_group[group][i], f"{group}_units_{i}") for i in range(slots)]
        for group in DEVICE_GROUPS
    }
    active = []
    room_type = (records[0].room_type or "").casefold()
    essential = ESSENTIAL_GROUPS.get(room_type, ("fan", "light"))
    for i, record in enumerate(records):
        occupied = _truth(record.extras.get("class_scheduled")) or (record.expected_occupancy or 0) > 0
        if occupied:
            for group in essential:
                if count_by_group[group][i] > 0:
                    model.Add(units[group][i] == count_by_group[group][i])
        active.append(occupied)

    temperatures = _add_thermal_constraints(
        model, records, units["ac"], thermal.capacity_kwh_per_c,
        thermal.heat_transfer_kw_per_c, thermal.ac_cop,
        comfort_min_c=thermal.comfort_min_c, comfort_max_c=thermal.comfort_max_c,
        ac_power_watts=power_by_group["ac"],
    )
    if temperatures is None:
        return RoomOptimization("unavailable", "A complete temperature input series is unavailable.")

    switch_changes = []
    energy_terms = []
    for group in DEVICE_GROUPS:
        for i, variable in enumerate(units[group]):
            energy_mwh_per_unit = round(power_by_group[group][i] * INTERVAL_MINUTES / 60.0 * 1000)
            energy_terms.append(energy_mwh_per_unit * variable)
            change = model.NewIntVar(0, max(count_by_group[group][i], count_by_group[group][i - 1] if i else 0), f"{group}_change_{i}")
            previous = 0 if i == 0 else units[group][i - 1]
            model.Add(change >= variable - previous)
            model.Add(change >= previous - variable)
            switch_changes.append(change)
    max_switch_total = max(1, sum(max(values, default=0) * 2 for values in count_by_group.values()) * slots)
    model.Minimize(sum(energy_terms) * (max_switch_total + 1) + sum(switch_changes))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_runtime_seconds
    solver.parameters.num_search_workers = 8
    solver_status = solver.Solve(model)
    if solver_status == cp_model.INFEASIBLE:
        return RoomOptimization(
            "infeasible",
            "CP-SAT status INFEASIBLE. No schedule satisfied the combined class-essential equipment, installed-unit, thermal-balance, and occupied-slot comfort constraints. Check the room/day temperature inputs and AC capacity; constraints were not relaxed.",
            baseline_energy_kwh=round(sum(baseline), 6),
            schedules=[],
        )
    if solver_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        status = "unknown" if solver_status == cp_model.UNKNOWN else "solver_error"
        return RoomOptimization("unavailable", f"CP-SAT status {status.upper()}; no schedule is reported.", baseline_energy_kwh=round(sum(baseline), 6), schedules=[])

    plan = {group: [solver.Value(value) for value in variables] for group, variables in units.items()}
    optimized = [
        scheduled_energy_kwh(record, {group: plan[group][i] for group in DEVICE_GROUPS})
        for i, record in enumerate(records)
    ]
    if any(value is None for value in optimized):
        return RoomOptimization("unavailable", "Optimized energy could not be calculated from complete equipment ratings.")
    temperatures_c = [solver.Value(variable) / 10.0 for variable in temperatures]
    status = "optimal" if solver_status == cp_model.OPTIMAL else "feasible"
    statement = "CP-SAT status OPTIMAL; the schedule is proven optimal." if status == "optimal" else "CP-SAT status FEASIBLE; a feasible schedule was found but optimality was not proven."
    if objective == "cost_savings" and tariff_per_kwh is None:
        statement += " Electricity tariff is not configured; cost optimization is unavailable."
        return RoomOptimization("unavailable", statement, round(sum(baseline), 6), None, [])
    statement += " The objective is energy minimization; a uniform configured tariff/carbon factor is a constant multiplier."
    return RoomOptimization(
        status,
        statement,
        round(sum(baseline), 6),
        round(sum(optimized), 6),
        [{"group": group, "units": values} for group, values in plan.items()],
        temperatures_c,
    )


def _add_thermal_constraints(
    model,
    records: Sequence[CampusDatasetRecord],
    ac_units,
    capacity_kwh_per_c: float,
    heat_transfer_kw_per_c: float,
    ac_cop: float,
    *,
    comfort_min_c: float,
    comfort_max_c: float,
    ac_power_watts: Sequence[float],
):
    from ortools.sat.python import cp_model

    initial = number(records[0], "indoor_temperature_start_c")
    if initial is None:
        return None
    interval_hours = INTERVAL_MINUTES / 60.0
    decay = math.exp(-heat_transfer_kw_per_c * interval_hours / capacity_kwh_per_c)
    scale = 1000
    decay_int = round(decay * scale)
    outside = [number(record, "outdoor_temperature_c") for record in records]
    if any(value is None for value in outside):
        return None
    lows = [initial, comfort_min_c, *(float(value) for value in outside)]
    highs = [initial, comfort_max_c, *(float(value) for value in outside)]
    lo_tenths = math.floor(min(lows) - 30) * 10
    hi_tenths = math.ceil(max(highs) + 30) * 10
    temperature = [model.NewIntVar(lo_tenths, hi_tenths, f"room_temp_{i}") for i in range(len(records) + 1)]
    model.Add(temperature[0] == round(initial * 10))
    for i, record in enumerate(records):
        outside_tenths = round(float(outside[i]) * 10)
        cooling_tenths_per_unit = round(
            ac_power_watts[i] / 1000.0 * ac_cop * interval_hours / capacity_kwh_per_c * 10 * scale
        )
        predicted_scaled = (
            decay_int * temperature[i]
            + (scale - decay_int) * outside_tenths
            - cooling_tenths_per_unit * ac_units[i]
        )
        # Integer tenths quantize the first-order thermal balance by at most 0.05 C.
        model.Add(scale * temperature[i + 1] >= predicted_scaled - scale // 2)
        model.Add(scale * temperature[i + 1] <= predicted_scaled + scale // 2)
        occupied = _truth(record.extras.get("class_scheduled")) or (record.expected_occupancy or 0) > 0
        if occupied:
            model.Add(temperature[i + 1] >= math.ceil(comfort_min_c * 10))
            model.Add(temperature[i + 1] <= math.floor(comfort_max_c * 10))
    return temperature[1:]


def _truth(value: str | None) -> bool:
    return value is not None and value.strip().casefold() in {"1", "true", "yes"}
