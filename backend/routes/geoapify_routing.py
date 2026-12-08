"""Server-side Geoapify truck routing and GeoJSON response normalization."""
from __future__ import annotations

import os
from typing import Any, Callable

from .routing_errors import RoutingConfigurationError, RoutingProviderError, RoutingTimeoutError, RoutingRateLimitError
from .route_normalization import normalize_geoapify_response
from .route_selection import find_distinct_truck_routes, TARGET_ROUTE_COUNT
from .route_geometry import (
    CHECKPOINT_MATCH_RADIUS_METERS,
    _route_coordinates,
    _haversine_meters,
    _resample_route,
    _point_at_fraction,
    _point_to_segment_meters,
    _checkpoint_positions,
    _checkpoint_difference_ratio,
    _checkpoint_difference_count,
    _routes_have_checkpoint_difference,
    _routes_are_same_path,
)

GEOAPIFY_ENDPOINT = "https://api.geoapify.com/v1/routing"
REQUEST_TIMEOUT = (4, 18)
HEAVY_TRUCK_MAX_WEIGHT_KG = 40_000
































def calculate_truck_routes(request_data: dict[str, Any], on_route: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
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

    checkpoint_interval = float(request_data.get("checkpointMiles", 25))
    if checkpoint_interval not in (10.0, 25.0, 50.0):
        checkpoint_interval = 25.0
    routes, errors = find_distinct_truck_routes(waypoints, api_key, checkpoint_interval, on_route=on_route)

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
