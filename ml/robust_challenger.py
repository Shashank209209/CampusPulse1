"""Train and select an ML challenger across multiple independent simulator seeds.

The deployed bundle is never overwritten. Historical and synthetic test sets are
locked before threshold selection and used once for the final comparison.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .config import CACHE_DIR, MODEL_DIR, REPORT_DIR, output, save_json
from .data_loader import load_dataset
from .data_split import chronological_split
from .evaluate_forecast import metrics
from .model_loader import load_models
from .refine_models import assess, fresh_data, predictions
from .train_isolation_forest import train_detector
from .train_lightgbm import train_forecast


TRAIN_SEEDS = [(95011, 95012, "2027-01-04"), (95021, 95022, "2027-02-01"), (95031, 95032, "2027-03-01")]
MONITOR_SEEDS = [(95101, 95102, "2027-01-11"), (95111, 95112, "2027-02-08"), (95121, 95122, "2027-03-08")]
VALIDATION_SEEDS = [(95201, 95202, "2027-04-05"), (95211, 95212, "2027-05-03"), (95221, 95222, "2027-05-31")]
LOCKED_TEST_SEEDS = [(95301, 95302, "2027-07-05"), (95311, 95312, "2027-08-02"), (95321, 95322, "2027-08-30")]


def _scenarios(seeds, prefix):
    return [(f"{prefix}_{seed}", fresh_data(seed, injection, start)) for seed, injection, start in seeds]


def _threshold_search(scored):
    """Choose a stable threshold on historical plus three synthetic validations."""
    best = None
    for residual in (0.5, 0.83, 1.0):
        for isolation in (0.42, 0.5, 0.56, 0.64):
            for relative_min in (0.05, 0.1):
                for relative_ratio in (0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.7, 1.0):
                    threshold = {
                        "residual_kwh": residual,
                        "isolation_score": isolation,
                        "device_runtime_minutes": 15,
                        "occupied_relative_min_kwh": relative_min,
                        "occupied_relative_residual": relative_ratio,
                        "occupied_utilization_min": 0.93,
                        "occupied_utilization_residual_min": 0.005,
                    }
                    evaluations = [assess(frame, r, s, threshold) for _, frame, r, s in scored]
                    precisions = np.asarray([item["precision"] for item in evaluations])
                    f1s = np.asarray([item["f1"] for item in evaluations])
                    unusual = np.asarray([
                        item["category_recall"].get("UNUSUAL_CONSUMPTION", 0.0)
                        for item in evaluations
                    ])
                    # Keep enough precision in every domain, then favor mean F1,
                    # consistency, and recall on the injected occupied anomaly.
                    if precisions[0] < 0.85 or np.any(precisions[1:] < 0.50):
                        continue
                    objective = float(f1s.mean() - 0.15 * f1s.std() + 0.05 * unusual.mean())
                    if best is None or objective > best[0]:
                        best = (objective, threshold, evaluations)
    if best is None:
        raise RuntimeError("No threshold candidate met the validation precision floors")
    return best


def main():
    production_hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in MODEL_DIR.glob("*.joblib")
    }
    production = load_models()
    data = load_dataset()
    train, historical_validation, historical_test = chronological_split(data)

    unique_times = train.timestamp.drop_duplicates()
    detector_boundary = unique_times.iloc[int(len(unique_times) * 0.8)]
    early = train[train.timestamp < detector_boundary]
    historical_monitor = train[train.timestamp >= detector_boundary]

    augmentation = _scenarios(TRAIN_SEEDS, "train")
    validation_scenarios = _scenarios(VALIDATION_SEEDS, "validation")
    monitor_scenarios = _scenarios(MONITOR_SEEDS, "monitor")
    fit = pd.concat([early, *(frame for _, frame in augmentation)], ignore_index=True)
    validation_fit = pd.concat(
        [historical_validation, *(frame for _, frame in validation_scenarios)],
        ignore_index=True,
    )
    dropped_features = ("room_id",)
    model, preprocessor = train_forecast(fit, validation_fit, drop_features=dropped_features)

    monitor = pd.concat(
        [historical_monitor, *(frame for _, frame in monitor_scenarios)],
        ignore_index=True,
    )
    monitor_prediction = model.predict(preprocessor.transform(monitor)).clip(min=0)
    detector = train_detector(monitor, monitor_prediction)
    candidate = {
        "lightgbm_model": model,
        "forecast_preprocessor": preprocessor,
        "isolation_forest": detector,
        "thresholds": {},
    }

    validation_frames = [("historical_validation", historical_validation), *validation_scenarios]
    scored_validation = []
    for name, frame in validation_frames:
        _, residual, scores = predictions(frame, candidate)
        scored_validation.append((name, frame, residual, scores))
    objective, thresholds, selected_validation = _threshold_search(scored_validation)
    candidate["thresholds"] = thresholds

    # Compare forecast/detection models only after the candidate threshold is frozen.
    locked_scenarios = _scenarios(LOCKED_TEST_SEEDS, "locked_test")
    test_frames = [("historical_test", historical_test), *locked_scenarios]
    evaluations = {}
    for name, frame in test_frames:
        original_prediction, original_residual, original_scores = predictions(frame, production)
        candidate_prediction, candidate_residual, candidate_scores = predictions(frame, candidate)
        evaluations[name] = {
            "original": {
                "forecast": metrics(frame.normal_energy_kwh, original_prediction),
                "anomaly": assess(frame, original_residual, original_scores, production["thresholds"]),
            },
            "robust_challenger": {
                "forecast": metrics(frame.normal_energy_kwh, candidate_prediction),
                "anomaly": assess(frame, candidate_residual, candidate_scores, thresholds),
            },
        }

    historical_original = evaluations["historical_test"]["original"]
    historical_candidate = evaluations["historical_test"]["robust_challenger"]
    synthetic_original = [evaluations[name]["original"] for name, _ in locked_scenarios]
    synthetic_candidate = [evaluations[name]["robust_challenger"] for name, _ in locked_scenarios]
    gates = {
        "historical_forecast_mae_nonregression": bool(
            historical_candidate["forecast"]["mae"] <= historical_original["forecast"]["mae"]
        ),
        "mean_locked_synthetic_forecast_mae_nonregression": bool(
            np.mean([v["forecast"]["mae"] for v in synthetic_candidate])
            <= np.mean([v["forecast"]["mae"] for v in synthetic_original])
        ),
        "historical_anomaly_f1_within_2_points": bool(
            historical_candidate["anomaly"]["f1"] >= historical_original["anomaly"]["f1"] - 0.02
        ),
        "mean_locked_synthetic_anomaly_f1_nonregression": bool(
            np.mean([v["anomaly"]["f1"] for v in synthetic_candidate])
            >= np.mean([v["anomaly"]["f1"] for v in synthetic_original])
        ),
        "mean_locked_synthetic_unusual_recall_within_5_points": bool(
            np.mean([v["anomaly"]["category_recall"].get("UNUSUAL_CONSUMPTION", 0.0) for v in synthetic_candidate])
            >= np.mean([v["anomaly"]["category_recall"].get("UNUSUAL_CONSUMPTION", 0.0) for v in synthetic_original]) - 0.05
        ),
    }
    cache = CACHE_DIR.parent / "robust_challenger"
    artifact_sizes = {}
    for name, artifact in (
        ("lightgbm_model.joblib", model),
        ("forecast_preprocessor.joblib", preprocessor),
        ("isolation_forest.joblib", detector),
    ):
        path = output(cache / name)
        joblib.dump(artifact, path)
        artifact_sizes[name] = path.stat().st_size
    save_json(cache / "thresholds.json", thresholds)

    report = {
        "protocol": {
            "dataset": "data/campus_dataset_merged.csv.gz",
            "historical_train_rows": len(train),
            "historical_validation_rows": len(historical_validation),
            "historical_test_rows": len(historical_test),
            "training_augmentation_seeds": TRAIN_SEEDS,
            "detector_monitor_seeds": MONITOR_SEEDS,
            "threshold_selection_seeds": VALIDATION_SEEDS,
            "locked_test_seeds": LOCKED_TEST_SEEDS,
            "locked_test_note": "New simulator seeds; no threshold selection or model changes after this evaluation.",
            "simulated_data_only": True,
            "feature_ablation": {"dropped_features": list(dropped_features), "reason": "Room IDs are reused across simulator seeds while generated room inventory varies; test whether the model generalizes better from physical room attributes."},
        },
        "validation_threshold_objective": objective,
        "selected_thresholds": thresholds,
        "validation_by_domain": {
            name: {
                "precision": item["precision"],
                "recall": item["recall"],
                "f1": item["f1"],
                "unusual_consumption_recall": item["category_recall"].get("UNUSUAL_CONSUMPTION", 0.0),
            }
            for (name, _, _, _), item in zip(scored_validation, selected_validation)
        },
        "evaluations": evaluations,
        "gates": gates,
        "decision": "candidate meets synthetic release gates; keep production bundle until real-campus validation" if all(gates.values()) else "retain production models; candidate did not pass every multi-domain gate",
        "production_artifacts_unchanged": production_hashes == {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in MODEL_DIR.glob("*.joblib")
        },
        "candidate_artifact_sizes_bytes": artifact_sizes,
    }
    save_json(REPORT_DIR / "robust_challenger_no_room_id.json", report)
    print("selected thresholds:", json.dumps(thresholds, sort_keys=True), flush=True)
    print("locked evaluation:", json.dumps(gates, sort_keys=True), flush=True)
    print(report["decision"], flush=True)


if __name__ == "__main__":
    main()
