"""Road-corridor uniqueness checks based on mileage-spaced checkpoints."""
from __future__ import annotations
from typing import Any
import math
from .route_measurements import _point_at_fraction, _resample_route, _point_to_segment_meters, _haversine_meters

CHECKPOINT_MATCH_RADIUS_METERS = 4_828.0  # 3 miles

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
    """Require multiple separated checkpoints outside the other road corridor.

    A single differing sample can be caused by a small interchange or local
    connector and is not enough to call two long routes distinct. Require at
    least two differing checkpoints in both directions, plus a modest fraction
    of each route's samples. This adapts to short trips and checkpoint spacing.
    """
    route_checkpoints = _checkpoint_positions(route, interval_miles)
    other_checkpoints = _checkpoint_positions(other, interval_miles)
    if len(route_checkpoints) < 2 or len(other_checkpoints) < 2:
        return False
    route_required = max(2, math.ceil(len(route_checkpoints) * 0.15))
    other_required = max(2, math.ceil(len(other_checkpoints) * 0.15))
    return (
        _checkpoint_difference_count(route, other, interval_miles) >= route_required
        and _checkpoint_difference_count(other, route, interval_miles) >= other_required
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

