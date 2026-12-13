"""Provenance-aware aggregations over streamed CampusPulse records."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Iterable, Literal

from app.schemas.common import AnomalyEvidence, AnomalyRecord
from app.services.dataset_repository import CAMPUS_TIMEZONE, CampusDatasetRecord


@dataclass(frozen=True, slots=True)
class PeriodKey:
    source_dataset: str
    source_schema_version: str
    configuration_version: str | None


@dataclass(slots=True)
class EnergyAggregate:
    record_count: int = 0
    observed_energy_kwh: float = 0.0
    normal_energy_kwh: float = 0.0
    avoidable_energy_kwh: float = 0.0
    avoidable_record_count: int = 0

    def add(self, record: CampusDatasetRecord) -> None:
        self.record_count += 1
        self.observed_energy_kwh += record.observed_energy_kwh
        self.normal_energy_kwh += record.normal_energy_kwh
        if record.avoidable_energy_kwh is not None:
            self.avoidable_energy_kwh += record.avoidable_energy_kwh
            self.avoidable_record_count += 1


@dataclass(slots=True)
class RoomAggregate:
    room_id: str
    building_id: str
    room_type: str | None = None
    capacity: int | None = None
    installed_power_kw: float | None = None
    equipment_counts: dict[str, int | None] = field(default_factory=dict)
    latest_timestamp: datetime | None = None

    def add(self, record: CampusDatasetRecord) -> None:
        if self.latest_timestamp is None or record.timestamp >= self.latest_timestamp:
            self.latest_timestamp = record.timestamp
            self.building_id = record.building_id
            self.room_type = record.room_type
            self.capacity = record.capacity
            self.installed_power_kw = record.installed_power_kw
            self.equipment_counts = dict(record.equipment_counts)


@dataclass(slots=True)
class OccupancyAggregate:
    records_with_occupancy: int = 0
    total_occupancy: int = 0

    @property
    def average_occupancy(self) -> float | None:
        if not self.records_with_occupancy:
            return None
        return self.total_occupancy / self.records_with_occupancy

    def add(self, record: CampusDatasetRecord) -> None:
        if record.occupancy is not None:
            self.records_with_occupancy += 1
            self.total_occupancy += record.occupancy


@dataclass(frozen=True, slots=True)
class TimeSeriesPoint:
    timestamp: datetime
    observed_energy_kwh: float
    normal_energy_kwh: float


@dataclass(slots=True)
class DatasetSnapshot:
    periods: dict[PeriodKey, EnergyAggregate] = field(default_factory=dict)
    building_energy: dict[tuple[PeriodKey, str], EnergyAggregate] = field(default_factory=dict)
    room_energy: dict[tuple[PeriodKey, str], EnergyAggregate] = field(default_factory=dict)
    daily_energy: dict[tuple[PeriodKey, date], EnergyAggregate] = field(default_factory=dict)
    room_profiles: dict[str, RoomAggregate] = field(default_factory=dict)
    occupancy: dict[PeriodKey, OccupancyAggregate] = field(default_factory=dict)
    anomaly_counts: dict[tuple[PeriodKey, str], int] = field(default_factory=dict)
    anomalies: list[AnomalyRecord] = field(default_factory=list)

    @property
    def building_ids(self) -> set[str]:
        return {profile.building_id for profile in self.room_profiles.values()}

    def latest_period(self) -> PeriodKey | None:
        if not self.periods:
            return None
        # Source/configuration periods remain separate; use the latest observed date
        # only where the existing scalar/trend API cannot expose period groups.
        return max(
            self.periods,
            key=lambda key: max(
                (day for (period, day) in self.daily_energy if period == key),
                default=date.min,
            ),
        )

    def time_series(self, interval: Literal["day"] = "day") -> dict[PeriodKey, list[TimeSeriesPoint]]:
        if interval != "day":
            raise ValueError("Only daily aggregation is currently supported.")
        result: dict[PeriodKey, list[TimeSeriesPoint]] = defaultdict(list)
        for (period, day), totals in sorted(
            self.daily_energy.items(),
            key=lambda item: (
                item[0][0].source_dataset,
                item[0][0].source_schema_version,
                item[0][0].configuration_version or "",
                item[0][1],
            ),
        ):
            result[period].append(
                TimeSeriesPoint(
                    timestamp=datetime.combine(day, time.min, tzinfo=CAMPUS_TIMEZONE),
                    observed_energy_kwh=totals.observed_energy_kwh,
                    normal_energy_kwh=totals.normal_energy_kwh,
                )
            )
        return dict(result)


def period_key(record: CampusDatasetRecord) -> PeriodKey:
    return PeriodKey(record.source_dataset, record.source_schema_version, record.configuration_version)


def build_dataset_snapshot(records: Iterable[CampusDatasetRecord]) -> DatasetSnapshot:
    snapshot = DatasetSnapshot()
    for record in records:
        period = period_key(record)
        day = record.timestamp.date()
        period_total = snapshot.periods.get(period)
        if period_total is None:
            period_total = snapshot.periods[period] = EnergyAggregate()
        period_total.add(record)

        building_key = (period, record.building_id)
        building_total = snapshot.building_energy.get(building_key)
        if building_total is None:
            building_total = snapshot.building_energy[building_key] = EnergyAggregate()
        building_total.add(record)

        room_key = (period, record.room_id)
        room_total = snapshot.room_energy.get(room_key)
        if room_total is None:
            room_total = snapshot.room_energy[room_key] = EnergyAggregate()
        room_total.add(record)

        daily_key = (period, day)
        daily_total = snapshot.daily_energy.get(daily_key)
        if daily_total is None:
            daily_total = snapshot.daily_energy[daily_key] = EnergyAggregate()
        daily_total.add(record)

        occupancy_total = snapshot.occupancy.get(period)
        if occupancy_total is None:
            occupancy_total = snapshot.occupancy[period] = OccupancyAggregate()
        occupancy_total.add(record)
        profile = snapshot.room_profiles.get(record.room_id)
        if profile is None:
            profile = RoomAggregate(room_id=record.room_id, building_id=record.building_id)
            snapshot.room_profiles[record.room_id] = profile
        profile.add(record)
        if record.is_anomaly:
            anomaly_type = record.anomaly_type or "unspecified"
            snapshot.anomaly_counts[(period, anomaly_type)] = snapshot.anomaly_counts.get((period, anomaly_type), 0) + 1
            incident_id = record.anomaly_event_id or (
                f"{record.source_dataset}:{record.room_id}:{record.timestamp.isoformat()}"
            )
            snapshot.anomalies.append(
                AnomalyRecord(
                    incident_id=incident_id,
                    room_id=record.room_id,
                    timestamp=record.timestamp,
                    anomaly_type=anomaly_type,
                    evidence=[
                        AnomalyEvidence(
                            description="Simulated observed energy",
                            observed_value=record.observed_energy_kwh,
                            unit="kWh",
                        ),
                        AnomalyEvidence(
                            description="Dataset normal-energy baseline",
                            expected_value=record.normal_energy_kwh,
                            unit="kWh",
                        ),
                    ],
                    estimated_avoidable_energy_kwh=record.avoidable_energy_kwh,
                )
            )
    return snapshot


def aggregate_campus_energy(records: Iterable[CampusDatasetRecord]) -> dict[PeriodKey, EnergyAggregate]:
    result: dict[PeriodKey, EnergyAggregate] = {}
    for record in records:
        result.setdefault(period_key(record), EnergyAggregate()).add(record)
    return result


def aggregate_building_energy(
    records: Iterable[CampusDatasetRecord],
) -> dict[tuple[PeriodKey, str], EnergyAggregate]:
    result: dict[tuple[PeriodKey, str], EnergyAggregate] = {}
    for record in records:
        result.setdefault((period_key(record), record.building_id), EnergyAggregate()).add(record)
    return result


def aggregate_room_energy(
    records: Iterable[CampusDatasetRecord],
) -> dict[tuple[PeriodKey, str], EnergyAggregate]:
    result: dict[tuple[PeriodKey, str], EnergyAggregate] = {}
    for record in records:
        result.setdefault((period_key(record), record.room_id), EnergyAggregate()).add(record)
    return result


def summarize_occupancy(records: Iterable[CampusDatasetRecord]) -> dict[PeriodKey, OccupancyAggregate]:
    result: dict[PeriodKey, OccupancyAggregate] = {}
    for record in records:
        result.setdefault(period_key(record), OccupancyAggregate()).add(record)
    return result


def summarize_anomalies(records: Iterable[CampusDatasetRecord]) -> dict[tuple[PeriodKey, str], int]:
    result: dict[tuple[PeriodKey, str], int] = {}
    for record in records:
        if record.is_anomaly:
            key = (period_key(record), record.anomaly_type or "unspecified")
            result[key] = result.get(key, 0) + 1
    return result


def aggregate_time_series(
    records: Iterable[CampusDatasetRecord], interval: Literal["day"] = "day"
) -> dict[PeriodKey, list[TimeSeriesPoint]]:
    if interval != "day":
        raise ValueError("Only daily aggregation is currently supported.")
    totals: dict[tuple[PeriodKey, date], EnergyAggregate] = {}
    for record in records:
        totals.setdefault((period_key(record), record.timestamp.date()), EnergyAggregate()).add(record)
    result: dict[PeriodKey, list[TimeSeriesPoint]] = defaultdict(list)
    for (period, day), aggregate in sorted(
        totals.items(),
        key=lambda item: (
            item[0][0].source_dataset,
            item[0][0].source_schema_version,
            item[0][0].configuration_version or "",
            item[0][1],
        ),
    ):
        result[period].append(
            TimeSeriesPoint(
                timestamp=datetime.combine(day, time.min, tzinfo=CAMPUS_TIMEZONE),
                observed_energy_kwh=aggregate.observed_energy_kwh,
                normal_energy_kwh=aggregate.normal_energy_kwh,
            )
        )
    return dict(result)
