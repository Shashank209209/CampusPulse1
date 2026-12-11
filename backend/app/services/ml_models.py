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
ANOMALY_SCAN_COLUMNS = TRAINING_COLUMNS | frozenset(
    {
        "actual_occupancy",
        "occupancy",
        "minutes_to_next_class",
        "ac_runtime_minutes",
        "fan_runtime_minutes",
        "light_runtime_minutes",
        "computer_runtime_minutes",
        "projector_runtime_minutes",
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
    records: list[CampusDatasetRecord]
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


def anomaly_values_for_record(
    record: CampusDatasetRecord,
    predicted_energy_kwh: float | None = None,
    features: dict[str, Any] | None = None,
) -> list[float]:
    features = features if features is not None else feature_values_for_record(record)
    observed = record.observed_energy_kwh
    expected_base = record.normal_energy_kwh if predicted_energy_kwh is None else max(0.0, float(predicted_energy_kwh))
    return [
        observed,
        expected_base,
        observed - expected_base,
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


def classify_hybrid_records(
    records: Sequence[CampusDatasetRecord],
    predicted_normal: Sequence[float],
    isolation_scores: Sequence[float],
    thresholds: dict[str, float] | None = None,
) -> tuple[list[bool], list[str]]:
    """Combine LightGBM residual, normal-only Isolation Forest, and schedule/runtime rules."""
    import numpy as np

    count = len(records)
    if not count:
        return [], []
    if not thresholds:
        fallback_thr = 0.60
        flags = [float(score) > fallback_thr for score in isolation_scores]
        return flags, ["isolation_forest_prediction" if flag else "normal" for flag in flags]

    obs = np.asarray([record.observed_energy_kwh for record in records], dtype=float)
    pred = np.maximum(0.0, np.asarray(predicted_normal, dtype=float))
    res = obs - pred
    scores = np.asarray(isolation_scores, dtype=float)

    exp_occ = np.asarray(
        [0.0 if record.expected_occupancy is None else float(record.expected_occupancy) for record in records],
        dtype=float,
    )
    occ = np.asarray(
        [0.0 if record.occupancy is None else float(record.occupancy) for record in records],
        dtype=float,
    )
    inst_kw = np.asarray(
        [0.0 if record.installed_power_kw is None else float(record.installed_power_kw) for record in records],
        dtype=float,
    )
    sched = np.asarray([_extra_flag(record.extras, "class_scheduled") for record in records], dtype=float)
    sched = np.where(np.isfinite(sched), sched, 0.0)
    mnext = np.asarray([_extra_number(record.extras, "minutes_to_next_class") for record in records], dtype=float)
    lt_rt = np.asarray([_extra_number(record.extras, "light_runtime_minutes") for record in records], dtype=float)
    fn_rt = np.asarray([_extra_number(record.extras, "fan_runtime_minutes") for record in records], dtype=float)
    pr_rt = np.asarray([_extra_number(record.extras, "projector_runtime_minutes") for record in records], dtype=float)
    lt_rt = np.where(np.isfinite(lt_rt), lt_rt, 0.0)
    fn_rt = np.where(np.isfinite(fn_rt), fn_rt, 0.0)
    pr_rt = np.where(np.isfinite(pr_rt), pr_rt, 0.0)

    res_thr = float(thresholds.get("residual_kwh", 0.8))
    if_thr = float(thresholds.get("isolation_score", 0.58))
    empty_res_thr = float(thresholds.get("empty_residual_kwh", res_thr))
    rel_thr = float(thresholds.get("occupied_relative_residual", 0.7))
    rel_min_kwh = float(thresholds.get("occupied_relative_min_kwh", 0.05))
    util_min = float(thresholds.get("occupied_utilization_min", 0.93))
    util_res_min = float(thresholds.get("occupied_utilization_residual_min", 0.005))
    rt_min = float(thresholds.get("device_runtime_minutes", 15.0))

    # Legitimate unscheduled usage: occupants actually present when no class was expected or scheduled.
    legit = (occ > 0) & (exp_occ == 0) & (sched == 0)
    empty = (occ == 0) & (exp_occ == 0) & (sched == 0) & (~legit)
    not_precool = np.where(np.isfinite(mnext), mnext > 30.0, True)

    non_ac_dev = empty & not_precool & ((lt_rt > rt_min) | (fn_rt > rt_min) | (pr_rt > rt_min))
    empty_waste = empty & not_precool & (res > empty_res_thr)

    occupied = ((occ > 0) | (exp_occ > 0)) & (sched == 1)
    rel = res / np.maximum(pred, 0.1)
    occ_spike = occupied & (res > rel_min_kwh) & (rel > rel_thr)
    half_hour_cap = np.where(inst_kw > 0, inst_kw * 0.5, 1.0)
    utilization = np.where(inst_kw > 0, obs / half_hour_cap, 0.0)
    occ_util = occupied & (inst_kw > 0) & (utilization >= util_min) & (res > util_res_min)

    ml_combo = (res > res_thr) & (scores > if_thr)
    detected = (ml_combo | non_ac_dev | empty_waste | occ_spike | occ_util) & (~legit)

    flags: list[bool] = []
    types: list[str] = []
    for idx in range(count):
        is_det = bool(detected[idx])
        flags.append(is_det)
        if not is_det:
            types.append("normal")
        elif non_ac_dev[idx] or empty_waste[idx]:
            types.append("empty_room_equipment_waste")
        elif occ_spike[idx] or occ_util[idx]:
            types.append("occupied_excess_load")
        else:
            types.append("ml_residual_and_isolation_forest")
    return flags, types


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
    records: list[CampusDatasetRecord] = []
    count = 0

    for record in repository.iter_records(columns=ANOMALY_SCAN_COLUMNS):
        records.append(record)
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
        records=records,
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
    valid_predictions = np.maximum(0.0, booster.predict(rows.features[split.validation], num_threads=n_jobs))
    predictions = np.maximum(0.0, booster.predict(rows.features[split.test], num_threads=n_jobs))
    forecast_scores = regression_metrics(rows.targets[split.test], predictions)
    room_q90 = float(np.quantile(np.abs(rows.targets[split.validation] - valid_predictions), 0.90))

    train_mean = float(np.mean(rows.targets[split.train]))
    mean_baseline = regression_metrics(rows.targets[split.test], np.full(len(split.test), train_mean))
    prev_week_preds = np.empty(len(rows.targets), dtype=float)
    for idx, rec in enumerate(rows.records):
        if (
            idx >= 336
            and rows.records[idx - 336].room_id == rec.room_id
            and (rec.timestamp - rows.records[idx - 336].timestamp).total_seconds() == 7 * 86400
        ):
            prev_week_preds[idx] = float(rows.targets[idx - 336])
        else:
            prev_week_preds[idx] = train_mean
    prev_week_baseline = regression_metrics(rows.targets[split.test], prev_week_preds[split.test])
    forecast_baselines = {
        "previous_week": prev_week_baseline,
        "training_mean": mean_baseline,
    }

    # Build LightGBM-residual monitoring features so normal-only Isolation Forest uses predictions, not target labels.
    train_preds = np.maximum(0.0, booster.predict(rows.features[split.train], num_threads=n_jobs))
    all_preds = np.zeros(len(rows.targets), dtype=float)
    all_preds[split.train] = train_preds
    all_preds[split.validation] = valid_predictions
    all_preds[split.test] = predictions
    mon_features = np.asarray(
        [anomaly_values_for_record(record, all_preds[idx]) for idx, record in enumerate(rows.records)],
        dtype=np.float32,
    )

    normal_train_mask = rows.anomaly_labels[split.train] == 0
    fit_indices = split.train[normal_train_mask] if normal_train_mask.any() else split.train
    anomaly_model = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        IsolationForest(
            n_estimators=max(n_estimators, 100),
            max_samples=min(512, len(fit_indices)),
            contamination="auto",
            random_state=42,
            n_jobs=1,
        ),
    )
    anomaly_model.fit(mon_features[fit_indices])
    val_scores = -anomaly_model.score_samples(mon_features[split.validation])
    test_scores = -anomaly_model.score_samples(mon_features[split.test])

    va_obs = np.asarray([rows.records[idx].observed_energy_kwh for idx in split.validation], dtype=float)
    va_res = va_obs - valid_predictions
    va_norm_mask = rows.anomaly_labels[split.validation] == 0
    if not va_norm_mask.any():
        va_norm_mask = np.ones(len(split.validation), dtype=bool)
    large_val = int(va_norm_mask.sum()) >= 500
    res_thr = max(0.05 if not large_val else 0.35, float(np.quantile(va_res[va_norm_mask], 0.995 if large_val else 0.90)))
    if_thr = float(np.quantile(val_scores[va_norm_mask], 0.92 if large_val else 0.80))

    va_recs = [rows.records[idx] for idx in split.validation]
    va_exp_occ = np.asarray([0.0 if r.expected_occupancy is None else float(r.expected_occupancy) for r in va_recs])
    va_occ = np.asarray([0.0 if r.occupancy is None else float(r.occupancy) for r in va_recs])
    va_sched = np.asarray([_extra_flag(r.extras, "class_scheduled") for r in va_recs])
    va_sched = np.where(np.isfinite(va_sched), va_sched, 0.0)
    va_empty_norm = va_norm_mask & (va_occ == 0) & (va_exp_occ == 0) & (va_sched == 0)
    empty_res_thr = (
        max(0.75, float(np.quantile(va_res[va_empty_norm], 0.995)))
        if large_val and va_empty_norm.any()
        else max(0.15, res_thr)
    )
    va_occ_norm = va_norm_mask & ((va_occ > 0) | (va_exp_occ > 0)) & (va_sched == 1)
    if large_val and va_occ_norm.any():
        va_rel = va_res[va_occ_norm] / np.maximum(valid_predictions[va_occ_norm], 0.1)
        rel_thr = max(0.70, float(np.quantile(va_rel, 0.995)))
    else:
        rel_thr = 0.70

    thresholds = {
        "residual_kwh": res_thr,
        "isolation_score": if_thr,
        "empty_residual_kwh": empty_res_thr,
        "device_runtime_minutes": 15.0,
        "occupied_relative_min_kwh": 0.05,
        "occupied_relative_residual": rel_thr,
        "occupied_utilization_min": 0.93,
        "occupied_utilization_residual_min": 0.005,
    }
    test_records = [rows.records[idx] for idx in split.test]
    test_flags, _ = classify_hybrid_records(test_records, predictions, test_scores, thresholds)
    test_predictions = np.asarray(test_flags, dtype=bool)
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
        "model_name": "LightGBM normal-energy forecast + Hybrid residual & Isolation Forest anomaly detector",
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
        "forecast_baselines": forecast_baselines,
        "prediction_interval": {"nominal": 0.9, "room_q_kwh": room_q90},
        "anomaly_metrics": detection_scores,
        "anomaly_thresholds": thresholds,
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
