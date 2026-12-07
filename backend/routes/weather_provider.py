"""Open-Meteo multi-location requests with per-coordinate cache reuse."""
from __future__ import annotations
from datetime import date, timedelta
from typing import Any
import requests
from django.core.cache import cache

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
WEATHER_TIMEOUT = (3, 12)
WEATHER_CACHE_TTL_SECONDS = 30 * 60
WEATHER_CACHE_VERSION = "v2"
MAX_LOCATIONS_PER_REQUEST = 25

def _parse_api_locations(payload: Any, expected: int) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and expected == 1:
        return [payload]
    raise ValueError("Unexpected Open-Meteo multi-location response")


def fetch_weather_batch(url: str, day: str, source: str, batch: list[dict[str, Any]]):
    hourly_fields = "temperature_2m,precipitation_probability,rain,snowfall,wind_speed_10m,wind_gusts_10m,weather_code"
    params = {
        "hourly": hourly_fields,
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "auto",
        "timeformat": "unixtime",
    }
    if url == FORECAST_URL:
        params["forecast_days"] = 16
        cache_window = "rolling-forecast"
    else:
        # UTC grouping can straddle the checkpoint's local date; fetch a
        # three-day local window so US timezone offsets cannot clip arrival.
        local_day = date.fromisoformat(day)
        params["start_hour"] = f"{(local_day - timedelta(days=1)).isoformat()}T00:00"
        params["end_hour"] = f"{(local_day + timedelta(days=2)).isoformat()}T00:00"
        cache_window = day

    # Cache coordinates independently so overlapping routes reuse weather
    # even when their checkpoint batches contain different locations.
    cached_locations: list[dict[str, Any] | None] = []
    cache_keys: list[str] = []
    missing_entries: list[dict[str, Any]] = []
    for entry in batch:
        lon, lat = entry["checkpoint"]["coordinate"]
        key = "roadzilla:weather:{}:{}:{}:{}:{}".format(
            WEATHER_CACHE_VERSION, url.rsplit("/", 1)[-1], cache_window,
            f"{lat:.6f}", f"{lon:.6f}")
        cache_keys.append(key)
        cached = cache.get(key)
        if isinstance(cached, dict) and isinstance(cached.get("hourly"), dict):
            cached_locations.append(cached)
        else:
            cached_locations.append(None)
            missing_entries.append(entry)

    if not missing_entries:
        return batch, cached_locations, None

    params["latitude"] = ",".join(f"{e['checkpoint']['coordinate'][1]:.6f}" for e in missing_entries)
    params["longitude"] = ",".join(f"{e['checkpoint']['coordinate'][0]:.6f}" for e in missing_entries)
    try:
        response = requests.get(url, params=params, timeout=WEATHER_TIMEOUT)
        if not response.ok:
            raise requests.RequestException(f"Open-Meteo HTTP {response.status_code}")
        locations = _parse_api_locations(response.json(), len(missing_entries))
        if len(locations) != len(missing_entries):
            raise ValueError("Open-Meteo returned a mismatched location count")
        by_entry = {id(entry): location for entry, location in zip(missing_entries, locations)}
        result_locations = []
        for entry, cached, key in zip(batch, cached_locations, cache_keys):
            location = cached if cached is not None else by_entry[id(entry)]
            if cached is None and isinstance(location, dict) and isinstance(location.get("hourly"), dict):
                cache.set(key, location, WEATHER_CACHE_TTL_SECONDS)
            result_locations.append(location)
        return batch, result_locations, None
    except (requests.RequestException, ValueError, TypeError):
        # Keep valid cache hits usable if the provider fails for cache misses.
        return batch, cached_locations, "Weather provider did not return usable forecast data."



def _number(hourly: dict[str, Any], key: str, index: int) -> float | None:
    values = hourly.get(key)
    if not isinstance(values, list) or index >= len(values) or values[index] is None:
        return None
    try:
        value = float(values[index])
    except (TypeError, ValueError):
        return None
    return value if value == value and abs(value) != float("inf") else None

