"""Versioned defaults for the software-only CampusPulse virtual campus."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CampusConfig:
    start_date: str = "2025-01-01"
    days: int = 90
    seed: int = 42
    timezone: str = "Asia/Kolkata"
    anomaly_rate: float = 0.012


ROOM_MIX = (("classroom", 30), ("laboratory", 15), ("seminar_hall", 5))
