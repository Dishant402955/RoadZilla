"""GeoJSON route coordinates and distance-based geometric measurements."""
from __future__ import annotations
import math
from typing import Any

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

