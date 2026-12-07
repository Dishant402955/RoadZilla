"""One Geoapify heavy-truck routing request and sanitized error mapping."""
from __future__ import annotations
from typing import Any
import requests
from .route_normalization import normalize_geoapify_response
from .routing_errors import RoutingConfigurationError, RoutingProviderError, RoutingRateLimitError, RoutingTimeoutError

GEOAPIFY_ENDPOINT = "https://api.geoapify.com/v1/routing"
REQUEST_TIMEOUT = (4, 18)

def fetch_route_strategy(route_type: str, waypoints: str, api_key: str, avoid_location: list[float] | list[list[float]] | None = None) -> tuple[str, dict[str, Any] | None, Exception | None]:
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

