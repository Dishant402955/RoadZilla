from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from django.core.cache import cache
from django.test import SimpleTestCase
from .weather import enrich_route_weather

class WeatherCacheAndPlaceTests(SimpleTestCase):
        def setUp(self):
            cache.clear()

        def tearDown(self):
            cache.clear()

        def test_reverse_geocoder_returns_nearby_locality_and_caches_it(self):
            from .weather import _checkpoint_location_name
    
            class PlaceResponse:
                ok = True
                def json(self):
                    return {"results": [{"suburb": "Mountain View", "state": "California", "formatted": "Mountain View, California, USA"}]}
    
            with patch.dict("os.environ", {"GEOAPIFY_API_KEY": "test-key"}), patch("routes.weather_places.requests.get", return_value=PlaceResponse()) as get:
                name = _checkpoint_location_name([-122.084, 37.422])
                cached = _checkpoint_location_name([-122.084, 37.422])
    
            self.assertEqual(name, "Mountain View, California")
            self.assertEqual(cached, name)
            get.assert_called_once()

        def test_weather_cache_reuses_coordinate_forecast_on_repeat_request(self):
            departure = datetime.now(timezone.utc) + timedelta(days=1)
            departure = departure.replace(minute=0, second=0, microsecond=0)
            route = {
                "id": "route-cache",
                "distanceMiles": 69.0,
                "durationSeconds": 7200,
                "coordinates": [[-122.0, 37.0], [-121.0, 37.0]],
            }
    
            class FakeResponse:
                ok = True
                def __init__(self, params):
                    self.params = params
                def json(self):
                    count = len(self.params["latitude"].split(","))
                    start = datetime.now(timezone.utc).date()
                    times = [(datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(16 * 24 + 1)]
                    return [{"hourly": {"time": times, "wind_speed_10m": [12] * len(times), "weather_code": [0] * len(times)}} for _ in range(count)]
    
            with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather_provider.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
                first = enrich_route_weather([dict(route)], departure.isoformat(), 25)
                second = enrich_route_weather([dict(route)], departure.isoformat(), 25)
    
            self.assertEqual(first["status"], "available")
            self.assertEqual(second["status"], "available")
            self.assertEqual(get.call_count, 1, "the forecast is cached and no separate current-conditions request is made")

        def test_expired_weather_cache_entry_triggers_provider_fetch(self):
            from .weather import FORECAST_URL, WEATHER_CACHE_VERSION, _make_checkpoint_shells
    
            departure = datetime.now(timezone.utc) + timedelta(days=1)
            departure = departure.replace(minute=0, second=0, microsecond=0)
            route = {
                "id": "route-expired-cache",
                "distanceMiles": 50.0,
                "durationSeconds": 3600,
                "coordinates": [[-122.0, 37.0], [-121.0, 37.0]],
            }
            entries = _make_checkpoint_shells([route], departure, 25)
            lon, lat = entries[0]["checkpoint"]["coordinate"]
            key = "roadzilla:weather:{}:{}:{}:{}:{}".format(
                WEATHER_CACHE_VERSION, FORECAST_URL.rsplit("/", 1)[-1], "rolling-forecast",
                f"{lat:.6f}", f"{lon:.6f}")
            cache.set(key, {"hourly": {"time": []}}, timeout=0)
            self.assertIsNone(cache.get(key), "zero-TTL cache entry should already be expired")
    
            class FakeResponse:
                ok = True
                def __init__(self, params):
                    self.params = params
                def json(self):
                    count = len(self.params["latitude"].split(","))
                    start = datetime.now(timezone.utc).date()
                    times = [(datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(16 * 24 + 1)]
                    return [{"hourly": {"time": times, "wind_speed_10m": [15] * len(times), "weather_code": [0] * len(times)}} for _ in range(count)]
    
            with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather_provider.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
                status = enrich_route_weather([route], departure.isoformat(), 25)
            self.assertEqual(status["status"], "available")
            self.assertEqual(get.call_count, 1, "only the hourly forecast fetch is needed")
