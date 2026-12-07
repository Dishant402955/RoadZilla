"""Pure weather/route math used by checkpoint forecast enrichment."""
from __future__ import annotations
from math import atan2, cos, radians, sin, sqrt
from typing import Any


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

