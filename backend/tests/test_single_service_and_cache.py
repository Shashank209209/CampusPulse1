from __future__ import annotations

import gzip

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import _mount_static_frontends, http_error_handler
from app.services import dataset_adapter
from app.services.dataset_repository import CampusDatasetRepository


def test_mount_static_frontends_serves_spas_and_preserves_api_404(tmp_path):
    main_dir = tmp_path / "main"
    vtu_dir = tmp_path / "vtu"
    main_dir.mkdir()
    vtu_dir.mkdir()
    (main_dir / "index.html").write_text("<html>MAIN_SPA</html>", encoding="utf-8")
    (vtu_dir / "index.html").write_text("<html>VTU_SPA</html>", encoding="utf-8")

    test_app = FastAPI()
    test_app.add_exception_handler(404, http_error_handler)

    @test_app.get("/health")
    async def health():
        return {"status": "ok"}

    _mount_static_frontends(
        test_app,
        Settings(static_main_dir=str(main_dir), static_vtu_dir=str(vtu_dir)),
    )

    with TestClient(test_app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert "MAIN_SPA" in client.get("/").text
        assert "MAIN_SPA" in client.get("/rooms").text
        vtu_redirect = client.get("/vtu", follow_redirects=False)
        assert vtu_redirect.status_code == 307
        assert "VTU_SPA" in client.get("/vtu/").text
        missing_api = client.get("/api/nonexistent")
        assert missing_api.status_code == 404
        assert missing_api.json()["error"]["code"] == "not_found"


def test_dataset_snapshot_disk_cache_roundtrip(tmp_path, monkeypatch):
    csv_path = tmp_path / "sample.csv.gz"
    with gzip.open(csv_path, "wt", encoding="utf-8") as gz:
        gz.write(
            "timestamp,building_id,room_id,observed_energy_kwh,normal_energy_kwh,source_dataset,source_schema_version\n"
            "2026-10-01T09:00:00+05:30,B01,R001,1.5,1.2,provided_campus_dataset_2026,v1\n"
        )
    monkeypatch.setattr(dataset_adapter, "_SNAPSHOT_CACHE_MIN_BYTES", 10)
    monkeypatch.delenv("CAMPUSPULSE_DISABLE_SNAPSHOT_CACHE", raising=False)

    svc1 = dataset_adapter.DatasetCampusPulseServices(CampusDatasetRepository(csv_path))
    snap1 = svc1._load_snapshot()
    cache_file = tmp_path / ".sample.csv.gz.snapshot_v1.pkl"
    assert cache_file.is_file()
    assert "R001" in snap1.room_profiles

    svc2 = dataset_adapter.DatasetCampusPulseServices(CampusDatasetRepository(csv_path))
    snap2 = svc2._load_snapshot()
    assert "R001" in snap2.room_profiles
