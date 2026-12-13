"""Package the locked-evaluation challenger as an opt-in inference profile."""
from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import shutil
import sys
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from .config import DATASET_PATH, ML_ROOT, MODEL_DIR, REPORT_DIR, output, read_json, save_json
from .data_loader import load_dataset
from .data_split import chronological_split
from .evaluate_forecast import grouped_metrics
from .refine_models import assess, predictions
from .uncertainty import calibrate, evaluate as interval_evaluate
from .waste_detector import flags


def main():
    source = ML_ROOT / "cache/robust_challenger"
    target = output(MODEL_DIR / "robust_candidate")
    if not (source / "lightgbm_model.joblib").exists():
        raise FileNotFoundError("Run python -m ml.robust_challenger first")
    for name in ("lightgbm_model.joblib", "forecast_preprocessor.joblib", "isolation_forest.joblib"):
        shutil.copy2(source / name, output(target / name))

    data = load_dataset()
    _, validation, test = chronological_split(data)
    model = joblib.load(target / "lightgbm_model.joblib")
    prep = joblib.load(target / "forecast_preprocessor.joblib")
    detector = joblib.load(target / "isolation_forest.joblib")
    thresholds = read_json(source / "thresholds.json")
    candidate = {"lightgbm_model": model, "forecast_preprocessor": prep,
                 "isolation_forest": detector, "thresholds": thresholds}

    pv, _, _ = predictions(validation, candidate)
    pt, residual, scores = predictions(test, candidate)
    room_q = calibrate(validation.normal_energy_kwh.to_numpy(), pv)
    aggregate_q = {}
    aggregate_metrics = {}
    for key in ["campus", *sorted(validation.building_id.unique())]:
        def totals(frame, prediction):
            group = frame.assign(prediction=prediction)
            if key != "campus":
                group = group[group.building_id == key]
            return group.groupby("timestamp")[["normal_energy_kwh", "prediction"]].sum()
        v = totals(validation, pv)
        t = totals(test, pt)
        q = calibrate(v.normal_energy_kwh.to_numpy(), v.prediction.to_numpy())
        aggregate_q[key] = q
        aggregate_metrics[key] = interval_evaluate(t.normal_energy_kwh.to_numpy(), t.prediction.to_numpy(), q)
    interval = interval_evaluate(test.normal_energy_kwh.to_numpy(), pt, room_q)
    forecast = grouped_metrics(test, pt)
    forecast["prediction_interval"] = interval
    forecast["aggregate_prediction_intervals"] = aggregate_metrics
    anomaly = {"combined": assess(test, residual, scores, thresholds)}
    anomaly["combined"].pop("category_counts", None)
    anomaly["category_recall"] = anomaly["combined"].pop("category_recall")
    legitimate = (test.is_unscheduled_usage.to_numpy() == 1) & (test.is_anomaly.to_numpy() == 0)
    flagged = flags(test, residual, scores, thresholds)[2]
    anomaly["legitimate_unscheduled"] = {"count": int(legitimate.sum()), "flagged": int((legitimate & flagged).sum())}

    # SHAP summaries are descriptive and computed on held-out evaluation inputs.
    import shap
    sample = test.sample(min(500, len(test)), random_state=42)
    x = prep.transform(sample)
    values = np.asarray(shap.TreeExplainer(model).shap_values(x))
    global_shap = {name: float(value) for name, value in zip(x.columns, np.abs(values).mean(axis=0))}
    metadata = {
        "version": "robust-candidate-1", "profile": "robust_candidate",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": str(DATASET_PATH.relative_to(ML_ROOT.parent)),
        "sha256": hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest(),
        "features": list(model.feature_name_), "categories": prep.categories,
        "dropped_features": list(getattr(prep, "drop_features", ())),
        "hyperparameters": model.get_params(), "best_iteration": model.best_iteration_,
        "python": sys.version,
        "libraries": {name: md.version(name) for name in ["numpy", "pandas", "lightgbm", "scikit-learn", "shap", "joblib"]},
        "seed": 42, "room_buildings": data.groupby("room_id").building_id.last().to_dict(),
        "global_shap": global_shap, "synthetic": True,
        "validation_note": "Selected on historical plus three synthetic validation seeds; locked synthetic gates passed. Real-campus validation remains pending.",
    }
    save_json(target / "anomaly_thresholds.json", thresholds)
    save_json(target / "prediction_interval_config.json", {"room_q": room_q, "nominal": .9, "aggregate_q": aggregate_q})
    save_json(target / "model_metadata.json", metadata)
    save_json(target / "forecast_feature_schema.json", {"features": list(model.feature_name_), "categories": prep.categories})
    from .train_isolation_forest import MONITOR_FEATURES
    save_json(target / "anomaly_feature_schema.json", {"features": MONITOR_FEATURES, "preprocessing": "numeric, no scaling"})
    report_dir = output(REPORT_DIR / "robust_candidate")
    save_json(report_dir / "forecast_metrics.json", forecast)
    save_json(report_dir / "anomaly_metrics.json", anomaly)
    source_report = read_json(REPORT_DIR / "robust_challenger_no_room_id.json")
    save_json(report_dir / "locked_comparison.json", source_report)
    print(json.dumps({"profile": "robust_candidate", "test_mae": forecast["interval"]["mae"],
                      "test_anomaly_f1": anomaly["combined"]["f1"], "prediction_interval": interval}, indent=2))


if __name__ == "__main__":
    main()
