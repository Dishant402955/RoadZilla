from datetime import datetime
from math import isfinite

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .weather import enrich_route_weather
from .route_analysis import rank_routes
from .geoapify_routing import (
    RoutingConfigurationError,
    RoutingProviderError,
    RoutingRateLimitError,
    RoutingTimeoutError,
    calculate_truck_routes,
)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


def _valid_coordinate(value, key, minimum, maximum):
    if not isinstance(value, dict) or key not in value:
        return False
    try:
        number = float(value[key])
    except (TypeError, ValueError):
        return False
    return isfinite(number) and minimum <= number <= maximum


@api_view(["POST"])
def route_request(request):
    data = request.data
    if not isinstance(data, dict):
        return Response({"error": "Request body must be a JSON object."}, status=400)
    if not _valid_coordinate(data.get("origin"), "latitude", -90, 90) or not _valid_coordinate(data.get("origin"), "longitude", -180, 180):
        return Response({"error": "Origin coordinates are invalid."}, status=400)
    if not _valid_coordinate(data.get("destination"), "latitude", -90, 90) or not _valid_coordinate(data.get("destination"), "longitude", -180, 180):
        return Response({"error": "Destination coordinates are invalid."}, status=400)
    try:
        raw_weight = data.get("cargoWeightLb")
        raw_interval = data.get("checkpointMiles")
        if isinstance(raw_weight, bool) or isinstance(raw_interval, bool):
            raise ValueError
        cargo_weight = float(raw_weight)
        interval_number = float(raw_interval)
        if not interval_number.is_integer():
            raise ValueError
        checkpoint_miles = int(interval_number)
    except (TypeError, ValueError):
        return Response({"error": "Cargo weight and checkpoint interval must be numbers."}, status=400)
    if not isfinite(cargo_weight) or cargo_weight < 0 or cargo_weight > 200000:
        return Response({"error": "Cargo weight must be between 0 and 200,000 lb."}, status=400)
    if checkpoint_miles not in (10, 25, 50):
        return Response({"error": "Checkpoint interval must be 10, 25, or 50 miles."}, status=400)
    departure = data.get("departureTime")
    if not isinstance(departure, str):
        return Response({"error": "Departure time is required as an ISO-8601 timestamp."}, status=400)
    try:
        parsed = datetime.fromisoformat(departure.replace("Z", "+00:00"))
    except ValueError:
        return Response({"error": "Departure time must be a valid ISO-8601 timestamp."}, status=400)
    if parsed.tzinfo is None:
        return Response({"error": "Departure time must include a timezone offset."}, status=400)

    normalized = {
        "origin": {"latitude": float(data["origin"]["latitude"]), "longitude": float(data["origin"]["longitude"])},
        "destination": {"latitude": float(data["destination"]["latitude"]), "longitude": float(data["destination"]["longitude"])},
        "departureTime": departure,
        "cargoWeightLb": cargo_weight,
        "checkpointMiles": checkpoint_miles,
    }
    if normalized["origin"] == normalized["destination"]:
        return Response({"error": "Origin and destination coordinates must differ."}, status=400)
    try:
        result = calculate_truck_routes(normalized)
    except RoutingConfigurationError as exc:
        return Response({"error": str(exc)}, status=503)
    except RoutingTimeoutError as exc:
        return Response({"error": str(exc)}, status=504)
    except RoutingRateLimitError as exc:
        return Response({"error": str(exc)}, status=429)
    except RoutingProviderError as exc:
        return Response({"error": str(exc)}, status=502)
    weather = enrich_route_weather(result.get("routes", []), departure, checkpoint_miles)
    result["weather"] = weather
    result["routeAnalysis"] = rank_routes(result.get("routes", []), cargo_weight)
    if weather.get("status") != "available":
        result.setdefault("warnings", []).append(
            "Weather data is partial or unavailable at some route checkpoints. Checkpoint weather is matched to estimated arrival time and is not a road-condition observation. Risk summaries and ranking use a transparent prototype cargo-weight/wind heuristic; they are not a safety model."
        )
    else:
        result.setdefault("warnings", []).append(
            "Checkpoint weather is from Open-Meteo and matched to estimated arrival time; it is forecast guidance, not a road-condition observation. Risk summaries and ranking use a transparent prototype cargo-weight/wind heuristic; they are not a safety model."
        )
    return Response(result)
