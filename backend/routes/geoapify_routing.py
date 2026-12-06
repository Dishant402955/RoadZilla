"""Server-side Geoapify truck routing and GeoJSON response normalization."""
from __future__ import annotations

import os
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests

GEOAPIFY_ENDPOINT = "https://api.geoapify.com/v1/routing"
REQUEST_TIMEOUT = (4, 18)
HEAVY_TRUCK_MAX_WEIGHT_KG = 40_000
ROUTE_TYPES = ("balanced", "short", "less_maneuvers", "avoid_tolls", "avoid_ferries", "avoid_highways")
TARGET_ROUTE_COUNT = 3
MAX_LOCATION_ALTERNATIVES = 12


class RoutingConfigurationError(Exception):
    pass


class RoutingProviderError(Exception):
    pass


class RoutingTimeoutError(Exception):
    pass


class RoutingRateLimitError(Exception):
    pass


def _route_coordinates(feature: dict[str, Any]) -> list[list[float]]:
    geometry = feature.get("geometry") or {}
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if geometry_type == "LineString" and isinstance(coordinates, list):
        points = coordinates
    elif geometry_type == "MultiLineString" and isinstance(coordinates, list):
        points = []
        for line in coordinates:
            if not isinstance(line, list):
                continue
            if points and line and points[-1] == line[0]:
                points.extend(line[1:])
            else:
                points.extend(line)
    else:
        raise ValueError("Unsupported GeoJSON route geometry")
    normalized = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            raise ValueError("Invalid GeoJSON coordinate")
        lon, lat = float(point[0]), float(point[1])
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("GeoJSON coordinate is out of range")
        normalized.append([lon, lat])
    if len(normalized) < 2:
        raise ValueError("Route geometry must contain at least two coordinates")
    return normalized


def _haversine_meters(a: list[float], b: list[float]) -> float:
    radius = 6_371_000.0
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = math.radians(b[0] - a[0])
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(value), math.sqrt(max(0.0, 1.0 - value)))


def _resample_route(coordinates: list[list[float]], samples: int = 32) -> list[list[float]]:
    cumulative = [0.0]
    for index in range(1, len(coordinates)):
        cumulative.append(cumulative[-1] + _haversine_meters(coordinates[index - 1], coordinates[index]))
    total = cumulative[-1]
    if total <= 0:
        return [coordinates[0]] * samples
    result = []
    segment = 1
    for sample in range(samples):
        target = total * sample / (samples - 1)
        while segment < len(cumulative) - 1 and cumulative[segment] < target:
            segment += 1
        start_distance, end_distance = cumulative[segment - 1], cumulative[segment]
        ratio = 0.0 if end_distance <= start_distance else (target - start_distance) / (end_distance - start_distance)
        start, end = coordinates[segment - 1], coordinates[segment]
        result.append([start[0] + (end[0] - start[0]) * ratio, start[1] + (end[1] - start[1]) * ratio])
    return result


def _routes_are_same_path(candidate: dict[str, Any], existing: dict[str, Any]) -> bool:
    # Compare equally spaced samples so provider vertex density changes do not
    # make the same road look like a new alternative.
    a = _resample_route(candidate["coordinates"])
    b = _resample_route(existing["coordinates"])
    distances = [_haversine_meters(point_a, point_b) for point_a, point_b in zip(a, b)]
    average_deviation = sum(distances) / len(distances)
    maximum_deviation = max(distances)
    return average_deviation < 1_000 and maximum_deviation < 5_000


def normalize_geoapify_response(payload: dict[str, Any], route_type: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Geoapify response must be a JSON object")
    features = payload.get("features")
    if not isinstance(features, list) or not features:
        message = payload.get("message")
        if message:
            raise RoutingProviderError("Geoapify could not calculate this truck route.")
        raise RoutingProviderError("Geoapify returned no route for this trip.")
    feature = features[0]
    properties = feature.get("properties") or {}
    coordinates = _route_coordinates(feature)
    distance_m = float(properties.get("distance", 0) or 0)
    duration_s = float(properties.get("time", 0) or 0)
    if distance_m <= 0 or duration_s <= 0:
        raise ValueError("Missing route distance or duration")
    names = {
        "balanced": "Balanced",
        "short": "Shortest",
        "less_maneuvers": "Fewer maneuvers",
        "avoid_tolls": "Avoid tolls",
        "avoid_ferries": "Avoid ferries",
        "avoid_highways": "Avoid highways",
    }
    return {
        "name": names.get(route_type, route_type),
        "description": f"Geoapify heavy-truck route · {names.get(route_type, route_type.lower())} preference",
        "distanceMiles": distance_m / 1609.344,
        "durationSeconds": duration_s,
        "coordinates": coordinates,
        "notices": [],
    }


def calculate_truck_routes(request_data: dict[str, Any]) -> dict[str, Any]:
    api_key = os.environ.get("GEOAPIFY_API_KEY", "").strip()
    if not api_key:
        raise RoutingConfigurationError("GEOAPIFY_API_KEY is not configured in the backend environment.")

    empty_weight_kg = float(os.environ.get("TRUCK_EMPTY_WEIGHT_KG", "14969"))
    gross_weight_kg = float(os.environ.get("TRUCK_GROSS_WEIGHT_KG", str(HEAVY_TRUCK_MAX_WEIGHT_KG)))
    current_weight_kg = float(os.environ.get(
        "TRUCK_CURRENT_WEIGHT_KG",
        str(empty_weight_kg + float(request_data["cargoWeightLb"]) * 0.45359237),
    ))
    if gross_weight_kg <= 0 or current_weight_kg <= 0 or empty_weight_kg < 0:
        raise RoutingConfigurationError("Truck weight configuration must contain positive kilogram values.")
    if gross_weight_kg > HEAVY_TRUCK_MAX_WEIGHT_KG:
        raise RoutingConfigurationError("Configured truck gross weight exceeds Geoapify's 40 metric tonne heavy_truck profile.")
    if current_weight_kg > gross_weight_kg or current_weight_kg > HEAVY_TRUCK_MAX_WEIGHT_KG:
        raise RoutingProviderError(
            "Estimated loaded truck weight exceeds the configured gross vehicle weight or Geoapify's 40 metric tonne "
            "heavy_truck profile. Reduce the payload or configure the correct vehicle profile."
        )

    origin = request_data["origin"]
    destination = request_data["destination"]
    waypoints = f"{origin['latitude']},{origin['longitude']}|{destination['latitude']},{destination['longitude']}"
    def fetch_strategy(route_type: str, avoid_location: list[float] | None = None) -> tuple[str, dict[str, Any] | None, Exception | None]:
        avoid_type = {"avoid_tolls": "tolls", "avoid_ferries": "ferries", "avoid_highways": "highways"}.get(route_type)
        params = {
            "waypoints": waypoints,
            "mode": "heavy_truck",
            "type": route_type if route_type in ("balanced", "short", "less_maneuvers") else "balanced",
            "units": "metric",
            "apiKey": api_key,
        }
        avoid_values = [avoid_type] if avoid_type else []
        if avoid_location:
            avoid_values.append(f"location:{avoid_location[1]},{avoid_location[0]}")
        if avoid_values:
            params["avoid"] = "|".join(avoid_values)
        try:
            response = requests.get(GEOAPIFY_ENDPOINT, params=params, timeout=REQUEST_TIMEOUT)
            if response.status_code in (401, 403):
                raise RoutingConfigurationError("Geoapify rejected the API key or Routing API permissions.")
            if response.status_code == 429:
                raise RoutingRateLimitError("Geoapify daily credits or rate limit reached. Try again later.")
            if response.status_code >= 500:
                raise RoutingProviderError("Geoapify routing service is temporarily unavailable.")
            if not response.ok:
                raise RoutingProviderError(f"Geoapify could not calculate this truck route (HTTP {response.status_code}).")
            try:
                route = normalize_geoapify_response(response.json(), route_type)
            except RoutingProviderError:
                return route_type, None, None
            except (ValueError, TypeError, KeyError) as exc:
                return route_type, None, RoutingProviderError("Geoapify returned an invalid route response.")
            return route_type, route, None
        except requests.Timeout:
            return route_type, None, RoutingTimeoutError("Geoapify routing request timed out. Try a shorter trip.")
        except requests.RequestException:
            return route_type, None, RoutingProviderError("Could not connect to Geoapify routing service.")
        except Exception as exc:
            return route_type, None, exc

    # First request normal preference variants in parallel. If they converge on
    # the same roads, make additional attempts that explicitly avoid a point on
    # an already-returned route. This asks the provider for a genuine detour
    # rather than cloning or relabeling a route.
    strategy_results: dict[str, tuple[dict[str, Any] | None, Exception | None]] = {}
    with ThreadPoolExecutor(max_workers=len(ROUTE_TYPES)) as executor:
        futures = {executor.submit(fetch_strategy, route_type): route_type for route_type in ROUTE_TYPES}
        for future in as_completed(futures):
            route_type, route, error = future.result()
            strategy_results[route_type] = (route, error)

    errors = [error for _, error in strategy_results.values() if error is not None]
    routes: list[dict[str, Any]] = []

    def add_unique(route: dict[str, Any] | None) -> bool:
        if route is None or any(_routes_are_same_path(route, existing) for existing in routes):
            return False
        routes.append(route)
        return True

    for route_type in ROUTE_TYPES:
        route, error = strategy_results.get(route_type, (None, None))
        if error is not None or route is None:
            continue
        add_unique(route)

    # Keep probing alternate road segments until three genuinely different
    # paths are found or the bounded provider-attempt budget is exhausted.
    attempts_used = 0
    attempted_points: set[tuple[float, float]] = set()
    while len(routes) < TARGET_ROUTE_COUNT and attempts_used < MAX_LOCATION_ALTERNATIVES:
        avoid_points: list[list[float]] = []
        for route in routes:
            coords = route["coordinates"]
            for fraction in (0.15, 0.35, 0.55, 0.75, 0.9):
                position = fraction * (len(coords) - 1)
                lower = int(math.floor(position))
                upper = int(math.ceil(position))
                blend = position - lower
                point = [
                    coords[lower][0] + (coords[upper][0] - coords[lower][0]) * blend,
                    coords[lower][1] + (coords[upper][1] - coords[lower][1]) * blend,
                ]
                key = (round(point[0], 5), round(point[1], 5))
                if key not in attempted_points:
                    attempted_points.add(key)
                    avoid_points.append(point)
        remaining = MAX_LOCATION_ALTERNATIVES - attempts_used
        avoid_points = avoid_points[:remaining]
        if not avoid_points:
            break
        attempts_used += len(avoid_points)
        with ThreadPoolExecutor(max_workers=min(6, len(avoid_points))) as executor:
            futures = {executor.submit(fetch_strategy, f"location_alternative_{attempts_used - len(avoid_points) + i + 1}", point): point
                       for i, point in enumerate(avoid_points)}
            for future in as_completed(futures):
                route_type, route, error = future.result()
                if error is not None:
                    errors.append(error)
                if route is not None:
                    route["name"] = "Road-avoidance alternative"
                    route["description"] = "Geoapify heavy-truck route · road-segment avoidance alternative"
                    add_unique(route)

    routes = routes[:TARGET_ROUTE_COUNT]
    for index, route in enumerate(routes, start=1):
        route["id"] = f"route{index}"

    if len(routes) < TARGET_ROUTE_COUNT:
        for error_type in (RoutingConfigurationError, RoutingRateLimitError, RoutingTimeoutError):
            matching = next((error for error in errors if isinstance(error, error_type)), None)
            if matching is not None:
                raise matching
        generic_error = next((error for error in errors if error is not None), None)
        if generic_error is not None:
            raise generic_error
        raise RoutingProviderError("Could not find three distinct truck routes for this trip. Try nearby endpoints or a different trip; the road network may not offer three viable alternatives.")
    return {
        "provider": "Geoapify Routing API",
        "vehicleProfile": {
            "description": "Geoapify's fixed heavy_truck profile (up to 40 metric tonnes, up to 4.1 m height); exact custom dimensions and axle loads are not applied.",
            "vehicleType": "heavy_truck",
            "grossWeightKg": gross_weight_kg,
            "currentWeightKg": current_weight_kg,
            "heightM": 4.1,
        },
        "routes": routes,
        "warnings": [
            "Geoapify uses a fixed heavy_truck profile, not your exact truck dimensions, axle load, or trailer configuration.",
            "Exactly three distinct route geometries are required. Additional road-segment avoidance requests are used when standard strategies overlap; the request fails rather than showing duplicate routes if three viable paths cannot be found.",
            "Check actual vehicle restrictions and local road conditions. This prototype is not certified navigation or a guarantee of legal passage.",
        ],
    }
