"""Reproducible software-only synthetic campus and half-hour energy data."""
from __future__ import annotations

import numpy as np
import pandas as pd


try:
    from .campus_config import CampusConfig, ROOM_MIX
except ImportError:  # supports running this module directly from simulation/
    from campus_config import CampusConfig, ROOM_MIX


def _rooms(rng: np.random.Generator) -> list[dict]:
    rooms = []
    idx = 0
    for room_type, count in ROOM_MIX:
        for _ in range(count):
            idx += 1
            building = f"B{((idx - 1) % 3) + 1:02d}"
            cap = {"classroom": 40, "laboratory": 30, "seminar_hall": 100}[room_type]
            n_ac = {"classroom": 2, "laboratory": 2, "seminar_hall": 4}[room_type]
            n_fans = max(2, round(cap / 12))
            n_lights = max(4, round(cap / 5))
            n_computers = 30 if room_type == "laboratory" else (2 if room_type == "classroom" else 4)
            n_projectors = 1
            ac_kw = 1.5
            fan_kw = 0.075
            light_kw = 0.018
            computer_kw = 0.12
            projector_kw = 0.30
            installed = n_ac * ac_kw + n_fans * fan_kw + n_lights * light_kw + n_computers * computer_kw + projector_kw
            rooms.append({
                "building_id": building, "room_id": f"R{idx:03d}", "room_type": room_type,
                "capacity": cap, "area_sqft": int(cap * 18), "num_ac": n_ac,
                "num_fans": n_fans, "num_lights": n_lights,
                "num_computers": n_computers, "num_projectors": n_projectors,
                "ac_unit_kw": ac_kw, "fan_unit_kw": fan_kw, "light_unit_kw": light_kw,
                "computer_unit_kw": computer_kw, "projector_unit_kw": projector_kw,
                "installed_power_kw": round(installed, 3),
                "essential_load_kw": round(0.08 + (0.18 if room_type == "laboratory" else 0.0), 3),
                "thermal_mass": float(rng.uniform(0.80, 0.94)),
            })
    return rooms


def _scheduled(room_type: str, room_phase: int, ts: pd.Timestamp) -> bool:
    hour = ts.hour + ts.minute / 60
    if ts.dayofweek >= 5:
        return False
    if room_type == "laboratory":
        return bool(9 <= hour < 17 and int(hour) % 2 == 1)
    return bool(8 <= hour < 17 and (int(hour) + room_phase) % 3 != 0)


def _anomaly_events(times: pd.DatetimeIndex, class_flags: list[bool], rng: np.random.Generator,
                    anomaly_rate: float) -> dict[int, str]:
    """Create short contiguous off-schedule events; rate approximates labeled-row share."""
    events: dict[int, str] = {}
    event_count = int(rng.poisson(len(times) * anomaly_rate / 3.5))
    for _ in range(event_count):
        kinds = ["ac_left_on", "overnight_computers", "weekend_waste", "unusual_reading"]
        kind = str(rng.choice(kinds))
        candidates = []
        for i, ts in enumerate(times):
            if class_flags[i] or i in events:
                continue
            hour = ts.hour + ts.minute / 60
            if kind == "ac_left_on" and ((i > 0 and class_flags[i - 1]) or hour >= 17 or hour < 8):
                candidates.append(i)
            elif kind == "overnight_computers" and 18 <= hour < 24:
                candidates.append(i)
            elif kind == "weekend_waste" and ts.dayofweek >= 5:
                candidates.append(i)
            elif kind == "unusual_reading":
                candidates.append(i)
        if not candidates:
            continue
        start = int(rng.choice(candidates))
        duration = 1 if kind == "unusual_reading" else int(rng.integers(2, 7))
        start_day = times[start].date()
        for i in range(start, min(len(times), start + duration)):
            if class_flags[i] or i in events or times[i].date() != start_day:
                break
            if kind == "overnight_computers" and times[i].hour < 18:
                break
            events[i] = kind
    return events


def simulate_campus(config: CampusConfig = CampusConfig(), weather: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return one row per room per 30-minute interval in one unified schema.

    Optional weather must have timestamp, outdoor_temperature, humidity columns. Hourly
    weather is forward-filled onto half-hour intervals; callers can pass Open-Meteo data.
    Without it, clearly synthetic weather is generated for a self-contained demo.
    """
    if config.days < 1:
        raise ValueError("days must be at least 1")
    if not 0 <= config.anomaly_rate <= 1:
        raise ValueError("anomaly_rate must be between 0 and 1")
    rng = np.random.default_rng(config.seed)
    start = pd.Timestamp(config.start_date, tz=config.timezone)
    times = pd.date_range(start, periods=config.days * 48, freq="30min")
    if weather is not None:
        required = {"timestamp", "outdoor_temperature", "humidity"}
        if not required.issubset(weather.columns):
            raise ValueError(f"weather missing columns: {sorted(required - set(weather.columns))}")
        wx = weather.copy()
        wx["timestamp"] = pd.to_datetime(wx["timestamp"])
        if wx["timestamp"].dt.tz is None:
            wx["timestamp"] = wx["timestamp"].dt.tz_localize(config.timezone)
        else:
            wx["timestamp"] = wx["timestamp"].dt.tz_convert(config.timezone)
        wx = wx.sort_values("timestamp").drop_duplicates("timestamp").set_index("timestamp")
        aligned = wx[["outdoor_temperature", "humidity"]].reindex(times, method="ffill").bfill()
        temps = aligned["outdoor_temperature"].to_numpy(dtype=float)
        humidity = aligned["humidity"].to_numpy(dtype=float)
        source_values = wx["weather_source"].dropna().unique().tolist() if "weather_source" in wx.columns else []
        weather_source = str(source_values[0]) if source_values else "supplied_weather"
    else:
        hour = np.array([t.hour + t.minute / 60 for t in times])
        day = np.arange(len(times)) / 48
        temps = 27 + 5 * np.sin((hour - 8) * np.pi / 12) + 1.8 * np.sin(day * np.pi / 7)
        temps += rng.normal(0, 0.5, len(times))
        humidity = np.clip(67 - 0.7 * (temps - 27) + rng.normal(0, 3, len(times)), 35, 95)
        weather_source = "synthetic_demo_weather"
    rooms = _rooms(rng)
    records: list[dict] = []
    for room in rooms:
        room_phase = int(rng.integers(0, 4))
        thermal = float(rng.uniform(25, 28))
        class_flags = [_scheduled(room["room_type"], room_phase, ts) for ts in times]
        anomaly_events = _anomaly_events(times, class_flags, rng, config.anomaly_rate)
        for slot, ts in enumerate(times):
            hour = ts.hour + ts.minute / 60
            weekend = ts.dayofweek >= 5
            # Recurring classes, with plausible timetable exceptions.
            class_scheduled = class_flags[slot]
            unscheduled_class = bool(rng.random() < 0.0015)
            occupied = class_scheduled or unscheduled_class
            occupancy = int(rng.integers(max(1, room["capacity"] // 3), room["capacity"] + 1)) if occupied else 0
            expected = int(room["capacity"] * 0.65) if class_scheduled else 0
            # Device usage and duty cycling are bounded by nameplate capacity.
            ac_on = bool(temps[slot] >= 25 and (occupied or (not weekend and 7 <= hour < 18 and rng.random() < 0.10)))
            ac_fraction = float(rng.uniform(0.48, 0.88)) if ac_on else float(rng.uniform(0.0, 0.04))
            fan_fraction = (0.55 if occupied else 0.08) * float(rng.uniform(0.75, 1.0))
            light_fraction = (1.0 if occupied else 0.10) * float(rng.uniform(0.85, 1.0))
            computer_fraction = (float(rng.uniform(0.70, 1.0)) if occupied else 0.02)
            projector_fraction = (float(rng.uniform(0.75, 1.0)) if occupied else 0.0)
            if room["room_type"] == "laboratory" and occupied:
                computer_fraction = float(rng.uniform(0.80, 1.0))
            # Outdoor heat and occupancy push indoor temperature up; AC operation cools it.
            thermal = room["thermal_mass"] * thermal + (1-room["thermal_mass"]) * temps[slot]
            thermal += 0.025 * (occupancy / max(room["capacity"], 1)) - 0.90 * ac_fraction
            thermal = float(np.clip(thermal, 20, 36))
            hours = 0.5
            base_kw = (
                room["num_ac"] * room["ac_unit_kw"] * ac_fraction
                + room["num_fans"] * room["fan_unit_kw"] * fan_fraction
                + room["num_lights"] * room["light_unit_kw"] * light_fraction
                + room["num_computers"] * room["computer_unit_kw"] * computer_fraction
                + room["num_projectors"] * room["projector_unit_kw"] * projector_fraction
                + room["essential_load_kw"]
            )
            normal = max(0, base_kw * hours * float(rng.normal(1, 0.025)))
            observed = normal
            anomaly_type = anomaly_events.get(slot, "none") if not unscheduled_class else "none"
            # Ensure the anomaly labels are outcomes only, never forecast inputs.
            if anomaly_type != "none":
                kind = anomaly_type
                if kind == "ac_left_on":
                    ac_fraction = max(ac_fraction, 0.78)
                    observed += room["num_ac"] * room["ac_unit_kw"] * max(0.0, ac_fraction - 0.05) * hours
                elif kind == "overnight_computers":
                    computer_fraction = max(computer_fraction, 0.75)
                    observed += room["num_computers"] * room["computer_unit_kw"] * 0.75 * hours
                elif kind == "weekend_waste":
                    ac_fraction = max(ac_fraction, 0.30)
                    observed += (room["num_ac"] * room["ac_unit_kw"] * 0.30 + 0.25) * hours
                else:
                    observed += float(rng.uniform(1.0, 3.0))
            observed = max(normal, observed)
            minutes_to_next = 0 if class_scheduled else (int((8-hour) % 24 * 60) if hour < 8 else 0)
            records.append({
                "timestamp": ts.isoformat(), "building_id": room["building_id"], "room_id": room["room_id"],
                "room_type": room["room_type"], "capacity": room["capacity"], "area_sqft": room["area_sqft"],
                "hour": ts.hour, "day_of_week": ts.dayofweek, "is_weekend": int(weekend), "is_holiday": 0,
                "class_scheduled": int(class_scheduled), "expected_occupancy": expected,
                "occupancy": occupancy, "minutes_to_next_class": minutes_to_next,
                "num_ac": room["num_ac"], "num_fans": room["num_fans"], "num_lights": room["num_lights"],
                "num_computers": room["num_computers"], "num_projectors": room["num_projectors"],
                "installed_power_kw": room["installed_power_kw"], "essential_load_kw": room["essential_load_kw"],
                "outdoor_temperature": round(float(temps[slot]), 2), "humidity": round(float(humidity[slot]), 1),
                "indoor_temperature": round(thermal, 2), "weather_source": weather_source,
                "normal_energy_kwh": round(float(normal), 4), "observed_energy_kwh": round(float(observed), 4),
                "is_anomaly": int(anomaly_type != "none"), "anomaly_type": anomaly_type,
                "ac_runtime_hours": round(ac_fraction * hours, 4),
                "computer_runtime_hours": round(computer_fraction * hours, 4),
                "device": "aggregate_room_meter_simulation", "data_kind": "simulated",
            })
    df = pd.DataFrame.from_records(records)
    # Use UTC-safe ISO strings while preserving campus-local Asia/Kolkata wall time.
    return df


def save_dataset(df: pd.DataFrame, path: str) -> None:
    """Write the unified dataset as UTF-8 CSV."""
    df.to_csv(path, index=False, encoding="utf-8")
