from .model_loader import load_models
from .weather_service import fetch_historical_weather as _historical,fetch_weather_forecast as _forecast
from .feature_engineering import prepare_forecast_features
from .forecasting import predict_room_energy,predict_building_energy,predict_campus_energy,predict_batch,predict_frame,records
from .explainability import explain_prediction,get_feature_importance
from .train_isolation_forest import monitoring_features,anomaly_scores
from .waste_detector import flags,incidents
from .config import REPORT_DIR,read_json
def fetch_historical_weather(start,end,*,force_refresh=False):
    d=_historical(start,end,force_refresh=force_refresh); return {'source':d.attrs.get('source'),'records':records(d)}
def fetch_weather_forecast(start,end,*,force_refresh=False):
    d=_forecast(start,end,force_refresh=force_refresh); return {'source':d.attrs.get('source'),'records':records(d)}
def detect_anomalies(rows):
    d=predict_frame(rows); m=load_models()
    x=monitoring_features(d,d.predicted_energy_kwh.to_numpy())
    s=anomaly_scores(m["isolation_forest"],x)
    _,_,f=flags(d,x.residual.to_numpy(),s,m["thresholds"])
    optional=['light_runtime_minutes','fan_runtime_minutes','projector_runtime_minutes']
    available=d.reindex(columns=optional).notna().sum(axis=1)
    result=d.assign(anomaly_score=s,detected=f,estimated_excess_energy_kwh=x.residual.clip(lower=0),detailed_device_evidence_available=available==len(optional))
    # Never echo evaluation targets/labels into public monitoring responses.
    return records(result.drop(columns=['normal_energy_kwh','excess_energy_kwh','avoidable_energy_kwh','is_anomaly','anomaly_type','anomaly_event_id','source_anomaly_type'],errors='ignore'))
def get_anomaly_incidents(rows):
    import pandas as pd
    return incidents(pd.DataFrame(detect_anomalies(rows)))
def get_model_metrics():
    m=load_models(); directory=m.get("report_dir",REPORT_DIR)
    return {"forecasting":read_json(directory/"forecast_metrics.json"),"anomaly_detection":read_json(directory/"anomaly_metrics.json"),"ashrae_disclosure":"Synthetic data; ASHRAE GEPIII not evaluated.","profile":m.get("profile","production")}

