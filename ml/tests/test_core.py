import json
import numpy as np
import pandas as pd
import pytest
from ml.data_loader import load_dataset
from ml.data_validation import validate_dataset
from ml.data_split import chronological_split
from ml.feature_engineering import prepare_forecast_features, FEATURES
from ml.preprocessing import ForecastPreprocessor
from ml.baselines import lag_baseline
from ml.evaluate_forecast import metrics
from ml.waste_detector import flags,incidents
from ml.uncertainty import bounds
@pytest.fixture(scope="module")
def data(): return load_dataset()
def test_dataset(data):
    r=validate_dataset(data,False)
    assert r["forecast_inputs_valid"] and not any(r["checks"].values())
def test_split(data):
    a,b,c=chronological_split(data)
    assert a.timestamp.max()<b.timestamp.min()<c.timestamp.min()
    assert sum(map(len,(a,b,c)))==len(data)
def test_leakage(data):
    x=prepare_forecast_features(data.head(100))
    assert list(x)==FEATURES
    assert not any(k in x for k in ["normal_energy_kwh","observed_energy_kwh","is_anomaly","actual_occupancy","excess_energy_kwh","ac_runtime_minutes"])
def test_missing(data):
    with pytest.raises(ValueError): prepare_forecast_features(data.head().drop(columns="expected_occupancy"))
def test_unseen(data):
    d=data.head(10).copy(); p=ForecastPreprocessor().fit(d)
    d["room_id"]="unseen"
    assert p.transform(d).room_id.isna().all()
def test_baseline(data):
    d=data.head(100)
    assert np.isnan(lag_baseline(d,d,1)).all()
def test_metrics():
    assert metrics([1,2],[1,2])["mae"]==0
    assert metrics([0],[0])["wape"] is None
def test_bounds():
    lo,hi=bounds(np.array([0.,2.]),1)
    assert list(lo)==[0,1] and list(hi)==[1,3]
def test_flags():
    d=pd.DataFrame({"actual_occupancy":[0,3],"class_scheduled":[0,0]})
    assert flags(d,np.array([2,2]),np.array([.8,.8]),{"residual_kwh":1,"isolation_score":.5})[2].tolist()==[True,False]
def test_import():
    from ml.inference import predict_batch, detect_anomalies, explain_prediction
    assert all(callable(f) for f in [predict_batch,detect_anomalies,explain_prediction])
def test_incidents(data):
    d=data[data.room_id=="R001"].head(3).copy().assign(detected=True,predicted_energy_kwh=1.,estimated_excess_energy_kwh=.5,anomaly_score=.8)
    result=incidents(d)
    assert len(result)==1 and result[0]["duration_minutes"]==90
    json.dumps(result)

