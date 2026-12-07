from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase

from .weather import _risk_level, enrich_route_weather


class WeatherRiskTests(SimpleTestCase):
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

        with patch("routes.weather.requests.get", side_effect=lambda url, params, timeout: FakeResponse(params)) as get:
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
        self.assertEqual(get.call_count, 1)

    def test_outside_forecast_window_is_explicitly_unavailable(self):
        departure = datetime.now(timezone.utc) + timedelta(days=30)
        route = {
            "id": "route1",
            "distanceMiles": 50.0,
            "durationSeconds": 3600,
            "coordinates": [[-122.0, 37.0], [-121.0, 37.0]],
        }
        with patch("routes.weather.requests.get") as get:
            status = enrich_route_weather([route], departure.isoformat(), 25)
        get.assert_not_called()
        self.assertEqual(status["status"], "unavailable")
        self.assertIsNone(route["checkpoints"][0]["risk"])
        self.assertFalse(route["checkpoints"][0]["weatherAvailable"])
