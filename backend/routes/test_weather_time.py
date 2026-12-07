from django.test import SimpleTestCase
from .weather import _risk_level

class WeatherTimezoneAndRiskTests(SimpleTestCase):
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
