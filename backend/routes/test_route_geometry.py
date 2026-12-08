from django.test import TestCase
from unittest.mock import patch
from .geoapify_routing import RoutingProviderError, normalize_geoapify_response, _routes_are_same_path, _checkpoint_difference_ratio, _routes_have_checkpoint_difference
from .test_helpers import feature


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

        def test_checkpoint_difference_rejects_routes_that_share_checkpoint_corridor(self):
            base = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
            near_duplicate = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36.01], [-98, 37]]}
            self.assertLess(_checkpoint_difference_ratio(near_duplicate, base, 25), 0.50)
            self.assertFalse(_routes_have_checkpoint_difference(near_duplicate, base, 25))

        def test_checkpoint_difference_accepts_route_with_distinct_checkpoint(self):
            base = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
            alternate = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36.5], [-98, 37.8]]}
            self.assertGreaterEqual(_checkpoint_difference_ratio(alternate, base, 25), 0.50)
            self.assertTrue(_routes_have_checkpoint_difference(alternate, base, 25))
        def test_one_local_checkpoint_difference_is_not_enough_for_a_distinct_route(self):
            route = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
            other = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
            with patch("routes.route_diversity._checkpoint_positions", return_value=[[0, 0]] * 10), patch(
                "routes.route_diversity._checkpoint_difference_count", side_effect=[1, 1]
            ):
                self.assertFalse(_routes_have_checkpoint_difference(route, other, 25))

        def test_multiple_checkpoint_differences_qualify_a_distinct_route(self):
            route = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
            other = {"distanceMiles": 250, "coordinates": [[-100, 35], [-99, 36], [-98, 37]]}
            with patch("routes.route_diversity._checkpoint_positions", return_value=[[0, 0]] * 10), patch(
                "routes.route_diversity._checkpoint_difference_count", side_effect=[2, 2]
            ):
                self.assertTrue(_routes_have_checkpoint_difference(route, other, 25))
