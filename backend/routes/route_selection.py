"""Concurrent, corridor-aware truck route discovery."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
from typing import Any, Callable
from .geoapify_client import fetch_route_strategy
from .route_geometry import (
    _checkpoint_positions, _checkpoint_difference_count, _routes_are_same_path,
    _routes_have_checkpoint_difference, _checkpoint_difference_ratio, _point_at_fraction,
)

TARGET_ROUTE_COUNT = 3
ROUTE2_STRATEGIES = ("balanced", "less_maneuvers", "avoid_tolls", "avoid_ferries", "avoid_highways")
ROUTE3_STRATEGIES = ("short", "balanced", "less_maneuvers", "avoid_tolls", "avoid_highways")
MAX_ROUTE2_REQUESTS = 5
MAX_ROUTE3_REQUESTS = 9
MAX_ROUTE_CONCURRENCY = 5
MAX_ROUTE_DETOUR_RATIO = 1.8


def _point_between_routes(first: dict[str, Any], second: dict[str, Any], fraction: float) -> list[float] | None:
    """Return an actual geographic midpoint between two route polylines at a shared progress fraction."""
    a = first.get("coordinates") or []
    b = second.get("coordinates") or []
    if len(a) < 2 or len(b) < 2:
        return None
    pa = _point_at_fraction(a, fraction)
    pb = _point_at_fraction(b, fraction)
    # Route geometry uses GeoJSON [longitude, latitude]. Geoapify waypoints
    # are formatted as latitude,longitude below.
    return [(pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0]


def _via_waypoints(base_waypoints: str, points: list[list[float]]) -> str:
    origin, destination = base_waypoints.split("|", 1)
    via = [f"{point[1]},{point[0]}" for point in points]
    return "|".join([origin, *via, destination])


def _via_waypoint(base_waypoints: str, point: list[float]) -> str:
    return _via_waypoints(base_waypoints, [point])


def _is_distinct(candidate: dict[str, Any], selected: list[dict[str, Any]], interval: float) -> bool:
    return all(not _routes_are_same_path(candidate, route)
               and _routes_have_checkpoint_difference(candidate, route, interval)
               for route in selected)


def _is_gap_distinct(candidate: dict[str, Any], selected: list[dict[str, Any]], interval: float) -> bool:
    """Allow a provider-snapped gap route to qualify on meaningful multi-point divergence.

    The standard filter is intentionally conservative. A route explicitly
    requested through multiple inter-route waypoints can be distinct over a
    smaller but still meaningful corridor segment, so require at least two
    checkpoints and 5% divergence in both directions against every route.
    """
    candidate_points = _checkpoint_positions(candidate, interval)
    if len(candidate_points) < 2:
        return False
    candidate_required = max(2, math.ceil(len(candidate_points) * 0.05))
    for existing in selected:
        existing_points = _checkpoint_positions(existing, interval)
        if len(existing_points) < 2:
            return False
        existing_required = max(2, math.ceil(len(existing_points) * 0.05))
        if (_checkpoint_difference_count(candidate, existing, interval) < candidate_required
                or _checkpoint_difference_count(existing, candidate, interval) < existing_required):
            return False
    return True


def _route3_score(candidate: dict[str, Any], selected: list[dict[str, Any]], interval: float) -> tuple[float, float]:
    """Prefer a route with strong divergence from both corridors, then shorter mileage."""
    novelty = min(_checkpoint_difference_ratio(candidate, route, interval) for route in selected)
    distance = float(candidate.get("distanceMiles") or float("inf"))
    shortest = min(float(route.get("distanceMiles") or float("inf")) for route in selected)
    detour = distance / shortest if shortest else float("inf")
    # The first score rewards corridor coverage; the second prefers a sensible
    # route length among similarly novel candidates.
    gap_bonus = 0.65 if candidate.get("_gapTargeted") else 0.0
    return novelty + gap_bonus - max(0.0, detour - 1.0) * 0.18, -distance


def find_distinct_truck_routes(waypoints: str, api_key: str, checkpoint_interval: float,
                               on_route: Callable[[dict[str, Any]], None] | None = None
                               ) -> tuple[list[dict[str, Any]], list[Exception]]:
    """Find shortest route, a distinct alternative, then target the corridor gap.

    Route geometry discovery never waits for weather. `on_route` is called as
    soon as each selected route is ready, allowing the SSE layer to start its
    weather job independently.
    """
    errors: list[Exception] = []
    selected: list[dict[str, Any]] = []

    def publish(route: dict[str, Any], route_index: int) -> None:
        route["id"] = f"route{route_index}"
        selected.append(route)
        if on_route:
            on_route(dict(route))

    # Route 1: Geoapify's explicit shortest truck route. This establishes a
    # stable baseline instead of letting arbitrary provider completion order win.
    _kind, shortest, error = fetch_route_strategy("short", waypoints, api_key)
    if error:
        errors.append(error)
    if shortest is None:
        # A balanced route is a reasonable fallback if the provider cannot
        # return its short strategy.
        _kind, shortest, error = fetch_route_strategy("balanced", waypoints, api_key)
        if error:
            errors.append(error)
    if shortest is None:
        return [], errors
    publish(shortest, 1)

    # Route 2: evaluate common truck-friendly strategies concurrently and choose
    # the shortest qualifying path, not the first request to finish.
    route2_candidates: list[dict[str, Any]] = []
    route2_jobs: list[tuple[str, str, list[float] | None]] = [
        (strategy, waypoints, None) for strategy in ROUTE2_STRATEGIES[:MAX_ROUTE2_REQUESTS]
    ]
    def collect_route2(jobs: list[tuple[str, str, list[float] | None]]) -> None:
        with ThreadPoolExecutor(max_workers=MAX_ROUTE_CONCURRENCY) as executor:
            futures = [executor.submit(fetch_route_strategy, strategy, targeted, api_key, avoid)
                       for strategy, targeted, avoid in jobs]
            for future in as_completed(futures):
                _kind, candidate, error = future.result()
                if error:
                    errors.append(error)
                if candidate and _is_distinct(candidate, selected, checkpoint_interval):
                    route2_candidates.append(candidate)
    collect_route2(route2_jobs)
    # Spend extra provider calls only if normal strategy choices all converge.
    # Then route around spaced points on Route 1 in parallel.
    if not route2_candidates:
        route1_checkpoints = _checkpoint_positions(selected[0], checkpoint_interval)
        avoid_jobs = []
        for fraction in (0.30, 0.50, 0.70):
            if route1_checkpoints:
                index = min(len(route1_checkpoints) - 1, round(fraction * (len(route1_checkpoints) - 1)))
                avoid_jobs.append(("balanced", waypoints, route1_checkpoints[index]))
        collect_route2(avoid_jobs)
    if not route2_candidates:
        return selected, errors
    route2 = min(route2_candidates, key=lambda route: float(route.get("distanceMiles") or float("inf")))
    publish(route2, 2)

    # Route 3: deliberately route through real Geoapify-snapped waypoints in
    # the geographic gap between the first two paths. These are actual routing
    # requests, never synthetic/interpolated route lines. Try several progress
    # positions and strategies concurrently within a strict request budget.
    route3_jobs: list[tuple[str, str, list[float] | None]] = []
    gap_points = {
        fraction: _point_between_routes(selected[0], selected[1], fraction)
        for fraction in (0.30, 0.35, 0.40, 0.60, 0.65, 0.70)
    }
    def corridor_barriers(fractions: tuple[float, ...]) -> list[list[float]]:
        # Avoid one real point on each existing route at each target progress
        # fraction. Combined with gap waypoints, this actively discourages
        # reusing either corridor while the provider routes through the gap.
        barriers: list[list[float]] = []
        for fraction in fractions:
            for route in selected[:2]:
                coordinates = route.get("coordinates") or []
                if len(coordinates) >= 2:
                    barriers.append(_point_at_fraction(coordinates, fraction))
        return barriers

    # Single and paired gap waypoints, each with paired corridor-avoidance
    # locations. Geoapify returns the actual truck road path through them.
    for index, fraction in enumerate((0.35, 0.65)):
        point = gap_points[fraction]
        if point is not None:
            route3_jobs.append((ROUTE3_STRATEGIES[index], _via_waypoint(waypoints, point), corridor_barriers((fraction,))))
    for index, pair in enumerate(((0.30, 0.60), (0.40, 0.70))):
        points = [gap_points[fraction] for fraction in pair]
        if all(point is not None for point in points):
            route3_jobs.append((ROUTE3_STRATEGIES[index + 2], _via_waypoints(waypoints, points), corridor_barriers(pair)))
    # One unmodified provider alternative plus paired avoidance probes are
    # fallbacks if the snapped gap waypoints have no truck-legal connection.
    route3_jobs.append(("balanced", waypoints, None))
    for fraction in (0.30, 0.40, 0.60, 0.70):
        route3_jobs.append(("balanced", waypoints, corridor_barriers((fraction,))))
    route3_jobs = route3_jobs[:MAX_ROUTE3_REQUESTS]

    route3_candidates: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=MAX_ROUTE_CONCURRENCY) as executor:
        futures = {
            executor.submit(fetch_route_strategy, strategy, targeted, api_key, avoid):
                (targeted.count("|") >= 2)
            for strategy, targeted, avoid in route3_jobs
        }
        for future in as_completed(futures):
            _kind, candidate, error = future.result()
            if error:
                errors.append(error)
            gap_targeted = futures[future]
            distinct = (
                _is_gap_distinct(candidate, selected, checkpoint_interval)
                if candidate and gap_targeted else
                _is_distinct(candidate, selected, checkpoint_interval)
            ) if candidate else False
            if candidate and distinct:
                shortest = min(float(route.get("distanceMiles") or float("inf")) for route in selected)
                distance = float(candidate.get("distanceMiles") or float("inf"))
                if distance <= shortest * MAX_ROUTE_DETOUR_RATIO:
                    candidate["_gapTargeted"] = gap_targeted
                    route3_candidates.append(candidate)
    if not route3_candidates:
        return selected, errors
    route3 = max(route3_candidates, key=lambda candidate: _route3_score(candidate, selected, checkpoint_interval))
    gap_targeted = bool(route3.pop("_gapTargeted", False))
    route3["name"] = "Alternate corridor"
    route3["description"] = (
        "A distinct route targeted through the geographic gap between Routes 1 and 2"
        if gap_targeted else "A distinct alternate truck corridor"
    )
    publish(route3, 3)
    return selected[:TARGET_ROUTE_COUNT], errors
