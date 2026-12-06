"""Prototype cargo-aware weather risk summaries and route ranking.

Cargo adjustments implement the load rules already specified in the project
README. They are screening heuristics, not an engineering or safety model.
"""
from __future__ import annotations

from typing import Any

RISK_LEVELS = ("Low", "Moderate", "High", "Severe", "No Travel")
RISK_SCORE = {risk: index for index, risk in enumerate(RISK_LEVELS)}


def _adjust_checkpoint_risk(checkpoint: dict[str, Any], cargo_weight_lb: float) -> str | None:
    if not checkpoint.get("weatherAvailable"):
        return None
    weather_risk = checkpoint.get("weatherRisk", checkpoint.get("risk"))
    if weather_risk not in RISK_SCORE:
        return None

    # The weather classifier already uses gusts when available. Apply the
    # documented payload rules to that same wind value, otherwise sustained wind.
    wind = checkpoint.get("windGustMph")
    if wind is None:
        wind = checkpoint.get("windMph")
    try:
        wind = float(wind) if wind is not None else None
    except (TypeError, ValueError):
        wind = None

    adjusted = weather_risk
    if wind is not None:
        if wind >= 55:
            adjusted = "No Travel"
        elif 45 <= wind < 55 and cargo_weight_lb > 30_000:
            adjusted = "No Travel"
        elif 35 <= wind < 45 and cargo_weight_lb > 40_000:
            adjusted = "Severe"

    return RISK_LEVELS[max(RISK_SCORE[weather_risk], RISK_SCORE[adjusted])]


def summarize_route_risk(route: dict[str, Any], cargo_weight_lb: float = 0.0) -> dict[str, Any]:
    """Summarize risk over checkpoint-represented mile segments.

    Each checkpoint represents the interval since the previous checkpoint.
    Unavailable weather and route tails without checkpoints remain unknown, never
    Low. Severity miles are weighted by segment length.
    """
    distance = max(0.0, float(route.get("distanceMiles") or 0.0))
    checkpoints = sorted(
        (cp for cp in route.get("checkpoints", []) if isinstance(cp, dict)),
        key=lambda cp: float(cp.get("mile") or 0),
    )
    severe_miles = high_risk_miles = high_or_worse_miles = moderate_miles = low_miles = no_travel_miles = 0.0
    unknown_miles = weighted_score = covered_miles = 0.0
    previous_mile = 0.0

    for cp in checkpoints:
        mile = min(distance, max(previous_mile, float(cp.get("mile") or 0.0)))
        segment_miles = mile - previous_mile
        previous_mile = mile
        if segment_miles <= 0:
            continue
        weather_risk = cp.get("weatherRisk", cp.get("risk")) if cp.get("weatherAvailable") else None
        adjusted_risk = _adjust_checkpoint_risk(cp, cargo_weight_lb)
        if cp.get("weatherAvailable") and weather_risk in RISK_SCORE:
            cp["weatherRisk"] = weather_risk
            cp["cargoRiskAdjustment"] = RISK_SCORE[adjusted_risk] - RISK_SCORE[weather_risk]
            cp["risk"] = adjusted_risk
        if adjusted_risk not in RISK_SCORE:
            unknown_miles += segment_miles
            continue

        covered_miles += segment_miles
        weighted_score += RISK_SCORE[adjusted_risk] * segment_miles
        if adjusted_risk in ("Severe", "No Travel"):
            severe_miles += segment_miles
        if adjusted_risk == "High":
            high_risk_miles += segment_miles
        if adjusted_risk in ("High", "Severe", "No Travel"):
            high_or_worse_miles += segment_miles
        if adjusted_risk == "Moderate":
            moderate_miles += segment_miles
        if adjusted_risk == "Low":
            low_miles += segment_miles
        if adjusted_risk == "No Travel":
            no_travel_miles += segment_miles

    unknown_miles += max(0.0, distance - previous_mile)
    complete = unknown_miles <= 1e-6 and covered_miles > 0
    average_score = weighted_score / covered_miles if covered_miles else None
    return {
        "severeRiskMiles": round(severe_miles, 1),
        "highRiskMiles": round(high_risk_miles, 1),
        "highOrWorseRiskMiles": round(high_or_worse_miles, 1),
        "moderateRiskMiles": round(moderate_miles, 1),
        "lowRiskMiles": round(low_miles, 1),
        "noTravelMiles": round(no_travel_miles, 1),
        "unknownRiskMiles": round(unknown_miles, 1),
        "averageRiskScore": round(average_score, 3) if average_score is not None else None,
        "weatherCoverageComplete": complete,
        "cargoWeightLb": round(max(0.0, cargo_weight_lb), 1),
        "riskBasis": "prototype cargo-adjusted weather screening; not road-condition or safety certification",
    }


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
