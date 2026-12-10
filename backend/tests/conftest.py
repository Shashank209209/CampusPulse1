import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_services
from app.main import app
from app.services.mock_adapters import MockCampusPulseServices


@pytest.fixture
def client():
    app.dependency_overrides[get_services] = lambda: MockCampusPulseServices()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_services, None)
