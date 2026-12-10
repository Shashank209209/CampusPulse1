"""Leakage-safe training, feature construction, and evaluation for CampusPulse ML."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Hashable, Iterable, Sequence

from app.services.dataset_repository import CampusDatasetRecord, CampusDatasetRepository, SERVICE_COLUMNS


NUMERIC_FEATURES = (
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "expected_occupancy",
    "capacity",
    "area_sqft",
    "installed_power_kw",
    "num_ac",
    "num_fans",
    "num_lights",
    "num_computers",
    "num_projectors",
    "outdoor_temperature_c",
    "relative_humidity_percent",
    "is_weekend",
    "is_holiday",
    "class_scheduled",
)
CATEGORICAL_FEATURES = (
    "building_id",
    "room_id",
    "room_type",
    "source_dataset",
    "source_schema_version",
    "configuration_version",
)
FEATURE_NAMES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
CATEGORICAL_INDICES = tuple(range(len(NUMERIC_FEATURES), len(FEATURE_NAMES)))
FORBIDDEN_FORECAST_FEATURES = frozenset(
    {
        "observed_energy_kwh",
        "excess_energy_kwh",
        "avoidable_energy_kwh",
        "is_anomaly",
        "anomaly_type",
        "source_anomaly_type",
        "ac_runtime_minutes",
        "fan_runtime_minutes",
        "light_runtime_minutes",
        "computer_runtime_minutes",
        "projector_runtime_minutes",
    }
)
assert not (set(FEATURE_NAMES) & FORBIDDEN_FORECAST_FEATURES)

ANOMALY_FEATURES = (
    "observed_energy_kwh",
    "normal_energy_kwh",
    "energy_residual_kwh",
    "expected_occupancy",
    "capacity",
    "installed_power_kw",
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "outdoor_temperature_c",
    "relative_humidity_percent",
)
TRAINING_COLUMNS = SERVICE_COLUMNS | frozenset(
    {
        "area_sqft",
        "outdoor_temperature_c",
        "relative_humidity_percent",
        "is_holiday",
        "class_scheduled",
        "is_weekend",
    }
)


@dataclass(frozen=True, slots=True)
class ChronologicalSplit:
    train: Any
    validation: Any
    test: Any


@dataclass(slots=True)
class TrainingRows:
    features: Any
    targets: Any
    anomaly_features: Any
    anomaly_labels: Any
    timestamps: Any
    periods: Any
    category_maps: dict[str, dict[str, int]]
    period_labels: dict[int, tuple[str, str, str | None]]
    room_profiles: dict[str, dict[str, Any]]


def chronological_split(
    timestamps: Sequence[int],
    periods: Sequence[Hashable],
    *,
    train_fraction: float = 0.70,
    validation_fraction: float = 0.15,
) -> ChronologicalSplit:
    """Split within each source/configuration at complete timestamp boundaries."""
    import numpy as np

    if not 0 < train_fraction < 1 or not 0 < validation_fraction < 1:
        raise ValueError("split fractions must be between zero and one")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train and validation fractions must leave a test split")
    timestamp_array = np.asarray(timestamps, dtype=np.int64)
    period_keys = list(dict.fromkeys(periods))
    period_codes = {key: index for index, key in enumerate(period_keys)}
    period_array = np.asarray([period_codes[key] for key in periods], dtype=np.int32)
    if len(timestamp_array) != len(period_array):
        raise ValueError("timestamp and period arrays must have equal lengths")
    train_mask = np.zeros(len(timestamp_array), dtype=bool)
    validation_mask = np.zeros(len(timestamp_array), dtype=bool)
    test_mask = np.zeros(len(timestamp_array), dtype=bool)
    for period in np.unique(period_array):
        indices = np.flatnonzero(period_array == period)
        unique_times = np.unique(timestamp_array[indices])
        if len(unique_times) < 3:
            raise ValueError("each source/configuration period needs at least three distinct timestamps")
        train_count = min(len(unique_times) - 2, max(1, math.floor(len(unique_times) * train_fraction)))
        validation_count = min(
            len(unique_times) - 1,
            max(train_count + 1, math.floor(len(unique_times) * (train_fraction + validation_fraction))),
        )
        train_end = unique_times[train_count - 1]
        validation_end = unique_times[validation_count - 1]
        train_mask[indices] = timestamp_array[indices] <= train_end
        validation_mask[indices] = (timestamp_array[indices] > train_end) & (timestamp_array[indices] <= validation_end)
        test_mask[indices] = timestamp_array[indices] > validation_end
    return ChronologicalSplit(np.flatnonzero(train_mask), np.flatnonzero(validation_mask), np.flatnonzero(test_mask))


def feature_values_for_record(record: CampusDatasetRecord) -> dict[str, Any]:
    extras = record.extras
    hour = record.timestamp.hour + record.timestamp.minute / 60.0
    weekday = record.timestamp.weekday()
    return {
        "timestamp": record.timestamp,
        "hour_sin": math.sin(2 * math.pi * hour / 24),
        "hour_cos": math.cos(2 * math.pi * hour / 24),
        "weekday_sin": math.sin(2 * math.pi * weekday / 7),
        "weekday_cos": math.cos(2 * math.pi * weekday / 7),
        "expected_occupancy": _record_number(record.expected_occupancy),
        "capacity": _record_number(record.capacity),
        "area_sqft": _extra_number(extras, "area_sqft"),
        "installed_power_kw": _record_number(record.installed_power_kw),
        "num_ac": _record_number(record.equipment_counts.get("num_ac")),
        "num_fans": _record_number(record.equipment_counts.get("num_fans")),
        "num_lights": _record_number(record.equipment_counts.get("num_lights")),
        "num_computers": _record_number(record.equipment_counts.get("num_computers")),
        "num_projectors": _record_number(record.equipment_counts.get("num_projectors")),
        "outdoor_temperature_c": _extra_number(extras, "outdoor_temperature_c"),
        "relative_humidity_percent": _extra_number(extras, "relative_humidity_percent"),
        "is_weekend": float(weekday >= 5),
        "is_holiday": _extra_flag(extras, "is_holiday"),
        "class_scheduled": _extra_flag(extras, "class_scheduled"),
        "building_id": record.building_id,
        "room_id": record.room_id,
        "room_type": record.room_type,
        "source_dataset": record.source_dataset,
        "source_schema_version": record.source_schema_version,
        "configuration_version": record.configuration_version,
    }


def encode_feature_values(values: dict[str, Any], category_maps: dict[str, dict[str, int]]) -> list[float]:
    encoded = [_finite_or_nan(values.get(name)) for name in NUMERIC_FEATURES]
    encoded.extend(
        float(category_maps.get(name, {}).get(_category_string(values.get(name)), -1))
        for name in CATEGORICAL_FEATURES
    )
    return encoded


def anomaly_values_for_record(record: CampusDatasetRecord) -> list[float]:
    features = feature_values_for_record(record)
    observed = record.observed_energy_kwh
    normal = record.normal_energy_kwh
    return [
        observed,
        normal,
        observed - normal,
        _finite_or_nan(features["expected_occupancy"]),
        _finite_or_nan(features["capacity"]),
        _finite_or_nan(features["installed_power_kw"]),
        features["hour_sin"],
        features["hour_cos"],
        features["weekday_sin"],
        features["weekday_cos"],
        _finite_or_nan(features["outdoor_temperature_c"]),
        _finite_or_nan(features["relative_humidity_percent"]),
    ]


def chronological_split_records(records: Sequence[CampusDatasetRecord]) -> ChronologicalSplit:
    periods = [
        (record.source_dataset, record.source_schema_version, record.configuration_version)
        for record in records
    ]
    period_ids = {period: index for index, period in enumerate(dict.fromkeys(periods))}
    timestamps = [int(record.timestamp.timestamp()) for record in records]
    return chronological_split(timestamps, [period_ids[key] for key in periods])


def load_training_rows(repository: CampusDatasetRepository, *, initial_capacity: int = 65536) -> TrainingRows:
    """Read only modeling columns into compact NumPy arrays for offline training."""
    import numpy as np

    if initial_capacity < 1:
        raise ValueError("initial_capacity must be positive")
    feature_count = len(FEATURE_NAMES)
    anomaly_count = len(ANOMALY_FEATURES)
    capacity = initial_capacity
    matrix = np.empty((capacity, feature_count), dtype=np.float32)
    targets = np.empty(capacity, dtype=np.float32)
    anomaly_matrix = np.empty((capacity, anomaly_count), dtype=np.float32)
    labels = np.full(capacity, -1, dtype=np.int8)
    timestamps = np.empty(capacity, dtype=np.int64)
    periods = np.empty(capacity, dtype=np.int16)
    category_maps: dict[str, dict[str, int]] = {name: {} for name in CATEGORICAL_FEATURES}
    period_ids: dict[tuple[str, str, str | None], int] = {}
    period_labels: dict[int, tuple[str, str, str | None]] = {}
    room_profiles: dict[str, dict[str, Any]] = {}
    room_profile_timestamps: dict[str, datetime] = {}
    count = 0

    for record in repository.iter_records(columns=TRAINING_COLUMNS):
        if count == capacity:
            capacity *= 2
            matrix = _grow(matrix, capacity)
            targets = _grow(targets, capacity)
            anomaly_matrix = _grow(anomaly_matrix, capacity)
            labels = _grow(labels, capacity)
            timestamps = _grow(timestamps, capacity)
            periods = _grow(periods, capacity)
        values = feature_values_for_record(record)
        for name in CATEGORICAL_FEATURES:
            category = _category_string(values.get(name))
            mapping = category_maps[name]
            if category not in mapping:
                mapping[category] = len(mapping)
        matrix[count] = encode_feature_values(values, category_maps)
        targets[count] = record.normal_energy_kwh
        anomaly_matrix[count] = anomaly_values_for_record(record)
        labels[count] = -1 if record.is_anomaly is None else int(record.is_anomaly)
        timestamps[count] = int(record.timestamp.timestamp())
        period = (record.source_dataset, record.source_schema_version, record.configuration_version)
        period_id = period_ids.setdefault(period, len(period_ids))
        period_labels[period_id] = period
        periods[count] = period_id
        profile = room_profiles.get(record.room_id)
        if profile is None or record.timestamp >= room_profile_timestamps[record.room_id]:
            room_profile_timestamps[record.room_id] = record.timestamp
            room_profiles[record.room_id] = {
                "timestamp": record.timestamp.isoformat(),
                "building_id": record.building_id,
                "room_type": record.room_type,
                "capacity": record.capacity,
                "area_sqft": values["area_sqft"],
                "installed_power_kw": record.installed_power_kw,
                "equipment_counts": dict(record.equipment_counts),
                "source_dataset": record.source_dataset,
                "source_schema_version": record.source_schema_version,
                "configuration_version": record.configuration_version,
            }
        count += 1

    return TrainingRows(
        features=matrix[:count],
        targets=targets[:count],
        anomaly_features=anomaly_matrix[:count],
        anomaly_labels=labels[:count],
        timestamps=timestamps[:count],
        periods=periods[:count],
        category_maps=category_maps,
        period_labels=period_labels,
        room_profiles=room_profiles,
    )


def regression_metrics(actual: Sequence[float], predicted: Sequence[float]) -> dict[str, float]:
    import numpy as np
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

    y_true = np.asarray(actual, dtype=float)
    y_pred = np.asarray(predicted, dtype=float)
    if not len(y_true):
        raise ValueError("metrics require at least one test value")
    denominator = float(np.abs(y_true).sum())
    wape = float(np.abs(y_true - y_pred).sum() / denominator * 100.0) if denominator else 0.0
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(math.sqrt(mean_squared_error(y_true, y_pred))),
        "wape": wape,
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else 0.0,
    }


def anomaly_metrics(actual: Sequence[int], predicted: Sequence[int]) -> dict[str, float] | None:
    import numpy as np
    from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

    y_true = np.asarray(actual, dtype=int)
    y_pred = np.asarray(predicted, dtype=int)
    if not len(y_true):
        return None
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, pos_label=1, average="binary", zero_division=0
    )
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    false_positive_rate = float(fp / (fp + tn)) if fp + tn else 0.0
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1_score": float(f1),
        "false_positive_rate": false_positive_rate,
    }


def train_and_save(
    repository: CampusDatasetRepository,
    output_dir: str | Path,
    *,
    num_boost_round: int = 350,
    n_estimators: int = 100,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Train LightGBM and Isolation Forest on training-only rows and save artifacts."""
    import lightgbm as lgb
    import numpy as np
    import joblib
    from sklearn.ensemble import IsolationForest
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rows = load_training_rows(repository)
    split = chronological_split(rows.timestamps, rows.periods)
    if not len(split.train) or not len(split.validation) or not len(split.test):
        raise ValueError("chronological split produced an empty train, validation, or test partition")

    train_set = lgb.Dataset(
        rows.features[split.train],
        label=rows.targets[split.train],
        feature_name=list(FEATURE_NAMES),
        categorical_feature=list(CATEGORICAL_INDICES),
        free_raw_data=False,
    )
    validation_set = lgb.Dataset(
        rows.features[split.validation],
        label=rows.targets[split.validation],
        feature_name=list(FEATURE_NAMES),
        categorical_feature=list(CATEGORICAL_INDICES),
        reference=train_set,
        free_raw_data=False,
    )
    booster = lgb.train(
        {
            "objective": "regression",
            "metric": "l1",
            "learning_rate": 0.04,
            "num_leaves": 31,
            "max_bin": 127,
            "min_data_in_leaf": 40,
            "feature_fraction": 0.9,
            "verbosity": -1,
            "num_threads": n_jobs,
            "force_col_wise": True,
            "seed": 42,
        },
        train_set,
        num_boost_round=num_boost_round,
        valid_sets=[validation_set],
        valid_names=["validation"],
        callbacks=[lgb.early_stopping(25, verbose=False), lgb.log_evaluation(0)],
    )
    predictions = booster.predict(rows.features[split.test], num_threads=n_jobs)
    forecast_scores = regression_metrics(rows.targets[split.test], predictions)

    anomaly_model = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        IsolationForest(
            n_estimators=n_estimators,
            max_samples=min(256, len(split.train)),
            contamination="auto",
            random_state=42,
            n_jobs=n_jobs,
        ),
    )
    anomaly_model.fit(rows.anomaly_features[split.train])
    test_scores = -anomaly_model.score_samples(rows.anomaly_features[split.test])
    test_predictions = anomaly_model.predict(rows.anomaly_features[split.test]) == -1
    labeled = rows.anomaly_labels[split.test] >= 0
    detection_scores = anomaly_metrics(
        rows.anomaly_labels[split.test][labeled], test_predictions[labeled].astype(int)
    )

    occupancy_profiles: dict[str, dict[str, dict[str, float]]] = {}
    occupancy_index = FEATURE_NAMES.index("expected_occupancy")
    scheduled_index = FEATURE_NAMES.index("class_scheduled")
    room_index = FEATURE_NAMES.index("room_id")
    profile_stats: dict[tuple[str, int, int], list[float]] = {}
    for index in split.train:
        row_index = int(index)
        room_code = int(rows.features[row_index, room_index])
        room_id = _category_from_code(rows.category_maps["room_id"], room_code)
        # Derive exact local weekday/half-hour slots from the recorded timestamp.
        timestamp = datetime.fromtimestamp(int(rows.timestamps[row_index]), tz=timezone_for_data())
        slot = timestamp.hour * 2 + int(timestamp.minute >= 30)
        key = (room_id, timestamp.weekday(), slot)
        values = profile_stats.setdefault(key, [0.0, 0.0, 0.0, 0.0])
        expected = float(rows.features[row_index, occupancy_index])
        if math.isfinite(expected):
            values[0] += expected
            values[1] += 1
        scheduled = float(rows.features[row_index, scheduled_index])
        if math.isfinite(scheduled):
            values[2] += scheduled
            values[3] += 1
    for (room_id, weekday, slot), (occupancy_sum, occupancy_count, scheduled_sum, scheduled_count) in profile_stats.items():
        occupancy_profiles.setdefault(room_id, {})[f"{weekday}:{slot}"] = {
            "expected_occupancy": occupancy_sum / occupancy_count if occupancy_count else 0.0,
            "class_scheduled": 1.0 if scheduled_count and scheduled_sum >= scheduled_count / 2 else 0.0,
        }

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(output / "forecast_lightgbm.txt"))
    joblib.dump(anomaly_model, output / "anomaly_isolation_forest.joblib", compress=3)
    metadata = {
        "model_name": "LightGBM normal-energy forecast + Isolation Forest anomaly detection",
        "feature_names": list(FEATURE_NAMES),
        "categorical_features": list(CATEGORICAL_FEATURES),
        "category_maps": rows.category_maps,
        "period_labels": {str(key): list(value) for key, value in rows.period_labels.items()},
        "training_rows": int(len(split.train)),
        "validation_rows": int(len(split.validation)),
        "test_rows": int(len(split.test)),
        "total_rows": int(len(rows.targets)),
        "periods": _period_stats(rows),
        "forecast_metrics": forecast_scores,
        "anomaly_metrics": detection_scores,
        "anomaly_test_rows_with_ground_truth": int(labeled.sum()),
        "best_iteration": int(booster.best_iteration or num_boost_round),
        "forecast_target": "normal_energy_kwh",
        "anomaly_features": list(ANOMALY_FEATURES),
        "room_profiles": rows.room_profiles,
        "occupancy_profiles": occupancy_profiles,
        "forecast_test_prediction_sample": [float(value) for value in predictions[:100]],
        "anomaly_test_score_sample": [float(value) for value in test_scores[:100]],
    }
    (output / "model_metadata.json").write_text(json.dumps(metadata, indent=2, allow_nan=False), encoding="utf-8")
    return metadata


def _period_stats(rows: TrainingRows) -> list[dict[str, Any]]:
    import numpy as np

    result = []
    for period_id, label in rows.period_labels.items():
        indices = np.flatnonzero(rows.periods == period_id)
        unique = np.unique(rows.timestamps[indices])
        result.append(
            {
                "source_dataset": label[0],
                "source_schema_version": label[1],
                "configuration_version": label[2],
                "records": int(len(indices)),
                "first_timestamp_epoch": int(unique[0]),
                "last_timestamp_epoch": int(unique[-1]),
            }
        )
    return result


def _grow(array: Any, capacity: int) -> Any:
    import numpy as np

    grown = np.empty((capacity, *array.shape[1:]), dtype=array.dtype)
    grown[: len(array)] = array
    return grown


def _record_number(value: int | float | None) -> float:
    return float(value) if value is not None else float("nan")


def _extra_number(extras: dict[str, str | None], key: str) -> float:
    raw = extras.get(key)
    try:
        number = float(raw) if raw is not None else float("nan")
        return number if math.isfinite(number) else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def _extra_flag(extras: dict[str, str | None], key: str) -> float:
    raw = extras.get(key)
    if raw is None:
        return float("nan")
    normalized = raw.casefold()
    if normalized in {"1", "true", "yes"}:
        return 1.0
    if normalized in {"0", "false", "no"}:
        return 0.0
    return float("nan")


def _finite_or_nan(value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return result if math.isfinite(result) else float("nan")


def _category_string(value: Any) -> str:
    return str(value) if value not in (None, "") else "__missing__"


def _category_from_code(mapping: dict[str, int], code: int) -> str:
    for label, value in mapping.items():
        if value == code:
            return label
    return "__missing__"


def timezone_for_data():
    from app.services.dataset_repository import CAMPUS_TIMEZONE

    return CAMPUS_TIMEZONE


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Train CampusPulse forecast and anomaly models.")
    parser.add_argument("--dataset", default="data/campus_dataset_merged.csv.gz")
    parser.add_argument("--output", default="models")
    parser.add_argument("--rounds", type=int, default=350)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    repository = CampusDatasetRepository(args.dataset)
    metadata = train_and_save(repository, args.output, num_boost_round=args.rounds, n_jobs=args.jobs)
    print(json.dumps({
        "rows": metadata["total_rows"],
        "training_rows": metadata["training_rows"],
        "validation_rows": metadata["validation_rows"],
        "test_rows": metadata["test_rows"],
        "forecast_metrics": metadata["forecast_metrics"],
        "anomaly_metrics": metadata["anomaly_metrics"],
        "model_dir": str(Path(args.output).resolve()),
    }, indent=2))


if __name__ == "__main__":
    main()
