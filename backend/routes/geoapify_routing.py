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
MAX_LOCATION_ALTERNATIVES = 60
CHECKPOINT_MATCH_RADIUS_METERS = 4_828.0  # 3 miles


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


def _point_at_fraction(coordinates: list[list[float]], fraction: float) -> list[float]:
    """Return a point at a fraction of actual route length, not vertex count."""
    cumulative = [0.0]
    for index in range(1, len(coordinates)):
        cumulative.append(cumulative[-1] + _haversine_meters(coordinates[index - 1], coordinates[index]))
    total = cumulative[-1]
    if total <= 0:
        return coordinates[0][:]
    target = max(0.0, min(1.0, fraction)) * total
    for index in range(1, len(cumulative)):
        if cumulative[index] >= target:
            span = cumulative[index] - cumulative[index - 1]
            ratio = (target - cumulative[index - 1]) / span if span > 0 else 0.0
            a, b = coordinates[index - 1], coordinates[index]
            return [a[0] + (b[0] - a[0]) * ratio, a[1] + (b[1] - a[1]) * ratio]
    return coordinates[-1][:]


def _point_to_segment_meters(point: list[float], start: list[float], end: list[float]) -> float:
    """Approximate point-to-road-segment distance in a local metric plane."""
    lat0 = math.radians(point[1])
    meters_per_lon = 111_320.0 * max(0.01, math.cos(lat0))
    meters_per_lat = 110_540.0
    px, py = 0.0, 0.0
    ax = (start[0] - point[0]) * meters_per_lon
    ay = (start[1] - point[1]) * meters_per_lat
    bx = (end[0] - point[0]) * meters_per_lon
    by = (end[1] - point[1]) * meters_per_lat
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    if length_squared <= 1e-9:
        return math.hypot(ax - px, ay - py)
    fraction = max(0.0, min(1.0, -(ax * dx + ay * dy) / length_squared))
    return math.hypot(ax + fraction * dx, ay + fraction * dy)


def _checkpoint_positions(route: dict[str, Any], interval_miles: float) -> list[list[float]]:
    coordinates = route.get("coordinates") or []
    distance = float(route.get("distanceMiles") or 0.0)
    if len(coordinates) < 2 or distance <= 0 or interval_miles <= 0:
        return []
    # Compare mileage-spaced route checkpoints, excluding the shared origin.
    # On short trips, adapt the comparison interval to retain at least four
    # interior/end samples; otherwise a single shared destination would make
    # every alternative impossible to distinguish mathematically.
    effective_interval = min(interval_miles, distance / 4.0)
    miles: list[float] = []
    current = effective_interval
    while current < distance:
        miles.append(current)
        current += effective_interval
    if not miles or distance - miles[-1] > effective_interval * 0.35:
        miles.append(distance)
    return [_point_at_fraction(coordinates, mile / distance) for mile in miles]


def _checkpoint_difference_ratio(route: dict[str, Any], other: dict[str, Any], interval_miles: float) -> float:
    """Fraction of route checkpoints more than 3 mi from the other road path."""
    checkpoints = _checkpoint_positions(route, interval_miles)
    other_coordinates = other.get("coordinates") or []
    if not checkpoints or len(other_coordinates) < 2:
        return 0.0
    # Resample to a bounded polyline for predictable cost while preserving road
    # corridor shape; point-to-segment distance avoids vertex-density bias.
    road = _resample_route(other_coordinates, samples=256)
    segments = list(zip(road, road[1:]))
    different = 0
    for checkpoint in checkpoints:
        nearest = min(_point_to_segment_meters(checkpoint, a, b) for a, b in segments)
        if nearest > CHECKPOINT_MATCH_RADIUS_METERS:
            different += 1
    return different / len(checkpoints)


def _checkpoint_difference_count(route: dict[str, Any], other: dict[str, Any], interval_miles: float) -> int:
    """Count this route's checkpoints outside the other route's road corridor."""
    checkpoints = _checkpoint_positions(route, interval_miles)
    other_coordinates = other.get("coordinates") or []
    if not checkpoints or len(other_coordinates) < 2:
        return 0
    road = _resample_route(other_coordinates, samples=256)
    segments = list(zip(road, road[1:]))
    return sum(
        min(_point_to_segment_meters(checkpoint, a, b) for a, b in segments)
        > CHECKPOINT_MATCH_RADIUS_METERS
        for checkpoint in checkpoints
    )


def _routes_have_checkpoint_difference(
    route: dict[str, Any], other: dict[str, Any], interval_miles: float,
) -> bool:
    """Use actual checkpoint counts, not a fixed percentage that forces detours."""
    return (
        _checkpoint_difference_count(route, other, interval_miles) >= 1
        and _checkpoint_difference_count(other, route, interval_miles) >= 1
    )


def _routes_are_same_path(candidate: dict[str, Any], existing: dict[str, Any]) -> bool:
    # Compare equally spaced samples so provider vertex density changes do not
    # make the same road look like a new alternative.
    a = _resample_route(candidate["coordinates"])
    b = _resample_route(existing["coordinates"])
    distances = [_haversine_meters(point_a, point_b) for point_a, point_b in zip(a, b)]
    average_deviation = sum(distances) / len(distances)
    maximum_deviation = max(distances)
    # A route is only distinct when it follows a meaningfully different road
    # corridor for a substantial part of the journey. A small local detour or
    # a changed checkpoint must not qualify as an alternative.
    materially_divergent = sum(distance > 1_500 for distance in distances) / len(distances)
    return average_deviation < 1_500 or materially_divergent < 0.22 or maximum_deviation < 4_000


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
    def fetch_strategy(route_type: str, avoid_location: list[float] | list[list[float]] | None = None) -> tuple[str, dict[str, Any] | None, Exception | None]:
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
            locations = avoid_location
            if isinstance(locations[0], (int, float)):
                locations = [locations]
            avoid_values.extend(
                f"location:{point[1]},{point[0]}"
                for point in locations
            )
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
    checkpoint_interval = float(request_data.get("checkpointMiles", 25))
    if checkpoint_interval not in (10.0, 25.0, 50.0):
        checkpoint_interval = 25.0

    def add_unique(route: dict[str, Any] | None) -> bool:
        if route is None:
            return False
        for existing in routes:
            if _routes_are_same_path(route, existing):
                return False
            if not _routes_have_checkpoint_difference(route, existing, checkpoint_interval):
                return False
        routes.append(route)
        return True

    for route_type in ROUTE_TYPES:
        route, error = strategy_results.get(route_type, (None, None))
        if error is not None or route is None:
            continue
        add_unique(route)

    # Probe alternative corridors in small batches. Each candidate must pass
    # full-path geometry dedupe and at least one distinct checkpoint against
    # every already-selected route. Stop early
    # once three qualified routes exist to avoid burning unnecessary API calls.
    attempts_used = 0
    attempted_points: set[tuple[tuple[float, float], ...]] = set()
    while len(routes) < TARGET_ROUTE_COUNT and attempts_used < MAX_LOCATION_ALTERNATIVES:
        avoid_points: list[list[list[float]]] = []
        # Work backward from the most recently selected route (route 2 when
        # finding route 3). Use the user's actual checkpoint interval, and
        # progressively avoid one checkpoint, then adjacent pairs/triples.
        # More checkpoints naturally create more candidate avoidance locations.
        for route in reversed(routes):
            checkpoints = _checkpoint_positions(route, checkpoint_interval)
            for window_size in (1, 2, 3):
                for start_index in range(max(0, len(checkpoints) - window_size + 1)):
                    barrier_set = checkpoints[start_index:start_index + window_size]
                    key = tuple((round(point[0], 5), round(point[1], 5)) for point in barrier_set)
                    if key not in attempted_points:
                        avoid_points.append(barrier_set)
        remaining = MAX_LOCATION_ALTERNATIVES - attempts_used
        avoid_points = avoid_points[:remaining]
        if not avoid_points:
            break
        # Use a small request batch and evaluate as responses arrive. Mark only
        # barriers actually sent; unsent candidates must remain available next
        # iteration or the search can stall after its first six requests.
        batch = avoid_points[:6]
        for barrier_set in batch:
            attempted_points.add(tuple((round(point[0], 5), round(point[1], 5)) for point in barrier_set))
        attempts_used += len(batch)
        with ThreadPoolExecutor(max_workers=len(batch)) as executor:
            futures = {executor.submit(fetch_strategy, f"location_alternative_{attempts_used - len(batch) + i + 1}", barrier_set): barrier_set
                       for i, barrier_set in enumerate(batch)}
            for future in as_completed(futures):
                route_type, route, error = future.result()
                if error is not None:
                    errors.append(error)
                if route is not None:
                    route["name"] = "Road-avoidance alternative"
                    route["description"] = "Geoapify heavy-truck route · alternative corridor, checkpoint-diversity verified"
                    add_unique(route)
                if len(routes) >= TARGET_ROUTE_COUNT:
                    break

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
        raise RoutingProviderError(
            "Could not find three materially different truck routes. "
            "The road network or routing provider may not offer three sufficiently different truck corridors "
            "for this trip. Try a longer trip or nearby endpoints."
        )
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
            "Exactly three materially different road corridors are requested. Full-path geometry deduplication rejects near-identical routes, and checkpoint-based corridor avoidance progressively seeks at least one distinct checkpoint per route pair. Additional bounded requests probe alternate corridors; the API returns an error rather than duplicate paths when the road network/provider cannot supply them.",
            "Check actual vehicle restrictions and local road conditions. This prototype is not certified navigation or a guarantee of legal passage.",
        ],
    }
