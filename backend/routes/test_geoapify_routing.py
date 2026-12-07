import os
from unittest.mock import patch
import requests
from django.test import TestCase
from rest_framework.test import APIClient
from .geoapify_routing import RoutingProviderError, calculate_truck_routes, _routes_have_checkpoint_difference
from .test_helpers import feature


class GeoapifyRoutingProviderTests(TestCase):
        def setUp(self):
            self.client = APIClient()
            self.body = {
                "origin": {"latitude": 37.0, "longitude": -122.0},
                "destination": {"latitude": 38.0, "longitude": -121.0},
                "departureTime": "2026-12-07T18:00:00Z",
                "cargoWeightLb": 25000,
                "checkpointMiles": 25,
            }

        def test_provider_timeout_is_reported_as_504(self):
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
                "routes.geoapify_client.requests.get", side_effect=requests.Timeout
            ):
                response = self.client.post("/api/routes/", self.body, format="json")
            self.assertEqual(response.status_code, 504)

        def test_provider_auth_error_is_reported_as_configuration_error(self):
            class FakeResponse:
                status_code = 401
                ok = False
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
                "routes.geoapify_client.requests.get", return_value=FakeResponse()
            ):
                response = self.client.post("/api/routes/", self.body, format="json")
            self.assertEqual(response.status_code, 503)

        def test_geoapify_rate_limit_is_reported_as_429(self):
            class FakeResponse:
                status_code = 429
                ok = False
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
                "routes.geoapify_client.requests.get", return_value=FakeResponse()
            ):
                response = self.client.post("/api/routes/", self.body, format="json")
            self.assertEqual(response.status_code, 429)
            self.assertIn("credits", response.json()["error"])

        def test_provider_requests_heavy_truck_strategies_and_deduplicates(self):
            class FakeResponse:
                status_code = 200
                ok = True
                def __init__(self, route_type, params):
                    self.route_type = route_type
                    self.params = params
                def json(self):
                    # Standard preferences overlap. A road-location avoid request
                    # yields a third distinct geometry in this fixture.
                    if "location:" in self.params.get("avoid", ""):
                        location_text = self.params["avoid"].split("location:", 1)[1].split("|", 1)[0]
                        avoid_lat, avoid_lon = (float(value) for value in location_text.split(",", 1))
                        if avoid_lon < -121.70:
                            coords = [[-122, 37], [-121.8, 37.05], [-121.4, 37.7], [-121, 38]]
                        elif avoid_lon < -121.40:
                            coords = [[-122, 37], [-121.8, 37.45], [-121.4, 37.3], [-121, 38]]
                        else:
                            coords = [[-122, 37], [-121.9037, 37.1252], [-122.0204, 38.1046], [-121.6605, 37.7820], [-121, 38]]
                    elif self.route_type == "short":
                        coords = [[-122, 37], [-121.5, 37.5], [-121, 38]]
                    else:
                        coords = [[-122, 37], [-121, 38]]
                    return {"type": "FeatureCollection", "features": [feature(coords, 160934.4, 3600)]}
            def fake_get(url, params, timeout):
                return FakeResponse(params["type"], params)
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
                "routes.geoapify_client.requests.get", side_effect=fake_get
            ) as get:
                result = calculate_truck_routes(self.body)
            self.assertGreaterEqual(get.call_count, 7)
            self.assertTrue(any("location:" in call.kwargs["params"].get("avoid", "") for call in get.call_args_list))
            self.assertEqual({call.kwargs["params"]["mode"] for call in get.call_args_list}, {"heavy_truck"})
            self.assertEqual({call.kwargs["params"]["type"] for call in get.call_args_list}, {"balanced", "short", "less_maneuvers"})
            self.assertTrue({"tolls", "ferries", "highways"}.issubset({call.kwargs["params"].get("avoid") for call in get.call_args_list}))
            self.assertEqual(len(result["routes"]), 3)
            self.assertEqual(len({tuple(tuple(point) for point in route["coordinates"]) for route in result["routes"]}), 3)
            for route_index, route in enumerate(result["routes"]):
                for other in result["routes"][route_index + 1:]:
                    self.assertTrue(_routes_have_checkpoint_difference(route, other, self.body["checkpointMiles"]))
                self.assertNotIn("checkpointDiversityPercent", route)
            self.assertEqual(result["vehicleProfile"]["vehicleType"], "heavy_truck")
            self.assertIn("fixed heavy_truck", result["vehicleProfile"]["description"])

        def test_fails_instead_of_returning_fewer_than_three_distinct_routes(self):
            class FakeResponse:
                status_code = 200
                ok = True
                def json(self):
                    # Every avoid preference still returns the same road geometry.
                    return {"type": "FeatureCollection", "features": [feature([[-122, 37], [-121, 38]], 5000, 600)]}
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
                "routes.geoapify_client.requests.get", return_value=FakeResponse()
            ):
                with self.assertRaisesRegex(RoutingProviderError, "three materially different truck routes"):
                    calculate_truck_routes(self.body)

        def test_rejects_estimated_gross_weight_above_40_metric_tonnes(self):
            body = dict(self.body, cargoWeightLb=100000)
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}):
                with self.assertRaises(RoutingProviderError):
                    calculate_truck_routes(body)

        def test_provider_server_error_is_sanitized(self):
            class FakeResponse:
                status_code = 503
                ok = False
            with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
                "routes.geoapify_client.requests.get", return_value=FakeResponse()
            ):
                response = self.client.post("/api/routes/", self.body, format="json")
            self.assertEqual(response.status_code, 502)
            self.assertIn("temporarily unavailable", response.json()["error"])
