"""Apply fetched Open-Meteo hourly series to checkpoint weather records."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any
from .weather_time import _nearest_hour_index
from .weather_provider import _number
from .weather_math import _weather_description, _risk_level

def apply_weather_batch_results(batch_results: list[Any], now: datetime, origin_timezone: str) -> bool:
    provider_failed = False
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
            zone_name = location.get("timezone") or origin_timezone
            cp["timezone"] = zone_name
            try:
                ZoneInfo(zone_name)
            except ZoneInfoNotFoundError:
                zone_name = origin_timezone
                cp["timezone"] = zone_name
            index = _nearest_hour_index(times, entry["arrival"], zone_name)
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
                forecast_index = _nearest_hour_index(times, target, zone_name)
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

    return provider_failed
