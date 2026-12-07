"""Validate and normalize public route API request payloads."""
from __future__ import annotations
from datetime import datetime
from math import isfinite
from typing import Any, Callable


def valid_coordinate(value: Any, key: str, minimum: float, maximum: float) -> bool:
    if not isinstance(value, dict) or key not in value:
        return False
    try:
        number = float(value[key])
    except (TypeError, ValueError):
        return False
    return isfinite(number) and minimum <= number <= maximum


def prepare_route_request(data: Any, departure_from_local: Callable) -> tuple[dict | None, str | None, dict | None, str | None]:
    """Return normalized route inputs, UTC departure, origin, or a validation error."""
    if not isinstance(data, dict):
        return None, None, None, "Request body must be a JSON object."
    for place, label in ((data.get("origin"), "Origin"), (data.get("destination"), "Destination")):
        if not valid_coordinate(place, "latitude", -90, 90) or not valid_coordinate(place, "longitude", -180, 180):
            return None, None, None, f"{label} coordinates are invalid."
    try:
        raw_weight, raw_interval = data.get("cargoWeightLb"), data.get("checkpointMiles")
        if isinstance(raw_weight, bool) or isinstance(raw_interval, bool):
            raise ValueError
        cargo_weight, interval_number = float(raw_weight), float(raw_interval)
        if not interval_number.is_integer():
            raise ValueError
        checkpoint_miles = int(interval_number)
    except (TypeError, ValueError):
        return None, None, None, "Cargo weight and checkpoint interval must be numbers."
    if not isfinite(cargo_weight) or not 0 <= cargo_weight <= 200000:
        return None, None, None, "Cargo weight must be between 0 and 200,000 lb."
    if checkpoint_miles not in (10, 25, 50):
        return None, None, None, "Checkpoint interval must be 10, 25, or 50 miles."

    origin = {"latitude": float(data["origin"]["latitude"]), "longitude": float(data["origin"]["longitude"])}
    departure_local, departure = data.get("departureLocal"), data.get("departureTime")
    if isinstance(departure_local, str):
        try:
            parsed, _zone = departure_from_local(departure_local, origin)
            departure = parsed.isoformat().replace("+00:00", "Z")
        except ValueError as exc:
            return None, None, None, str(exc)
    elif isinstance(departure, str):
        try:
            parsed = datetime.fromisoformat(departure.replace("Z", "+00:00"))
        except ValueError:
            return None, None, None, "Departure time must be a valid ISO-8601 timestamp."
        if parsed.tzinfo is None:
            return None, None, None, "Departure time must include a timezone offset."
    else:
        return None, None, None, "Departure local time and origin coordinates are required."

    normalized = {
        "origin": origin,
        "destination": {"latitude": float(data["destination"]["latitude"]), "longitude": float(data["destination"]["longitude"])},
        "departureTime": departure,
        "cargoWeightLb": cargo_weight,
        "checkpointMiles": checkpoint_miles,
    }
    if normalized["origin"] == normalized["destination"]:
        return None, None, None, "Origin and destination coordinates must differ."
    return normalized, departure, origin, None



from .saved_route_validation import prepare_weather_refresh
