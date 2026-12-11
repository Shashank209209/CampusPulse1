"""LightGBM, Isolation Forest, and SHAP adapters for the existing API contracts."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import threading
from collections import OrderedDict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from typing import Any

import numpy as np

from app.core.errors import RecordNotFound, ServiceUnavailable
from app.schemas.common import (
    AnomaliesQuery,
    AnomaliesResponse,
    AnomalyDetectionMetrics,
    AnomalyEvidence,
    AnomalyRecord,
    ExplanationResponse,
    FeatureImportance,
    ForecastPoint,
    ForecastQuery,
    ForecastResponse,
    ModelMetricsResponse,
    OptimizeRequest,
    OptimizationResponse,
    RecommendationsQuery,
    RecommendationsResponse,
    SavingsQuery,
    SavingsResponse,
    SimulateRequest,
    SimulationResponse,
    WeatherQuery,
    WeatherResponse,
)
from app.services.dataset_adapter import DatasetCampusPulseServices
from app.services.dataset_aggregation import PeriodKey
from app.services.dataset_repository import CAMPUS_TIMEZONE, CampusDatasetRepository, DatasetFilters, SERVICE_COLUMNS
from app.services.energy_service import CampusEnergyPlanningService
from app.services.ml_models import (
    ANOMALY_SCAN_COLUMNS,
    FEATURE_NAMES,
    anomaly_values_for_record,
    classify_hybrid_records,
    encode_feature_values,
    feature_values_for_record,
)
from app.services.weather_service import OpenMeteoWeatherService, WeatherPoint


class CampusMLArtifacts:
    """Load saved training artifacts without making application startup train models."""

    def __init__(self, model_dir: str | Path):
        self.model_dir = Path(model_dir)
        self.available = False
        self.error: str | None = None
        self.booster: Any = None
        self.anomaly_model: Any = None
        self.metadata: dict[str, Any] = {}
        self._shap_explainer: Any = None
        try:
            import joblib
            import lightgbm as lgb

            metadata_path = self.model_dir / "model_metadata.json"
            forecast_path = self.model_dir / "forecast_lightgbm.txt"
            anomaly_path = self.model_dir / "anomaly_isolation_forest.joblib"
            if not all(path.is_file() for path in (metadata_path, forecast_path, anomaly_path)):
                self.error = "Model artifacts are not available. Run the backend model-training command."
                return
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata.get("feature_names") != list(FEATURE_NAMES):
                self.error = "Saved model feature contract does not match this backend version."
                return
            # Git on Windows can convert LF to CRLF, invalidating LightGBM byte offsets.
            self.booster = lgb.Booster(model_str=forecast_path.read_text(encoding="utf-8"))
            self.anomaly_model = joblib.load(anomaly_path)
            if hasattr(self.anomaly_model, "steps"):
                for _, step in self.anomaly_model.steps:
                    if hasattr(step, "n_jobs"):
                        step.n_jobs = 1
            elif hasattr(self.anomaly_model, "n_jobs"):
                self.anomaly_model.n_jobs = 1
            self.metadata = metadata
            self.available = True
        except Exception as exc:
            self.error = f"Model artifacts could not be loaded ({type(exc).__name__})."
            logging.getLogger(__name__).warning("ml_artifact_load_failed reason=%s", type(exc).__name__)

    @property
    def category_maps(self) -> dict[str, dict[str, int]]:
        return self.metadata.get("category_maps", {})

    def predict_energy(self, rows: list[list[float]]) -> list[float]:
        if not self.available:
            raise RuntimeError(self.error or "model unavailable")
        return [float(value) for value in self.booster.predict(np.asarray(rows, dtype=np.float32))]

    def classify_anomalies(self, rows: list[list[float]]) -> tuple[list[bool], list[float]]:
        if not self.available:
            raise RuntimeError(self.error or "model unavailable")
        matrix = np.asarray(rows, dtype=np.float32)
        predictions = self.anomaly_model.predict(matrix)
        scores = -self.anomaly_model.score_samples(matrix)
        return [int(value) == -1 for value in predictions], [float(value) for value in scores]

    def anomaly_scores_for(self, rows: list[list[float]]) -> list[float]:
        if not self.available:
            raise RuntimeError(self.error or "model unavailable")
        matrix = np.asarray(rows, dtype=np.float32)
        return [float(value) for value in (-self.anomaly_model.score_samples(matrix))]

    @property
    def anomaly_thresholds(self) -> dict[str, float] | None:
        raw = self.metadata.get("anomaly_thresholds")
        return raw if isinstance(raw, dict) else None

    @property
    def room_uncertainty_halfwidth(self) -> float | None:
        pi = self.metadata.get("prediction_interval")
        if isinstance(pi, dict) and isinstance(pi.get("room_q_kwh"), (int, float)):
            return float(pi["room_q_kwh"])
        rmse = self.metadata.get("forecast_metrics", {}).get("rmse")
        return float(rmse) * 1.645 if isinstance(rmse, (int, float)) else None

    def metrics_response(self) -> ModelMetricsResponse:
        regression = self.metadata.get("forecast_metrics", {})
        anomaly = self.metadata.get("anomaly_metrics")
        anomaly_metrics = AnomalyDetectionMetrics(**anomaly) if anomaly else None
        pi = self.metadata.get("prediction_interval")
        baselines = self.metadata.get("forecast_baselines")
        return ModelMetricsResponse(
            data_status="simulated",
            message=(
                "Evaluation metrics use chronological held-out rows from the simulated campus dataset; "
                "they are not meter-data performance guarantees."
            ),
            model_name=self.metadata.get("model_name"),
            mae=regression.get("mae"),
            rmse=regression.get("rmse"),
            wape=regression.get("wape"),
            r2=regression.get("r2"),
            anomaly_detection_metrics=anomaly_metrics,
            baseline_metrics=baselines if isinstance(baselines, dict) else None,
            prediction_interval_level=float(pi["nominal"]) if isinstance(pi, dict) and "nominal" in pi else 0.9,
            prediction_interval_halfwidth_kwh=round(self.room_uncertainty_halfwidth, 4)
            if self.room_uncertainty_halfwidth is not None
            else None,
        )

    def explain(
        self,
        feature_values: dict[str, Any],
        prediction: float,
        explanation_id: str | None = None,
        related_incident_id: str | None = None,
        related_prediction_id: str | None = None,
    ) -> ExplanationResponse:
        if not self.available:
            raise RecordNotFound("Explanation")
        import shap

        encoded = np.asarray(
            [encode_feature_values(feature_values, self.category_maps)], dtype=np.float32
        )
        if self._shap_explainer is None:
            self._shap_explainer = shap.TreeExplainer(self.booster)
        raw_values = self._shap_explainer.shap_values(encoded)
        if isinstance(raw_values, list):
            raw_values = raw_values[0]
        contributions = np.asarray(raw_values, dtype=float).reshape(-1)
        order = np.argsort(np.abs(contributions))[::-1][:8]
        important = []
        for index in order:
            name = FEATURE_NAMES[int(index)]
            value = feature_values.get(name)
            if isinstance(value, (int, float)) and math.isfinite(float(value)):
                display_value: float | str | None = float(value)
            elif value is None:
                display_value = None
            else:
                display_value = str(value)
            important.append(
                FeatureImportance(
                    feature=name,
                    value=display_value,
                    contribution=float(contributions[index]),
                )
            )
        strongest = important[0] if important else None
        direction = "raises" if strongest and (strongest.contribution or 0) > 0 else "lowers"
        feature_text = strongest.feature if strongest else "available inputs"
        explanation_id = explanation_id or _stable_prediction_id(
            str(feature_values.get("room_id", "room")), feature_values["timestamp"]
        )
        return ExplanationResponse(
            data_status="simulated",
            message="SHAP explains this model output; feature contributions are not proof of cause.",
            explanation_id=explanation_id,
            related_incident_id=related_incident_id,
            related_prediction_id=related_prediction_id or explanation_id,
            important_features=important,
            explanation_text=(
                f"The LightGBM model predicts {prediction:.4f} kWh of normal energy. "
                f"Among the reported inputs, {feature_text} has the largest absolute SHAP contribution and {direction} the prediction. "
                "The explanation describes LightGBM forecast behavior, not the Isolation Forest decision or a causal explanation."
            ),
        )


class DatasetMLCampusPulseServices(DatasetCampusPulseServices):
    """Compose existing campus data, Open-Meteo, and trained ML artifacts."""

    def __init__(
        self,
        repository: CampusDatasetRepository,
        weather_service: OpenMeteoWeatherService,
        model_dir: str | Path,
        *,
        tariff_per_kwh: float | None = None,
        emission_factor_kg_per_kwh: float | None = None,
        optimization_max_runtime_seconds: float = 5.0,
        recommendation_advisor: Any = None,
        load_legacy_models: bool = True,
    ):
        super().__init__(repository, tariff_per_kwh=tariff_per_kwh)
        self.weather_service = weather_service
        self.models = CampusMLArtifacts(model_dir) if load_legacy_models else SimpleNamespace(available=False, metadata={})
        self._explanations: OrderedDict[
            str, tuple[dict[str, Any], float, str | None, str | None]
        ] = OrderedDict()
        self._explanation_limit = 24576
        self._planning_records: OrderedDict[tuple[PeriodKey, date], list] = OrderedDict()
        self._planning_lock = threading.Lock()
        self._planning_compute_lock = threading.Lock()
        self._planning_cache_limit = 4
        self._forecast_cache: OrderedDict[tuple[str | None, int], tuple[float, ForecastResponse, int]] = OrderedDict()
        self._forecast_cache_lock = threading.Lock()
        self._forecast_cache_ttl_seconds = 30.0
        self._forecast_cache_limit = 128
        self._forecast_cache_point_limit = 20_000
        self._forecast_cache_points = 0
        self._anomaly_cache: OrderedDict[str | None, AnomaliesResponse] = OrderedDict()
        self._anomaly_cache_lock = threading.Lock()
        self._anomaly_cache_limit = 9
        self._anomaly_compute_lock = threading.Lock()
        self.energy = CampusEnergyPlanningService(
            self._planning_day,
            self._get_snapshot,
            tariff_per_kwh=tariff_per_kwh,
            emission_factor_kg_per_kwh=emission_factor_kg_per_kwh,
            max_runtime_seconds=optimization_max_runtime_seconds,
            advisor=recommendation_advisor,
        )

    async def optimize(self, request: OptimizeRequest) -> OptimizationResponse:
        return await self.energy.optimize(request)

    async def simulate(self, request: SimulateRequest) -> SimulationResponse:
        return await self.energy.simulate(request)

    async def savings(self, query: SavingsQuery) -> SavingsResponse:
        return await self.energy.savings(query)

    async def recommendations(self, query: RecommendationsQuery) -> RecommendationsResponse:
        return await self.energy.recommendations(
            query,
            anomaly_provider=lambda room_id: self.anomalies(AnomaliesQuery(room_id=room_id)),
            forecast_provider=lambda room_id: self.forecast(ForecastQuery(room_id=room_id, horizon_hours=24)),
        )

    async def _planning_day(self, day_offset: int, target_date: date | None):
        period_metadata = self.models.metadata.get("periods", [])
        if period_metadata:
            source_period = max(period_metadata, key=lambda value: value["last_timestamp_epoch"])
            period = PeriodKey(
                source_period["source_dataset"],
                source_period["source_schema_version"],
                source_period.get("configuration_version"),
            )
            first_day = datetime.fromtimestamp(
                source_period["first_timestamp_epoch"], tz=CAMPUS_TIMEZONE
            ).date()
            last_day = datetime.fromtimestamp(
                source_period["last_timestamp_epoch"], tz=CAMPUS_TIMEZONE
            ).date()
            selected_day = target_date or last_day - timedelta(days=day_offset)
            if selected_day < first_day or selected_day > last_day:
                raise RecordNotFound("Dataset date")
        else:
            snapshot = await self._get_snapshot()
            period = snapshot.latest_period()
            if period is None:
                raise RecordNotFound("Dataset period")
            available_days = sorted(day for (key, day) in snapshot.daily_energy if key == period)
            if target_date is not None:
                selected_day = target_date
                if selected_day not in available_days:
                    raise RecordNotFound("Dataset date")
            else:
                if day_offset >= len(available_days):
                    raise RecordNotFound("Dataset date")
                selected_day = available_days[-1 - day_offset]
        cache_key = (period, selected_day)
        with self._planning_lock:
            cached = self._planning_records.get(cache_key)
            if cached is not None:
                self._planning_records.move_to_end(cache_key)
        if cached is None:
            cached = await asyncio.to_thread(self._load_planning_day_sync, period, selected_day, cache_key)
        return period, selected_day, cached

    def _load_planning_day_sync(self, period: PeriodKey, selected_day: date, cache_key: tuple[PeriodKey, date]) -> list:
        with self._planning_compute_lock:
            with self._planning_lock:
                cached = self._planning_records.get(cache_key)
                if cached is not None:
                    self._planning_records.move_to_end(cache_key)
                    return cached
            start = datetime.combine(selected_day, time.min, tzinfo=CAMPUS_TIMEZONE)
            end = start + timedelta(days=1) - timedelta(microseconds=1)
            columns = SERVICE_COLUMNS | frozenset({
                "class_scheduled", "ac_power_watts", "fan_power_watts", "light_power_watts",
                "computer_power_watts", "projector_power_watts", "standby_power_watts",
                "thermal_capacity_kwh_per_c", "heat_transfer_kw_per_c", "ac_cop",
                "comfort_min_temperature_c", "comfort_max_temperature_c", "ac_units_on", "fans_on",
                "lights_on", "computers_on", "projectors_on", "ac_runtime_minutes", "fan_runtime_minutes",
                "light_runtime_minutes", "computer_runtime_minutes", "projector_runtime_minutes",
                "indoor_temperature_start_c", "indoor_temperature_end_c", "outdoor_temperature_c",
            })
            loaded = list(
                self.repository.iter_records(
                    filters=DatasetFilters(start=start, end=end),
                    columns=columns,
                    reject_duplicates=False,
                )
            )
            selected = [
                record for record in loaded
                if PeriodKey(record.source_dataset, record.source_schema_version, record.configuration_version) == period
            ]
            with self._planning_lock:
                cached = self._planning_records.setdefault(cache_key, selected)
                self._planning_records.move_to_end(cache_key)
                while len(self._planning_records) > self._planning_cache_limit:
                    self._planning_records.popitem(last=False)
                return cached

    async def weather(self, query: WeatherQuery) -> WeatherResponse:
        return await self.weather_service.weather(query)

    async def forecast(self, query: ForecastQuery) -> ForecastResponse:
        key = (query.room_id, query.horizon_hours)
        now = monotonic()
        with self._forecast_cache_lock:
            cached = self._forecast_cache.get(key)
            if cached is not None and cached[0] > now:
                self._forecast_cache.move_to_end(key)
                return cached[1].model_copy(deep=True)
            if cached is not None:
                self._forecast_cache.pop(key, None)
                self._forecast_cache_points -= cached[2]
        response = await self._forecast_uncached(query)
        points = len(response.forecasts)
        if points <= self._forecast_cache_point_limit:
            with self._forecast_cache_lock:
                previous = self._forecast_cache.pop(key, None)
                if previous is not None:
                    self._forecast_cache_points -= previous[2]
                self._forecast_cache[key] = (
                    monotonic() + self._forecast_cache_ttl_seconds,
                    response.model_copy(deep=True),
                    points,
                )
                self._forecast_cache_points += points
                self._forecast_cache.move_to_end(key)
                while (
                    len(self._forecast_cache) > self._forecast_cache_limit
                    or self._forecast_cache_points > self._forecast_cache_point_limit
                ):
                    _, (_, _, evicted_points) = self._forecast_cache.popitem(last=False)
                    self._forecast_cache_points -= evicted_points
        return response

    async def _forecast_uncached(self, query: ForecastQuery) -> ForecastResponse:
        if not self.models.available:
            return await super().forecast(query)
        room_metadata = self.models.metadata.get("room_profiles", {})
        selected = [
            (room_id, SimpleNamespace(
                building_id=profile.get("building_id"),
                room_type=profile.get("room_type"),
                capacity=profile.get("capacity"),
                installed_power_kw=profile.get("installed_power_kw"),
                equipment_counts=profile.get("equipment_counts", {}),
            ))
            for room_id, profile in room_metadata.items()
            if query.room_id is None or room_id == query.room_id
        ]
        if not selected:
            return ForecastResponse(
                data_status="simulated",
                message="No matching room is present in the campus dataset.",
                room_id=query.room_id,
                forecasts=[],
            )
        now = datetime.now(CAMPUS_TIMEZONE)
        start = now.replace(second=0, microsecond=0, minute=(0 if now.minute < 30 else 30))
        if start <= now:
            start += timedelta(minutes=30)
        steps = query.horizon_hours * 2
        timestamps = [start + timedelta(minutes=30 * index) for index in range(steps)]
        try:
            weather_points = await self.weather_service.aligned_half_hour(start, timestamps[-1])
        except ServiceUnavailable:
            weather_points = []
        weather_by_time = {point.timestamp: point for point in weather_points}
        batch: list[list[float]] = []
        pending: list[tuple[str, datetime, dict[str, Any]]] = []
        results: list[ForecastPoint] = []
        for room_id, profile in selected:
            for timestamp in timestamps:
                values = self._future_features(room_id, profile, timestamp, weather_by_time)
                batch.append(encode_feature_values(values, self.models.category_maps))
                pending.append((room_id, timestamp, values))
                if len(batch) >= 8192:
                    self._append_forecasts(batch, pending, results)
                    batch, pending = [], []
        if batch:
            self._append_forecasts(batch, pending, results)
        results.sort(key=lambda item: (item.forecast_timestamp, item.room_id))
        weather_note = (
            "Open-Meteo forecast context is used where available; later horizons may have missing weather inputs."
            if weather_points
            else "Weather service was unavailable; the model handled weather inputs as missing."
        )
        return ForecastResponse(
            data_status="simulated",
            message=(
                "LightGBM predictions target normal_energy_kwh trained on simulated campus estimates. "
                + weather_note
            ),
            room_id=query.room_id,
            forecasts=results,
        )

    async def anomalies(self, query: AnomaliesQuery) -> AnomaliesResponse:
        if not self.models.available:
            return await super().anomalies(query)
        with self._anomaly_cache_lock:
            cached = self._anomaly_cache.get(query.room_id)
            if cached is not None:
                self._anomaly_cache.move_to_end(query.room_id)
                return cached.model_copy(deep=True)
        return await asyncio.to_thread(self._compute_anomalies, query.room_id)

    def _compute_anomalies(self, room_id: str | None) -> AnomaliesResponse:
        # Serialize cold calculations so concurrent calls do not each scan all 432k rows.
        with self._anomaly_compute_lock:
            with self._anomaly_cache_lock:
                cached = self._anomaly_cache.get(room_id)
                if cached is not None:
                    self._anomaly_cache.move_to_end(room_id)
                    return cached.model_copy(deep=True)
                if room_id is not None and None in self._anomaly_cache:
                    all_cached = self._anomaly_cache[None]
                    return AnomaliesResponse(
                        data_status=all_cached.data_status,
                        message=all_cached.message,
                        anomalies=[
                            item.model_copy(deep=True)
                            for item in all_cached.anomalies
                            if item.room_id == room_id
                        ],
                    )
            return self._compute_anomalies_uncached(room_id)

    def _compute_anomalies_uncached(self, room_id: str | None) -> AnomaliesResponse:
        records = self.repository.iter_records(
            filters=DatasetFilters(room_id=room_id),
            columns=ANOMALY_SCAN_COLUMNS,
            reject_duplicates=False,
        )
        anomalies: list[AnomalyRecord] = []
        batch_records = []
        for record in records:
            batch_records.append(record)
            if len(batch_records) >= 4096:
                self._classify_batch(batch_records, anomalies)
                batch_records = []
        if batch_records:
            self._classify_batch(batch_records, anomalies)
        anomalies.sort(key=lambda item: (item.timestamp, item.room_id, item.incident_id))
        response = AnomaliesResponse(
            data_status="simulated",
            message=(
                "Hybrid detector combining LightGBM residuals, normal-only Isolation Forest, and schedule/runtime rules "
                "on simulated energy inputs (excluding legitimate unscheduled occupancy). Evidence includes ground-truth "
                "labels for evaluation only."
            ),
            anomalies=anomalies,
        )
        with self._anomaly_cache_lock:
            self._anomaly_cache[room_id] = response.model_copy(deep=True)
            self._anomaly_cache.move_to_end(room_id)
            while len(self._anomaly_cache) > self._anomaly_cache_limit:
                self._anomaly_cache.popitem(last=False)
        return response

    async def explanation(self, explanation_id: str) -> ExplanationResponse:
        if explanation_id == "demo-id" and not self.models.available:
            return await super().explanation(explanation_id)
        item = self._explanations.get(explanation_id)
        if item is None:
            if not self.models.available:
                return await super().explanation(explanation_id)
            raise RecordNotFound("Explanation")
        self._explanations.move_to_end(explanation_id)
        values, prediction, related_incident_id, related_prediction_id = item
        return await asyncio.to_thread(
            self.models.explain,
            values,
            prediction,
            explanation_id,
            related_incident_id,
            related_prediction_id,
        )

    async def model_metrics(self) -> ModelMetricsResponse:
        if not self.models.available:
            return await super().model_metrics()
        return self.models.metrics_response()

    def _append_forecasts(
        self,
        batch: list[list[float]],
        pending: list[tuple[str, datetime, dict[str, Any]]],
        output: list[ForecastPoint],
    ) -> None:
        predictions = self.models.predict_energy(batch)
        halfwidth = self.models.room_uncertainty_halfwidth
        for (room_id, timestamp, values), prediction in zip(pending, predictions):
            bounded_prediction = max(0.0, prediction)
            self._store_explanation(_stable_prediction_id(room_id, timestamp), values, bounded_prediction)
            temp_val = values.get("outdoor_temperature_c")
            outdoor_c = float(temp_val) if isinstance(temp_val, (int, float)) and math.isfinite(temp_val) else None
            lower = max(0.0, bounded_prediction - halfwidth) if halfwidth is not None else None
            upper = (bounded_prediction + halfwidth) if halfwidth is not None else None
            output.append(
                ForecastPoint(
                    room_id=room_id,
                    forecast_timestamp=timestamp,
                    predicted_energy_kwh=bounded_prediction,
                    uncertainty_lower_kwh=round(lower, 6) if lower is not None else None,
                    uncertainty_upper_kwh=round(upper, 6) if upper is not None else None,
                    uncertainty_level=0.9 if halfwidth is not None else None,
                    outdoor_temperature_c=round(outdoor_c, 2) if outdoor_c is not None else None,
                )
            )

    def _future_features(
        self,
        room_id: str,
        profile: Any,
        timestamp: datetime,
        weather_by_time: dict[datetime, WeatherPoint],
    ) -> dict[str, Any]:
        hour = timestamp.hour + timestamp.minute / 60.0
        weekday = timestamp.weekday()
        slot = timestamp.hour * 2 + int(timestamp.minute >= 30)
        schedule = self.models.metadata.get("occupancy_profiles", {}).get(room_id, {}).get(
            f"{weekday}:{slot}", {}
        )
        weather = weather_by_time.get(timestamp)
        equipment = profile.equipment_counts
        # The room profile belongs to the latest row; its corresponding category values
        # are embedded in the room metadata saved during training.
        saved_profile = self.models.metadata.get("room_profiles", {}).get(room_id, {})
        return {
            "timestamp": timestamp,
            "hour_sin": math.sin(2 * math.pi * hour / 24),
            "hour_cos": math.cos(2 * math.pi * hour / 24),
            "weekday_sin": math.sin(2 * math.pi * weekday / 7),
            "weekday_cos": math.cos(2 * math.pi * weekday / 7),
            "expected_occupancy": schedule.get("expected_occupancy"),
            "capacity": profile.capacity,
            "area_sqft": saved_profile.get("area_sqft"),
            "installed_power_kw": profile.installed_power_kw,
            "num_ac": equipment.get("num_ac"),
            "num_fans": equipment.get("num_fans"),
            "num_lights": equipment.get("num_lights"),
            "num_computers": equipment.get("num_computers"),
            "num_projectors": equipment.get("num_projectors"),
            "outdoor_temperature_c": weather.outdoor_temperature_c if weather else None,
            "relative_humidity_percent": weather.humidity_percent if weather else None,
            "is_weekend": float(weekday >= 5),
            "is_holiday": None,
            "class_scheduled": schedule.get("class_scheduled"),
            "building_id": profile.building_id,
            "room_id": room_id,
            "room_type": profile.room_type,
            "source_dataset": saved_profile.get("source_dataset"),
            "source_schema_version": saved_profile.get("source_schema_version"),
            "configuration_version": saved_profile.get("configuration_version"),
        }

    def _classify_batch(self, records, output) -> None:
        feature_values = [_feature_values(record) for record in records]
        feature_rows = [
            encode_feature_values(values, self.models.category_maps)
            for values in feature_values
        ]
        predicted_normal = [max(0.0, value) for value in self.models.predict_energy(feature_rows)]
        monitoring_rows = [
            anomaly_values_for_record(record, predicted, values)
            for record, predicted, values in zip(records, predicted_normal, feature_values)
        ]
        scores = self.models.anomaly_scores_for(monitoring_rows)
        flags, detected_types = classify_hybrid_records(
            records,
            predicted_normal,
            scores,
            self.models.anomaly_thresholds,
        )
        for record, values, is_anomaly, detected_type, score, prediction in zip(
            records, feature_values, flags, detected_types, scores, predicted_normal
        ):
            if not is_anomaly:
                continue
            incident_id = _stable_anomaly_id(record.room_id, record.timestamp, record.source_dataset)
            prediction_id = _stable_prediction_id(record.room_id, record.timestamp)
            self._store_explanation(
                incident_id,
                values,
                prediction,
                related_incident_id=incident_id,
                related_prediction_id=prediction_id,
            )
            residual_kwh = round(max(0.0, record.observed_energy_kwh - prediction), 4)
            label = "anomaly" if record.is_anomaly is True else "normal" if record.is_anomaly is False else None
            output.append(
                AnomalyRecord(
                    incident_id=incident_id,
                    room_id=record.room_id,
                    timestamp=record.timestamp,
                    anomaly_type=detected_type,
                    evidence=[
                        AnomalyEvidence(
                            description="Isolation Forest anomaly score (larger means more unusual)",
                            observed_value=round(score, 4),
                            unit="score",
                        ),
                        AnomalyEvidence(
                            description="Hybrid detector classification",
                            observed_value=detected_type,
                        ),
                        AnomalyEvidence(
                            description="Dataset-provided ground-truth label (evaluation only)",
                            observed_value=label,
                            unit="label",
                        ),
                        AnomalyEvidence(
                            description="Simulated observed energy",
                            observed_value=round(record.observed_energy_kwh, 4),
                            unit="kWh",
                        ),
                        AnomalyEvidence(
                            description="LightGBM normal-energy baseline",
                            expected_value=round(prediction, 4),
                            unit="kWh",
                        ),
                    ],
                    estimated_avoidable_energy_kwh=residual_kwh,
                )
            )

    def _store_explanation(
        self,
        key: str,
        values: dict[str, Any],
        prediction: float,
        *,
        related_incident_id: str | None = None,
        related_prediction_id: str | None = None,
    ) -> None:
        self._explanations[key] = (
            dict(values), prediction, related_incident_id, related_prediction_id
        )
        self._explanations.move_to_end(key)
        while len(self._explanations) > self._explanation_limit:
            self._explanations.popitem(last=False)

    @staticmethod
    def _training_columns():
        from app.services.ml_models import TRAINING_COLUMNS

        return TRAINING_COLUMNS


def _feature_values(record) -> dict[str, Any]:
    return feature_values_for_record(record)


def _anomaly_features(record) -> list[float]:
    return anomaly_values_for_record(record)


def _stable_prediction_id(room_id: str, timestamp: datetime) -> str:
    digest = hashlib.sha256(f"{room_id}|{timestamp.isoformat()}".encode()).hexdigest()[:24]
    return f"pred-{digest}"


def _stable_anomaly_id(room_id: str, timestamp: datetime, source_dataset: str) -> str:
    digest = hashlib.sha256(f"{room_id}|{timestamp.isoformat()}|{source_dataset}".encode()).hexdigest()[:24]
    return f"if-{digest}"
