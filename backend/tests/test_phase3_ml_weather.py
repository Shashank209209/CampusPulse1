from __future__ import annotations

import csv
import gzip
import asyncio
from datetime import datetime, timedelta

import httpx
import pytest

from app.schemas.common import WeatherQuery
from app.services.dataset_repository import CampusDatasetRepository
from app.services.ml_models import (
    FEATURE_NAMES,
    FORBIDDEN_FORECAST_FEATURES,
    chronological_split,
    train_and_save,
)
from app.services.ml_adapter import CampusMLArtifacts, DatasetMLCampusPulseServices
from app.services.weather_service import (
    CAMPUS_TZ,
    OpenMeteoWeatherService,
    WeatherPoint,
    align_hourly_to_half_hour,
)
from app.api.dependencies import get_services
from app.main import app
from fastapi.testclient import TestClient


def test_forecast_feature_contract_excludes_target_and_future_leakage():
    assert not (set(FEATURE_NAMES) & FORBIDDEN_FORECAST_FEATURES)
    assert "normal_energy_kwh" not in FEATURE_NAMES
    assert "is_anomaly" not in FEATURE_NAMES
    assert "observed_energy_kwh" not in FEATURE_NAMES


def test_chronological_split_is_ordered_and_period_local():
    timestamps = list(range(100)) + list(range(200, 300))
    periods = ["historical-a"] * 100 + ["historical-b"] * 100
    split = chronological_split(timestamps, periods)
    assert len(split.train) == 140
    assert len(split.validation) == 30
    assert len(split.test) == 30
    for group_start in (0, 100):
        train = [index for index in split.train if group_start <= index < group_start + 100]
        valid = [index for index in split.validation if group_start <= index < group_start + 100]
        test = [index for index in split.test if group_start <= index < group_start + 100]
        assert max(train) < min(valid) < max(valid) < min(test)


def test_open_meteo_success_cache_and_timezone(tmp_path):
    async def run():
        calls = []

        def respond(request):
            calls.append(request)
            return httpx.Response(200, json={"current": {
                "time": "2026-12-10T10:00", "temperature_2m": 25.5, "relative_humidity_2m": 60,
            }})

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        service = OpenMeteoWeatherService(cache_dir=tmp_path, client=client)
        first = await service.weather(WeatherQuery())
        second = await service.weather(WeatherQuery())
        await client.aclose()
        assert first == second
        assert len(calls) == 1
        assert first.data_status == "available"
        assert first.timestamp.utcoffset() == timedelta(hours=5, minutes=30)
        assert "simulated" in first.message
    asyncio.run(run())


def test_open_meteo_failure_is_service_unavailable(tmp_path):
    async def run():
        async_client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(503))
        )
        service = OpenMeteoWeatherService(cache_dir=tmp_path, client=async_client)
        from app.core.errors import ServiceUnavailable
        with pytest.raises(ServiceUnavailable):
            await service.weather(WeatherQuery())
        await async_client.aclose()
    asyncio.run(run())


def test_open_meteo_selects_archive_for_history_and_forecast_for_future(tmp_path):
    async def run():
        from app.services.weather_service import ARCHIVE_URL, FORECAST_URL
        now = datetime.now(CAMPUS_TZ).replace(minute=0, second=0, microsecond=0)
        requested_urls = []

        def respond(request):
            requested_urls.append(str(request.url))
            start_date = request.url.params.get("start_date", now.date().isoformat())
            base = datetime.combine(datetime.fromisoformat(start_date).date(), datetime.min.time(), tzinfo=CAMPUS_TZ)
            horizon = 48 if "start_date" not in request.url.params else 2
            times = [(base + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M") for hour in range(horizon)]
            return httpx.Response(200, json={"hourly": {
                "time": times,
                "temperature_2m": [24 + hour * 0.1 for hour in range(horizon)],
                "relative_humidity_2m": [50 + hour * 0.1 for hour in range(horizon)],
            }})

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        service = OpenMeteoWeatherService(cache_dir=tmp_path, client=client)
        historical_start = datetime.combine(now.date() - timedelta(days=2), datetime.min.time(), tzinfo=CAMPUS_TZ)
        historic = await service.hourly(historical_start, historical_start + timedelta(hours=1))
        future_start = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=CAMPUS_TZ)
        future = await service.hourly(future_start, future_start + timedelta(hours=1))
        await client.aclose()
        assert historic and historic[0].source == "Open-Meteo archive"
        assert future and future[0].source == "Open-Meteo forecast"
        assert any(ARCHIVE_URL in url for url in requested_urls)
        assert any(FORECAST_URL in url for url in requested_urls)
    asyncio.run(run())


def test_hourly_weather_interpolates_without_extrapolating():
    start = datetime(2026, 12, 10, 10, tzinfo=CAMPUS_TZ)
    readings = [
        WeatherPoint(start, 20, 50),
        WeatherPoint(start + timedelta(hours=1), 22, 60),
    ]
    aligned = align_hourly_to_half_hour(readings, start, start + timedelta(hours=1, minutes=30))
    assert [point.timestamp.minute for point in aligned] == [0, 30, 0]
    assert [point.outdoor_temperature_c for point in aligned] == [20, 21, 22]
    assert all(point.timestamp.tzinfo is not None for point in aligned)


@pytest.fixture(scope="module")
def trained_tiny_models(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("ml-dataset")
    dataset = data_dir / "sample.csv.gz"
    fields = [
        "timestamp", "building_id", "room_id", "observed_energy_kwh",
        "normal_energy_kwh", "source_dataset", "source_schema_version",
        "room_type", "capacity", "installed_power_kw", "expected_occupancy",
        "num_ac", "num_fans", "num_lights", "num_computers", "num_projectors",
        "is_anomaly", "configuration_version", "area_sqft", "class_scheduled",
        "outdoor_temperature_c", "relative_humidity_percent",
    ]
    with gzip.open(dataset, "wt", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for room_index, room in enumerate(("R001", "R002")):
            for period_index, (source, base) in enumerate((("winter-period", "2025-01-01"), ("fall-period", "2026-09-03"))):
                start = datetime.fromisoformat(base).replace(tzinfo=CAMPUS_TZ)
                for slot in range(80):
                    timestamp = start + timedelta(minutes=30 * slot)
                    normal = 0.7 + room_index * 0.1 + (slot % 48) * 0.002
                    writer.writerow({
                        "timestamp": timestamp.isoformat(), "building_id": "B01",
                        "room_id": room, "observed_energy_kwh": f"{normal * (1.5 if slot % 13 == 0 else 1):.4f}",
                        "normal_energy_kwh": f"{normal:.4f}", "source_dataset": source,
                        "source_schema_version": "1", "room_type": "classroom", "capacity": 30,
                        "installed_power_kw": 3.5, "expected_occupancy": slot % 30,
                        "num_ac": 1, "num_fans": 2, "num_lights": 8, "num_computers": 1,
                        "num_projectors": 1, "is_anomaly": int(slot % 13 == 0),
                        "configuration_version": "config-1", "area_sqft": 500,
                        "class_scheduled": int(8 <= timestamp.hour <= 17),
                        "outdoor_temperature_c": 27, "relative_humidity_percent": 55,
                    })
    model_dir = data_dir / "models"
    metadata = train_and_save(
        CampusDatasetRepository(dataset), model_dir,
        num_boost_round=10, n_estimators=20, n_jobs=1,
    )
    return dataset, model_dir, metadata


def test_training_artifacts_metrics_and_historical_periods(trained_tiny_models):
    _, model_dir, metadata = trained_tiny_models
    assert metadata["total_rows"] == 320
    assert metadata["training_rows"] + metadata["validation_rows"] + metadata["test_rows"] == 320
    assert len(metadata["periods"]) == 2
    assert set(metadata["forecast_metrics"]) == {"mae", "rmse", "wape", "r2"}
    assert set(metadata["anomaly_metrics"]) >= {"precision", "recall", "f1_score"}
    artifacts = CampusMLArtifacts(model_dir)
    assert artifacts.available
    metrics = artifacts.metrics_response()
    assert metrics.data_status == "simulated"
    assert metrics.mae is not None and metrics.rmse is not None


def test_fallback_when_model_artifacts_unavailable(trained_tiny_models, tmp_path):
    async def run():
        artifacts = CampusMLArtifacts(tmp_path / "missing")
        assert not artifacts.available
        dataset, _, _ = trained_tiny_models

        class NoWeather:
            async def weather(self, query):
                from app.core.errors import ServiceUnavailable
                raise ServiceUnavailable("weather")

            async def aligned_half_hour(self, start, end):
                from app.core.errors import ServiceUnavailable
                raise ServiceUnavailable("weather")

        service = DatasetMLCampusPulseServices(CampusDatasetRepository(dataset), NoWeather(), tmp_path / "missing")
        from app.schemas.common import ForecastQuery
        forecast = await service.forecast(ForecastQuery(room_id="R001", horizon_hours=1))
        assert forecast.data_status == "simulated"
        assert forecast.forecasts == []
    asyncio.run(run())


def test_five_ml_weather_endpoints_use_injected_services(trained_tiny_models):
    dataset, model_dir, _ = trained_tiny_models

    class TestWeather:
        def __init__(self):
            self.aligned_calls = 0

        async def weather(self, query):
            from app.schemas.common import WeatherResponse
            return WeatherResponse(
                data_status="available", message="Open-Meteo fixture; energy remains simulated.",
                location="Bengaluru, IN", timestamp=datetime.now(CAMPUS_TZ),
                outdoor_temperature_c=27.0, humidity_percent=55.0,
            )

        async def aligned_half_hour(self, start, end):
            self.aligned_calls += 1
            values = []
            stamp = start.replace(minute=(0 if start.minute < 30 else 30), second=0, microsecond=0)
            while stamp <= end:
                values.append(WeatherPoint(stamp, 27.0, 55.0))
                stamp += timedelta(minutes=30)
            return values

    weather_service = TestWeather()
    services = DatasetMLCampusPulseServices(CampusDatasetRepository(dataset), weather_service, model_dir)
    app.dependency_overrides[get_services] = lambda: services
    try:
        with TestClient(app) as client:
            weather = client.get("/api/weather")
            forecast = client.get("/api/forecast", params={"room_id": "R001", "horizon_hours": 1})
            cached_forecast = client.get("/api/forecast", params={"room_id": "R001", "horizon_hours": 1})
            anomalies = client.get("/api/anomalies", params={"room_id": "R001"})
            cached_anomalies = client.get("/api/anomalies", params={"room_id": "R001"})
            metrics = client.get("/api/model/metrics")
            assert weather.status_code == forecast.status_code == cached_forecast.status_code == anomalies.status_code == cached_anomalies.status_code == metrics.status_code == 200
            assert weather.json()["data_status"] == "available"
            assert "simulated" in forecast.json()["message"]
            assert len(forecast.json()["forecasts"]) == 2
            assert cached_forecast.json() == forecast.json()
            assert weather_service.aligned_calls == 1
            assert all(point["predicted_energy_kwh"] >= 0 for point in forecast.json()["forecasts"])
            assert anomalies.json()["data_status"] == "simulated"
            assert cached_anomalies.json() == anomalies.json()
            assert anomalies.json()["anomalies"]
            assert all(
                any("ground-truth" in entry["description"] for entry in record["evidence"])
                for record in anomalies.json()["anomalies"]
            )
            assert metrics.json()["mae"] is not None
            explanation_id = anomalies.json()["anomalies"][0]["incident_id"]
            explanation = client.get(f"/api/explanations/{explanation_id}")
            assert explanation.status_code == 200
            assert explanation.json()["explanation_id"] == explanation_id
            assert explanation.json()["related_incident_id"] == explanation_id
            assert explanation.json()["important_features"]
    finally:
        app.dependency_overrides.pop(get_services, None)


def test_default_dependency_provider_loads_dataset_and_model_artifacts():
    from app.services.ml_adapter import DatasetMLCampusPulseServices

    services = get_services()
    assert isinstance(services, DatasetMLCampusPulseServices)
    assert services.models.available
    with TestClient(app) as client:
        response = client.get("/api/model/metrics")
    assert response.status_code == 200
    assert response.json()["mae"] is not None
