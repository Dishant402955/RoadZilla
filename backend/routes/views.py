from datetime import datetime
from math import isfinite

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .weather import enrich_route_weather, departure_from_local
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
    departure_local = data.get("departureLocal")
    departure = data.get("departureTime")
    origin_coordinates = {"latitude": float(data["origin"]["latitude"]), "longitude": float(data["origin"]["longitude"])}
    if isinstance(departure_local, str):
        try:
            parsed, origin_timezone = departure_from_local(departure_local, origin_coordinates)
            departure = parsed.isoformat().replace("+00:00", "Z")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
    elif isinstance(departure, str):
        try:
            parsed = datetime.fromisoformat(departure.replace("Z", "+00:00"))
        except ValueError:
            return Response({"error": "Departure time must be a valid ISO-8601 timestamp."}, status=400)
        if parsed.tzinfo is None:
            return Response({"error": "Departure time must include a timezone offset."}, status=400)
        origin_timezone = None
    else:
        return Response({"error": "Departure local time and origin coordinates are required."}, status=400)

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
    weather = enrich_route_weather(result.get("routes", []), departure, checkpoint_miles, origin_coordinates)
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


@api_view(["POST"])
def weather_refresh(request):
    """Refresh forecast/risk for saved route geometry without rerouting."""
    data = request.data
    if not isinstance(data, dict):
        return Response({"error": "Request body must be a JSON object."}, status=400)
    routes = data.get("routes")
    if not isinstance(routes, list) or len(routes) != 3:
        return Response({"error": "Weather refresh requires exactly three saved route geometries."}, status=400)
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
        return Response({"error": "Cargo weight or checkpoint interval is invalid."}, status=400)
    origin = data.get("origin")
    if (not _valid_coordinate(origin, "latitude", -90, 90) or not _valid_coordinate(origin, "longitude", -180, 180)) and isinstance(data.get("departureTime"), str):
        # Compatibility for existing saved records with an absolute timestamp:
        # use the first saved route coordinate as the timezone reference.
        first_route = routes[0] if routes and isinstance(routes[0], dict) else {}
        first_coordinate = (first_route.get("coordinates") or [[None, None]])[0]
        if isinstance(first_coordinate, (list, tuple)) and len(first_coordinate) >= 2:
            try:
                origin = {"longitude": float(first_coordinate[0]), "latitude": float(first_coordinate[1])}
            except (TypeError, ValueError):
                origin = None
    if not _valid_coordinate(origin, "latitude", -90, 90) or not _valid_coordinate(origin, "longitude", -180, 180):
        return Response({"error": "Origin coordinates are required to resolve US local departure time."}, status=400)
    origin_coordinates = {"latitude": float(origin["latitude"]), "longitude": float(origin["longitude"])}
    departure_local = data.get("departureLocal")
    departure = data.get("departureTime")
    if isinstance(departure_local, str):
        try:
            parsed, origin_timezone = departure_from_local(departure_local, origin_coordinates)
            departure = parsed.isoformat().replace("+00:00", "Z")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
    elif isinstance(departure, str):
        try:
            parsed = datetime.fromisoformat(departure.replace("Z", "+00:00"))
        except ValueError:
            return Response({"error": "Departure time must be a valid ISO-8601 timestamp."}, status=400)
        if parsed.tzinfo is None:
            return Response({"error": "Departure time must include a timezone offset."}, status=400)
    else:
        return Response({"error": "Departure local time is required."}, status=400)

    normalized_routes = []
    for index, route in enumerate(routes, start=1):
        if not isinstance(route, dict):
            return Response({"error": "Saved route geometry is invalid."}, status=400)
        coordinates = route.get("coordinates")
        if not isinstance(coordinates, list) or len(coordinates) < 2 or len(coordinates) > 20000:
            return Response({"error": "Saved route geometry is invalid."}, status=400)
        valid_coordinates = []
        for coordinate in coordinates:
            if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
                return Response({"error": "Saved route coordinates are invalid."}, status=400)
            try:
                longitude, latitude = float(coordinate[0]), float(coordinate[1])
            except (TypeError, ValueError):
                return Response({"error": "Saved route coordinates are invalid."}, status=400)
            if not isfinite(longitude) or not isfinite(latitude) or not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
                return Response({"error": "Saved route coordinates are invalid."}, status=400)
            valid_coordinates.append([longitude, latitude])
        try:
            distance = float(route.get("distanceMiles"))
            duration_seconds = float(route.get("durationSeconds"))
        except (TypeError, ValueError):
            return Response({"error": "Saved route distance or duration is invalid."}, status=400)
        if not isfinite(distance) or not isfinite(duration_seconds) or distance <= 0 or duration_seconds <= 0:
            return Response({"error": "Saved route distance or duration is invalid."}, status=400)
        normalized_routes.append({
            "id": str(route.get("id") or f"route{index}"),
            "name": str(route.get("name") or f"Route {index}"),
            "description": str(route.get("description") or "Saved truck route"),
            "distanceMiles": distance,
            "durationSeconds": duration_seconds,
            "coordinates": valid_coordinates,
            "notices": route.get("notices") if isinstance(route.get("notices"), list) else [],
        })

    weather = enrich_route_weather(normalized_routes, departure, interval_miles, origin_coordinates)
    route_analysis = rank_routes(normalized_routes, cargo_weight)
    return Response({"routes": normalized_routes, "weather": weather, "routeAnalysis": route_analysis})
