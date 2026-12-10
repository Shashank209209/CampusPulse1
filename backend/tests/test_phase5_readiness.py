from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import dependencies
from app.api.dependencies import get_services
from app.core.errors import ServiceUnavailable
from app.main import app
from app.services.mock_adapters import MockCampusPulseServices


def test_mock_provider_requires_explicit_offline_mode(monkeypatch, tmp_path):
    settings = dependencies.get_settings()
    monkeypatch.setattr(dependencies, "_backend_dir", lambda: tmp_path)
    dependencies.get_services.cache_clear()
    try:
        monkeypatch.setattr(settings, "use_mock_services", False)
        with pytest.raises(ServiceUnavailable):
            dependencies.get_services()

        dependencies.get_services.cache_clear()
        monkeypatch.setattr(settings, "use_mock_services", True)
        assert isinstance(dependencies.get_services(), MockCampusPulseServices)
    finally:
        dependencies.get_services.cache_clear()


def test_missing_dataset_returns_service_unavailable_in_real_mode(monkeypatch, tmp_path):
    settings = dependencies.get_settings()
    monkeypatch.setattr(settings, "use_mock_services", False)
    monkeypatch.setattr(dependencies, "_backend_dir", lambda: tmp_path)
    dependencies.get_services.cache_clear()
    app.dependency_overrides.pop(get_services, None)
    try:
        with TestClient(app) as client:
            response = client.get("/api/campus/overview")
        assert response.status_code == 503
        assert response.json() == {
            "error": {"code": "service_unavailable", "message": "Campus dataset is temporarily unavailable."}
        }
        assert "Traceback" not in response.text
    finally:
        dependencies.get_services.cache_clear()
