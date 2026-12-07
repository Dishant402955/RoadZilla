"""Generate route checkpoint locations and estimated arrival instants."""
from __future__ import annotations
from datetime import datetime, timedelta
from typing import Any
from .weather_math import _segment_miles, _coordinate_at
from .weather_time import timezone_for_coordinate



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
            try:
                checkpoint_timezone = timezone_for_coordinate(coordinate)
            except (ValueError, TypeError):
                checkpoint_timezone = "America/New_York"
            cp = {
                "id": index,
                "mile": int(round(mile)),
                "coordinate": coordinate,
                "timezone": checkpoint_timezone,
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

