import hashlib
import json
import pandas as pd
import numpy as np
import pytest
from ml.config import MODEL_DIR, REPORT_DIR, read_json
from ml import weather_service as w
from ml import inference as inf
from ml.data_loader import load_dataset
from ml.data_split import chronological_split

def test_refinement_preserves_models():
    r=read_json(REPORT_DIR/'refinement_metrics.json')
    for name,digest in r['model_hashes'].items(): assert hashlib.sha256((MODEL_DIR/name).read_bytes()).hexdigest()==digest
    assert r['fresh_protocol']['rows']==50400
    if r['accepted']: assert r['fresh_candidate']['f1']>=r['fresh_before']['f1']
    else: assert r['selected_thresholds']==read_json(MODEL_DIR/'anomaly_thresholds_original.json')

def test_aggregate_intervals():
    _,_,d=chronological_split(load_dataset()); sample=d.head(100)
    for result in [inf.predict_campus_energy(sample),inf.predict_building_energy(sample,'B01')]:
        assert all(0<=r['lower_prediction_bound_kwh']<=r['predicted_energy_kwh']<=r['upper_prediction_bound_kwh'] for r in result)
    assert set(inf.load_models()['uncertainty']['aggregate_q'])=={'campus','B01','B02','B03'}

def test_missing_detail():
    d=load_dataset().head(3); result=inf.detect_anomalies(d)
    assert all(not r['detailed_device_evidence_available'] for r in result)
    assert all('normal_energy_kwh' not in r and 'is_anomaly' not in r for r in result)
    json.dumps(result,allow_nan=False)

def test_weather_cache_and_adapter(monkeypatch):
    from ml.config import CACHE_DIR
    path=CACHE_DIR/'test_fixture'; monkeypatch.setattr(w,'CACHE_DIR',path)
    times=pd.date_range('2024-01-12',periods=24,freq='h')
    payload={'hourly':{'time':times.strftime('%Y-%m-%dT%H:%M').tolist(),'temperature_2m':[22]*24,'relative_humidity_2m':[60]*24}}
    class Response:
        def raise_for_status(self): pass
        def json(self): return payload
    monkeypatch.setattr(w.requests,'get',lambda *a,**k:Response())
    for p in path.glob('*.json'): p.unlink()
    first=w.fetch_historical_weather('2024-01-12','2024-01-12')
    assert len(first)==48 and first.timestamp.diff().dropna().eq(pd.Timedelta(minutes=30)).all()
    def fail(*a,**k): raise w.requests.ConnectionError('offline')
    monkeypatch.setattr(w.requests,'get',fail)
    second=w.fetch_historical_weather('2024-01-12','2024-01-12')
    assert second.attrs['source']=='open_meteo_cache' and first.equals(second)
    result=inf.fetch_historical_weather('2024-01-12','2024-01-12'); assert len(result['records'])==48
    json.dumps(result,allow_nan=False)
    for p in path.glob('*.json'): p.unlink()

def test_forecast_cache_expiry(monkeypatch):
    from ml.config import CACHE_DIR
    path=CACHE_DIR/'forecast_test_fixture'; monkeypatch.setattr(w,'CACHE_DIR',path)
    for p in path.glob('*.json'): p.unlink()
    day=pd.Timestamp.now(tz='Asia/Kolkata').normalize()+pd.Timedelta(days=1)
    date=str(day.date()); times=pd.date_range(day,periods=24,freq='h')
    payload={'hourly':{'time':times.strftime('%Y-%m-%dT%H:%M').tolist(),'temperature_2m':[25]*24,'relative_humidity_2m':[55]*24}}
    class Response:
        def raise_for_status(self): pass
        def json(self): return payload
    monkeypatch.setattr(w.requests,'get',lambda *a,**k:Response())
    result=inf.fetch_weather_forecast(date,date); assert len(result['records'])==48
    def fail(*a,**k): raise w.requests.ConnectionError('offline')
    monkeypatch.setattr(w.requests,'get',fail)
    assert inf.fetch_weather_forecast(date,date)['source']=='open_meteo_cache'
    import os,time
    for p in path.glob('*.json'): os.utime(p,(time.time()-7200,time.time()-7200))
    with pytest.raises(RuntimeError): inf.fetch_weather_forecast(date,date)
    for p in path.glob('*.json'): p.unlink()

def test_next_day_weather_forecast_pipeline(monkeypatch):
    from ml import verify_weather as v
    from ml.config import CACHE_DIR
    target=CACHE_DIR/'next_day_test_fixture'
    monkeypatch.setattr(v,'REPORT_DIR',target)
    def weather(start,end):
        times=pd.date_range(pd.Timestamp(start,tz='Asia/Kolkata'),periods=48,freq='30min')
        frame=pd.DataFrame({'timestamp':times,'outdoor_temperature_c':25.,'relative_humidity_percent':55.})
        frame.attrs['source']='fixture_not_live'
        return frame
    monkeypatch.setattr(v,'fetch_historical_weather',weather)
    monkeypatch.setattr(v,'fetch_weather_forecast',weather)
    v.main()
    report=read_json(target/'next_day_weather_forecast.json')
    assert report['weather_source']=='fixture_not_live'
    assert len(report['campus_intervals'])==48
    assert len(report['room_intervals'])==2400
    assert report['campus_total_kwh']>=0
    json.dumps(report,allow_nan=False)
    for p in target.glob('*.json'): p.unlink()

def test_force_refresh_bypasses_usable_cache(monkeypatch):
    from ml.config import CACHE_DIR
    import tempfile
    CACHE_DIR.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE_DIR) as folder:
        from pathlib import Path
        monkeypatch.setattr(w,'CACHE_DIR',Path(folder))
        times=pd.date_range('2025-03-01',periods=24,freq='h')
        payload={'hourly':{'time':times.strftime('%Y-%m-%dT%H:%M').tolist(),'temperature_2m':[22]*24,'relative_humidity_2m':[60]*24}}
        class Response:
            def raise_for_status(self): pass
            def json(self): return payload
        monkeypatch.setattr(w.requests,'get',lambda *a,**k:Response())
        assert w.fetch_historical_weather('2025-03-01','2025-03-01').attrs['source']=='open_meteo_live'
        def offline(*args,**kwargs): raise w.requests.ConnectionError('offline')
        monkeypatch.setattr(w.requests,'get',offline)
        with pytest.raises(RuntimeError): w.fetch_historical_weather('2025-03-01','2025-03-01',force_refresh=True)
        assert w.fetch_historical_weather('2025-03-01','2025-03-01').attrs['source']=='open_meteo_cache'

def test_occupied_utilization_deployment():
    from ml.waste_detector import flags,combined_scores
    r=read_json(REPORT_DIR/'occupied_utilization_evaluation.json')
    assert r['deployed'] and all(r['gates'].values())
    t=read_json(MODEL_DIR/'anomaly_thresholds.json')
    assert t==r['candidate']
    d=pd.DataFrame({'actual_occupancy':[10,10,0,10], 'class_scheduled':[1,1,0,0], 'installed_power_kw':[2.]*4, 'observed_energy_kwh':[.95,.5,.95,.95]})
    residual=np.array([.01,.01,.01,.01]); s=np.zeros(4)
    f=flags(d,residual,s,t)[2]
    assert f.tolist()==[True,False,False,False]
    assert np.array_equal(f,combined_scores(d,residual,s,t)>1)
    for k,v in r['model_hashes'].items(): assert hashlib.sha256((MODEL_DIR/k).read_bytes()).hexdigest()==v
