"""Unit-explicit equipment energy and dataset-parameterized room thermal models."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

from app.services.dataset_repository import CampusDatasetRecord


INTERVAL_MINUTES = 30
DEVICE_GROUPS: dict[str, tuple[str, str, str, str]] = {
    "ac": ("num_ac", "ac_power_watts", "ac_units_on", "ac_runtime_minutes"),
    "fan": ("num_fans", "fan_power_watts", "fans_on", "fan_runtime_minutes"),
    "light": ("num_lights", "light_power_watts", "lights_on", "light_runtime_minutes"),
    "computer": ("num_computers", "computer_power_watts", "computers_on", "computer_runtime_minutes"),
    "projector": ("num_projectors", "projector_power_watts", "projectors_on", "projector_runtime_minutes"),
}


@dataclass(frozen=True, slots=True)
class ThermalModel:
    capacity_kwh_per_c: float
    heat_transfer_kw_per_c: float
    ac_cop: float
    comfort_min_c: float
    comfort_max_c: float
    initial_temperature_c: float


def number(record: CampusDatasetRecord, key: str) -> float | None:
    raw = record.extras.get(key)
    if raw is None or not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def required_units(record: CampusDatasetRecord, group: str) -> int | None:
    count_column, _, on_column, _ = DEVICE_GROUPS[group]
    installed = record.equipment_counts.get(count_column)
    if installed is None:
        return None
    active = number(record, on_column)
    if active is None or active < 0 or active > installed or not active.is_integer():
        return None
    return int(active)


def baseline_energy_kwh(record: CampusDatasetRecord) -> float | None:
    """Compute one half-hour baseline from rated watts, operating units and runtime."""
    total_kwh = 0.0
    for group, (count_key, power_key, on_key, runtime_key) in DEVICE_GROUPS.items():
        installed = record.equipment_counts.get(count_key)
        if installed is None:
            return None
        if installed == 0:
            continue
        power_w = number(record, power_key)
        active_units = number(record, on_key)
        runtime_minutes = number(record, runtime_key)
        if power_w is None or active_units is None or runtime_minutes is None:
            return None
        if power_w < 0 or active_units < 0 or active_units > installed or runtime_minutes < 0 or runtime_minutes > INTERVAL_MINUTES:
            return None
        total_kwh += power_w * active_units * runtime_minutes / 60.0 / 1000.0
    standby_w = number(record, "standby_power_watts")
    if standby_w is None or standby_w < 0:
        return None
    total_kwh += standby_w * INTERVAL_MINUTES / 60.0 / 1000.0
    return total_kwh


def scheduled_energy_kwh(
    record: CampusDatasetRecord,
    scheduled_units: Mapping[str, int],
    *,
    interval_minutes: int = INTERVAL_MINUTES,
    runtime_minutes_by_group: Mapping[str, float] | None = None,
) -> float | None:
    if interval_minutes <= 0:
        raise ValueError("interval_minutes must be positive")
    total_kwh = 0.0
    for group, (count_key, power_key, _, _) in DEVICE_GROUPS.items():
        installed = record.equipment_counts.get(count_key)
        if installed is None:
            return None
        units = scheduled_units.get(group, 0)
        if units < 0 or units > installed:
            raise ValueError(f"scheduled {group} units exceed known equipment availability")
        if installed == 0:
            continue
        power_w = number(record, power_key)
        if power_w is None or power_w < 0:
            return None
        runtime = (runtime_minutes_by_group or {}).get(group, interval_minutes)
        if not math.isfinite(runtime) or runtime < 0 or runtime > interval_minutes:
            return None
        total_kwh += power_w * units * runtime / 60.0 / 1000.0
    standby_w = number(record, "standby_power_watts")
    if standby_w is None or standby_w < 0:
        return None
    total_kwh += standby_w * interval_minutes / 60.0 / 1000.0
    return total_kwh


def thermal_model(
    record: CampusDatasetRecord,
    *,
    comfort_min_c: float | None = None,
    comfort_max_c: float | None = None,
) -> ThermalModel | None:
    capacity = number(record, "thermal_capacity_kwh_per_c")
    transfer = number(record, "heat_transfer_kw_per_c")
    cop = number(record, "ac_cop")
    initial = number(record, "indoor_temperature_start_c")
    lower = comfort_min_c if comfort_min_c is not None else number(record, "comfort_min_temperature_c")
    upper = comfort_max_c if comfort_max_c is not None else number(record, "comfort_max_temperature_c")
    if (
        capacity is None or capacity <= 0 or transfer is None or transfer < 0
        or cop is None or cop <= 0 or initial is None
        or lower is None or upper is None or lower >= upper
    ):
        return None
    return ThermalModel(capacity, transfer, cop, lower, upper, initial)


def simulate_temperature(
    records: Sequence[CampusDatasetRecord],
    ac_units: Sequence[int],
    *,
    interval_minutes: int = INTERVAL_MINUTES,
    comfort_min_c: float | None = None,
    comfort_max_c: float | None = None,
) -> list[float] | None:
    """Use the dataset's C, UA, COP, outdoor, and indoor-state values.

    Occupant heat gain is omitted because the dataset provides no calibrated
    occupant-to-watt conversion. These temperatures remain simulation estimates.
    """
    if len(records) != len(ac_units):
        raise ValueError("records and AC schedule lengths must match")
    if not records:
        return []
    model = thermal_model(records[0], comfort_min_c=comfort_min_c, comfort_max_c=comfort_max_c)
    if model is None:
        return None
    ac_w = number(records[0], "ac_power_watts")
    if ac_w is None:
        return None
    temperature = model.initial_temperature_c
    interval_hours = interval_minutes / 60.0
    result: list[float] = []
    for record, running in zip(records, ac_units):
        outdoor = number(record, "outdoor_temperature_c")
        if outdoor is None:
            return None
        decay = math.exp(-model.heat_transfer_kw_per_c * interval_hours / model.capacity_kwh_per_c)
        cooling_kwh = ac_w / 1000.0 * model.ac_cop * running * interval_hours
        temperature = outdoor + (temperature - outdoor) * decay - cooling_kwh / model.capacity_kwh_per_c
        result.append(temperature)
    return result
