import os
from functools import lru_cache
from .config import MODEL_DIR,REPORT_DIR,read_json

PROFILES = {"production": MODEL_DIR, "robust_candidate": MODEL_DIR / "robust_candidate"}

@lru_cache(maxsize=2)
def load_models(profile=None):
    import joblib
    profile = profile or os.environ.get("CAMPUSPULSE_ML_PROFILE", "production")
    if profile not in PROFILES:
        raise ValueError(f"Unknown ML profile {profile!r}; choose one of {sorted(PROFILES)}")
    directory = PROFILES[profile]
    names=["lightgbm_model","forecast_preprocessor","isolation_forest"]
    if not all((directory/(n+".joblib")).is_file() for n in names):
        raise FileNotFoundError(f"Model profile {profile!r} is incomplete")
    return {**{n:joblib.load(directory/(n+".joblib")) for n in names},"thresholds":read_json(directory/"anomaly_thresholds.json"),"uncertainty":read_json(directory/"prediction_interval_config.json"),"metadata":read_json(directory/"model_metadata.json"),"profile":profile,"report_dir":REPORT_DIR/profile}

