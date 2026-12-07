import os
from unittest.mock import patch

import requests
from django.test import TestCase
from rest_framework.test import APIClient

from .geoapify_routing import (
    RoutingConfigurationError,
    RoutingProviderError,
    calculate_truck_routes,
    normalize_geoapify_response,
    _routes_are_same_path,
    _checkpoint_difference_ratio,
    _routes_meet_checkpoint_diversity,
)


def feature(coords, distance=1609.344, duration=3600):
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": coords},
        "properties": {"distance": distance, "time": duration},
    }


class GeoapifyResponseTests(TestCase):
    def test_normalizes_geojson_and_converts_distance(self):
        route = normalize_geoapify_response(
            {"type": "FeatureCollection", "features": [feature([[-122, 37], [-121, 38]])]},
            "balanced",
        )
        self.assertEqual(route["name"], "Balanced")
        self.assertAlmostEqual(route["distanceMiles"], 1.0)
        self.assertEqual(route["durationSeconds"], 3600)
        self.assertEqual(route["coordinates"][0], [-122.0, 37.0])

    def test_flattens_multiline_geometry_without_duplicate_join(self):
        route_feature = feature([[-122, 37], [-121, 38]])
        route_feature["geometry"] = {
            "type": "MultiLineString",
            "coordinates": [[[-122, 37], [-121, 38]], [[-121, 38], [-120, 39]]],
        }
        route = normalize_geoapify_response({"features": [route_feature]}, "short")
        self.assertEqual(route["coordinates"], [[-122, 37], [-121, 38], [-120, 39]])

    def test_rejects_missing_route(self):
        with self.assertRaises(RoutingProviderError):
            normalize_geoapify_response({"features": []}, "balanced")

    def test_same_corridor_with_small_local_detour_is_not_distinct(self):
        base = {"coordinates": [[-122, 37], [-121.5, 37.5], [-121, 38]]}
        slight_detour = {"coordinates": [[-122, 37], [-121.5, 37.501], [-121, 38]]}
        self.assertTrue(_routes_are_same_path(slight_detour, base))

    def test_separate_road_corridor_is_distinct(self):
        base = {"coordinates": [[-122, 37], [-121.5, 37.5], [-121, 38]]}
        alternate = {"coordinates": [[-122, 37], [-121.5, 37.9], [-121, 38]]}
        self.assertFalse(_routes_are_same_path(alternate, base))

    def test_checkpoint_diversity_rejects_routes_that_share_checkpoint_corridor(self):
        base = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
        near_duplicate = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36.01], [-98, 37]]}
        self.assertLess(_checkpoint_difference_ratio(near_duplicate, base, 25), 0.50)
        self.assertFalse(_routes_meet_checkpoint_diversity(near_duplicate, base, 25))

    def test_checkpoint_diversity_accepts_routes_with_half_or_more_distinct_checkpoints(self):
        base = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
        alternate = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36.5], [-98, 37.8]]}
        self.assertGreaterEqual(_checkpoint_difference_ratio(alternate, base, 25), 0.50)
        self.assertTrue(_routes_meet_checkpoint_diversity(alternate, base, 25))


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

    def test_missing_geoapify_key_returns_configuration_error(self):
        with patch.dict(os.environ, {"GEOAPIFY_API_KEY": ""}):
            response = self.client.post("/api/routes/", self.body, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertIn("GEOAPIFY_API_KEY", response.json()["error"])

    def test_provider_timeout_is_reported_as_504(self):
        with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
            "routes.geoapify_routing.requests.get", side_effect=requests.Timeout
        ):
            response = self.client.post("/api/routes/", self.body, format="json")
        self.assertEqual(response.status_code, 504)

    def test_provider_auth_error_is_reported_as_configuration_error(self):
        class FakeResponse:
            status_code = 401
            ok = False
        with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
            "routes.geoapify_routing.requests.get", return_value=FakeResponse()
        ):
            response = self.client.post("/api/routes/", self.body, format="json")
        self.assertEqual(response.status_code, 503)

    def test_endpoint_returns_normalized_provider_response(self):
        with patch("routes.views.calculate_truck_routes", return_value={"provider": "Geoapify", "routes": [{"id": "route1"}]}):
            response = self.client.post("/api/routes/", self.body, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["routes"][0]["id"], "route1")

    def test_geoapify_rate_limit_is_reported_as_429(self):
        class FakeResponse:
            status_code = 429
            ok = False
        with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test-key"}), patch(
            "routes.geoapify_routing.requests.get", return_value=FakeResponse()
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
            "routes.geoapify_routing.requests.get", side_effect=fake_get
        ) as get:
            result = calculate_truck_routes(self.body)
        self.assertGreaterEqual(get.call_count, 7)
        self.assertTrue(any(call.kwargs["params"].get("avoid", "").count("location:") >= 3 for call in get.call_args_list))
        self.assertEqual({call.kwargs["params"]["mode"] for call in get.call_args_list}, {"heavy_truck"})
        self.assertEqual({call.kwargs["params"]["type"] for call in get.call_args_list}, {"balanced", "short", "less_maneuvers"})
        self.assertTrue({"tolls", "ferries", "highways"}.issubset({call.kwargs["params"].get("avoid") for call in get.call_args_list}))
        self.assertEqual(len(result["routes"]), 3)
        self.assertEqual(len({tuple(tuple(point) for point in route["coordinates"]) for route in result["routes"]}), 3)
        for route_index, route in enumerate(result["routes"]):
            for other in result["routes"][route_index + 1:]:
                self.assertTrue(_routes_meet_checkpoint_diversity(route, other, self.body["checkpointMiles"]))
            self.assertGreaterEqual(route["checkpointDiversityPercent"], 50)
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
            "routes.geoapify_routing.requests.get", return_value=FakeResponse()
        ):
            with self.assertRaisesRegex(RoutingProviderError, "three truck routes with at least 50% distinct checkpoints"):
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
            "routes.geoapify_routing.requests.get", return_value=FakeResponse()
        ):
            response = self.client.post("/api/routes/", self.body, format="json")
        self.assertEqual(response.status_code, 502)
        self.assertIn("temporarily unavailable", response.json()["error"])
