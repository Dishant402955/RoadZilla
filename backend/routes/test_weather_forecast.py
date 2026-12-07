from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from django.core.cache import cache
from django.test import SimpleTestCase
from .weather import enrich_route_weather

class WeatherForecastEnrichmentTests(SimpleTestCase):
        def setUp(self):
            cache.clear()

        def tearDown(self):
            cache.clear()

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
    
            with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather_provider.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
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
    
            with patch("routes.weather_provider.requests.get", side_effect=lambda url, params, timeout: EmptyWeatherResponse(params)):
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
            with patch("routes.weather._add_checkpoint_location_names"), patch("routes.weather_provider.requests.get") as get:
                status = enrich_route_weather([route], departure.isoformat(), 25)
            get.assert_not_called()  # no unnecessary current-conditions request outside the trip forecast window
            self.assertEqual(status["status"], "unavailable")
            self.assertIsNone(route["checkpoints"][0]["risk"])
            self.assertFalse(route["checkpoints"][0]["weatherAvailable"])
