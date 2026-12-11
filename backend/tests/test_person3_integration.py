"""End-to-end API checks against the already trained Person 3 artifacts."""
import hashlib
import pytest
from fastapi.testclient import TestClient
from app.api.dependencies import get_services
from app.main import app
from app.services.person3_adapter import Person3CampusServices, inference, ROOT
from app.services.ml_adapter import _stable_prediction_id
from app.services.weather_service import WeatherPoint

@pytest.fixture(scope="module")
def selected_service():
    from app.services.dataset_repository import CampusDatasetRepository
    class Weather:
        async def aligned_half_hour(self,start,end):
            return [WeatherPoint(start,25.,60.)]
    return Person3CampusServices(CampusDatasetRepository(ROOT/"data/campus_dataset_merged.csv.gz"),
                                 Weather(),ROOT/"backend/models")

def test_api_selected_model_parity(selected_service):
    s=selected_service
    app.dependency_overrides[get_services]=lambda:s
    try:
        with TestClient(app) as client:
            result=client.get("/api/forecast",params={"room_id":"R001","horizon_hours":1})
            assert result.status_code==200,result.text
            points=result.json()["forecasts"]
            assert len(points)==2 and "historical template weather" in result.json()["message"]
            for point in points:
                from datetime import datetime
                ts=datetime.fromisoformat(point["forecast_timestamp"])
                key=_stable_prediction_id("R001",ts)
                row=s._explanations[key][0]
                direct=inference.predict_batch([row])[0]
                assert point["predicted_energy_kwh"]==pytest.approx(direct["predicted_energy_kwh"])
                assert point["uncertainty_lower_kwh"]==pytest.approx(direct["lower_prediction_bound_kwh"])
            explanation=client.get(f"/api/explanations/{key}")
            assert explanation.status_code==200 and explanation.json()["important_features"]
            campus=client.get("/api/forecast",params={"horizon_hours":1})
            assert campus.status_code==200,campus.text
            body=campus.json()
            assert len(body["forecasts"])==100 and len(body["campus_forecasts"])==2
            for total in body["campus_forecasts"]:
                same=[p for p in body["forecasts"] if p["forecast_timestamp"]==total["forecast_timestamp"]]
                assert total["predicted_energy_kwh"]==pytest.approx(sum(p["predicted_energy_kwh"] for p in same))
                assert total["uncertainty_upper_kwh"]-total["predicted_energy_kwh"]==pytest.approx(s.selected["uncertainty"]["aggregate_q"]["campus"])
            metrics=client.get("/api/model/metrics").json()
            assert metrics["model_name"].startswith("Person 3")
            assert metrics["anomaly_detection_metrics"]["f1_score"]==inference.get_model_metrics()["anomaly_detection"]["combined"]["f1"]
            anomalies=client.get("/api/anomalies",params={"room_id":"R001"})
            assert anomalies.status_code==200,anomalies.text
            d=s._data(); direct=inference.detect_anomalies(d[d.room_id=="R001"])
            assert len(anomalies.json()["anomalies"])==sum(r["detected"] for r in direct)
            assert anomalies.json()["anomalies"]
            a=anomalies.json()["anomalies"][0]
            assert a["estimated_avoidable_energy_kwh"] is None
            assert client.get("/api/explanations/"+a["incident_id"]).status_code==200
    finally:
        app.dependency_overrides.pop(get_services,None)

def test_artifacts_unchanged(selected_service):
    import json
    ref=json.loads((ROOT/"ml/reports/occupied_utilization_evaluation.json").read_text())
    for filename,digest in ref["model_hashes"].items():
        assert hashlib.sha256((ROOT/"ml/models"/filename).read_bytes()).hexdigest()==digest

def test_service_parity_without_event_loop(selected_service,monkeypatch):
    """Also usable in restricted runners that cannot create loopback sockets."""
    import asyncio
    from app.schemas.common import ForecastQuery,AnomaliesQuery
    async def inline(fn,*args,**kwargs):
        return fn(*args,**kwargs)
    monkeypatch.setattr(asyncio,"to_thread",inline)
    def run(coro):
        try: coro.send(None)
        except StopIteration as done: return done.value
        raise AssertionError("Unexpected suspension in synchronous service test")
    s=selected_service
    response=run(s.forecast(ForecastQuery(room_id="R001",horizon_hours=1)))
    assert len(response.forecasts)==2
    for point in response.forecasts:
        key=_stable_prediction_id("R001",point.forecast_timestamp)
        direct=inference.predict_batch([s._explanations[key][0]])[0]
        assert point.predicted_energy_kwh==pytest.approx(direct["predicted_energy_kwh"])
    explanation=run(s.explanation(key))
    assert explanation.important_features
    campus=run(s.forecast(ForecastQuery(horizon_hours=1)))
    assert len(campus.forecasts)==100 and len(campus.campus_forecasts)==2
    for total in campus.campus_forecasts:
        assert total.predicted_energy_kwh==pytest.approx(sum(p.predicted_energy_kwh for p in campus.forecasts if p.forecast_timestamp==total.forecast_timestamp))
        assert total.uncertainty_upper_kwh-total.predicted_energy_kwh==pytest.approx(s.selected["uncertainty"]["aggregate_q"]["campus"])
    metrics=run(s.model_metrics())
    assert metrics.anomaly_detection_metrics.f1_score==inference.get_model_metrics()["anomaly_detection"]["combined"]["f1"]
    anomalies=run(s.anomalies(AnomaliesQuery(room_id="R001")))
    direct=inference.detect_anomalies(s._data().loc[lambda d:d.room_id=="R001"])
    assert len(anomalies.anomalies)==sum(r["detected"] for r in direct)
    assert anomalies.anomalies
    assert run(s.explanation(anomalies.anomalies[0].incident_id)).important_features
