"""Open-Meteo checkpoint weather forecasts and route checkpoint generation."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .weather_math import _weather_description, _risk_level
from .weather_time import timezone_for_coordinate, departure_from_local, _parse_provider_local_time, _nearest_hour_index
from .weather_places import _checkpoint_location_name, _add_checkpoint_location_names
from .weather_checkpoints import _make_checkpoint_shells
from .weather_provider import fetch_weather_batch, _parse_api_locations
from .weather_processing import apply_weather_batch_results

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
WEATHER_TIMEOUT = (3, 12)
MAX_LOCATIONS_PER_REQUEST = 25
WEATHER_CACHE_TTL_SECONDS = 30 * 60
WEATHER_CACHE_VERSION = "v2"


def _forecast_source(arrival: datetime, now: datetime) -> tuple[str | None, str | None]:
    day = arrival.date()
    today = now.date()
    if day >= today and day <= today + timedelta(days=15) and arrival >= now - timedelta(hours=1):
        return FORECAST_URL, "Forecast"
    if date(2022, 1, 1) <= day < today or arrival < now - timedelta(hours=1):
        return HISTORICAL_FORECAST_URL, "Archived forecast"
    return None, None












def enrich_route_weather(routes: list[dict[str, Any]], departure_time: str, interval_miles: int, origin: dict[str, Any] | None = None) -> dict[str, Any]:
    """Add real checkpoint locations/arrival estimates and Open-Meteo values.

    Weather-provider failures are non-fatal: route geometry remains usable and
    checkpoints explicitly report unavailable weather rather than fake values.
    """
    try:
        departure = datetime.fromisoformat(departure_time.replace("Z", "+00:00"))
        if departure.tzinfo is None:
            departure = departure.replace(tzinfo=timezone.utc)
        departure = departure.astimezone(timezone.utc)
    except (TypeError, ValueError):
        for route in routes:
            route["checkpoints"] = []
        return {"provider": "Open-Meteo", "status": "unavailable", "message": "Invalid departure time."}

    origin_timezone = "America/New_York"
    if origin:
        try:
            origin_timezone = timezone_for_coordinate([origin["longitude"], origin["latitude"]])
        except (ValueError, KeyError, TypeError):
            pass
    entries = _make_checkpoint_shells(routes, departure, interval_miles)
    now = datetime.now(timezone.utc)
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        url, source = _forecast_source(entry["arrival"], now)
        if not url:
            entry["checkpoint"]["weatherError"] = "Outside Open-Meteo's available forecast/archive window."
            continue
        entry["checkpoint"]["weatherSource"] = source
        grouping_day = entry["arrival"].date().isoformat() if url == HISTORICAL_FORECAST_URL else "future-window"
        grouped[(url, grouping_day, source)].append(entry)

    provider_failed = False


    # Weather batches are independent too. Bound concurrency to avoid flooding
    # Open-Meteo while overlapping network latency for long cross-country trips.
    batch_jobs = []
    for (url, day, source), day_entries in grouped.items():
        for offset in range(0, len(day_entries), MAX_LOCATIONS_PER_REQUEST):
            batch_jobs.append((url, day, source, day_entries[offset:offset + MAX_LOCATIONS_PER_REQUEST]))

    batch_results = []
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(batch_jobs)))) as executor:
        futures = [executor.submit(fetch_weather_batch, url, day, source, batch)
                   for url, day, source, batch in batch_jobs]
        for future in as_completed(futures):
            batch_results.append(future.result())

    provider_failed = apply_weather_batch_results(batch_results, now, origin_timezone)

    # Add nearby locality names independently; a geocoder failure never affects
    # the arrival forecast or route-risk calculation. Results are cached for a week.
    _add_checkpoint_location_names(entries)

    available = sum(1 for entry in entries if entry["checkpoint"].get("weatherAvailable"))
    forecast_start = now.replace(minute=0, second=0, microsecond=0)
    return {
        "provider": "Open-Meteo",
        "forecastStartTime": forecast_start.isoformat().replace("+00:00", "Z"),
        "originTimezone": origin_timezone,
        "status": "available" if available == len(entries) and entries else "partial" if available else "unavailable",
        "availableCheckpoints": available,
        "totalCheckpoints": len(entries),
        "message": "Weather is matched to the nearest hourly forecast using estimated arrival times. Forecasts are not road-condition observations." if available else "Weather forecasts could not be retrieved for these checkpoints.",
        "providerFailure": provider_failed,
    }
