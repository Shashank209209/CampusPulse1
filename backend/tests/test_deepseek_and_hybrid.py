from __future__ import annotations

import asyncio
import math
from datetime import datetime, timedelta

import httpx
from fastapi.testclient import TestClient

from app.api.dependencies import get_services
from app.core.config import Settings
from app.main import app
from app.schemas.common import AnomaliesResponse, AnomalyRecord, ForecastPoint, ForecastResponse, RecommendationsQuery
from app.services.dataset_aggregation import PeriodKey, build_dataset_snapshot
from app.services.dataset_repository import CAMPUS_TIMEZONE, CampusDatasetRecord
from app.services.energy_service import CampusEnergyPlanningService
from app.services.ml_models import anomaly_values_for_record, feature_values_for_record
from app.services.recommendation_llm import DeepSeekRecommendationAdvisor
from tests.test_energy_phase4 import sample_records


def test_deepseek_settings_normalize_blank_key(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "   ")
    settings = Settings(_env_file=None)
    assert settings.deepseek_api_key is None


def test_anomaly_features_match_when_reused_for_prediction_and_scoring():
    record = sample_records()[16]
    features = feature_values_for_record(record)

    computed = anomaly_values_for_record(record, 0.42)
    reused = anomaly_values_for_record(record, 0.42, features)
    assert len(computed) == len(reused)
    assert all(
        left == right or (math.isnan(left) and math.isnan(right))
        for left, right in zip(computed, reused)
    )


def test_deepseek_advisor_caches_and_falls_back_on_error():
    async def run():
        calls = 0

        def success_handler(request):
            nonlocal calls
            calls += 1
            assert str(request.url) == "https://api.deepseek.com/chat/completions"
            assert request.headers["authorization"] == "Bearer test-secret"
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"recommendation_text":"Review R001 AC shutoff outside 08:00-11:00 to save up to 1.2 kWh (simulated).","reason":"CP-SAT schedule and LightGBM forecast both agree load is avoidable during unoccupied slots."}'
                            }
                        }
                    ]
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(success_handler))
        advisor = DeepSeekRecommendationAdvisor(api_key="test-secret", client=client)
        facts = {"room_id": "R001", "energy_saved_kwh": 1.2}
        first = await advisor.advise(facts)
        second = await advisor.advise(facts)
        await client.aclose()
        assert first == second
        assert calls == 1
        assert first is not None and "R001" in first[0]

        failing_client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(503))
        )
        failing_advisor = DeepSeekRecommendationAdvisor(api_key="test-secret", client=failing_client)
        assert await failing_advisor.advise(facts) is None
        await failing_client.aclose()

        disabled = DeepSeekRecommendationAdvisor(api_key=None)
        assert await disabled.advise(facts) is None

    asyncio.run(run())


def test_energy_service_uses_deepseek_advisor_and_falls_back():
    records = sample_records()
    period = PeriodKey("phase4-test-period", "v1", "cfg1")
    selected_date = records[0].timestamp.date()
    snapshot = build_dataset_snapshot(records)

    async def day_provider(day_offset, target_date):
        return period, selected_date, records

    async def snapshot_provider():
        return snapshot

    async def anomalies(room_id):
        row = records[16]
        return AnomaliesResponse(
            anomalies=[
                AnomalyRecord(
                    incident_id="inc-1",
                    room_id=room_id or "R001",
                    timestamp=row.timestamp,
                    anomaly_type="empty_room_equipment_waste",
                )
            ]
        )

    async def forecast(room_id):
        row = records[16]
        return ForecastResponse(
            forecasts=[
                ForecastPoint(
                    room_id=room_id,
                    forecast_timestamp=row.timestamp,
                    predicted_energy_kwh=0.42,
                )
            ]
        )

    async def run():
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": '{"recommendation_text":"Turn off idle AC after morning class in R001 (simulated estimate).","reason":"Computed CP-SAT savings confirm comfort bands remain satisfied."}'
                                }
                            }
                        ]
                    },
                )
            )
        )
        advisor = DeepSeekRecommendationAdvisor(api_key="test-key", client=client)
        service = CampusEnergyPlanningService(
            day_provider,
            snapshot_provider,
            tariff_per_kwh=8.0,
            emission_factor_kg_per_kwh=0.72,
            advisor=advisor,
        )
        res = await service.recommendations(
            RecommendationsQuery(room_id="R001"),
            anomaly_provider=anomalies,
            forecast_provider=forecast,
        )
        await client.aclose()
        assert "DeepSeek" in res.message
        assert "Turn off idle AC" in res.recommendations[0].recommendation_text

    asyncio.run(run())


def test_live_artifacts_emit_uncertainty_baselines_and_hybrid_metrics():
    get_services.cache_clear()
    with TestClient(app) as client:
        metrics = client.get("/api/model/metrics").json()
        forecast = client.get("/api/forecast", params={"room_id": "R001", "horizon_hours": 4}).json()
        anomalies = client.get("/api/anomalies", params={"room_id": "R001"}).json()

    assert metrics["anomaly_detection_metrics"]["f1_score"] >= 0.80
    assert metrics["anomaly_detection_metrics"]["false_positive_rate"] <= 0.02
    assert metrics["baseline_metrics"]["previous_week"]["mae"] is not None
    assert metrics["prediction_interval_level"] == 0.9
    assert metrics["prediction_interval_halfwidth_kwh"] > 0

    assert len(forecast["forecasts"]) == 8
    first_pt = forecast["forecasts"][0]
    assert first_pt["uncertainty_lower_kwh"] is not None
    assert first_pt["uncertainty_upper_kwh"] >= first_pt["predicted_energy_kwh"]
    assert first_pt["uncertainty_level"] == 0.9

    if anomalies["anomalies"]:
        assert anomalies["anomalies"][0]["estimated_avoidable_energy_kwh"] is not None
