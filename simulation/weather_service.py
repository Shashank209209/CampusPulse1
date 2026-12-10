"""Optional Open-Meteo historical weather adapter with a local JSON cache.

This adapter only supplies weather context. It does not require campus IoT hardware.
The campus simulator accepts the returned hourly frame and aligns it to half-hour slots.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def fetch_open_meteo_archive(latitude: float, longitude: float, start_date: str, end_date: str,
                             *, timezone: str = "Asia/Kolkata", cache_path: str | Path | None = None,
                             timeout_seconds: int = 20) -> pd.DataFrame:
    """Fetch hourly 2 m temperature and relative humidity or use a matching cached response."""
    key = f"{latitude:.4f}_{longitude:.4f}_{start_date}_{end_date}_{timezone}"
    path = Path(cache_path) if cache_path else Path(__file__).resolve().parent.parent / "data" / "weather_cache" / f"{key}.json"
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
    else:
        query = urlencode({"latitude": latitude, "longitude": longitude,
            "start_date": start_date, "end_date": end_date,
            "hourly": "temperature_2m,relative_humidity_2m", "timezone": timezone})
        request = Request(f"{ARCHIVE_URL}?{query}", headers={"User-Agent": "CampusPulse-prototype/1.0"})
        with urlopen(request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload.get("error"):
            raise RuntimeError(f"Open-Meteo returned an error: {payload.get('reason', 'unknown error')}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
    hourly = payload.get("hourly", {})
    names = ("time", "temperature_2m", "relative_humidity_2m")
    if any(name not in hourly for name in names):
        raise ValueError("Open-Meteo response lacks the requested hourly weather fields")
    return pd.DataFrame({"timestamp": pd.to_datetime(hourly["time"]),
        "outdoor_temperature": hourly["temperature_2m"], "humidity": hourly["relative_humidity_2m"],
        "weather_source": "open_meteo_archive"})
