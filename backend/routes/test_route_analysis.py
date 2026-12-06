from django.test import SimpleTestCase

from .route_analysis import rank_routes, summarize_route_risk


def checkpoint(mile, risk, available=True):
    return {"mile": mile, "risk": risk, "weatherAvailable": available}


class RouteRiskAnalysisTests(SimpleTestCase):
    def test_mileage_summary_weights_checkpoint_segments_and_unknowns(self):
        route = {
            "distanceMiles": 40,
            "checkpoints": [
                checkpoint(10, "Low"),
                checkpoint(25, "High"),
                checkpoint(40, "Severe"),
            ],
        }
        summary = summarize_route_risk(route)
        self.assertEqual(summary["severeRiskMiles"], 15.0)
        self.assertEqual(summary["highOrWorseRiskMiles"], 30.0)
        self.assertEqual(summary["unknownRiskMiles"], 0.0)
        self.assertTrue(summary["weatherCoverageComplete"])

    def test_unavailable_weather_is_unknown_not_low(self):
        route = {"distanceMiles": 30, "checkpoints": [checkpoint(10, "Low"), checkpoint(20, None, False)]}
        summary = summarize_route_risk(route)
        self.assertEqual(summary["unknownRiskMiles"], 20.0)
        self.assertFalse(summary["weatherCoverageComplete"])

    def test_ranking_uses_severe_then_high_then_average_then_duration(self):
        routes = [
            {"id": "a", "distanceMiles": 20, "durationSeconds": 100, "checkpoints": [checkpoint(10, "High"), checkpoint(20, "Low")]},
            {"id": "b", "distanceMiles": 20, "durationSeconds": 120, "checkpoints": [checkpoint(10, "Low"), checkpoint(20, "Low")]},
            {"id": "c", "distanceMiles": 20, "durationSeconds": 90, "checkpoints": [checkpoint(10, "High"), checkpoint(20, "High")]},
        ]
        result = rank_routes(routes)
        self.assertEqual(result["recommendedRouteId"], "b")
        self.assertEqual(result["rankingOrder"], ["b", "a", "c"])

    def test_no_recommendation_when_any_route_weather_is_incomplete(self):
        routes = [
            {"id": "a", "distanceMiles": 10, "durationSeconds": 100, "checkpoints": [checkpoint(10, "Low")]},
            {"id": "b", "distanceMiles": 10, "durationSeconds": 100, "checkpoints": [checkpoint(10, None, False)]},
        ]
        result = rank_routes(routes)
        self.assertIsNone(result["recommendedRouteId"])
        self.assertEqual(result["rankingStatus"], "incomplete_weather")
