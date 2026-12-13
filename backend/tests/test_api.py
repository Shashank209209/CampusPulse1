import logging

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_services
from app.core.errors import RecordNotFound, ServiceUnavailable
from app.core.config import Settings
from app.main import app
from app.schemas.common import (
    AnomaliesResponse,
    CampusOverviewResponse,
    ExplanationResponse,
    ForecastResponse,
    ModelMetricsResponse,
    OptimizationResponse,
    RecommendationsResponse,
    RoomsResponse,
    SavingsResponse,
    SimulationResponse,
    WeatherResponse,
)

EXPECTED_GETS = [
    "/api/campus/overview",
    "/api/rooms",
    "/api/weather",
    "/api/forecast",
    "/api/anomalies",
    "/api/explanations/{id}",
    "/api/savings",
    "/api/recommendations",
    "/api/model/metrics",
]


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize("path", EXPECTED_GETS)
def test_get_routes_return_labeled_placeholder(client, path):
    resolved_path = path.replace("{id}", "demo-id")
    response = client.get(resolved_path)
    assert response.status_code == 200
    assert response.json()["data_status"] == "simulated"


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/optimize", {"room_ids": ["R-101"], "objective": "energy_savings", "constraints": {}}),
        ("/api/simulate", {"scenario_name": "reduced-hours", "parameters": {"hours": 4}}),
    ],
)
def test_post_routes_accept_validated_payloads(client, path, payload):
    response = client.post(path, json=payload)
    assert response.status_code == 200
    assert response.json()["data_status"] == "simulated"


def test_simulate_rejects_missing_scenario_name(client):
    response = client.post("/api/simulate", json={"parameters": {}})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_swagger_is_enabled(client):
    assert client.get("/docs").status_code == 200


class CustomOverviewService:
    async def overview(self) -> CampusOverviewResponse:
        return CampusOverviewResponse(
            data_status="available",
            message="Returned by the custom integration test provider.",
            total_buildings=3,
            total_rooms=42,
            total_energy_consumption_kwh=1250.5,
            energy_cost=None,
            energy_trends=[],
        )


def test_custom_service_provider_replaces_mock_through_dependency_injection():
    app.dependency_overrides[get_services] = lambda: CustomOverviewService()
    try:
        with TestClient(app) as custom_client:
            response = custom_client.get("/api/campus/overview")
    finally:
        app.dependency_overrides.pop(get_services, None)

    assert response.status_code == 200
    assert response.json() == {
        "data_status": "available",
        "message": "Returned by the custom integration test provider.",
        "total_buildings": 3,
        "total_rooms": 42,
        "total_energy_consumption_kwh": 1250.5,
        "energy_cost": None,
        "energy_trends": [],
    }


def test_unknown_explanation_id_returns_not_found(client):
    response = client.get("/api/explanations/not-in-mock-data")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Explanation was not found."}}


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
)
def test_cors_allows_configured_local_frontend(client, origin):
    response = client.options(
        "/api/campus/overview",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "GET" in response.headers["access-control-allow-methods"]
    get_response = client.get("/health", headers={"Origin": origin})
    assert get_response.status_code == 200
    assert "X-Request-ID" in get_response.headers.get("access-control-expose-headers", "")


def test_openapi_documents_all_frontend_paths_and_response_schemas(client):
    expected = {
        "/api/campus/overview": ("get", "CampusOverviewResponse"),
        "/api/rooms": ("get", "RoomsResponse"),
        "/api/weather": ("get", "WeatherResponse"),
        "/api/forecast": ("get", "ForecastResponse"),
        "/api/anomalies": ("get", "AnomaliesResponse"),
        "/api/explanations/{id}": ("get", "ExplanationResponse"),
        "/api/optimize": ("post", "OptimizationResponse"),
        "/api/simulate": ("post", "SimulationResponse"),
        "/api/savings": ("get", "SavingsResponse"),
        "/api/recommendations": ("get", "RecommendationsResponse"),
        "/api/model/metrics": ("get", "ModelMetricsResponse"),
    }
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for path, (method, schema) in expected.items():
        operation = paths[path][method]
        assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"] == (
            f"#/components/schemas/{schema}"
        )


def test_cors_origins_accept_json_list_environment_value(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000","http://127.0.0.1:3000"]')
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_application_environment_is_configurable_and_validated(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    assert Settings(_env_file=None).app_env == "production"
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ValueError):
        Settings(_env_file=None)


def test_request_id_is_returned_logged_and_lifecycle_is_clean(caplog):
    request_id = "frontend-request.42"
    with caplog.at_level(logging.INFO):
        with TestClient(app) as local_client:
            response = local_client.get("/health", headers={"X-Request-ID": request_id})

    assert response.status_code == 200
    assert response.headers["x-request-id"] == request_id
    assert f"request_complete request_id={request_id}" in caplog.text
    assert "application_start environment=development" in caplog.text
    assert "application_stop environment=development" in caplog.text


@pytest.mark.parametrize(
    ("method", "path", "payload", "schema", "fields"),
    [
        ("GET", "/api/campus/overview", None, CampusOverviewResponse, {"total_buildings", "total_rooms", "total_energy_consumption_kwh", "energy_cost", "energy_trends"}),
        ("GET", "/api/rooms", None, RoomsResponse, {"rooms"}),
        ("GET", "/api/weather", None, WeatherResponse, {"location", "timestamp", "outdoor_temperature_c", "humidity_percent"}),
        ("GET", "/api/forecast", None, ForecastResponse, {"room_id", "forecasts"}),
        ("GET", "/api/anomalies", None, AnomaliesResponse, {"anomalies"}),
        ("GET", "/api/explanations/demo-id", None, ExplanationResponse, {"explanation_id", "related_incident_id", "related_prediction_id", "important_features", "explanation_text"}),
        ("POST", "/api/optimize", {"room_ids": ["R-101"]}, OptimizationResponse, {"recommended_schedules", "baseline_energy_kwh", "optimized_energy_kwh", "optimization_status"}),
        ("POST", "/api/simulate", {"scenario_name": "reduced-hours"}, SimulationResponse, {"scenario_id", "input_assumptions", "simulated_energy_kwh", "comparison"}),
        ("GET", "/api/savings", None, SavingsResponse, {"energy_saved_kwh", "money_saved", "co2_avoided_kg", "savings_percentage"}),
        ("GET", "/api/recommendations", None, RecommendationsResponse, {"recommendations"}),
        ("GET", "/api/model/metrics", None, ModelMetricsResponse, {"model_name", "mae", "rmse", "wape", "r2", "anomaly_detection_metrics"}),
    ],
)
def test_endpoints_return_their_typed_response_contract(client, method, path, payload, schema, fields):
    response = client.request(method, path, json=payload)
    assert response.status_code == 200
    body = response.json()
    assert fields <= body.keys()
    assert schema.model_fields.keys() <= body.keys()
    parsed = schema.model_validate(body)
    assert isinstance(parsed, schema)
    assert isinstance(body["message"], str)
    assert isinstance(body["data_status"], str)
    assert body["data_status"] == "simulated"
    assert response.headers.get("x-request-id")


def test_multiple_endpoints_work_in_one_client_session(client):
    overview = client.get("/api/campus/overview")
    weather = client.get("/api/weather", params={"location": "Campus"})
    simulation = client.post(
        "/api/simulate",
        json={"scenario_name": "reduced-hours", "parameters": {"hours": 4}},
    )

    assert [overview.status_code, weather.status_code, simulation.status_code] == [200, 200, 200]
    assert all(response.json()["data_status"] == "simulated" for response in (overview, weather, simulation))
    assert weather.json()["location"] == "Campus"
    assert simulation.json()["input_assumptions"] == {"hours": 4.0}
    assert all(response.headers.get("x-request-id") for response in (overview, weather, simulation))


@pytest.mark.parametrize(
    "payload",
    [
        {"objective": "unknown"},
        {"room_ids": ["bad room"]},
        {"constraints": {"tariff_per_kwh": -1}},
        {"constraints": {"energy_limit": "high"}},
        {"constraints": {"energy_limit": True}},
    ],
)
def test_optimize_rejects_invalid_contract_values(client, payload):
    response = client.post("/api/optimize", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    "payload",
    [
        {"scenario_name": "   "},
        {"scenario_name": "energy plan", "parameters": {"tariff_per_kwh": -0.1}},
        {"scenario_name": "energy plan", "parameters": {"energy_kwh": -2}},
        {"scenario_name": "energy plan", "parameters": {"nested": [1, 2]}},
    ],
)
def test_simulate_rejects_invalid_contract_values(client, payload):
    response = client.post("/api/simulate", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/optimize", '{"constraints":{"energy_limit":Infinity}}'),
        ("/api/simulate", '{"scenario_name":"test","parameters":{"temperature_c":NaN}}'),
    ],
)
def test_non_finite_numeric_values_are_rejected(path, body, client):
    response = client.post(path, content=body, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize("horizon", [0, 721, -1])
def test_forecast_rejects_horizon_outside_documented_bounds(client, horizon):
    response = client.get("/api/forecast", params={"horizon_hours": horizon})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize("horizon", [1, 720])
def test_forecast_accepts_horizon_boundaries(client, horizon):
    response = client.get("/api/forecast", params={"horizon_hours": horizon})
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/rooms", {"room_id": "bad room"}),
        ("/api/anomalies", {"room_id": ""}),
        ("/api/weather", {"location": "   "}),
        ("/api/savings", {"period": " "}),
    ],
)
def test_invalid_query_parameters_use_consistent_error_shape(client, path, params):
    response = client.get(path, params=params)
    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    assert response.json()["error"]["code"] == "validation_error"


class MissingExplanationService:
    async def explanation(self, explanation_id: str):
        raise RecordNotFound("Explanation")


class UnavailableForecastService:
    async def forecast(self, query):
        raise ServiceUnavailable("Forecast service")


class BrokenForecastService:
    async def forecast(self, query):
        raise RuntimeError("INTERNAL_SECRET=do-not-return")


@pytest.mark.parametrize(
    ("path", "service", "status", "code"),
    [
        ("/api/explanations/missing-id", MissingExplanationService(), 404, "not_found"),
        ("/api/forecast", UnavailableForecastService(), 503, "service_unavailable"),
    ],
)
def test_missing_records_and_unavailable_services_have_consistent_errors(client, path, service, status, code):
    app.dependency_overrides[get_services] = lambda: service
    try:
        response = client.get(path)
    finally:
        app.dependency_overrides.pop(get_services, None)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "details" not in response.json()["error"]


def test_unexpected_service_failure_is_logged_but_response_is_sanitized(caplog):
    request_id = "forecast-error-123"
    app.dependency_overrides[get_services] = lambda: BrokenForecastService()
    try:
        with caplog.at_level(logging.ERROR):
            with TestClient(app, raise_server_exceptions=False) as local_client:
                response = local_client.get("/api/forecast", headers={"X-Request-ID": request_id})
    finally:
        app.dependency_overrides.pop(get_services, None)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert response.headers["x-request-id"] == request_id
    assert "INTERNAL_SECRET" not in response.text
    assert "do-not-return" not in response.text
    assert "Traceback" not in response.text
    assert request_id in caplog.text
    assert "INTERNAL_SECRET=do-not-return" in caplog.text
