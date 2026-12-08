import os
import time
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient
from .geoapify_routing import RoutingConfigurationError, RoutingProviderError


class RoutingEndpointTests(TestCase):
        def setUp(self):
            self.client = APIClient()
            self.body = {
                "origin": {"latitude": 37.0, "longitude": -122.0},
                "destination": {"latitude": 38.0, "longitude": -121.0},
                "departureTime": "2026-12-07T18:00:00Z",
                "cargoWeightLb": 25000,
                "checkpointMiles": 25,
            }

        def test_health_endpoint(self):
            response = self.client.get("/api/health/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "ok")

        def test_non_object_json_is_rejected(self):
            response = self.client.post("/api/routes/", [1, 2], format="json")
            self.assertEqual(response.status_code, 400)

        def test_fractional_checkpoint_interval_is_rejected(self):
            body = dict(self.body)
            body["checkpointMiles"] = 25.5
            response = self.client.post("/api/routes/", body, format="json")
            self.assertEqual(response.status_code, 400)

        def test_invalid_coordinates_are_rejected(self):
            body = dict(self.body)
            body["origin"] = {"latitude": 120, "longitude": -122}
            response = self.client.post("/api/routes/", body, format="json")
            self.assertEqual(response.status_code, 400)

        def test_route_response_includes_cargo_adjusted_risk_and_recommendation(self):
            routes = []
            for route_id, duration in (("route1", 120), ("route2", 150), ("route3", 180)):
                routes.append({
                    "id": route_id,
                    "name": route_id,
                    "description": "test route",
                    "distanceMiles": 10,
                    "durationSeconds": duration,
                    "coordinates": [[-122.0, 37.0], [-121.0, 38.0]],
                    "notices": [],
                    "checkpoints": [{
                        "id": 1, "mile": 10, "coordinate": [-121.0, 38.0],
                        "arrivalTime": "2026-12-07T18:00:00Z", "weatherAvailable": True,
                        "weatherSource": "Forecast", "weatherDescription": "Windy",
                        "windMph": 40, "windGustMph": 50, "rainInPerHour": 0,
                        "snowInPerHour": 0, "temperatureF": 50,
                        "precipitationProbability": 0, "weatherCode": 3,
                        "risk": "Severe", "weatherError": None,
                    }],
                })
            with patch("routes.views.calculate_truck_routes", return_value={"routes": routes, "provider": "Geoapify", "warnings": []}), patch(
                "routes.views.enrich_route_weather", return_value={"provider": "Open-Meteo", "status": "available"}
            ):
                body = dict(self.body, cargoWeightLb=30_001)
                response = self.client.post("/api/routes/", body, format="json")
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["routeAnalysis"]["recommendedRouteId"], "route1")
            self.assertEqual(payload["routes"][0]["checkpoints"][0]["weatherRisk"], "Severe")
            self.assertEqual(payload["routes"][0]["checkpoints"][0]["risk"], "No Travel")
            self.assertEqual(payload["routes"][0]["riskSummary"]["noTravelMiles"], 10.0)

        def test_saved_route_weather_refresh_does_not_call_routing_provider(self):
            routes = [
                {
                    "id": f"route{i}", "name": f"Route {i}", "description": "saved route",
                    "distanceMiles": 100, "durationSeconds": 7200,
                    "coordinates": [[-122.0, 37.0], [-121.5, 37.5], [-121.0, 38.0]],
                    "notices": [],
                }
                for i in range(1, 4)
            ]
            weather_result = {"provider": "Open-Meteo", "status": "available"}
            with patch("routes.views.calculate_truck_routes") as route_calculation, patch(
                "routes.views.enrich_route_weather", return_value=weather_result
            ) as weather_refresh:
                response = self.client.post("/api/weather/refresh/", {
                    "departureTime": self.body["departureTime"],
                    "cargoWeightLb": 25000,
                    "checkpointMiles": 25,
                    "routes": routes,
                }, format="json")
            self.assertEqual(response.status_code, 200)
            route_calculation.assert_not_called()
            weather_refresh.assert_called_once()
            self.assertEqual(len(response.json()["routes"]), 3)
            self.assertEqual(response.json()["weather"]["status"], "available")

        def test_geometry_endpoint_returns_routes_without_waiting_for_weather(self):
            routes = [{"id": f"route{i}", "name": f"Route {i}", "description": "geometry",
                       "distanceMiles": 100, "durationSeconds": 7200,
                       "coordinates": [[-122.0, 37.0], [-121.0, 38.0]], "notices": []}
                      for i in range(1, 4)]
            with patch("routes.views.calculate_truck_routes", return_value={"routes": routes, "warnings": []}), patch(
                "routes.views.enrich_route_weather") as weather, patch("routes.views.rank_routes") as ranking:
                response = self.client.post("/api/routes/geometry/", self.body, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()["routes"]), 3)
            weather.assert_not_called()
            ranking.assert_not_called()

        def test_missing_geoapify_key_returns_configuration_error(self):
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": ""}):
                response = self.client.post("/api/routes/", self.body, format="json")
            self.assertEqual(response.status_code, 503)
            self.assertIn("GEOAPIFY_API_KEY", response.json()["error"])

        def test_endpoint_returns_normalized_provider_response(self):
            with patch("routes.views.calculate_truck_routes", return_value={"provider": "Geoapify", "routes": [{"id": "route1"}]}):
                response = self.client.post("/api/routes/", self.body, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["routes"][0]["id"], "route1")

        def test_progressive_route_stream_emits_routes_and_weather_events(self):
            routes = [
                {"id": f"route{i}", "name": f"Route {i}", "description": "stream test",
                 "distanceMiles": 100, "durationSeconds": 7200,
                 "coordinates": [[-122.0, 37.0], [-121.0, 38.0]], "notices": []}
                for i in range(1, 4)
            ]

            def calculate(_normalized, on_route=None):
                for index, route in enumerate(routes):
                    on_route(dict(route))
                    if index == 0:
                        time.sleep(0.08)
                return {"provider": "Geoapify", "routes": routes, "warnings": []}

            def enrich(route_list, *_args):
                # Route 1 weather is deliberately slow. It must not prevent
                # route 2/3 geometry or their weather from streaming.
                if route_list[0]["id"] == "route1":
                    time.sleep(0.15)
                route_list[0]["checkpoints"] = [{"id": 1, "mile": 10, "weatherAvailable": True}]
                return {"provider": "Open-Meteo", "status": "available", "originTimezone": "America/Los_Angeles"}

            with patch("routes.views.calculate_truck_routes", side_effect=calculate), patch(
                "routes.views.enrich_route_weather", side_effect=enrich
            ), patch("routes.views.rank_routes", return_value={"recommendedRouteId": "route1"}):
                response = self.client.post("/api/routes/stream/", self.body, format="json")
                self.assertEqual(response.status_code, 200)
                chunks = b"".join(response.streaming_content).decode("utf-8")

            self.assertIn('"type":"route"', chunks)
            self.assertIn('"type":"weather"', chunks)
            self.assertIn('"type":"complete"', chunks)
            self.assertEqual(chunks.count('"type":"route"'), 3)
            self.assertEqual(chunks.count('"type":"weather"'), 3)
            first_weather = chunks.find('"type":"weather","route":{"id":"route1"')
            second_route = chunks.find('"type":"route","route":{"id":"route2"')
            third_route = chunks.find('"type":"route","route":{"id":"route3"')
            self.assertGreaterEqual(first_weather, 0)
            self.assertGreater(second_route, 0)
            self.assertGreater(third_route, second_route)
            self.assertGreater(first_weather, third_route, "slow route 1 weather must not block route 2/3 discovery")
