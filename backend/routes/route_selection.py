"""Bounded route strategy probing and distinct-corridor selection."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from .geoapify_client import fetch_route_strategy
from .route_geometry import _checkpoint_positions, _routes_are_same_path, _routes_have_checkpoint_difference
from .routing_errors import RoutingConfigurationError, RoutingRateLimitError, RoutingTimeoutError, RoutingProviderError

ROUTE_TYPES = ("balanced", "short", "less_maneuvers", "avoid_tolls", "avoid_ferries", "avoid_highways")
TARGET_ROUTE_COUNT = 3
MAX_LOCATION_ALTERNATIVES = 60

def find_distinct_truck_routes(waypoints: str, api_key: str, checkpoint_interval: float) -> tuple[list[dict[str, Any]], list[Exception]]:
    """Fetch and select three genuinely distinct heavy-truck road corridors."""
    # First request normal preference variants in parallel. If they converge on
    # the same roads, make additional attempts that explicitly avoid a point on
    # an already-returned route. This asks the provider for a genuine detour
    # rather than cloning or relabeling a route.
    strategy_results: dict[str, tuple[dict[str, Any] | None, Exception | None]] = {}
    with ThreadPoolExecutor(max_workers=len(ROUTE_TYPES)) as executor:
        futures = {executor.submit(fetch_route_strategy, route_type, waypoints, api_key): route_type for route_type in ROUTE_TYPES}
        for future in as_completed(futures):
            route_type, route, error = future.result()
            strategy_results[route_type] = (route, error)

    errors = [error for _, error in strategy_results.values() if error is not None]
    routes: list[dict[str, Any]] = []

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
            futures = {executor.submit(fetch_route_strategy, f"location_alternative_{attempts_used - len(batch) + i + 1}", waypoints, api_key, barrier_set): barrier_set
                       for i, barrier_set in enumerate(batch)}
            for future in as_completed(futures):
                route_type, route, error = future.result()
                if error is not None:
                    errors.append(error)
                if route is not None:
                    route["name"] = "Road-avoidance alternative"
                    route["description"] = "Alternative corridor"
                    add_unique(route)
                if len(routes) >= TARGET_ROUTE_COUNT:
                    break

    routes = routes[:TARGET_ROUTE_COUNT]
    for index, route in enumerate(routes, start=1):
        route["id"] = f"route{index}"

    return routes[:TARGET_ROUTE_COUNT], errors
