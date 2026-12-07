"""HTTP endpoints for health, truck routing, and saved-route weather refresh."""
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .request_validation import prepare_route_request, prepare_weather_refresh, valid_coordinate as _valid_coordinate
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


@api_view(["POST"])
def route_request(request):
    normalized, departure, origin, error = prepare_route_request(request.data, departure_from_local)
    if error:
        return Response({"error": error}, status=400)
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

    weather = enrich_route_weather(result.get("routes", []), departure, normalized["checkpointMiles"], origin)
    result["weather"] = weather
    result["routeAnalysis"] = rank_routes(result.get("routes", []), normalized["cargoWeightLb"])
    if weather.get("status") != "available":
        warning = (
            "Weather data is partial or unavailable at some route checkpoints. "
            "Checkpoint weather is matched to estimated arrival time and is not a road-condition observation. "
            "Risk summaries and ranking use a transparent prototype cargo-weight/wind heuristic; they are not a safety model."
        )
    else:
        warning = (
            "Checkpoint weather is from Open-Meteo and matched to estimated arrival time; it is forecast guidance, not a road-condition observation. "
            "Risk summaries and ranking use a transparent prototype cargo-weight/wind heuristic; they are not a safety model."
        )
    result.setdefault("warnings", []).append(warning)
    return Response(result)


@api_view(["POST"])
def weather_refresh(request):
    """Refresh forecast/risk for saved route geometry without rerouting."""
    if not isinstance(request.data, dict):
        return Response({"error": "Request body must be a JSON object."}, status=400)
    routes, departure, cargo_weight, interval_miles, origin, error = prepare_weather_refresh(request.data, departure_from_local)
    if error:
        return Response({"error": error}, status=400)
    weather = enrich_route_weather(routes, departure, interval_miles, origin)
    route_analysis = rank_routes(routes, cargo_weight)
    return Response({"routes": routes, "weather": weather, "routeAnalysis": route_analysis})


@api_view(["POST"])
def route_geometry_request(request):
    """Return truck route geometry before the separate weather enrichment."""
    normalized, _departure, _origin, error = prepare_route_request(request.data, departure_from_local)
    if error:
        return Response({"error": error}, status=400)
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
    result["warnings"] = list(result.get("warnings", []))
    return Response(result)
