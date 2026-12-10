"""Materialize the simulator's aggregate room timetable for integrations."""
from __future__ import annotations

try:
    from .campus_simulator import CampusConfig, simulate_campus
except ImportError:  # supports running this module directly from simulation/
    from campus_simulator import CampusConfig, simulate_campus


def generate_timetable(config: CampusConfig | None = None):
    """Return unique scheduled room slots with aggregate expected occupancy.

    The simulator is the source of truth for room schedules; this adapter keeps
    integrations from reimplementing its recurring timetable rules.
    """
    frame = simulate_campus(config or CampusConfig(days=1))
    columns = ["timestamp", "building_id", "room_id", "room_type",
               "class_scheduled", "expected_occupancy", "minutes_to_next_class"]
    return frame[columns].drop_duplicates().reset_index(drop=True)
