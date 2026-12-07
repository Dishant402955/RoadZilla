from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from .weather import _risk_level, enrich_route_weather


class WeatherRiskTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()


    def test_departure_local_is_resolved_in_origin_us_timezone_with_dst(self):
        from .weather import departure_from_local, _parse_provider_local_time, timezone_for_coordinate
        sf = {"longitude": -122.4194, "latitude": 37.7749}
        self.assertEqual(timezone_for_coordinate([sf["longitude"], sf["latitude"]]), "America/Los_Angeles")
        summer, zone = departure_from_local("2026-07-01T09:00:00", sf)
        winter, _ = departure_from_local("2026-01-01T09:00:00", sf)
        self.assertEqual(zone, "America/Los_Angeles")
        self.assertEqual(summer.isoformat(), "2026-07-01T16:00:00+00:00")
        self.assertEqual(winter.isoformat(), "2026-01-01T17:00:00+00:00")
        epoch = summer.timestamp()
        self.assertEqual(_parse_provider_local_time(epoch, zone), summer)

    def test_spring_dst_nonexistent_departure_time_is_rejected(self):
        from .weather import departure_from_local
        with self.assertRaisesRegex(ValueError, "does not exist"):
            departure_from_local("2026-03-08T02:30:00", {"longitude": -122.4194, "latitude": 37.7749})

    def test_fall_dst_ambiguous_departure_time_is_rejected(self):
        from .weather import departure_from_local
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            departure_from_local("2026-11-01T01:30:00", {"longitude": -122.4194, "latitude": 37.7749})

    def test_risk_thresholds_match_project_screening(self):
        self.assertEqual(_risk_level(24.9, 0.0, 0.0), "Low")
        self.assertEqual(_risk_level(25.0, 0.0, 0.0), "Moderate")
        self.assertEqual(_risk_level(35.0, 0.0, 0.0), "High")
        self.assertEqual(_risk_level(45.0, 0.0, 0.0), "Severe")
        self.assertEqual(_risk_level(55.0, 0.0, 0.0), "No Travel")
        self.assertEqual(_risk_level(0.0, 1.01, 0.0), "No Travel")
        self.assertEqual(_risk_level(0.0, 0.0, 3.01), "No Travel")

    def test_adds_route_checkpoint_positions_and_real_hourly_weather(self):
        departure = datetime.now(timezone.utc) + timedelta(days=1)
        departure = departure.replace(minute=0, second=0, microsecond=0)
        route = {
            "id": "route1",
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
                day = datetime.now(timezone.utc).date()
                start = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
                times = [(start + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M") for hour in range(16 * 24 + 1)]
                return [
                    {
                        "hourly": {
                            "time": times,
                            "temperature_2m": [70] * len(times),
                            "precipitation_probability": [10] * len(times),
                            "rain": [0.0] * len(times),
                            "snowfall": [0.0] * len(times),
                            "wind_speed_10m": [20] * len(times),
                            "wind_gusts_10m": [47] * len(times),
                            "weather_code": [3] * len(times),
                        }
                    }
                    for _ in range(count)
                ]

        with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
            status = enrich_route_weather([route], departure.isoformat(), 25)

        self.assertEqual(status["status"], "available")
        self.assertEqual(status["availableCheckpoints"], len(route["checkpoints"]))
        self.assertGreaterEqual(len(route["checkpoints"]), 2)
        self.assertEqual(route["checkpoints"][0]["risk"], "Severe")
        self.assertEqual(route["checkpoints"][0]["weatherDescription"], "Overcast")
        self.assertEqual(route["checkpoints"][0]["windGustMph"], 47)
        self.assertTrue(route["checkpoints"][0]["weatherAvailable"])
        self.assertEqual(len(route["checkpoints"][0]["hourlyForecast"]), 49)
        self.assertEqual(route["checkpoints"][0]["hourlyForecast"][0]["offsetHours"], 0)
        self.assertEqual(route["checkpoints"][0]["hourlyForecast"][-1]["offsetHours"], 48)
        self.assertEqual(get.call_count, 1, "only the arrival/hourly forecast is fetched")
        self.assertEqual(get.call_args.kwargs["params"]["timezone"], "auto")
        self.assertEqual(get.call_args.kwargs["params"]["timeformat"], "unixtime")

    def test_reverse_geocoder_returns_nearby_locality_and_caches_it(self):
        from .weather import _checkpoint_location_name

        class PlaceResponse:
            ok = True
            def json(self):
                return {"results": [{"suburb": "Mountain View", "state": "California", "formatted": "Mountain View, California, USA"}]}

        with patch.dict("os.environ", {"GEOAPIFY_API_KEY": "test-key"}), patch("routes.weather.requests.get", return_value=PlaceResponse()) as get:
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

        with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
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

        with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
            status = enrich_route_weather([route], departure.isoformat(), 25)
        self.assertEqual(status["status"], "available")
        self.assertEqual(get.call_count, 1, "only the hourly forecast fetch is needed")

    def test_missing_weather_values_remain_unknown_not_low(self):
        departure = datetime.now(timezone.utc) + timedelta(days=1)
        route = {
            "id": "route-missing-weather",
            "distanceMiles": 50.0,
            "durationSeconds": 3600,
            "coordinates": [[-122.0, 37.0], [-121.0, 37.0]],
        }

        class EmptyWeatherResponse:
            ok = True
            def __init__(self, params):
                self.params = params
            def json(self):
                count = len(self.params["latitude"].split(","))
                start = datetime.now(timezone.utc).date()
                times = [(datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(16 * 24 + 1)]
                return [{"hourly": {"time": times}} for _ in range(count)]

        with patch("routes.weather.requests.get", side_effect=lambda url, params, timeout: EmptyWeatherResponse(params)):
            status = enrich_route_weather([route], departure.isoformat(), 25)

        cp = route["checkpoints"][0]
        self.assertEqual(status["status"], "unavailable")
        self.assertFalse(cp["weatherAvailable"])
        self.assertIsNone(cp["risk"])
        self.assertEqual(cp["weatherDescription"], "Weather conditions unavailable")

    def test_outside_forecast_window_is_explicitly_unavailable(self):
        departure = datetime.now(timezone.utc) + timedelta(days=30)
        route = {
            "id": "route1",
            "distanceMiles": 50.0,
            "durationSeconds": 3600,
            "coordinates": [[-122.0, 37.0], [-121.0, 37.0]],
        }
        with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather.requests.get") as get:
            status = enrich_route_weather([route], departure.isoformat(), 25)
        get.assert_not_called()  # no unnecessary current-conditions request outside the trip forecast window
        self.assertEqual(status["status"], "unavailable")
        self.assertIsNone(route["checkpoints"][0]["risk"])
        self.assertFalse(route["checkpoints"][0]["weatherAvailable"])
