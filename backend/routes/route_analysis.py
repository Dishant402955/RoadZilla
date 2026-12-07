"""Prototype cargo-aware weather risk summaries and route ranking.

Cargo adjustments implement the load rules already specified in the project
README. They are screening heuristics, not an engineering or safety model.
"""
from __future__ import annotations

from typing import Any
from .risk_summary import summarize_route_risk, RISK_LEVELS, RISK_SCORE






def rank_routes(routes: list[dict[str, Any]], cargo_weight_lb: float = 0.0) -> dict[str, Any]:
    """Rank routes using available weather, coverage, risk, then drive time.

    Missing weather remains explicitly unknown. Known Severe/No Travel and High
    miles are compared first, then unknown miles, average observed risk, and
    duration. A route is always recommended when route alternatives exist.
    """
    for route in routes:
        route["riskSummary"] = summarize_route_risk(route, cargo_weight_lb)
        route.pop("riskRank", None)
    if not routes:
        return {
            "recommendedRouteId": None,
            "rankingStatus": "no_routes",
            "cargoWeightLb": round(max(0.0, cargo_weight_lb), 1),
            "rankingOrder": [],
        }

    ordered = sorted(
        routes,
        key=lambda route: (
            route["riskSummary"]["severeRiskMiles"],
            route["riskSummary"]["highRiskMiles"],
            route["riskSummary"]["unknownRiskMiles"],
            route["riskSummary"]["averageRiskScore"] if route["riskSummary"]["averageRiskScore"] is not None else float("inf"),
            float(route.get("durationSeconds") or float("inf")),
        ),
    )
    for index, route in enumerate(ordered, start=1):
        route["riskRank"] = index
    return {
        "recommendedRouteId": ordered[0].get("id"),
        "rankingStatus": "available_weather" if all(route["riskSummary"]["weatherCoverageComplete"] for route in routes) else "partial_weather",
        "cargoWeightLb": round(max(0.0, cargo_weight_lb), 1),
        "rankingOrder": [route.get("id") for route in ordered],
        "rankingCriteria": ["fewest observed Severe/No Travel miles", "fewest observed High-risk miles", "fewest unknown miles", "lowest observed average risk", "shortest drive time"],
        "cargoAdjustmentPolicy": "Wind >=55 mph is No Travel for any load; wind 45-54 mph is No Travel when cargo >30,000 lb; wind 35-44 mph is Severe when cargo >40,000 lb. Prototype screening rules.",
    }
