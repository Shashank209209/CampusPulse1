import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_services
from app.main import app
from app.services.dataset_adapter import DatasetCampusPulseServices
from app.services.dataset_repository import CampusDatasetRepository


@pytest.fixture(scope="module")
def dataset_api_client():
    services = DatasetCampusPulseServices(
        CampusDatasetRepository("data/campus_dataset_merged.csv.gz")
    )
    assert isinstance(services, DatasetCampusPulseServices)
    app.dependency_overrides[get_services] = lambda: services
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_services, None)


def test_dataset_backed_overview_and_rooms_match_validated_population(dataset_api_client):
    overview = dataset_api_client.get("/api/campus/overview")
    rooms = dataset_api_client.get("/api/rooms")

    assert overview.status_code == rooms.status_code == 200
    overview_body = overview.json()
    room_body = rooms.json()
    assert overview_body["data_status"] == room_body["data_status"] == "simulated"
    assert overview_body["total_buildings"] == 3
    assert overview_body["total_rooms"] == 50
    assert overview_body["total_energy_consumption_kwh"] == pytest.approx(67_851.56869826063)
    assert overview_body["energy_cost"] is None
    assert "two separate source periods" in overview_body["message"]
    assert len(overview_body["energy_trends"]) == 90
    assert len(room_body["rooms"]) == 50
    assert sum(room["energy_consumption_kwh"] for room in room_body["rooms"]) == pytest.approx(
        overview_body["total_energy_consumption_kwh"]
    )
    snapshot = get_services()._load_snapshot()
    assert sum(period.record_count for period in snapshot.periods.values()) == 432_000
    assert sorted(period.record_count for period in snapshot.periods.values()) == [216_000, 216_000]
    assert len(snapshot.periods) == 2
    assert len(snapshot.room_profiles) == 50
    assert len(snapshot.building_ids) == 3
    assert sum(snapshot.anomaly_counts.values()) == 18_416
    assert len(snapshot.time_series()) == 2


def test_dataset_backed_room_and_anomaly_filters(dataset_api_client):
    room = dataset_api_client.get("/api/rooms", params={"room_id": "R001", "building": "B01"})
    anomalies = dataset_api_client.get("/api/anomalies")
    room_anomalies = dataset_api_client.get("/api/anomalies", params={"room_id": "R001"})

    assert room.status_code == 200
    assert len(room.json()["rooms"]) == 1
    assert room.json()["rooms"][0]["room_id"] == "R001"
    assert anomalies.status_code == 200
    assert len(anomalies.json()["anomalies"]) == 18_416
    assert room_anomalies.status_code == 200
    assert all(item["room_id"] == "R001" for item in room_anomalies.json()["anomalies"])
    assert anomalies.json()["data_status"] == "simulated"
