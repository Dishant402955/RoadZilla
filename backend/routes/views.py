"""HTTP endpoints for health, truck routing, and saved-route weather refresh."""
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.http import StreamingHttpResponse
import json
import queue
import threading
from concurrent.futures import ThreadPoolExecutor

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


@api_view(["POST"])
def route_stream(request):
    """Stream route geometry as it qualifies and checkpoint weather as it arrives."""
    normalized, departure, origin, error = prepare_route_request(request.data, departure_from_local)
    if error:
        return Response({"error": error}, status=400)

    events: queue.Queue[dict | None] = queue.Queue()

    def produce():
        weather_jobs = {}
        weather_routes = {}
        try:
            with ThreadPoolExecutor(max_workers=3) as weather_executor:
                def weather_ready(route_id, future):
                    try:
                        weather = future.result()
                    except Exception:
                        weather = {"status": "unavailable", "message": "Weather enrichment failed."}
                    events.put({"type": "weather", "route": weather_routes[route_id], "weather": weather})

                def route_ready(route):
                    events.put({"type": "route", "route": route})
                    route_copy = dict(route)
                    weather_routes[route["id"]] = route_copy
                    future = weather_executor.submit(
                        enrich_route_weather, [route_copy], departure, normalized["checkpointMiles"], origin
                    )
                    weather_jobs[route["id"]] = future
                    future.add_done_callback(lambda completed, route_id=route["id"]: weather_ready(route_id, completed))

                result = calculate_truck_routes(normalized, on_route=route_ready)
                for future in weather_jobs.values():
                    future.result()
                result["routes"] = [weather_routes[route["id"]] for route in result.get("routes", [])]
                result["routeAnalysis"] = rank_routes(result.get("routes", []), normalized["cargoWeightLb"])
                events.put({"type": "complete", "result": result})
        except RoutingConfigurationError as exc:
            events.put({"type": "error", "error": str(exc), "status": 503})
        except RoutingTimeoutError as exc:
            events.put({"type": "error", "error": str(exc), "status": 504})
        except RoutingRateLimitError as exc:
            events.put({"type": "error", "error": str(exc), "status": 429})
        except RoutingProviderError as exc:
            events.put({"type": "error", "error": str(exc), "status": 502})
        except Exception:
            events.put({"type": "error", "error": "Route streaming failed unexpectedly.", "status": 500})
        finally:
            events.put(None)

    threading.Thread(target=produce, daemon=True).start()

    def stream():
        while True:
            item = events.get()
            if item is None:
                break
            yield f"data: {json.dumps(item, separators=(',', ':'))}\n\n"

    response = StreamingHttpResponse(stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache, no-transform"
    response["X-Accel-Buffering"] = "no"
    return response
