"""Weather-only route risk summaries and deterministic route ranking."""
from __future__ import annotations

from typing import Any

RISK_SCORE = {"Low": 0, "Moderate": 1, "High": 2, "Severe": 3, "No Travel": 4}


def summarize_route_risk(route: dict[str, Any]) -> dict[str, Any]:
    """Summarize checkpoint risk over the mile segments they represent.

    Each checkpoint represents the interval since the previous checkpoint
    (starting at mile zero). Unknown checkpoint weather remains unknown and is
    never counted as Low risk.
    """
    distance = max(0.0, float(route.get("distanceMiles") or 0.0))
    checkpoints = sorted(
        (cp for cp in route.get("checkpoints", []) if isinstance(cp, dict)),
        key=lambda cp: float(cp.get("mile") or 0),
    )
    severe_miles = high_miles = unknown_miles = weighted_score = covered_miles = 0.0
    previous_mile = 0.0
    for cp in checkpoints:
        mile = min(distance, max(previous_mile, float(cp.get("mile") or 0.0)))
        segment_miles = mile - previous_mile
        previous_mile = mile
        risk = cp.get("risk") if cp.get("weatherAvailable") else None
        if segment_miles <= 0:
            continue
        if risk not in RISK_SCORE:
            unknown_miles += segment_miles
            continue
        covered_miles += segment_miles
        weighted_score += RISK_SCORE[risk] * segment_miles
        if risk in ("Severe", "No Travel"):
            severe_miles += segment_miles
        if risk in ("High", "Severe", "No Travel"):
            high_miles += segment_miles

    # Any route tail without a checkpoint is unknown, not implicitly safe.
    unknown_miles += max(0.0, distance - previous_mile)
    complete = unknown_miles <= 1e-6 and covered_miles > 0
    average_score = weighted_score / covered_miles if covered_miles else None
    return {
        "severeRiskMiles": round(severe_miles, 1),
        "highOrWorseRiskMiles": round(high_miles, 1),
        "unknownRiskMiles": round(unknown_miles, 1),
        "averageRiskScore": round(average_score, 3) if average_score is not None else None,
        "weatherCoverageComplete": complete,
        "riskBasis": "weather-only checkpoint screening; not cargo-adjusted",
    }


def rank_routes(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank routes by Severe miles, High+ miles, average risk, then duration.

    Do not publish a recommendation if any alternative has incomplete weather,
    because treating missing forecasts as safe could produce a misleading winner.
    """
    for route in routes:
        route["riskSummary"] = summarize_route_risk(route)
    if not routes or any(not route["riskSummary"]["weatherCoverageComplete"] for route in routes):
        return {"recommendedRouteId": None, "rankingStatus": "incomplete_weather"}

    ordered = sorted(
        routes,
        key=lambda route: (
            route["riskSummary"]["severeRiskMiles"],
            route["riskSummary"]["highOrWorseRiskMiles"],
            route["riskSummary"]["averageRiskScore"],
            float(route.get("durationSeconds") or float("inf")),
        ),
    )
    for index, route in enumerate(ordered, start=1):
        route["riskRank"] = index
    return {
        "recommendedRouteId": ordered[0].get("id"),
        "rankingStatus": "weather_only",
        "rankingOrder": [route.get("id") for route in ordered],
    }
