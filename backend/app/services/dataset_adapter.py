"""Dataset-backed campus read methods; all remaining services stay simulated."""

import asyncio
import threading
from pathlib import Path

from app.schemas.common import (
    AnomaliesQuery,
    AnomaliesResponse,
    CampusOverviewResponse,
    EnergyTrendPoint,
    EquipmentInfo,
    RoomsQuery,
    RoomsResponse,
    RoomRecord,
)
from app.services.dataset_aggregation import DatasetSnapshot, build_dataset_snapshot
from app.services.dataset_repository import CampusDatasetRepository, DatasetFilters
from app.services.mock_adapters import MockCampusPulseServices


_EQUIPMENT_TYPES = {
    "num_ac": "air_conditioner",
    "num_fans": "fan",
    "num_lights": "light_fixture",
    "num_computers": "computer",
    "num_projectors": "projector",
}


class DatasetCampusPulseServices(MockCampusPulseServices):
    """Use simulated dataset data for campus, rooms, and anomaly reads only."""

    def __init__(self, repository: CampusDatasetRepository, *, tariff_per_kwh: float | None = None):
        self.repository = repository
        self.tariff_per_kwh = tariff_per_kwh
        self._snapshot: DatasetSnapshot | None = None
        self._snapshot_lock = threading.Lock()

    def _load_snapshot(self) -> DatasetSnapshot:
        with self._snapshot_lock:
            if self._snapshot is None:
                self._snapshot = build_dataset_snapshot(self.repository.iter_records())
            return self._snapshot

    async def _get_snapshot(self) -> DatasetSnapshot:
        if self._snapshot is None:
            return await asyncio.to_thread(self._load_snapshot)
        return self._snapshot

    async def overview(self) -> CampusOverviewResponse:
        snapshot = await self._get_snapshot()
        latest_period = snapshot.latest_period()
        trends = []
        if latest_period is not None:
            trends = [
                EnergyTrendPoint(timestamp=point.timestamp, energy_kwh=point.observed_energy_kwh)
                for point in snapshot.time_series()[latest_period]
            ]
        total_energy = snapshot.periods[latest_period].observed_energy_kwh if latest_period is not None else None
        return CampusOverviewResponse(
            data_status="simulated",
            message=(
                "Simulated estimates from two separate source periods; total consumption and trend show only "
                "the latest period, with no interpolation across the historical gap."
            ),
            total_buildings=len(snapshot.building_ids),
            total_rooms=len(snapshot.room_profiles),
            total_energy_consumption_kwh=total_energy,
            energy_cost=round(total_energy * self.tariff_per_kwh, 2) if total_energy is not None and self.tariff_per_kwh is not None else None,
            energy_trends=trends,
        )

    async def rooms(self, query: RoomsQuery) -> RoomsResponse:
        snapshot = await self._get_snapshot()
        latest_period = snapshot.latest_period()
        profiles = []
        for profile in snapshot.room_profiles.values():
            if query.room_id is not None and profile.room_id != query.room_id:
                continue
            if query.building is not None and profile.building_id != query.building:
                continue
            equipment = [
                EquipmentInfo(
                    equipment_type=equipment_type,
                    attributes={"installed_count": profile.equipment_counts[column]},
                )
                for column, equipment_type in _EQUIPMENT_TYPES.items()
                if profile.equipment_counts.get(column) is not None
            ]
            period_energy = snapshot.room_energy.get((latest_period, profile.room_id)) if latest_period else None
            profiles.append(
                RoomRecord(
                    room_id=profile.room_id,
                    building_id=profile.building_id,
                    room_type=profile.room_type,
                    capacity=profile.capacity,
                    equipment=equipment,
                    energy_consumption_kwh=(
                        period_energy.observed_energy_kwh if period_energy is not None else None
                    ),
                )
            )
        profiles.sort(key=lambda item: (item.building_id or "", item.room_id))
        return RoomsResponse(
            data_status="simulated",
            message=(
                "Simulated estimates; per-room energy reflects only the latest source period. "
                "Room metadata and equipment counts reflect the latest available configuration."
            ),
            rooms=profiles,
        )

    async def anomalies(self, query: AnomaliesQuery) -> AnomaliesResponse:
        snapshot = await self._get_snapshot()
        records = [
            item for item in snapshot.anomalies
            if query.room_id is None or item.room_id == query.room_id
        ]
        records.sort(key=lambda item: (item.timestamp, item.room_id, item.incident_id))
        return AnomaliesResponse(
            data_status="simulated",
            message=(
                "Simulated ground-truth anomaly labels from the dataset; estimated avoidable energy is null "
                "where the source did not provide it."
            ),
            anomalies=records,
        )
