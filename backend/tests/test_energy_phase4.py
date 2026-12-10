from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_services
from app.core.errors import CampusPulseError
from app.main import app
from app.schemas.common import (
    AnomaliesResponse,
    AnomalyRecord,
    EnergyTrendPoint,
    ForecastPoint,
    ForecastResponse,
    RecommendationsQuery,
    RecommendationsResponse,
    SavingsQuery,
)
from app.services.dataset_aggregation import PeriodKey, build_dataset_snapshot
from app.services.dataset_repository import CAMPUS_TIMEZONE, CampusDatasetRecord
from app.services.energy_service import CampusEnergyPlanningService
from app.services.energy_simulation import baseline_energy_kwh, simulate_temperature
from app.services.mock_adapters import MockCampusPulseServices


def sample_records(room_id: str = "R001", room_type: str = "classroom"):
    start = datetime(2026, 12, 7, 0, 0, tzinfo=CAMPUS_TIMEZONE)
    result = []
    for index in range(48):
        active_class = 16 <= index < 22
        active = active_class
        extras = {
            "ac_power_watts": "1000", "fan_power_watts": "50", "light_power_watts": "10",
            "computer_power_watts": "100", "projector_power_watts": "150", "standby_power_watts": "20",
            "ac_units_on": "1" if active else "0", "fans_on": "2" if active else "0",
            "lights_on": "4" if active else "0", "computers_on": "2" if active and room_type == "laboratory" else "0",
            "projectors_on": "1" if active and room_type != "laboratory" else "0",
            "ac_runtime_minutes": "30" if active else "0", "fan_runtime_minutes": "30" if active else "0",
            "light_runtime_minutes": "30" if active else "0", "computer_runtime_minutes": "30" if active and room_type == "laboratory" else "0",
            "projector_runtime_minutes": "30" if active and room_type != "laboratory" else "0",
            "thermal_capacity_kwh_per_c": "5", "heat_transfer_kw_per_c": "0.2", "ac_cop": "3",
            "comfort_min_temperature_c": "23", "comfort_max_temperature_c": "27",
            "indoor_temperature_start_c": "25" if index == 0 else "25.0",
            "outdoor_temperature_c": "25" if index < 16 else "28",
            "class_scheduled": "1" if active_class else "0",
        }
        result.append(CampusDatasetRecord(
            timestamp=start + timedelta(minutes=30 * index),
            building_id="B01", room_id=room_id, room_type=room_type, capacity=40,
            observed_energy_kwh=0.5 if active else 0.01, normal_energy_kwh=0.45 if active else 0.01,
            source_dataset="phase4-test-period", source_schema_version="v1", configuration_version="cfg1",
            equipment_counts={"num_ac": 1, "num_fans": 2, "num_lights": 4, "num_computers": 2, "num_projectors": 1},
            expected_occupancy=20 if active_class else 0,
            avoidable_energy_kwh=0.05 if active_class else 0.0,
            extras=extras,
        ))
    return result


def create_service(records=None, tariff=None, emissions=None):
    records = records or sample_records()
    period = PeriodKey("phase4-test-period", "v1", "cfg1")
    selected_date = records[0].timestamp.date()
    snapshot = build_dataset_snapshot(records)

    async def day_provider(day_offset, target_date):
        selected = target_date or selected_date
        if selected != selected_date or day_offset != 0:
            from app.core.errors import RecordNotFound
            raise RecordNotFound("Dataset date")
        return period, selected, records

    async def snapshot_provider():
        return snapshot

    return CampusEnergyPlanningService(
        day_provider, snapshot_provider,
        tariff_per_kwh=tariff,
        emission_factor_kg_per_kwh=emissions,
        max_runtime_seconds=2.0,
    )


def test_equipment_energy_uses_watts_units_runtime_and_preserves_missing_values():
    row = sample_records()[16]
    # 1000W AC + 100W fans + 40W lights + 150W projector + 20W standby, each for 30 min.
    assert baseline_energy_kwh(row) == pytest.approx(0.655)
    incomplete = CampusDatasetRecord(
        timestamp=row.timestamp, building_id=row.building_id, room_id=row.room_id,
        observed_energy_kwh=0.5, normal_energy_kwh=0.4, source_dataset="s", source_schema_version="v",
        equipment_counts={"num_ac": 1}, extras={},
    )
    assert baseline_energy_kwh(incomplete) is None


def test_thermal_simulation_uses_dataset_thermal_values_and_timezone():
    records = sample_records()
    temperatures = simulate_temperature(records[:3], [0, 0, 1])
    assert temperatures is not None
    assert len(temperatures) == 3
    assert all(10 < value < 40 for value in temperatures)
    assert simulate_temperature(records[:1], [0], interval_minutes=30) is not None


def test_cp_sat_keeps_class_essential_equipment_and_reports_solver_status():
    async def run():
        result = await create_service().optimize(
            __import__("app.schemas.common", fromlist=["OptimizeRequest"]).OptimizeRequest(room_ids=["R001"])
        )
        assert result.optimization_status == "completed"
        assert result.baseline_energy_kwh is not None
        assert result.optimized_energy_kwh is not None
        assert result.optimized_energy_kwh <= result.baseline_energy_kwh
        assert "CP-SAT status OPTIMAL" in result.message or "CP-SAT status FEASIBLE" in result.message
        schedules = {item.equipment_id.split(":")[-1]: item for item in result.recommended_schedules}
        assert {"fan", "light", "projector"} <= schedules.keys()
        assert all(item.weekdays == [1] for item in result.recommended_schedules)
    asyncio.run(run())


def test_cp_sat_returns_infeasible_when_comfort_cannot_be_met():
    async def run():
        from app.schemas.common import OptimizeRequest
        result = await create_service().optimize(OptimizeRequest(
            room_ids=["R001"], constraints={"comfort_min_c": 45, "comfort_max_c": 46}
        ))
        assert result.optimization_status == "infeasible"
        assert result.optimized_energy_kwh is None
        assert "CP-SAT status INFEASIBLE" in result.message
    asyncio.run(run())


@pytest.mark.parametrize(
    ("room_type", "required_group"),
    [("classroom", "projector"), ("laboratory", "computer"), ("seminar_hall", "projector")],
)
def test_room_type_class_essentials_are_scheduled(room_type, required_group):
    async def run():
        from app.schemas.common import OptimizeRequest
        result = await create_service(sample_records(room_type=room_type)).optimize(
            OptimizeRequest(room_ids=["R001"])
        )
        assert result.optimization_status == "completed"
        assert any(item.equipment_id.endswith(required_group) for item in result.recommended_schedules)
    asyncio.run(run())


def test_simulation_changes_occupancy_schedule_and_preserves_unknown_factors():
    async def run():
        from app.schemas.common import SimulateRequest
        service = create_service()
        unchanged = await service.simulate(SimulateRequest(scenario_name="baseline"))
        reduced = await service.simulate(SimulateRequest(
            scenario_name="lower-occupancy",
            parameters={"occupancy_multiplier": 0, "operating_hours": 0, "ac_scheduling": "off_when_unoccupied"},
        ))
        assert unchanged.simulated_energy_kwh == pytest.approx(unchanged.comparison.baseline_energy_kwh)
        assert reduced.simulated_energy_kwh < unchanged.simulated_energy_kwh
        assert reduced.data_status == "simulated"
        assert reduced.input_assumptions["tariff_inr_per_kwh"] == "not configured"
        assert reduced.input_assumptions["emission_factor_kg_per_kwh"] == "not configured"
        alias = await service.simulate(SimulateRequest(
            scenario_name="hours-alias", parameters={"hours": 0},
        ))
        assert alias.input_assumptions["hours"] == 0
        with pytest.raises(CampusPulseError):
            await service.simulate(SimulateRequest(
                scenario_name="ambiguous-hours", parameters={"hours": 1, "operating_hours": 2},
            ))
    asyncio.run(run())


def test_savings_requires_configured_tariff_and_emissions_factor():
    async def run():
        from app.schemas.common import OptimizeRequest
        service = create_service(tariff=8.0, emissions=None)
        await service.optimize(OptimizeRequest(room_ids=["R001"]))
        result = await service.savings(SavingsQuery(period="scenario"))
        assert result.energy_saved_kwh is not None
        assert result.money_saved == pytest.approx(result.energy_saved_kwh * 8.0)
        assert result.co2_avoided_kg is None

        no_factors = await create_service().savings(SavingsQuery(period="latest_day"))
        assert no_factors.energy_saved_kwh is not None
        assert no_factors.money_saved is None
        assert no_factors.co2_avoided_kg is None
    asyncio.run(run())


class Phase4APIServices(MockCampusPulseServices):
    def __init__(self, planner):
        self.planner = planner

    async def optimize(self, request):
        return await self.planner.optimize(request)

    async def simulate(self, request):
        return await self.planner.simulate(request)

    async def savings(self, query):
        return await self.planner.savings(query)

    async def recommendations(self, query):
        async def anomalies(room_id):
            row = sample_records()[16]
            return AnomaliesResponse(anomalies=[AnomalyRecord(
                incident_id="incident-1", room_id=room_id or "R001", timestamp=row.timestamp,
                anomaly_type="simulated_test_label",
            )])

        async def forecast(room_id):
            row = sample_records()[16]
            return ForecastResponse(forecasts=[ForecastPoint(
                room_id=room_id, forecast_timestamp=row.timestamp, predicted_energy_kwh=0.42,
            )])
        return await self.planner.recommendations(query, anomaly_provider=anomalies, forecast_provider=forecast)


def test_phase4_endpoints_return_existing_response_schemas():
    services = Phase4APIServices(create_service(tariff=8.0, emissions=0.7))
    app.dependency_overrides[get_services] = lambda: services
    try:
        with TestClient(app) as client:
            optimized = client.post("/api/optimize", json={"room_ids": ["R001"]})
            simulated = client.post("/api/simulate", json={"scenario_name": "occupied-only", "parameters": {"equipment_scheduling": "occupied_only"}})
            savings = client.get("/api/savings", params={"period": "scenario"})
            recommendations = client.get("/api/recommendations", params={"room_id": "R001"})
        assert [optimized.status_code, simulated.status_code, savings.status_code, recommendations.status_code] == [200] * 4
        assert optimized.json()["optimization_status"] == "completed"
        assert optimized.json()["baseline_energy_kwh"] >= optimized.json()["optimized_energy_kwh"]
        assert simulated.json()["comparison"]["baseline_energy_kwh"] is not None
        assert savings.json()["money_saved"] is not None, savings.json()
        assert savings.json()["co2_avoided_kg"] is not None
        assert recommendations.json()["recommendations"][0]["estimated_impact"]["energy_saved_kwh"] is not None
    finally:
        app.dependency_overrides.pop(get_services, None)


def test_identical_optimize_request_uses_equivalent_cached_result(monkeypatch):
    from app.schemas.common import OptimizeRequest
    from app.services import energy_service
    from app.services.energy_optimizer import RoomOptimization

    calls = 0

    def fake_solver(*args, **kwargs):
        nonlocal calls
        calls += 1
        return RoomOptimization(
            "optimal", "CP-SAT found an optimal schedule.",
            baseline_energy_kwh=2.0, optimized_energy_kwh=1.0,
            schedules=[],
        )

    monkeypatch.setattr(energy_service, "optimize_room", fake_solver)

    async def run():
        service = create_service()
        request = OptimizeRequest(room_ids=["R001"])
        cold = await service.optimize(request)
        warm = await service.optimize(request)
        assert cold.model_dump() == warm.model_dump()
        assert cold.optimization_status == "completed"
        assert "CP-SAT status OPTIMAL" in warm.message
        assert calls == 1

    asyncio.run(run())


def test_feasible_schedule_is_not_reported_as_optimal(monkeypatch):
    from app.schemas.common import OptimizeRequest
    from app.services import energy_service
    from app.services.energy_optimizer import RoomOptimization

    monkeypatch.setattr(
        energy_service,
        "optimize_room",
        lambda *args, **kwargs: RoomOptimization(
            "feasible", "solver reached time limit", 2.0, 1.0, schedules=[]
        ),
    )

    async def run():
        result = await create_service().optimize(OptimizeRequest(room_ids=["R001"]))
        assert result.optimization_status == "completed"
        assert "CP-SAT status FEASIBLE" in result.message
        assert "optimality was not proven" in result.message

    asyncio.run(run())


def test_unknown_solver_status_remains_unavailable_and_explicit(monkeypatch):
    from app.schemas.common import OptimizeRequest
    from app.services import energy_service
    from app.services.energy_optimizer import RoomOptimization

    monkeypatch.setattr(
        energy_service,
        "optimize_room",
        lambda *args, **kwargs: RoomOptimization(
            "unknown", "CP-SAT status UNKNOWN; no schedule is reported.", 2.0, None, schedules=[]
        ),
    )

    async def run():
        result = await create_service().optimize(OptimizeRequest(room_ids=["R001"]))
        assert result.optimization_status == "unavailable"
        assert result.optimized_energy_kwh is None
        assert "CP-SAT status UNKNOWN" in result.message

    asyncio.run(run())


def test_dataset_snapshot_cache_matches_uncached_service_result():
    from app.services.dataset_adapter import DatasetCampusPulseServices

    class MemoryRepository:
        def __init__(self, records):
            self.records = records
            self.scans = 0

        def iter_records(self, **kwargs):
            self.scans += 1
            yield from self.records

    async def run():
        repository = MemoryRepository(sample_records()[:2])
        service = DatasetCampusPulseServices(repository)
        first = await service.overview()
        second = await service.overview()
        rooms = await service.rooms(__import__("app.schemas.common", fromlist=["RoomsQuery"]).RoomsQuery())
        assert first.model_dump() == second.model_dump()
        assert rooms.rooms
        assert repository.scans == 1

        configured = DatasetCampusPulseServices(MemoryRepository(sample_records()[:2]), tariff_per_kwh=2.0)
        configured_overview = await configured.overview()
        assert configured_overview.energy_cost == pytest.approx(
            configured_overview.total_energy_consumption_kwh * 2.0
        )

    asyncio.run(run())
