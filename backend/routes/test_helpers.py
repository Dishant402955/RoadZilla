"""Shared small fixtures for backend tests."""
def feature(coords, distance=1609.344, duration=3600):
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": coords},
        "properties": {"distance": distance, "time": duration},
    }
