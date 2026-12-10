"""Equipment schedule optimization using OR-Tools CP-SAT when installed.

Input slots are half-hour intervals. The CP-SAT formulation minimizes electricity
cost plus switching penalties subject to mandatory class operation, essential loads,
and a simplified indoor-temperature comfort envelope. A deterministic safe fallback
is provided for environments where OR-Tools is not yet installed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

try:
    from .thermal_simulator import ThermalParameters, simulate_indoor_temperature
except ImportError:  # supports running this module directly from simulation/
    from thermal_simulator import ThermalParameters, simulate_indoor_temperature


@dataclass(frozen=True)
class OptimizationConfig:
    interval_hours: float = 0.5
    tariff_per_kwh: float = 8.0
    initial_temperature_c: float = 25.0
    comfort_min_c: float = 22.0
    comfort_max_c: float = 26.0
    switching_penalty: float = 0.02
    min_on_slots: int = 2
    min_off_slots: int = 2
    cooling_per_ac_c: float = 0.85
    max_runtime: float = 10.0


def optimize_schedule(
    slots: Sequence[dict], *, ac_power_kw: float, config: OptimizationConfig = OptimizationConfig(),
    initial_ac_on: bool = False, require_ac_for_class: bool = False,
) -> dict:
    """Optimize one controllable AC circuit over ordered half-hour slot dictionaries.

    Required per-slot keys: outdoor_temperature_c, occupancy_fraction, class_scheduled.
    Optional keys: essential_load_kw, ac_available, required_on. Results are advisory.
    Occupied class slots receive a comfort constraint; they do not automatically force
    the compressor on unless require_ac_for_class is explicitly enabled.
    """
    if not slots:
        return {"status": "empty", "engine": "none", "schedule": [], "energy_kwh": 0.0,
                "cost": 0.0, "indoor_temperature_c": []}
    if ac_power_kw < 0 or config.interval_hours <= 0:
        raise ValueError("AC power must be nonnegative and interval length positive")
    outdoors = [float(s["outdoor_temperature_c"]) for s in slots]
    occupancy = [float(s["occupancy_fraction"]) for s in slots]
    required = [bool(s.get("required_on", False) or (require_ac_for_class and s.get("class_scheduled", False))) for s in slots]
    available = [bool(s.get("ac_available", True)) for s in slots]
    if any(r and not a for r, a in zip(required, available)):
        raise ValueError("a slot requires AC but marks it unavailable")
    try:
        from ortools.sat.python import cp_model
        result = _solve_cp_sat(slots, outdoors, occupancy, required, available, ac_power_kw, config, initial_ac_on, cp_model)
        return result
    except ImportError:
        # Explicit fallback for a runnable demo without the optional solver package.
        chosen = [int(r) for r in required]
        temps = simulate_indoor_temperature(outdoors, occupancy, chosen, config.initial_temperature_c,
            ThermalParameters(cooling_per_ac_c=config.cooling_per_ac_c,
                comfort_min_c=config.comfort_min_c, comfort_max_c=config.comfort_max_c))
        # Extend runtime only where a hot/occupied room would otherwise exceed comfort.
        for i in range(len(chosen)):
            if not chosen[i] and occupancy[i] > 0 and (temps[i] > config.comfort_max_c or outdoors[i] > config.comfort_max_c + 2):
                chosen[i] = 1
                temps = simulate_indoor_temperature(outdoors, occupancy, chosen, config.initial_temperature_c,
                    ThermalParameters(cooling_per_ac_c=config.cooling_per_ac_c,
                        comfort_min_c=config.comfort_min_c, comfort_max_c=config.comfort_max_c))
        energy = sum(chosen) * ac_power_kw * config.interval_hours
        return {"status": "fallback_feasible_estimate", "engine": "heuristic_no_ortools",
            "schedule": chosen, "energy_kwh": round(energy, 4),
            "cost": round(energy * config.tariff_per_kwh, 2), "indoor_temperature_c": temps,
            "note": "Install requirements.txt to use the CP-SAT optimizer; fallback is a simulated estimate."}


def _solve_cp_sat(slots, outdoors, occupancy, required, available, ac_power_kw, config, initial_ac_on, cp_model):
    model = cp_model.CpModel()
    n = len(slots)
    ac = [model.NewBoolVar(f"ac_{i}") for i in range(n)]
    temp = [model.NewIntVar(100, 400, f"temp_tenths_c_{i}") for i in range(n + 1)]
    model.Add(temp[0] == round(config.initial_temperature_c * 10))
    for i in range(n):
        if not available[i]:
            model.Add(ac[i] == 0)
        if required[i]:
            model.Add(ac[i] == 1)
        # T[t+1] = 0.88*T[t] + 0.12*T_out + occupancy heat - AC cooling.
        # Temperatures use tenths of a degree and the equality is scaled by 100.
        out10 = round(outdoors[i] * 10)
        # temp variables are in tenths of a degree, so convert Celsius terms
        # to tenths before scaling the recurrence by 100.
        heat100 = round(0.12 * max(0.0, occupancy[i]) * 1000)
        cool100 = round(config.cooling_per_ac_c * 1000)
        predicted100 = 88 * temp[i] + 12 * out10 + heat100 - cool100 * ac[i]
        # Permit nearest-0.1 C quantization instead of requiring an exact fraction
        # of a tenth of a degree at every recurrence step.
        model.Add(100 * temp[i + 1] >= predicted100 - 50)
        model.Add(100 * temp[i + 1] <= predicted100 + 50)
        if occupancy[i] > 0:
            model.Add(temp[i + 1] >= round(config.comfort_min_c * 10))
            model.Add(temp[i + 1] <= round(config.comfort_max_c * 10))
    switches = []
    for i, var in enumerate(ac):
        sw = model.NewBoolVar(f"switch_{i}")
        up = model.NewBoolVar(f"start_{i}")
        down = model.NewBoolVar(f"stop_{i}")
        prev = int(initial_ac_on) if i == 0 else ac[i - 1]
        model.Add(var != prev).OnlyEnforceIf(sw)
        model.Add(var == prev).OnlyEnforceIf(sw.Not())
        # Exact transition indicators: up = current ON and previous OFF.
        if isinstance(prev, int):
            if prev == 0:
                model.Add(up == var)
                model.Add(down == 0)
            else:
                model.Add(up == 0)
                model.Add(down + var == 1)
        else:
            model.Add(up <= var)
            model.Add(up + prev <= 1)
            model.Add(up >= var - prev)
            model.Add(down <= prev)
            model.Add(down + var <= 1)
            model.Add(down >= prev - var)
        for j in range(i, min(n, i + max(1, config.min_on_slots))):
            model.Add(ac[j] == 1).OnlyEnforceIf(up)
        for j in range(i, min(n, i + max(1, config.min_off_slots))):
            model.Add(ac[j] == 0).OnlyEnforceIf(down)
        switches.append(sw)
    # Integer objective, costs scaled to preserve decimals.
    energy_cost_cents = round(ac_power_kw * config.interval_hours * config.tariff_per_kwh * 100)
    switch_cost_cents = round(config.switching_penalty * 100)
    model.Minimize(sum(energy_cost_cents * v for v in ac) + sum(switch_cost_cents * v for v in switches))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = config.max_runtime
    solver.parameters.num_search_workers = 8
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": "infeasible", "engine": "ortools_cp_sat", "schedule": [],
                "energy_kwh": None, "cost": None, "indoor_temperature_c": []}
    chosen = [solver.Value(v) for v in ac]
    temps = [round(solver.Value(v) / 10, 1) for v in temp[1:]]
    energy = sum(chosen) * ac_power_kw * config.interval_hours
    return {"status": "optimal" if status == cp_model.OPTIMAL else "feasible", "engine": "ortools_cp_sat",
            "schedule": chosen, "energy_kwh": round(energy, 4),
            "cost": round(energy * config.tariff_per_kwh, 2), "indoor_temperature_c": temps}
