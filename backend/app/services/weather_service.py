"""Open-Meteo weather access, caching, and Asia/Kolkata interval alignment."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.core.errors import ServiceUnavailable
from app.schemas.common import WeatherQuery, WeatherResponse


try:
    CAMPUS_TZ = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:  # Python on Windows may not ship an IANA zone database.
    CAMPUS_TZ = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_VARIABLES = ("temperature_2m", "relative_humidity_2m")


@dataclass(frozen=True, slots=True)
class WeatherPoint:
    timestamp: datetime
    outdoor_temperature_c: float | None
    humidity_percent: float | None
    source: str = "Open-Meteo"


class OpenMeteoWeatherService:
    """Weather API adapter with a small TTL disk cache and no synthetic fallback."""

    def __init__(
        self,
        latitude: float = 12.9716,
        longitude: float = 77.5946,
        location: str = "Bengaluru, IN",
        *,
        cache_dir: str | Path,
        timeout_seconds: float = 10.0,
        cache_ttl_seconds: int = 21600,
        client: httpx.AsyncClient | None = None,
    ):
        self.latitude = latitude
        self.longitude = longitude
        self.location = location
        self.cache_dir = Path(cache_dir)
        self.timeout_seconds = timeout_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self.client = client
        self._memory_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._resolved_locations: dict[str, tuple[float, float, str]] = {
            "campus": (latitude, longitude, location),
            "bengaluru": (latitude, longitude, location),
            "bangalore": (latitude, longitude, location),
            location.casefold(): (latitude, longitude, location),
        }

    async def weather(self, query: WeatherQuery) -> WeatherResponse:
        latitude, longitude, label = await self._resolve_location(query.location)
        payload = await self._request_json(
            FORECAST_URL,
            {
                "latitude": latitude,
                "longitude": longitude,
                "current": ",".join(WEATHER_VARIABLES),
                "timezone": "Asia/Kolkata",
                "forecast_days": 1,
            },
            cache_seconds=min(self.cache_ttl_seconds, 1800),
        )
        current = payload.get("current") or {}
        timestamp = _parse_local_time(current.get("time"))
        temperature = _optional_finite(current.get("temperature_2m"))
        humidity = _optional_finite(current.get("relative_humidity_2m"))
        if timestamp is None or temperature is None or humidity is None:
            raise ServiceUnavailable("Open-Meteo current weather")
        return WeatherResponse(
            data_status="available",
            message="Current weather from Open-Meteo; campus energy values remain simulated estimates.",
            location=label,
            timestamp=timestamp,
            outdoor_temperature_c=temperature,
            humidity_percent=humidity,
        )

    async def hourly(
        self,
        start: datetime,
        end: datetime,
        *,
        location: str | None = None,
    ) -> list[WeatherPoint]:
        """Fetch historical/forecast hourly observations for an inclusive interval."""
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("weather interval timestamps must be timezone-aware")
        start = start.astimezone(CAMPUS_TZ)
        end = end.astimezone(CAMPUS_TZ)
        if end < start:
            raise ValueError("weather interval end must not precede its start")
        latitude, longitude, _ = await self._resolve_location(location)
        today = datetime.now(CAMPUS_TZ).date()
        pieces: list[tuple[datetime, datetime, str]] = []
        if end.date() < today:
            pieces.append((start, end, ARCHIVE_URL))
        elif start.date() < today:
            history_end = datetime.combine(today - timedelta(days=1), time.max, tzinfo=CAMPUS_TZ)
            pieces.append((start, min(end, history_end), ARCHIVE_URL))
            forecast_start = datetime.combine(today, time.min, tzinfo=CAMPUS_TZ)
            pieces.append((max(start, forecast_start), end, FORECAST_URL))
        else:
            pieces.append((start, end, FORECAST_URL))

        points: dict[datetime, WeatherPoint] = {}
        for piece_start, piece_end, endpoint in pieces:
            if piece_end < piece_start:
                continue
            params: dict[str, Any] = {
                "latitude": latitude,
                "longitude": longitude,
                "hourly": ",".join(WEATHER_VARIABLES),
                "timezone": "Asia/Kolkata",
            }
            if endpoint == ARCHIVE_URL:
                params.update(start_date=piece_start.date().isoformat(), end_date=piece_end.date().isoformat())
            else:
                days = min(16, max(1, (piece_end.date() - datetime.now(CAMPUS_TZ).date()).days + 1))
                params["forecast_days"] = days
            payload = await self._request_json(endpoint, params, cache_seconds=self.cache_ttl_seconds)
            hourly = payload.get("hourly") or {}
            times = hourly.get("time") or []
            temperatures = hourly.get("temperature_2m") or []
            humidities = hourly.get("relative_humidity_2m") or []
            if not times or len(times) != len(temperatures) or len(times) != len(humidities):
                raise ServiceUnavailable("Open-Meteo hourly weather")
            source = "Open-Meteo archive" if endpoint == ARCHIVE_URL else "Open-Meteo forecast"
            for raw_time, raw_temp, raw_humidity in zip(times, temperatures, humidities):
                timestamp = _parse_local_time(raw_time)
                if timestamp is None or timestamp < piece_start or timestamp > piece_end:
                    continue
                points[timestamp] = WeatherPoint(
                    timestamp=timestamp,
                    outdoor_temperature_c=_optional_finite(raw_temp),
                    humidity_percent=_optional_finite(raw_humidity),
                    source=source,
                )
        return [points[timestamp] for timestamp in sorted(points)]

    async def aligned_half_hour(
        self,
        start: datetime,
        end: datetime,
        *,
        location: str | None = None,
    ) -> list[WeatherPoint]:
        hourly = await self.hourly(start, end + timedelta(hours=1), location=location)
        return align_hourly_to_half_hour(hourly, start, end)

    async def _resolve_location(self, requested: str | None) -> tuple[float, float, str]:
        if requested is None or not requested.strip():
            return self.latitude, self.longitude, self.location
        normalized = requested.strip().casefold()
        if normalized in self._resolved_locations:
            return self._resolved_locations[normalized]
        payload = await self._request_json(
            GEOCODING_URL,
            {"name": requested.strip(), "count": 1, "language": "en", "format": "json"},
            cache_seconds=7 * 24 * 3600,
        )
        results = payload.get("results") or []
        if not results:
            raise ServiceUnavailable("Open-Meteo location lookup")
        first = results[0]
        try:
            latitude = float(first["latitude"])
            longitude = float(first["longitude"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ServiceUnavailable("Open-Meteo location lookup") from exc
        label = ", ".join(str(first[key]) for key in ("name", "admin1", "country") if first.get(key))
        result = (latitude, longitude, label or requested.strip())
        self._resolved_locations[normalized] = result
        return result

    async def _request_json(
        self,
        endpoint: str,
        params: dict[str, Any],
        *,
        cache_seconds: int,
    ) -> dict[str, Any]:
        key = hashlib.sha256(
            (endpoint + "?" + json.dumps(params, sort_keys=True, separators=(",", ":"))).encode("utf-8")
        ).hexdigest()
        cached = self._read_cache(key)
        if cached is not None:
            return cached
        try:
            if self.client is not None:
                response = await self.client.get(endpoint, params=params, timeout=self.timeout_seconds)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.get(endpoint, params=params)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("error"):
                raise ServiceUnavailable("Open-Meteo weather")
        except ServiceUnavailable:
            raise
        except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
            raise ServiceUnavailable("Open-Meteo weather") from exc
        self._write_cache(key, payload, cache_seconds)
        return payload

    def _read_cache(self, key: str) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc).timestamp()
        entry = self._memory_cache.get(key)
        if entry and entry[0] >= now:
            return entry[1]
        path = self.cache_dir / f"{key}.json"
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved.get("expires_at", 0) >= now and isinstance(saved.get("payload"), dict):
                payload = saved["payload"]
                self._memory_cache[key] = (saved["expires_at"], payload)
                return payload
        except (OSError, ValueError, AttributeError):
            return None
        return None

    def _write_cache(self, key: str, payload: dict[str, Any], ttl: int) -> None:
        if ttl <= 0:
            return
        expires_at = datetime.now(timezone.utc).timestamp() + ttl
        self._memory_cache[key] = (expires_at, payload)
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path = self.cache_dir / f"{key}.json"
            temporary = path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({"expires_at": expires_at, "payload": payload}, separators=(",", ":")),
                encoding="utf-8",
            )
            temporary.replace(path)
        except OSError:
            # An in-memory cache still protects this process when disk cache is read-only.
            return


def align_hourly_to_half_hour(
    readings: list[WeatherPoint], start: datetime, end: datetime
) -> list[WeatherPoint]:
    """Linearly align hourly weather onto local :00/:30 points; no values are fabricated beyond coverage."""
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("alignment interval timestamps must be timezone-aware")
    start = start.astimezone(CAMPUS_TZ)
    end = end.astimezone(CAMPUS_TZ)
    if end < start:
        raise ValueError("alignment interval end must not precede its start")
    ordered = sorted(readings, key=lambda item: item.timestamp)
    if not ordered:
        return []
    result: list[WeatherPoint] = []
    stamp = start.replace(minute=(0 if start.minute < 30 else 30), second=0, microsecond=0)
    if stamp < start:
        stamp += timedelta(minutes=30)
    index = 0
    while stamp <= end:
        while index + 1 < len(ordered) and ordered[index + 1].timestamp <= stamp:
            index += 1
        left = ordered[index]
        right = ordered[index + 1] if index + 1 < len(ordered) else None
        if left.timestamp == stamp:
            temp, humidity = left.outdoor_temperature_c, left.humidity_percent
        elif right is not None and left.timestamp < stamp < right.timestamp:
            fraction = (stamp - left.timestamp).total_seconds() / (right.timestamp - left.timestamp).total_seconds()
            temp = _interpolate(left.outdoor_temperature_c, right.outdoor_temperature_c, fraction)
            humidity = _interpolate(left.humidity_percent, right.humidity_percent, fraction)
        else:
            temp = humidity = None
        if temp is not None or humidity is not None:
            result.append(WeatherPoint(stamp, temp, humidity, left.source))
        stamp += timedelta(minutes=30)
    return result


def _interpolate(left: float | None, right: float | None, fraction: float) -> float | None:
    if left is None or right is None:
        return None
    return left + (right - left) * fraction


def _parse_local_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=CAMPUS_TZ)
    return parsed.astimezone(CAMPUS_TZ)


def _optional_finite(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None
