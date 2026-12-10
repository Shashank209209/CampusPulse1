"""Small transparent thermal model used for optimization scenarios.

This is a planning approximation, not a calibrated building-energy model.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class ThermalParameters:
    retention: float = 0.88
    occupancy_gain_c: float = 0.12
    cooling_per_ac_c: float = 0.85
    comfort_min_c: float = 22.0
    comfort_max_c: float = 26.0


def simulate_indoor_temperature(
    outdoor_temperature_c: Sequence[float],
    occupancy_fraction: Sequence[float],
    ac_on: Sequence[int | bool],
    initial_temperature_c: float = 25.0,
    params: ThermalParameters = ThermalParameters(),
) -> list[float]:
    """Step indoor temperature for equally sized intervals (30 minutes by default)."""
    n = len(outdoor_temperature_c)
    if len(occupancy_fraction) != n or len(ac_on) != n:
        raise ValueError("thermal input sequences must have equal lengths")
    if not 0 <= params.retention <= 1:
        raise ValueError("retention must be between 0 and 1")
    temp = float(initial_temperature_c)
    result = []
    for outdoor, occupied, ac in zip(outdoor_temperature_c, occupancy_fraction, ac_on):
        temp = (params.retention * temp + (1 - params.retention) * float(outdoor)
                + params.occupancy_gain_c * max(0.0, float(occupied))
                - params.cooling_per_ac_c * bool(ac))
        temp = min(40.0, max(10.0, temp))
        result.append(round(temp, 2))
    return result
