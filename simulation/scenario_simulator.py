"""What-if scenario interface combining schedule optimization and savings."""
from __future__ import annotations

from copy import deepcopy

try:
    from .energy_optimizer import OptimizationConfig, optimize_schedule
    from .savings_calculator import calculate_savings
except ImportError:  # supports running this module directly from simulation/
    from energy_optimizer import OptimizationConfig, optimize_schedule
    from savings_calculator import calculate_savings


def simulate_scenario(slots: list[dict], *, ac_power_kw: float, current_schedule: list[int] | None = None,
                      tariff_per_kwh: float = 8.0, grid_emission_kg_per_kwh: float = 0.716,
                      occupancy_multiplier: float = 1.0, outdoor_temperature_delta_c: float = 0.0,
                      config: OptimizationConfig | None = None, uncertainty_pct: float | None = None) -> dict:
    """Rerun a scenario with changed occupancy/weather assumptions; no controls are sent."""
    if occupancy_multiplier < 0:
        raise ValueError("occupancy_multiplier cannot be negative")
    scenario = deepcopy(slots)
    for slot in scenario:
        slot["occupancy_fraction"] = min(1.0, max(0.0, float(slot["occupancy_fraction"]) * occupancy_multiplier))
        slot["outdoor_temperature_c"] = float(slot["outdoor_temperature_c"]) + outdoor_temperature_delta_c
    cfg = config or OptimizationConfig(tariff_per_kwh=tariff_per_kwh)
    optimized = optimize_schedule(scenario, ac_power_kw=ac_power_kw, config=cfg)
    if current_schedule is None:
        current_schedule = [int(bool(s.get("current_ac_on", s.get("class_scheduled", False)))) for s in scenario]
    if len(current_schedule) != len(scenario):
        raise ValueError("current_schedule length must match slots")
    baseline = sum(int(v) for v in current_schedule) * ac_power_kw * cfg.interval_hours
    optimized_kwh = optimized.get("energy_kwh")
    savings = calculate_savings(baseline, optimized_kwh or 0.0, tariff_per_kwh=tariff_per_kwh,
                                grid_emission_kg_per_kwh=grid_emission_kg_per_kwh,
                                uncertainty_pct=uncertainty_pct)
    return {"status": optimized["status"], "optimizer": optimized, "savings": savings,
            "assumptions": {"occupancy_multiplier": occupancy_multiplier,
                "outdoor_temperature_delta_c": outdoor_temperature_delta_c,
                "interval_minutes": round(cfg.interval_hours * 60), "data_kind": "simulated"},
            "recommendation_only": True}
