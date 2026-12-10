import csv
import gzip
from datetime import datetime

import pytest

from app.services.dataset_aggregation import (
    aggregate_building_energy,
    aggregate_campus_energy,
    aggregate_room_energy,
    aggregate_time_series,
    build_dataset_snapshot,
    summarize_anomalies,
    summarize_occupancy,
)
from app.services.dataset_repository import (
    CAMPUS_TIMEZONE,
    CampusDatasetRepository,
    DatasetFilters,
    DatasetRowError,
    DatasetSchemaError,
)


FIELDS = [
    "timestamp",
    "building_id",
    "room_id",
    "room_type",
    "observed_energy_kwh",
    "normal_energy_kwh",
    "source_dataset",
    "source_schema_version",
    "configuration_version",
    "capacity",
    "num_ac",
    "installed_power_kw",
    "actual_occupancy",
    "occupancy",
    "expected_occupancy",
    "is_anomaly",
    "anomaly_type",
    "anomaly_event_id",
    "avoidable_energy_kwh",
]


def row(
    timestamp="2025-01-01T00:00:00+05:30",
    room_id="R001",
    building_id="B01",
    room_type="classroom",
    observed="1.25",
    normal="0.75",
    source="source_2025",
    schema="schema_v1",
    configuration="config_2025",
    occupancy="12",
    anomaly="0",
    anomaly_type="NORMAL",
    avoidable="",
):
    return {
        "timestamp": timestamp,
        "building_id": building_id,
        "room_id": room_id,
        "room_type": room_type,
        "observed_energy_kwh": observed,
        "normal_energy_kwh": normal,
        "source_dataset": source,
        "source_schema_version": schema,
        "configuration_version": configuration,
        "capacity": "40",
        "num_ac": "2",
        "installed_power_kw": "3.5",
        "actual_occupancy": occupancy,
        "occupancy": occupancy,
        "expected_occupancy": occupancy,
        "is_anomaly": anomaly,
        "anomaly_type": anomaly_type,
        "anomaly_event_id": "event-1" if anomaly == "1" else "",
        "avoidable_energy_kwh": avoidable,
    }


def write_gzip_csv(path, rows, fields=FIELDS):
    with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return CampusDatasetRepository(path)


def test_loads_timezone_aware_rows_and_preserves_provenance(tmp_path):
    repository = write_gzip_csv(tmp_path / "sample.csv.gz", [row()])
    result = list(repository.iter_records())
    assert len(result) == 1
    assert result[0].timestamp.tzinfo == CAMPUS_TIMEZONE
    assert str(result[0].timestamp.tzinfo) == "Asia/Kolkata"
    assert result[0].source_dataset == "source_2025"
    assert result[0].source_schema_version == "schema_v1"


def test_missing_optional_values_remain_none_not_zero(tmp_path):
    values = row(occupancy="", anomaly="", avoidable="")
    values["capacity"] = ""
    values["num_ac"] = ""
    values["installed_power_kw"] = ""
    repository = write_gzip_csv(tmp_path / "optional.csv.gz", [values])
    result = next(repository.iter_records())
    assert result.capacity is None
    assert result.equipment_counts["num_ac"] is None
    assert result.installed_power_kw is None
    assert result.occupancy is None
    assert result.is_anomaly is None
    assert result.avoidable_energy_kwh is None


def test_missing_required_column_is_rejected(tmp_path):
    fields = [name for name in FIELDS if name != "observed_energy_kwh"]
    repository = write_gzip_csv(tmp_path / "missing.csv.gz", [row()], fields)
    with pytest.raises(DatasetSchemaError, match="observed_energy_kwh"):
        list(repository.iter_records())


@pytest.mark.parametrize(
    ("bad_values", "message"),
    [
        ({"timestamp": "not-a-timestamp"}, "ISO-8601"),
        ({"timestamp": "2025-01-01T00:00:00"}, "timezone offset"),
        ({"observed_energy_kwh": "-0.1"}, "non-negative"),
        ({"normal_energy_kwh": "-0.1"}, "non-negative"),
    ],
)
def test_invalid_timestamp_and_energy_values_are_rejected(tmp_path, bad_values, message):
    values = row()
    values.update(bad_values)
    repository = write_gzip_csv(tmp_path / "invalid.csv.gz", [values])
    with pytest.raises(DatasetRowError, match=message):
        list(repository.iter_records())


def test_duplicate_room_timestamp_is_rejected(tmp_path):
    duplicated = row()
    repository = write_gzip_csv(tmp_path / "duplicates.csv.gz", [duplicated, duplicated])
    with pytest.raises(DatasetRowError, match="Duplicate room/timestamp"):
        list(repository.iter_records())


def test_filters_by_building_room_type_and_inclusive_date_range(tmp_path):
    rows = [
        row(),
        row(timestamp="2025-01-01T00:30:00+05:30", room_id="R002", building_id="B01", room_type="laboratory"),
        row(timestamp="2025-01-02T00:00:00+05:30", room_id="R003", building_id="B02", room_type="classroom"),
    ]
    repository = write_gzip_csv(tmp_path / "filtered.csv.gz", rows)
    filtered = list(
        repository.iter_records(
            filters=DatasetFilters(
                building_id="B01",
                room_id="R002",
                room_type="laboratory",
                start=datetime.fromisoformat("2025-01-01T00:30:00+05:30"),
                end=datetime.fromisoformat("2025-01-01T00:30:00+05:30"),
            )
        )
    )
    assert [item.room_id for item in filtered] == ["R002"]


def test_aggregations_keep_source_periods_separate_and_do_not_double_count(tmp_path):
    rows = [
        row(observed="1", normal="0.5", occupancy="10", anomaly="1", anomaly_type="waste"),
        row(timestamp="2025-01-01T00:30:00+05:30", observed="2", normal="1", occupancy="", anomaly="0"),
        row(
            timestamp="2026-09-03T00:00:00+05:30",
            observed="3",
            normal="1.5",
            source="source_2026",
            schema="schema_v2",
            configuration="config_2026",
            occupancy="20",
        ),
        row(
            timestamp="2026-09-03T00:30:00+05:30",
            room_id="R002",
            building_id="B02",
            observed="4",
            normal="2",
            source="source_2026",
            schema="schema_v2",
            configuration="config_2026",
            occupancy="",
        ),
    ]
    repository = write_gzip_csv(tmp_path / "aggregate.csv.gz", rows)
    records = list(repository.iter_records())
    campus = aggregate_campus_energy(records)
    buildings = aggregate_building_energy(records)
    rooms = aggregate_room_energy(records)
    occupancy = summarize_occupancy(records)
    anomalies = summarize_anomalies(records)
    series = aggregate_time_series(records)
    snapshot = build_dataset_snapshot(records)

    assert len(campus) == 2
    assert sorted(x.observed_energy_kwh for x in campus.values()) == [3.0, 7.0]
    assert len(buildings) == 3
    assert len(rooms) == 3
    assert sum(x.observed_energy_kwh for x in rooms.values()) == 10.0
    assert sum(x.observed_energy_kwh for x in buildings.values()) == 10.0
    assert len(occupancy) == 2
    assert sorted(x.records_with_occupancy for x in occupancy.values()) == [1, 1]
    assert sum(anomalies.values()) == 1
    assert len(series) == 2
    assert sorted(len(points) for points in series.values()) == [1, 1]
    assert len(snapshot.periods) == 2
    assert sorted(item.observed_energy_kwh for item in snapshot.periods.values()) == [3.0, 7.0]
    assert sorted(item.average_occupancy for item in occupancy.values()) == [10.0, 20.0]
    assert len(snapshot.anomalies) == 1
