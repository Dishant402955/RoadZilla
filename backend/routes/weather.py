"""Open-Meteo checkpoint weather forecasts and route checkpoint generation."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from math import atan2, cos, radians, sin, sqrt
from typing import Any

import requests
from django.core.cache import cache

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
WEATHER_TIMEOUT = (3, 12)
MAX_LOCATIONS_PER_REQUEST = 25
WEATHER_CACHE_TTL_SECONDS = 30 * 60
WEATHER_CACHE_VERSION = "v1"


def _segment_miles(a: list[float], b: list[float]) -> float:
    lat1, lat2 = radians(a[1]), radians(b[1])
    dlat, dlon = radians(b[1] - a[1]), radians(b[0] - a[0])
    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 3958.8 * 2 * atan2(sqrt(h), sqrt(max(0.0, 1.0 - h)))


def _coordinate_at(coordinates: list[list[float]], cumulative: list[float], target: float) -> list[float]:
    for index in range(1, len(cumulative)):
        if cumulative[index] >= target:
            span = cumulative[index] - cumulative[index - 1]
            fraction = (target - cumulative[index - 1]) / span if span > 0 else 0.0
            return [
                coordinates[index - 1][0] + (coordinates[index][0] - coordinates[index - 1][0]) * fraction,
                coordinates[index - 1][1] + (coordinates[index][1] - coordinates[index - 1][1]) * fraction,
            ]
    return coordinates[-1]


def _weather_description(code: Any) -> str:
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "Weather conditions unavailable"
    if code == 0:
        return "Clear"
    if code in (1, 2, 3):
        return {1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast"}[code]
    if code in (45, 48):
        return "Fog"
    if code in (51, 53, 55, 56, 57):
        return "Drizzle or freezing drizzle"
    if code in (61, 63, 65, 66, 67):
        return "Rain or freezing rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow or snow showers"
    if code in (80, 81, 82):
        return "Rain showers"
    if code in (95, 96, 99):
        return "Thunderstorm"
    return "Mixed weather"


def _risk_level(wind_mph: float | None, rain_in: float | None, snow_in: float | None) -> str:
    # Use gusts when available; these conservative thresholds are project-defined screening,
    # not official road closure guidance.
    wind = wind_mph if wind_mph is not None else 0.0
    rain = rain_in if rain_in is not None else 0.0
    snow = snow_in if snow_in is not None else 0.0
    if wind >= 55 or rain > 1.0 or snow > 3.0:
        return "No Travel"
    if wind >= 45 or rain >= 0.5 or snow >= 2.0:
        return "Severe"
    if wind >= 35 or rain >= 0.25 or snow >= 1.0:
        return "High"
    if wind >= 25 or rain >= 0.10 or snow >= 0.5:
        return "Moderate"
    return "Low"


def _make_checkpoint_shells(routes: list[dict[str, Any]], departure: datetime, interval_miles: int) -> list[dict[str, Any]]:
    checkpoints: list[dict[str, Any]] = []
    for route in routes:
        coords = route.get("coordinates") or []
        distance = float(route.get("distanceMiles") or 0)
        duration_seconds = float(route.get("durationSeconds") or 0)
        if len(coords) < 2 or distance <= 0 or duration_seconds <= 0:
            route["checkpoints"] = []
            route["weatherSource"] = "Open-Meteo"
            continue
        cumulative = [0.0]
        for i in range(1, len(coords)):
            cumulative.append(cumulative[-1] + _segment_miles(coords[i - 1], coords[i]))
        geometry_distance = cumulative[-1]
        if geometry_distance <= 0:
            route["checkpoints"] = []
            continue
        targets = list(range(interval_miles, int(distance), interval_miles))
        if not targets or distance - targets[-1] > interval_miles * 0.35:
            targets.append(distance)
        route_checkpoints = []
        for index, mile in enumerate(targets, start=1):
            coordinate = _coordinate_at(coords, cumulative, mile * geometry_distance / distance)
            arrival = departure + timedelta(seconds=duration_seconds * mile / distance)
            cp = {
                "id": index,
                "mile": int(round(mile)),
                "coordinate": coordinate,
                "arrivalTime": arrival.isoformat().replace("+00:00", "Z"),
                "weatherAvailable": False,
                "weatherSource": None,
                "weatherDescription": "Forecast unavailable",
                "windMph": None,
                "windGustMph": None,
                "rainInPerHour": None,
                "snowInPerHour": None,
                "temperatureF": None,
                "precipitationProbability": None,
                "weatherCode": None,
                "risk": None,
                "weatherError": None,
                "hourlyForecast": [],
            }
            route_checkpoints.append(cp)
            checkpoints.append({"route": route, "checkpoint": cp, "arrival": arrival})
        route["checkpoints"] = route_checkpoints
        route["weatherSource"] = "Open-Meteo"
    return checkpoints


def _forecast_source(arrival: datetime, now: datetime) -> tuple[str | None, str | None]:
    day = arrival.date()
    today = now.date()
    if day >= today and day <= today + timedelta(days=15) and arrival >= now - timedelta(hours=1):
        return FORECAST_URL, "Forecast"
    if date(2022, 1, 1) <= day < today or arrival < now - timedelta(hours=1):
        return HISTORICAL_FORECAST_URL, "Archived forecast"
    return None, None


def _parse_api_locations(payload: Any, expected: int) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and expected == 1:
        return [payload]
    raise ValueError("Unexpected Open-Meteo multi-location response")


def _nearest_hour_index(times: list[str], arrival: datetime) -> int | None:
    best_index = None
    best_delta = None
    for index, value in enumerate(times):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            delta = abs((parsed.astimezone(timezone.utc) - arrival).total_seconds())
        except (TypeError, ValueError):
            continue
        if best_delta is None or delta < best_delta:
            best_delta, best_index = delta, index
    # Don't assign a forecast more than 90 minutes away from the estimated arrival.
    return best_index if best_delta is not None and best_delta <= 90 * 60 else None


def _number(hourly: dict[str, Any], key: str, index: int) -> float | None:
    values = hourly.get(key)
    if not isinstance(values, list) or index >= len(values) or values[index] is None:
        return None
    try:
        value = float(values[index])
    except (TypeError, ValueError):
        return None
    return value if value == value and abs(value) != float("inf") else None


def enrich_route_weather(routes: list[dict[str, Any]], departure_time: str, interval_miles: int) -> dict[str, Any]:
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

    def fetch_weather_batch(url: str, day: str, source: str, batch: list[dict[str, Any]]):
        hourly_fields = "temperature_2m,precipitation_probability,rain,snowfall,wind_speed_10m,wind_gusts_10m,weather_code"
        params = {
            "hourly": hourly_fields,
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
        }
        if url == FORECAST_URL:
            params["forecast_days"] = 16
            cache_window = "rolling-forecast"
        else:
            params["start_hour"] = f"{day}T00:00"
            params["end_hour"] = f"{(date.fromisoformat(day) + timedelta(days=1)).isoformat()}T00:00"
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

    for batch, locations, batch_error in batch_results:
        if batch_error:
            provider_failed = True
        locations = locations or [None] * len(batch)
        for entry, location in zip(batch, locations):
            cp = entry["checkpoint"]
            if location is None:
                cp["weatherError"] = batch_error or "Weather provider did not return usable forecast data."
                continue
            source = cp.get("weatherSource")
            hourly = location.get("hourly") if isinstance(location, dict) else None
            times = hourly.get("time") if isinstance(hourly, dict) else None
            if not isinstance(times, list):
                cp["weatherError"] = "Hourly forecast data is unavailable for this checkpoint."
                provider_failed = True
                continue
            index = _nearest_hour_index(times, entry["arrival"])
            if index is None:
                cp["weatherError"] = "No hourly forecast close to the estimated arrival time."
                continue
            # Preserve a 49-point rolling forecast for the interactive 0-48h
            # map timeline. Values are checkpoint-specific; absent hours stay
            # explicitly unavailable instead of being filled with safe values.
            forecast_start = now.replace(minute=0, second=0, microsecond=0)
            hourly_forecast = []
            for offset in range(49):
                target = forecast_start + timedelta(hours=offset)
                forecast_index = _nearest_hour_index(times, target)
                if forecast_index is None:
                    hourly_forecast.append({"offsetHours": offset, "time": target.isoformat().replace("+00:00", "Z"), "weatherAvailable": False, "risk": None})
                    continue
                forecast_wind = _number(hourly, "wind_speed_10m", forecast_index)
                forecast_gust = _number(hourly, "wind_gusts_10m", forecast_index)
                forecast_rain = _number(hourly, "rain", forecast_index)
                forecast_snow_cm = _number(hourly, "snowfall", forecast_index)
                forecast_snow = forecast_snow_cm / 2.54 if forecast_snow_cm is not None else None
                forecast_code = _number(hourly, "weather_code", forecast_index)
                has_weather = any(value is not None for value in (forecast_wind, forecast_gust, forecast_rain, forecast_snow, forecast_code))
                hourly_forecast.append({
                    "offsetHours": offset,
                    "time": target.isoformat().replace("+00:00", "Z"),
                    "weatherAvailable": has_weather,
                    "weatherDescription": _weather_description(forecast_code),
                    "windMph": forecast_wind,
                    "windGustMph": forecast_gust,
                    "rainInPerHour": forecast_rain,
                    "snowInPerHour": forecast_snow,
                    "temperatureF": _number(hourly, "temperature_2m", forecast_index),
                    "precipitationProbability": _number(hourly, "precipitation_probability", forecast_index),
                    "weatherCode": int(forecast_code) if forecast_code is not None else None,
                    "risk": _risk_level(forecast_gust if forecast_gust is not None else forecast_wind, forecast_rain, forecast_snow) if has_weather else None,
                })
            cp["hourlyForecast"] = hourly_forecast

            wind = _number(hourly, "wind_speed_10m", index)
            gust = _number(hourly, "wind_gusts_10m", index)
            rain = _number(hourly, "rain", index)
            snowfall_cm = _number(hourly, "snowfall", index)
            snow_inches = snowfall_cm / 2.54 if snowfall_cm is not None else None
            code = _number(hourly, "weather_code", index)
            has_weather = any(value is not None for value in (wind, gust, rain, snow_inches, code))
            cp.update({
                "weatherAvailable": has_weather,
                "weatherSource": source,
                "weatherDescription": _weather_description(code) if has_weather else "Weather conditions unavailable",
                "windMph": wind,
                "windGustMph": gust,
                "rainInPerHour": rain,
                "snowInPerHour": snow_inches,
                "temperatureF": _number(hourly, "temperature_2m", index),
                "precipitationProbability": _number(hourly, "precipitation_probability", index),
                "weatherCode": int(code) if code is not None else None,
                "risk": _risk_level(gust if gust is not None else wind, rain, snow_inches) if has_weather else None,
                "weatherError": None if has_weather else "Weather values are unavailable for this checkpoint.",
            })

    # Fetch a separate live/current snapshot for each checkpoint. The arrival
    # forecast above may be historical or future; current conditions always use
    # the live forecast endpoint and are displayed separately in the map popup.
    current_fields = "temperature_2m,precipitation,rain,showers,snowfall,wind_speed_10m,wind_gusts_10m,weather_code"
    for offset in range(0, len(entries), MAX_LOCATIONS_PER_REQUEST):
        batch = entries[offset:offset + MAX_LOCATIONS_PER_REQUEST]
        if not batch:
            continue
        params = {
            "latitude": ",".join(f"{e['checkpoint']['coordinate'][1]:.6f}" for e in batch),
            "longitude": ",".join(f"{e['checkpoint']['coordinate'][0]:.6f}" for e in batch),
            "current": current_fields,
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
        }
        try:
            response = requests.get(FORECAST_URL, params=params, timeout=WEATHER_TIMEOUT)
            if not response.ok:
                raise requests.RequestException(f"Open-Meteo HTTP {response.status_code}")
            locations = _parse_api_locations(response.json(), len(batch))
            if len(locations) != len(batch):
                raise ValueError("Open-Meteo returned a mismatched current-weather location count")
            for entry, location in zip(batch, locations):
                current = location.get("current") if isinstance(location, dict) else None
                if not isinstance(current, dict):
                    continue
                cp = entry["checkpoint"]
                wind = _number(current, "wind_speed_10m", 0) if isinstance(current.get("wind_speed_10m"), list) else current.get("wind_speed_10m")
                gust = _number(current, "wind_gusts_10m", 0) if isinstance(current.get("wind_gusts_10m"), list) else current.get("wind_gusts_10m")
                rain = current.get("rain")
                showers = current.get("showers")
                precipitation = current.get("precipitation")
                rain_value = float(rain if rain is not None else showers if showers is not None else precipitation) if any(v is not None for v in (rain, showers, precipitation)) else None
                snow_cm = current.get("snowfall")
                snow_inches = float(snow_cm) / 2.54 if snow_cm is not None else None
                code = current.get("weather_code")
                try:
                    code = int(code) if code is not None else None
                except (TypeError, ValueError):
                    code = None
                try:
                    wind = float(wind) if wind is not None else None
                    gust = float(gust) if gust is not None else None
                    temperature = float(current.get("temperature_2m")) if current.get("temperature_2m") is not None else None
                except (TypeError, ValueError):
                    wind, gust, temperature = None, None, None
                has_current = any(v is not None for v in (wind, gust, rain_value, snow_inches, code, temperature))
                cp["currentWeather"] = {
                    "weatherAvailable": has_current,
                    "time": current.get("time"),
                    "weatherDescription": _weather_description(code) if has_current else "Current conditions unavailable",
                    "temperatureF": temperature,
                    "windMph": wind,
                    "windGustMph": gust,
                    "rainInPerHour": rain_value,
                    "snowInPerHour": snow_inches,
                    "weatherCode": code,
                    "risk": _risk_level(gust if gust is not None else wind, rain_value, snow_inches) if has_current else None,
                }
        except (requests.RequestException, ValueError, TypeError):
            # Current observations are supplemental. Keep the arrival forecast
            # usable even if this additional request fails.
            for entry in batch:
                entry["checkpoint"]["currentWeather"] = {"weatherAvailable": False, "weatherDescription": "Current conditions unavailable"}

    available = sum(1 for entry in entries if entry["checkpoint"].get("weatherAvailable"))
    forecast_start = now.replace(minute=0, second=0, microsecond=0)
    return {
        "provider": "Open-Meteo",
        "forecastStartTime": forecast_start.isoformat().replace("+00:00", "Z"),
        "status": "available" if available == len(entries) and entries else "partial" if available else "unavailable",
        "availableCheckpoints": available,
        "totalCheckpoints": len(entries),
        "message": "Weather is matched to the nearest hourly forecast using estimated arrival times. Forecasts are not road-condition observations." if available else "Weather forecasts could not be retrieved for these checkpoints.",
        "providerFailure": provider_failed,
    }
