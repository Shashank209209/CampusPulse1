from functools import lru_cache
from .config import MODEL_DIR,read_json
@lru_cache(maxsize=1)
def load_models():
    import joblib
    names=["lightgbm_model","forecast_preprocessor","isolation_forest"]
    if not all((MODEL_DIR/(n+".joblib")).is_file() for n in names): raise FileNotFoundError("Train models first: python -m ml.train_pipeline")
    return {**{n:joblib.load(MODEL_DIR/(n+".joblib")) for n in names},"thresholds":read_json(MODEL_DIR/"anomaly_thresholds.json"),"uncertainty":read_json(MODEL_DIR/"prediction_interval_config.json"),"metadata":read_json(MODEL_DIR/"model_metadata.json")}

