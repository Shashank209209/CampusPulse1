"""Transparent, assumption-based energy, money, carbon, and uncertainty estimates."""
from __future__ import annotations


def calculate_savings(baseline_kwh: float, optimized_kwh: float, *, tariff_per_kwh: float = 8.0,
                      grid_emission_kg_per_kwh: float = 0.716, uncertainty_pct: float | None = None) -> dict:
    """Calculate estimated savings. Tariff and emissions factor are configurable inputs."""
    if min(baseline_kwh, optimized_kwh, tariff_per_kwh, grid_emission_kg_per_kwh) < 0:
        raise ValueError("energy, tariff, and emission factor must be nonnegative")
    saved = max(0.0, baseline_kwh - optimized_kwh)
    pct = 100 * saved / baseline_kwh if baseline_kwh > 0 else 0.0
    result = {"baseline_kwh": round(baseline_kwh, 4), "optimized_kwh": round(optimized_kwh, 4),
              "energy_saved_kwh": round(saved, 4), "money_saved": round(saved * tariff_per_kwh, 2),
              "tariff_per_kwh": tariff_per_kwh, "co2_avoided_kg": round(saved * grid_emission_kg_per_kwh, 4),
              "grid_emission_kg_per_kwh": grid_emission_kg_per_kwh, "savings_pct": round(pct, 2),
              "estimate_label": "simulated estimate; not verified savings"}
    if uncertainty_pct is not None:
        if uncertainty_pct < 0:
            raise ValueError("uncertainty_pct must be nonnegative")
        margin = saved * uncertainty_pct / 100
        result["uncertainty_pct"] = uncertainty_pct
        result["energy_saved_range_kwh"] = [round(max(0.0, saved - margin), 4), round(saved + margin, 4)]
    return result
