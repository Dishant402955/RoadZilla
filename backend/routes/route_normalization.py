"""Normalize Geoapify's GeoJSON route response into the frontend contract."""
from __future__ import annotations
from typing import Any
from .route_geometry import _route_coordinates
from .routing_errors import RoutingProviderError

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
        "description": names.get(route_type, route_type.replace("_", " ").title()),
        "distanceMiles": distance_m / 1609.344,
        "durationSeconds": duration_s,
        "coordinates": coordinates,
        "notices": [],
    }

