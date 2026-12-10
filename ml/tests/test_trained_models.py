import hashlib
import json
import joblib
import numpy as np
import pandas as pd
import pytest
from ml.config import DATASET_PATH, MODEL_DIR, REPORT_DIR, read_json
from ml.data_loader import load_dataset
from ml.data_split import chronological_split
from ml.feature_engineering import FEATURES
from ml.inference import (load_models, predict_batch, predict_room_energy, predict_building_energy,
                          predict_campus_energy, detect_anomalies, get_anomaly_incidents,
                          explain_prediction, get_feature_importance, get_model_metrics)
from ml.train_isolation_forest import monitoring_features, anomaly_scores
from ml.waste_detector import flags, device_evidence

@pytest.fixture(scope='module')
def heldout(): return chronological_split(load_dataset())[2]

@pytest.fixture(scope='module')
def rows(heldout): return heldout.head(100)

def test_artifacts_and_reload(rows):
    m=load_models(); assert m['metadata']['sha256']==hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest()
    assert m['metadata']['features']==FEATURES
    x=m['forecast_preprocessor'].transform(rows)
    p=m['lightgbm_model'].predict(x)
    assert m['lightgbm_model'].best_iteration_>0
    assert len(m['isolation_forest'].estimators_)==150
    fresh=joblib.load(MODEL_DIR/'forecast_preprocessor.joblib')
    pd.testing.assert_frame_equal(x,fresh.transform(rows))
    np.testing.assert_allclose(p,joblib.load(MODEL_DIR/'lightgbm_model.joblib').predict(x))
    z=monitoring_features(rows,p.clip(min=0))
    np.testing.assert_allclose(anomaly_scores(m['isolation_forest'],z),anomaly_scores(joblib.load(MODEL_DIR/'isolation_forest.joblib'),z))

def test_forecasts(rows):
    batch=predict_batch(rows); room=rows.room_id.iloc[0]; building=rows.building_id.iloc[0]
    assert len(batch)==100 and len(predict_room_energy(rows,room))==2
    assert all(0<=r['lower_prediction_bound_kwh']<=r['predicted_energy_kwh']<=r['upper_prediction_bound_kwh'] for r in batch)
    for selected,result in [(batch,predict_campus_energy(rows)),([r for r in batch if r['building_id']==building],predict_building_energy(rows,building))]:
        expected=pd.DataFrame(selected).groupby('timestamp').predicted_energy_kwh.sum().sort_index()
        actual=pd.DataFrame(result).set_index('timestamp').predicted_energy_kwh.sort_index()
        np.testing.assert_allclose(expected,actual,atol=1e-7)
    json.dumps(batch,allow_nan=False)
    with pytest.raises(ValueError): predict_campus_energy(rows.iloc[:-1])

def test_anomalies(heldout):
    d=pd.DataFrame(detect_anomalies(heldout)); expected=read_json(REPORT_DIR/'anomaly_metrics.json')['combined']['confusion_matrix']
    from sklearn.metrics import confusion_matrix
    assert confusion_matrix(heldout.is_anomaly,d.detected,labels=[0,1]).tolist()==expected
    assert not d.loc[(heldout.is_unscheduled_usage.to_numpy()==1)&(heldout.is_anomaly.to_numpy()==0),'detected'].any()
    for category in ['AC_LEFT_ON','FANS_LEFT_ON','LIGHTS_LEFT_ON','OVERNIGHT_COMPUTERS','WEEKEND_WASTE','HOLIDAY_WASTE','UNUSUAL_CONSUMPTION']:
        assert d.loc[heldout.anomaly_type.to_numpy()==category,'detected'].any(),category

def test_device_evidence():
    d=pd.DataFrame({'actual_occupancy':[0,0,1,0], 'class_scheduled':[0]*4,'minutes_to_next_class':[60,60,60,15],'light_runtime_minutes':[30,0,30,30]})
    assert device_evidence(d,{}).tolist()==[True,False,False,False]
    assert flags(d,np.zeros(4),np.zeros(4),{'residual_kwh':1,'isolation_score':.5})[2].tolist()==[True,False,False,False]

def test_explanations_and_incidents(heldout):
    subset=heldout[heldout.anomaly_type=='LIGHTS_LEFT_ON'].head(20)
    detected=get_anomaly_incidents(subset)
    assert detected and any('lights' in v['suspected_cause'] for v in detected)
    explanation=explain_prediction(subset.iloc[0].to_dict())
    assert abs(explanation['base_value_kwh']+sum(c['shap_value'] for c in explanation['shap_contributions'])-explanation['raw_prediction_kwh'])<1e-5
    assert len(get_feature_importance())==len(FEATURES)
    json.dumps([detected,explanation,get_model_metrics()],allow_nan=False)

def test_interval_report(heldout):
    result=pd.DataFrame(predict_batch(heldout)); y=heldout.normal_energy_kwh.to_numpy()
    actual=((y>=result.lower_prediction_bound_kwh)&(y<=result.upper_prediction_bound_kwh)).mean()
    reported=get_model_metrics()['forecasting']['prediction_interval']
    assert abs(actual-reported['empirical_coverage'])<.001
    assert abs((result.upper_prediction_bound_kwh-result.lower_prediction_bound_kwh).mean()-reported['mean_width_kwh'])<1e-7
