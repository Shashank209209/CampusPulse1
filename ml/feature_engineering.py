import numpy as np
import pandas as pd
TARGET = "normal_energy_kwh"
CATEGORICAL = ["room_id","building_id","room_type"]
RAW = CATEGORICAL + ["room_capacity","area_sqft","installed_power_kw","num_ac","num_fans","num_lights","num_computers","num_projectors","class_scheduled","expected_occupancy","minutes_to_next_class","is_holiday","outdoor_temperature_c","relative_humidity_percent"]
FEATURES = RAW + ["hour","minute","day_of_week","month","is_weekend","time_sin","time_cos","expected_occupancy_ratio","cooling_degrees"]
def timestamps(values):
    t = pd.to_datetime(values, errors="raise", utc=False)
    if not isinstance(t.dtype, pd.DatetimeTZDtype):
        t = t.dt.tz_localize("Asia/Kolkata")
    return t.dt.tz_convert("Asia/Kolkata")
def prepare_forecast_features(df):
    missing = set(RAW + ["timestamp"]) - set(df.columns)
    if missing: raise ValueError(f"Missing required inputs: {sorted(missing)}")
    x = df[RAW].copy()
    t = timestamps(df["timestamp"])
    if t.isna().any() or ((t.dt.minute % 30 != 0) | (t.dt.second != 0) | (t.dt.microsecond != 0)).any(): raise ValueError("Expected valid half-hour timestamps")
    for c in RAW:
        if c not in CATEGORICAL: x[c] = pd.to_numeric(x[c], errors="raise")
    if x[RAW].isna().any().any(): raise ValueError("Missing required forecast values")
    if not np.isfinite(x.drop(columns=CATEGORICAL).to_numpy(dtype=float)).all(): raise ValueError("Non-finite inputs")
    if (x.room_capacity <= 0).any() or (x.expected_occupancy < 0).any() or (x.expected_occupancy > x.room_capacity).any(): raise ValueError("Invalid occupancy/capacity")
    if not x.relative_humidity_percent.between(0,100).all(): raise ValueError("Invalid humidity")
    x["hour"], x["minute"], x["day_of_week"], x["month"] = t.dt.hour, t.dt.minute, t.dt.dayofweek, t.dt.month
    x["is_weekend"] = (t.dt.dayofweek >= 5).astype(int)
    angle = 2*np.pi*(x.hour*60+x.minute)/1440
    x["time_sin"], x["time_cos"] = np.sin(angle), np.cos(angle)
    x["expected_occupancy_ratio"] = x.expected_occupancy/x.room_capacity
    x["cooling_degrees"] = (x.outdoor_temperature_c-24).clip(lower=0)
    return x[FEATURES]

