from unittest.mock import patch
from threading import Lock
import time
from django.test import SimpleTestCase
from .route_selection import find_distinct_truck_routes, _point_between_routes, _via_waypoint, _is_distinct


class RouteSelectionTests(SimpleTestCase):
    def setUp(self):
        self.shortest = {
            "name": "Shortest", "distanceMiles": 1000.0, "durationSeconds": 60000,
            "coordinates": [[-100.0, 30.0], [-95.0, 35.0], [-90.0, 40.0]], "notices": [],
        }
        self.route2_long = {
            "name": "Balanced", "distanceMiles": 1300.0, "durationSeconds": 70000,
            "coordinates": [[-100.0, 30.0], [-95.0, 40.0], [-90.0, 40.0]], "notices": [],
        }
        self.route2_short = dict(self.route2_long, distanceMiles=1150.0, name="Avoid tolls")
        self.gap_route = {
            "name": "Gap route", "distanceMiles": 1450.0, "durationSeconds": 80000,
            "coordinates": [[-100.0, 30.0], [-95.0, 37.5], [-90.0, 40.0]], "notices": [],
        }
        self.base_waypoints = "30.0,-100.0|40.0,-90.0"

    def test_shortest_first_and_route3_targets_gap_between_routes(self):
        calls = []
        active = 0
        max_active = 0
        lock = Lock()

        def fake_fetch(strategy, waypoints, api_key, avoid_location=None):
            nonlocal active, max_active
            if strategy != "short":
                with lock:
                    active += 1
                    max_active = max(max_active, active)
                time.sleep(0.02)
            calls.append((strategy, waypoints, avoid_location))
            try:
                if strategy == "short" and waypoints == self.base_waypoints:
                    return strategy, dict(self.shortest), None
                if waypoints.count("|") >= 2:
                    return strategy, dict(self.gap_route), None
                if strategy == "avoid_tolls":
                    return strategy, dict(self.route2_short), None
                if strategy in ("balanced", "less_maneuvers"):
                    return strategy, dict(self.route2_long), None
                return strategy, dict(self.shortest), None
            finally:
                if strategy != "short":
                    with lock:
                        active -= 1

        emitted = []
        with patch("routes.route_selection.fetch_route_strategy", side_effect=fake_fetch):
            routes, errors = find_distinct_truck_routes(self.base_waypoints, "test", 25, emitted.append)

        self.assertFalse(errors)
        self.assertEqual([route["id"] for route in routes], ["route1", "route2", "route3"])
        self.assertEqual(routes[0]["distanceMiles"], 1000.0)
        self.assertEqual(routes[1]["distanceMiles"], 1150.0, "choose shortest qualifying Route 2")
        self.assertEqual(routes[2]["coordinates"], self.gap_route["coordinates"])
        self.assertTrue(_is_distinct(routes[2], routes[:2], 25), "Route 3 must differ from both selected routes")
        self.assertGreater(max_active, 1, "Route strategy requests should run concurrently")
        self.assertLessEqual(max_active, 5, "Provider concurrency must stay bounded")
        self.assertEqual([route["id"] for route in emitted], ["route1", "route2", "route3"])
        via_calls = [call for call in calls if call[1].count("|") == 2]
        self.assertTrue(via_calls, "Route 3 should use provider-routed gap waypoints")
        point = _point_between_routes(self.shortest, self.route2_long, 0.35)
        via_text = f"{point[1]},{point[0]}"
        self.assertTrue(any(via_text in call[1] for call in via_calls))

    def test_gap_waypoint_is_geographic_midpoint_not_synthetic_route(self):
        point = _point_between_routes(self.shortest, self.route2_long, 0.5)
        self.assertGreater(point[0], -96.0)
        self.assertLess(point[0], -95.0)
        self.assertGreater(point[1], 35.0)
        self.assertLess(point[1], 39.0)
        via = _via_waypoint(self.base_waypoints, point)
        self.assertTrue(via.startswith("30.0,-100.0|"))
        self.assertTrue(via.endswith("|40.0,-90.0"))
