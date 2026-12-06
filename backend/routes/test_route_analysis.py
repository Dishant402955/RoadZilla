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
        self.assertEqual(summary["highRiskMiles"], 15.0)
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

    def test_recommendation_uses_available_weather_when_some_route_weather_is_incomplete(self):
        routes = [
            {"id": "a", "distanceMiles": 10, "durationSeconds": 100, "checkpoints": [checkpoint(10, "Low")]},
            {"id": "b", "distanceMiles": 10, "durationSeconds": 100, "checkpoints": [checkpoint(10, None, False)]},
        ]
        result = rank_routes(routes)
        self.assertEqual(result["recommendedRouteId"], "a")
        self.assertEqual(result["rankingStatus"], "partial_weather")

    def test_cargo_over_30k_makes_45_to_54_mph_wind_no_travel(self):
        route = {"distanceMiles": 10, "checkpoints": [checkpoint(10, "Severe")]}
        route["checkpoints"][0]["windGustMph"] = 50
        summary = summarize_route_risk(route, 30_001)
        self.assertEqual(route["checkpoints"][0]["weatherRisk"], "Severe")
        self.assertEqual(route["checkpoints"][0]["risk"], "No Travel")
        self.assertEqual(summary["noTravelMiles"], 10.0)

    def test_cargo_over_40k_makes_35_to_44_mph_wind_severe(self):
        route = {"distanceMiles": 10, "checkpoints": [checkpoint(10, "High")]}
        route["checkpoints"][0]["windGustMph"] = 40
        summary = summarize_route_risk(route, 40_001)
        self.assertEqual(route["checkpoints"][0]["risk"], "Severe")
        self.assertEqual(summary["severeRiskMiles"], 10.0)

    def test_cargo_thresholds_are_strict_and_wind_55_is_no_travel_for_any_load(self):
        route = {"distanceMiles": 10, "checkpoints": [checkpoint(10, "Severe")]}
        route["checkpoints"][0]["windGustMph"] = 50
        summarize_route_risk(route, 30_000)
        self.assertEqual(route["checkpoints"][0]["risk"], "Severe")
        route2 = {"distanceMiles": 10, "checkpoints": [checkpoint(10, "No Travel")]}
        route2["checkpoints"][0]["windGustMph"] = 55
        summarize_route_risk(route2, 0)
        self.assertEqual(route2["checkpoints"][0]["risk"], "No Travel")

    def test_cargo_rules_do_not_modify_rain_only_risk(self):
        route = {"distanceMiles": 10, "checkpoints": [checkpoint(10, "High")]}
        route["checkpoints"][0]["rainInPerHour"] = 0.4
        summarize_route_risk(route, 75_000)
        self.assertEqual(route["checkpoints"][0]["risk"], "High")
        self.assertEqual(route["checkpoints"][0]["cargoRiskAdjustment"], 0)

    def test_high_weather_risk_plus_cargo_rule_reaches_no_travel(self):
        route = {"distanceMiles": 10, "checkpoints": [checkpoint(10, "High")]}
        route["checkpoints"][0]["windGustMph"] = 48
        summary = summarize_route_risk(route, 50_000)
        self.assertEqual(route["checkpoints"][0]["risk"], "No Travel")
        self.assertEqual(summary["noTravelMiles"], 10.0)

    def test_ranking_uses_high_category_miles_after_severe_miles_tie(self):
        routes = [
            {"id": "more-high", "distanceMiles": 20, "durationSeconds": 80, "checkpoints": [checkpoint(10, "Severe"), checkpoint(20, "High")]},
            {"id": "less-high", "distanceMiles": 20, "durationSeconds": 120, "checkpoints": [checkpoint(10, "Severe"), checkpoint(20, "Moderate")]},
        ]
        result = rank_routes(routes)
        self.assertEqual(result["rankingOrder"], ["less-high", "more-high"])

    def test_when_weather_is_missing_on_all_routes_recommend_shortest_available_route(self):
        routes = [
            {"id": "long", "distanceMiles": 10, "durationSeconds": 120, "checkpoints": [checkpoint(10, None, False)]},
            {"id": "short", "distanceMiles": 10, "durationSeconds": 60, "checkpoints": [checkpoint(10, None, False)]},
        ]
        result = rank_routes(routes)
        self.assertEqual(result["recommendedRouteId"], "short")
        self.assertEqual(result["rankingStatus"], "partial_weather")
