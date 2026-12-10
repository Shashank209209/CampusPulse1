import pandas as pd
import pytest
from ml import weather_service as w

def test_weather_mock(monkeypatch):
    payload={'hourly':{'time':pd.date_range('2025-01-01',periods=24,freq='h').strftime('%Y-%m-%dT%H:%M').tolist(),'temperature_2m':list(range(24)),'relative_humidity_2m':[60]*24}}
    class Response:
        def raise_for_status(self): pass
        def json(self): return payload
    monkeypatch.setattr(w.requests,'get',lambda *a,**k:Response())
    monkeypatch.setattr(w,'save_json',lambda *a:None)
    d=w.fetch_historical_weather('2025-01-01','2025-01-01')
    assert len(d)==48 and d.outdoor_temperature_c.iloc[1]==.5

def test_weather_error(monkeypatch):
    def fail(*a,**k): raise w.requests.ConnectionError('offline')
    monkeypatch.setattr(w.requests,'get',fail)
    with pytest.raises(RuntimeError): w.fetch_historical_weather('2024-01-01','2024-01-01')

def test_weather_range():
    with pytest.raises(ValueError): w.fetch_weather_forecast('2020-01-01','2020-01-02')
