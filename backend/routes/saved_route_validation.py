"""Validate saved route geometry before a weather-only refresh."""
from __future__ import annotations
from datetime import datetime
from math import isfinite
from typing import Any, Callable
from .request_validation import valid_coordinate

def prepare_weather_refresh(data: dict[str, Any], departure_from_local: Callable) -> tuple[list[dict] | None, str | None, float | None, int | None, dict | None, str | None]:
    """Validate saved route geometry and return normalized weather-only inputs."""
    routes = data.get("routes")
    if not isinstance(routes, list) or len(routes) != 3:
        return None, None, None, None, None, "Weather refresh requires exactly three saved route geometries."
    try:
        cargo_weight = float(data.get("cargoWeightLb"))
        interval_value = float(data.get("checkpointMiles"))
        if isinstance(data.get("cargoWeightLb"), bool) or isinstance(data.get("checkpointMiles"), bool):
            raise ValueError
        if not isfinite(cargo_weight) or not 0 <= cargo_weight <= 200000 or not interval_value.is_integer():
            raise ValueError
        interval_miles = int(interval_value)
        if interval_miles not in (10, 25, 50):
            raise ValueError
    except (TypeError, ValueError):
        return None, None, None, None, None, "Cargo weight or checkpoint interval is invalid."

    origin = data.get("origin")
    if (not valid_coordinate(origin, "latitude", -90, 90) or not valid_coordinate(origin, "longitude", -180, 180)) and isinstance(data.get("departureTime"), str):
        first_route = routes[0] if routes and isinstance(routes[0], dict) else {}
        first_coordinate = (first_route.get("coordinates") or [[None, None]])[0]
        if isinstance(first_coordinate, (list, tuple)) and len(first_coordinate) >= 2:
            try:
                origin = {"longitude": float(first_coordinate[0]), "latitude": float(first_coordinate[1])}
            except (TypeError, ValueError):
                origin = None
    if not valid_coordinate(origin, "latitude", -90, 90) or not valid_coordinate(origin, "longitude", -180, 180):
        return None, None, None, None, None, "Origin coordinates are required to resolve US local departure time."
    origin_coordinates = {"latitude": float(origin["latitude"]), "longitude": float(origin["longitude"])}

    departure_local, departure = data.get("departureLocal"), data.get("departureTime")
    if isinstance(departure_local, str):
        try:
            parsed, _zone = departure_from_local(departure_local, origin_coordinates)
            departure = parsed.isoformat().replace("+00:00", "Z")
        except ValueError as exc:
            return None, None, None, None, None, str(exc)
    elif isinstance(departure, str):
        try:
            parsed = datetime.fromisoformat(departure.replace("Z", "+00:00"))
        except ValueError:
            return None, None, None, None, None, "Departure time must be a valid ISO-8601 timestamp."
        if parsed.tzinfo is None:
            return None, None, None, None, None, "Departure time must include a timezone offset."
    else:
        return None, None, None, None, None, "Departure local time is required."

    normalized_routes = []
    for index, route in enumerate(routes, start=1):
        if not isinstance(route, dict):
            return None, None, None, None, None, "Saved route geometry is invalid."
        coordinates = route.get("coordinates")
        if not isinstance(coordinates, list) or len(coordinates) < 2 or len(coordinates) > 20000:
            return None, None, None, None, None, "Saved route geometry is invalid."
        valid_coordinates = []
        for coordinate in coordinates:
            if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
                return None, None, None, None, None, "Saved route coordinates are invalid."
            try:
                longitude, latitude = float(coordinate[0]), float(coordinate[1])
            except (TypeError, ValueError):
                return None, None, None, None, None, "Saved route coordinates are invalid."
            if not isfinite(longitude) or not isfinite(latitude) or not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
                return None, None, None, None, None, "Saved route coordinates are invalid."
            valid_coordinates.append([longitude, latitude])
        try:
            distance, duration = float(route.get("distanceMiles")), float(route.get("durationSeconds"))
        except (TypeError, ValueError):
            return None, None, None, None, None, "Saved route distance or duration is invalid."
        if not isfinite(distance) or not isfinite(duration) or distance <= 0 or duration <= 0:
            return None, None, None, None, None, "Saved route distance or duration is invalid."
        normalized_routes.append({
            "id": str(route.get("id") or f"route{index}"),
            "name": str(route.get("name") or f"Route {index}"),
            "description": str(route.get("description") or "Saved truck route"),
            "distanceMiles": distance,
            "durationSeconds": duration,
            "coordinates": valid_coordinates,
            "notices": route.get("notices") if isinstance(route.get("notices"), list) else [],
        })
    return normalized_routes, departure, cargo_weight, interval_miles, origin_coordinates, None

