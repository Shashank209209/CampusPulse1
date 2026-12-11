"""Streaming, validated access to the merged CampusPulse dataset."""

import csv
import gzip
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


try:
    CAMPUS_TIMEZONE = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:  # Windows Python may not include the IANA database.
    # The official CSV uses the fixed +05:30 Asia/Kolkata offset in both periods.
    CAMPUS_TIMEZONE = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")
REQUIRED_COLUMNS = frozenset(
    {
        "timestamp",
        "building_id",
        "room_id",
        "observed_energy_kwh",
        "normal_energy_kwh",
        "source_dataset",
        "source_schema_version",
    }
)
SERVICE_COLUMNS = frozenset(
    {
        "room_type",
        "capacity",
        "room_capacity",
        "installed_power_kw",
        "num_ac",
        "num_fans",
        "num_lights",
        "num_computers",
        "num_projectors",
        "actual_occupancy",
        "expected_occupancy",
        "occupancy",
        "is_anomaly",
        "anomaly_type",
        "anomaly_event_id",
        "avoidable_energy_kwh",
        "configuration_version",
    }
)
_OPTIONAL_COLUMNS = SERVICE_COLUMNS | frozenset(
    {
        "area_sqft",
        "outdoor_temperature_c",
        "relative_humidity_percent",
        "indoor_temperature_c",
        "ac_runtime_minutes",
        "computer_runtime_minutes",
        "weather_source",
        "weather_alignment_method",
        "has_detailed_device_data",
        "measurement_granularity",
        "is_holiday",
        "is_weekend",
        "class_scheduled",
        "minutes_to_next_class",
        "is_unscheduled_usage",
        "anomaly_type",
        "excess_energy_kwh",
        "ac_power_watts",
        "fan_power_watts",
        "light_power_watts",
        "computer_power_watts",
        "projector_power_watts",
        "standby_power_watts",
        "thermal_capacity_kwh_per_c",
        "heat_transfer_kw_per_c",
        "ac_cop",
        "comfort_min_temperature_c",
        "comfort_max_temperature_c",
        "ac_units_on",
        "fans_on",
        "lights_on",
        "computers_on",
        "projectors_on",
        "fan_runtime_minutes",
        "light_runtime_minutes",
        "computer_runtime_minutes",
        "projector_runtime_minutes",
        "indoor_temperature_start_c",
        "indoor_temperature_end_c",
    }
)
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_EQUIPMENT_COUNT_COLUMNS = (
    "num_ac",
    "num_fans",
    "num_lights",
    "num_computers",
    "num_projectors",
)


class DatasetError(ValueError):
    """Base error for dataset access and validation failures."""


class DatasetSchemaError(DatasetError):
    """The CSV does not have the expected required structure."""


class DatasetRowError(DatasetError):
    """A CSV row contains invalid data."""


@dataclass(frozen=True, slots=True)
class DatasetFilters:
    building_id: str | None = None
    room_id: str | None = None
    room_type: str | None = None
    start: datetime | None = None
    end: datetime | None = None

    def __post_init__(self) -> None:
        for name in ("building_id", "room_id", "room_type"):
            value = getattr(self, name)
            if value is not None and not value.strip():
                raise ValueError(f"{name} filter must not be blank")
        for name in ("start", "end"):
            value = getattr(self, name)
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{name} must include a timezone offset")
        if self.start is not None and self.end is not None and self.start > self.end:
            raise ValueError("start must not be later than end")

    @property
    def start_local(self) -> datetime | None:
        return self.start.astimezone(CAMPUS_TIMEZONE) if self.start else None

    @property
    def end_local(self) -> datetime | None:
        return self.end.astimezone(CAMPUS_TIMEZONE) if self.end else None


@dataclass(frozen=True, slots=True)
class CampusDatasetRecord:
    timestamp: datetime
    building_id: str
    room_id: str
    observed_energy_kwh: float
    normal_energy_kwh: float
    source_dataset: str
    source_schema_version: str
    room_type: str | None = None
    capacity: int | None = None
    installed_power_kw: float | None = None
    equipment_counts: Mapping[str, int | None] = field(default_factory=dict)
    occupancy: int | None = None
    expected_occupancy: int | None = None
    is_anomaly: bool | None = None
    anomaly_type: str | None = None
    anomaly_event_id: str | None = None
    avoidable_energy_kwh: float | None = None
    configuration_version: str | None = None
    extras: Mapping[str, str | None] = field(default_factory=dict)


class CampusDatasetRepository:
    """Stream selected fields from a compressed CSV without retaining all rows."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def iter_records(
        self,
        *,
        filters: DatasetFilters | None = None,
        columns: Iterable[str] | None = None,
        reject_duplicates: bool = True,
    ) -> Iterator[CampusDatasetRecord]:
        filters = filters or DatasetFilters()
        requested = set(SERVICE_COLUMNS if columns is None else columns)
        selected = set(REQUIRED_COLUMNS) | requested
        if filters.room_type is not None:
            selected.add("room_type")

        try:
            with gzip.open(self.path, "rt", encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream)
                try:
                    header = next(reader)
                except StopIteration as exc:
                    raise DatasetSchemaError("Dataset is empty; a CSV header is required.") from exc
                if len(header) != len(set(header)):
                    raise DatasetSchemaError("Dataset contains duplicate column names.")
                missing = sorted(REQUIRED_COLUMNS - set(header))
                if missing:
                    raise DatasetSchemaError(f"Dataset is missing required columns: {', '.join(missing)}")
                unknown = sorted(selected - set(header) - _OPTIONAL_COLUMNS)
                if unknown:
                    raise DatasetSchemaError(f"Requested columns are not available: {', '.join(unknown)}")
                indexes = {name: header.index(name) for name in selected if name in header}
                # The published merge manifest guarantees room_id/timestamp ordering.
                # Enforcing that order allows duplicate detection with constant memory.
                previous_key: tuple[str, datetime] | None = None

                for row_number, row in enumerate(reader, start=2):
                    if len(row) != len(header):
                        raise DatasetRowError(
                            f"Row {row_number} has {len(row)} values; expected {len(header)}."
                        )

                    def raw(name: str) -> str | None:
                        index = indexes.get(name)
                        if index is None:
                            return None
                        value = row[index].strip()
                        return value or None

                    if not reject_duplicates:
                        if filters.building_id is not None and raw("building_id") != filters.building_id:
                            continue
                        if filters.room_id is not None and raw("room_id") != filters.room_id:
                            continue
                        if filters.room_type is not None and (raw("room_type") or "").casefold() != filters.room_type.casefold():
                            continue
                        timestamp = _parse_timestamp(raw("timestamp"), row_number)
                        if not _timestamp_in_range(timestamp, filters):
                            continue

                    building_id = _required_id(raw("building_id"), "building_id", row_number)
                    room_id = _required_id(raw("room_id"), "room_id", row_number)
                    observed = _required_energy(raw("observed_energy_kwh"), "observed_energy_kwh", row_number)
                    normal = _required_energy(raw("normal_energy_kwh"), "normal_energy_kwh", row_number)
                    source = _required_text(raw("source_dataset"), "source_dataset", row_number)
                    schema_version = _required_text(raw("source_schema_version"), "source_schema_version", row_number)

                    if reject_duplicates:
                        timestamp = _parse_timestamp(raw("timestamp"), row_number)
                        key = (room_id, timestamp)
                        if key == previous_key:
                            raise DatasetRowError(
                                f"Duplicate room/timestamp record for {room_id} at {timestamp.isoformat()} (row {row_number})."
                            )
                        if previous_key is not None and key < previous_key:
                            raise DatasetRowError(
                                f"Row {row_number} is out of room/timestamp order; duplicate validation requires the documented sorted CSV format."
                            )
                        previous_key = key
                        if filters.building_id is not None and building_id != filters.building_id:
                            continue
                        if filters.room_id is not None and room_id != filters.room_id:
                            continue
                        if filters.room_type is not None and (raw("room_type") or "").casefold() != filters.room_type.casefold():
                            continue
                        if not _timestamp_in_range(timestamp, filters):
                            continue

                    capacity = _optional_int(raw("capacity"), "capacity", row_number)
                    if capacity is None:
                        capacity = _optional_int(raw("room_capacity"), "room_capacity", row_number)
                    counts = {
                        name: _optional_int(raw(name), name, row_number)
                        for name in _EQUIPMENT_COUNT_COLUMNS
                    }
                    occupancy = _optional_int(raw("actual_occupancy"), "actual_occupancy", row_number)
                    expected_occupancy = _optional_int(raw("expected_occupancy"), "expected_occupancy", row_number)
                    if occupancy is None:
                        occupancy = _optional_int(raw("occupancy"), "occupancy", row_number)
                    if occupancy is None:
                        occupancy = expected_occupancy

                    known = (
                        REQUIRED_COLUMNS
                        | SERVICE_COLUMNS
                        | {"timestamp", "room_capacity"}
                    )
                    extras = {name: raw(name) for name in selected - known if name in indexes}
                    yield CampusDatasetRecord(
                        timestamp=timestamp,
                        building_id=building_id,
                        room_id=room_id,
                        observed_energy_kwh=observed,
                        normal_energy_kwh=normal,
                        source_dataset=source,
                        source_schema_version=schema_version,
                        room_type=raw("room_type"),
                        capacity=capacity,
                        installed_power_kw=_optional_nonnegative_float(raw("installed_power_kw"), "installed_power_kw", row_number),
                        equipment_counts=counts,
                        occupancy=occupancy,
                        expected_occupancy=expected_occupancy,
                        is_anomaly=_optional_bool(raw("is_anomaly"), "is_anomaly", row_number),
                        anomaly_type=raw("anomaly_type"),
                        anomaly_event_id=raw("anomaly_event_id"),
                        avoidable_energy_kwh=_optional_nonnegative_float(raw("avoidable_energy_kwh"), "avoidable_energy_kwh", row_number),
                        configuration_version=raw("configuration_version"),
                        extras=extras,
                    )
        except DatasetError:
            raise
        except (OSError, EOFError, UnicodeError, csv.Error) as exc:
            raise DatasetError(f"Could not read compressed campus dataset at {self.path}.") from exc


def _required_text(value: str | None, column: str, row: int) -> str:
    if value is None:
        raise DatasetRowError(f"Row {row} is missing required value in {column}.")
    return value


def _required_id(value: str | None, column: str, row: int) -> str:
    value = _required_text(value, column, row)
    if not _ID_PATTERN.fullmatch(value):
        raise DatasetRowError(f"Row {row} has invalid {column} identifier {value!r}.")
    return value


def _parse_timestamp(value: str | None, row: int) -> datetime:
    value = _required_text(value, "timestamp", row)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DatasetRowError(f"Row {row} has invalid ISO-8601 timestamp {value!r}.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DatasetRowError(f"Row {row} timestamp must include a timezone offset.")
    return parsed.astimezone(CAMPUS_TIMEZONE)


def _required_energy(value: str | None, column: str, row: int) -> float:
    result = _optional_nonnegative_float(value, column, row)
    if result is None:
        raise DatasetRowError(f"Row {row} is missing required value in {column}.")
    return result


def _optional_nonnegative_float(value: str | None, column: str, row: int) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except ValueError as exc:
        raise DatasetRowError(f"Row {row} has invalid number in {column}: {value!r}.") from exc
    if not math.isfinite(result) or result < 0:
        raise DatasetRowError(f"Row {row} must have a finite, non-negative value in {column}.")
    return result


def _optional_int(value: str | None, column: str, row: int) -> int | None:
    if value is None:
        return None
    try:
        result = int(value)
    except ValueError as exc:
        raise DatasetRowError(f"Row {row} has invalid integer in {column}: {value!r}.") from exc
    if result < 0:
        raise DatasetRowError(f"Row {row} must have a non-negative value in {column}.")
    return result


def _optional_bool(value: str | None, column: str, row: int) -> bool | None:
    if value is None:
        return None
    normalized = value.casefold()
    if normalized in {"1", "true", "yes"}:
        return True
    if normalized in {"0", "false", "no"}:
        return False
    raise DatasetRowError(f"Row {row} has invalid boolean in {column}: {value!r}.")


def _timestamp_in_range(timestamp: datetime, filters: DatasetFilters) -> bool:
    if filters.start_local is not None and timestamp < filters.start_local:
        return False
    if filters.end_local is not None and timestamp > filters.end_local:
        return False
    return True
