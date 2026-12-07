"""Optional reverse-geocoding for human-readable route checkpoint names."""
from __future__ import annotations
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
import requests
from django.core.cache import cache



def _checkpoint_location_name(coordinate: list[float]) -> str | None:
    """Resolve a checkpoint to a nearby locality using Geoapify reverse geocoding."""
    import os

    lon, lat = coordinate
    cache_key = f"roadzilla:checkpoint-place:v1:{lat:.4f}:{lon:.4f}"
    cached = cache.get(cache_key)
    if isinstance(cached, str) and cached:
        return cached
    api_key = os.environ.get("GEOAPIFY_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        response = requests.get(
            "https://api.geoapify.com/v1/geocode/reverse",
            params={"lat": lat, "lon": lon, "format": "json", "apiKey": api_key},
            timeout=(2, 4),
        )
        if not response.ok:
            return None
        results = response.json().get("results", [])
        if not results:
            return None
        place = results[0]
        locality = next((place.get(key) for key in ("suburb", "district", "city", "town", "village", "municipality") if place.get(key)), None)
        state = place.get("state")
        name = ", ".join(value for value in (locality, state) if value) or place.get("formatted")
        if isinstance(name, str) and name.strip():
            cache.set(cache_key, name.strip(), 7 * 24 * 60 * 60)
            return name.strip()
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return None
    return None


def _add_checkpoint_location_names(entries: list[dict[str, Any]]) -> None:
    """Populate human-readable nearby place names without blocking weather data."""
    if not entries:
        return
    unique: dict[tuple[float, float], list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        lon, lat = entry["checkpoint"]["coordinate"]
        unique[(round(lon, 4), round(lat, 4))].append(entry)
    with ThreadPoolExecutor(max_workers=min(4, len(unique))) as executor:
        futures = {executor.submit(_checkpoint_location_name, [lon, lat]): key for key in unique for lon, lat in [key]}
        for future in as_completed(futures):
            try:
                name = future.result()
            except Exception:
                name = None
            if name:
                for entry in unique[futures[future]]:
                    entry["checkpoint"]["locationName"] = name

