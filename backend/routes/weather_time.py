"""Timezone resolution and UTC-safe forecast timestamp matching."""
from __future__ import annotations
from datetime import datetime, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any



@lru_cache(maxsize=1)
def _timezone_finder():
    from timezonefinder import TimezoneFinder
    return TimezoneFinder()


def timezone_for_coordinate(coordinate: list[float]) -> str:
    """Return the IANA timezone at [longitude, latitude]."""
    lon, lat = float(coordinate[0]), float(coordinate[1])
    zone = _timezone_finder().timezone_at(lng=lon, lat=lat)
    if not zone:
        raise ValueError("Could not determine the local timezone for the origin.")
    return zone


def departure_from_local(departure_local: str, origin: dict[str, Any]) -> tuple[datetime, str]:
    """Interpret submitted wall time at the origin, not in the browser timezone."""
    try:
        wall = datetime.fromisoformat(departure_local)
        if wall.tzinfo is not None:
            raise ValueError("Departure local time must not contain a timezone offset.")
        zone_name = timezone_for_coordinate([origin["longitude"], origin["latitude"]])
        zone = ZoneInfo(zone_name)
        aware = wall.replace(tzinfo=zone, fold=0)
        # Round-trip catches nonexistent local times during spring DST; compare
        # fold offsets too so ambiguous fall-back times are not guessed silently.
        if aware.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != wall:
            raise ValueError("The selected departure time does not exist in the origin timezone due to daylight-saving time.")
        alternate = wall.replace(tzinfo=zone, fold=1)
        if alternate.utcoffset() != aware.utcoffset():
            raise ValueError("The selected departure time is ambiguous due to daylight-saving time. Choose a time outside the repeated hour.")
        return aware.astimezone(timezone.utc), zone_name
    except (TypeError, ValueError, ZoneInfoNotFoundError, KeyError) as exc:
        raise ValueError(str(exc) or "Invalid departure local time or origin timezone.") from exc


def _parse_provider_local_time(value: Any, zone_name: str) -> datetime | None:
    try:
        # Open-Meteo's unixtime format is an unambiguous UTC instant, including
        # repeated/nonexistent local wall-clock hours at DST boundaries.
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, timezone.utc)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo(zone_name))
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        return None


def _nearest_hour_index(times: list[str], target: datetime, zone_name: str = "UTC") -> int | None:
    best_index = None
    best_delta = None
    for index, value in enumerate(times):
        parsed = _parse_provider_local_time(value, zone_name)
        if parsed is None:
            continue
        delta = abs((parsed - target.astimezone(timezone.utc)).total_seconds())
        if best_delta is None or delta < best_delta:
            best_delta, best_index = delta, index
    return best_index if best_delta is not None and best_delta <= 90 * 60 else None

