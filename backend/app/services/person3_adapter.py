"""Person 3 inference bridge. Loads selected saved models; no training."""
from __future__ import annotations
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
import sys
import threading

from app.core.errors import RecordNotFound, ServiceUnavailable
from app.schemas.common import (
    AnomaliesResponse, AnomalyRecord, AnomalyEvidence, ExplanationResponse,
    FeatureImportance, ForecastResponse, ForecastPoint, ModelMetricsResponse,
    AnomalyDetectionMetrics,
)
from app.services.dataset_repository import CAMPUS_TIMEZONE
from app.services.ml_adapter import DatasetMLCampusPulseServices, _stable_prediction_id, _stable_anomaly_id

# Support the documented uvicorn app.main:app invocation from backend/.
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml import inference
from ml.feature_engineering import RAW, timestamps
from ml.waste_detector import DEVICE_RUNTIME
from ml.uncertainty import bounds

MONITOR = ["observed_energy_kwh", "actual_occupancy", "hour", "ac_runtime_minutes",
           "computer_runtime_minutes", "light_runtime_minutes", "fan_runtime_minutes",
           "projector_runtime_minutes", "is_weekend", "is_synthetic"]
COLUMNS = list(dict.fromkeys(RAW + ["timestamp", "source_dataset"] + MONITOR))

class Person3CampusServices(DatasetMLCampusPulseServices):
    """Keep existing planning/weather/cache behavior; route ML through ml.inference."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, load_legacy_models=False, **kwargs)
        try:
            self.selected = inference.load_models()
        except (ImportError, OSError, ValueError) as exc:
            raise ServiceUnavailable("Person 3 saved ML artifacts") from exc
        self.models.available = True
        self._person3_data = None
        self._person3_lock = threading.Lock()

    def _data(self):
        import pandas as pd
        with self._person3_lock:
            if self._person3_data is None:
                frame = pd.read_csv(self.repository.path, usecols=COLUMNS)
                frame["timestamp"] = timestamps(frame.timestamp)
                self._person3_data = frame.sort_values(["timestamp", "room_id"]).reset_index(drop=True)
            return self._person3_data

    async def _forecast_uncached(self, query):
        import pandas as pd
        frame = await asyncio.to_thread(self._data)
        if query.room_id:
            frame = frame[frame.room_id == query.room_id]
        if frame.empty:
            return ForecastResponse(data_status="simulated", message="No matching room.", room_id=query.room_id)
        now = datetime.now(CAMPUS_TIMEZONE)
        start = now.replace(second=0, microsecond=0, minute=0 if now.minute < 30 else 30) + timedelta(minutes=30)
        slots = [start+timedelta(minutes=30*i) for i in range(query.horizon_hours*2)]
        try:
            wx = await self.weather_service.aligned_half_hour(start, slots[-1])
        except ServiceUnavailable:
            wx = []
        weather={p.timestamp:p for p in wx}
        # Latest complete matching weekday schedule; no future occupancy or outcomes.
        by_weekday={}
        days=frame.timestamp.dt.normalize()
        for weekday in {t.weekday() for t in slots}:
            day=days[frame.timestamp.dt.day_of_week==weekday].max()
            template=frame.loc[days==day, ["timestamp"]+RAW].copy()
            for (h,m), group in template.groupby([template.timestamp.dt.hour,template.timestamp.dt.minute]):
                by_weekday[(weekday,h,m)]=group
        parts=[]; fallback=0
        for slot in slots:
            template=by_weekday.get((slot.weekday(),slot.hour,slot.minute))
            if template is None: raise ServiceUnavailable("Matching timetable")
            rows=template.copy()
            rows["timestamp"]=slot
            point=weather.get(slot)
            if point is not None and point.outdoor_temperature_c is not None and point.humidity_percent is not None:
                rows["outdoor_temperature_c"]=point.outdoor_temperature_c
                rows["relative_humidity_percent"]=point.humidity_percent
            else:
                fallback+=1
            parts.append(rows)
        inputs=pd.concat(parts,ignore_index=True)
        results=await asyncio.to_thread(inference.predict_batch,inputs)
        points=[]
        for row,p in zip(inputs.to_dict("records"),results):
            ts=pd.Timestamp(p["timestamp"]).to_pydatetime().astimezone(CAMPUS_TIMEZONE)
            self._store_explanation(_stable_prediction_id(p["room_id"],ts),row,p["predicted_energy_kwh"])
            points.append(ForecastPoint(room_id=p["room_id"],forecast_timestamp=ts,
                predicted_energy_kwh=p["predicted_energy_kwh"],
                uncertainty_lower_kwh=p["lower_prediction_bound_kwh"],uncertainty_upper_kwh=p["upper_prediction_bound_kwh"],
                uncertainty_level=.9,outdoor_temperature_c=row["outdoor_temperature_c"]))
        aggregate=[]
        if query.room_id is None:
            # Calibrate totals with the selected campus residual quantile, not sums of room bounds.
            sums=inputs[["timestamp","room_id"]].assign(predicted=[p["predicted_energy_kwh"] for p in results]).groupby("timestamp")
            expected=len(self.selected["metadata"]["room_buildings"])
            q=self.selected["uncertainty"]["aggregate_q"]["campus"]
            for ts,g in sums:
                if len(g)!=expected: raise ServiceUnavailable("Complete campus forecast coverage")
                total=float(g.predicted.sum()); lo,hi=bounds(total,q)
                aggregate.append(ForecastPoint(room_id="campus",forecast_timestamp=ts,predicted_energy_kwh=total,
                    uncertainty_lower_kwh=float(lo),uncertainty_upper_kwh=float(hi),uncertainty_level=.9))
        return ForecastResponse(data_status="simulated",room_id=query.room_id,
            message=f"Person 3 saved LightGBM; assumed latest matching weekday timetable. {fallback}/{len(slots)} slots use historical template weather (not live).",
            forecasts=points,campus_forecasts=aggregate)

    async def anomalies(self, query):
        return await asyncio.to_thread(self._compute_anomalies,query.room_id)

    def _compute_anomalies_uncached(self, room_id):
        import pandas as pd
        frame=self._data()
        if room_id is not None: frame=frame[frame.room_id==room_id]
        alerts=[]
        for offset in range(0,len(frame),8192):
            batch=frame.iloc[offset:offset+8192]
            detected=inference.detect_anomalies(batch)
            for row,result in zip(batch.to_dict("records"),detected):
                if not result["detected"]: continue
                ts=row["timestamp"].to_pydatetime()
                key=_stable_anomaly_id(row["room_id"],ts,row["source_dataset"])
                pred_id=_stable_prediction_id(row["room_id"],ts)
                prediction=result["predicted_energy_kwh"]
                self._store_explanation(key,row,prediction,related_incident_id=key,related_prediction_id=pred_id)
                evidence=[
                    AnomalyEvidence(description="Isolation Forest anomaly score (larger means more unusual)",observed_value=result["anomaly_score"],unit="score"),
                    AnomalyEvidence(description="Simulated observed energy",observed_value=row["observed_energy_kwh"],unit="kWh"),
                    AnomalyEvidence(description="LightGBM normal-energy baseline",expected_value=prediction,unit="kWh"),
                ]
                kind="unusual consumption"
                if row["actual_occupancy"]==0 and row["class_scheduled"]==0:
                    active=[name for name,col in DEVICE_RUNTIME.items() if pd.notna(row.get(col)) and row[col]>15]
                    if active: kind="suspected "+", ".join(active)+" operation in empty room"
                for name,col in DEVICE_RUNTIME.items():
                    value=row.get(col)
                    if pd.notna(value): evidence.append(AnomalyEvidence(description=f"{name} runtime",observed_value=float(value),unit="min"))
                alerts.append(AnomalyRecord(incident_id=key,room_id=row["room_id"],timestamp=ts,anomaly_type=kind,
                    evidence=evidence,estimated_avoidable_energy_kwh=None))
        response=AnomaliesResponse(data_status="simulated",message="Person 3 saved hybrid detector. Residuals are suspected excess, not confirmed savings.",anomalies=alerts)
        with self._anomaly_cache_lock:
            self._anomaly_cache[room_id]=response.model_copy(deep=True)
            self._anomaly_cache.move_to_end(room_id)
            while len(self._anomaly_cache)>self._anomaly_cache_limit: self._anomaly_cache.popitem(last=False)
        return response

    async def explanation(self, explanation_id):
        item=self._explanations.get(explanation_id)
        if item is None: raise RecordNotFound("Explanation")
        row,prediction,incident,pred_id=item
        result=await asyncio.to_thread(inference.explain_prediction,row)
        return ExplanationResponse(data_status="simulated",message=result["note"],explanation_id=explanation_id,
            related_incident_id=incident,related_prediction_id=pred_id or explanation_id,
            important_features=[FeatureImportance(feature=x["feature"],value=x["value"],contribution=x["shap_value"]) for x in result["shap_contributions"]],
            explanation_text=f"Person 3 LightGBM predicted {prediction:.4f} kWh. SHAP explains expected consumption, not physical causation.")

    async def model_metrics(self):
        m=inference.get_model_metrics(); f=m["forecasting"]["test"]["interval"]; a=m["anomaly_detection"]["combined"]
        baselines={k:{metric:v["baseline"][metric] for metric in ("mae","rmse","wape","r2")}
                   for k,v in m["forecasting"]["test"]["baselines"].items()}
        return ModelMetricsResponse(data_status="simulated",message="Person 3 retrospective historical synthetic test; not physical campus performance.",
            model_name="Person 3 LightGBM + combined hybrid detector",mae=f["mae"],rmse=f["rmse"],wape=f["wape"],r2=f["r2"],
            anomaly_detection_metrics=AnomalyDetectionMetrics(precision=a["precision"],recall=a["recall"],f1_score=a["f1"],false_positive_rate=a["false_positive_rate"]),
            baseline_metrics=baselines,prediction_interval_level=.9,prediction_interval_halfwidth_kwh=self.selected["uncertainty"]["room_q"])
