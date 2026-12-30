"""Risk queue ordering for the weekly intervention review.

The queue blends three signals an engineer actually weighs: how poor the
condition score is, how many severe findings are open, and how old the
structure is. The weighting lives here so the API, the digest and the
export all rank the same bridge in the same place.
"""

from .analytics import condition_band, risk_score
from .formatting import bridge_age_years, format_risk
from .queries import bridges_with_finding_counts
from .serializers import bridge_summary_payload

AGE_WEIGHT_CAP = 20


def age_component(bridge):
    """Age contribution to urgency, capped so age never dominates."""
    return min(AGE_WEIGHT_CAP, bridge_age_years(bridge.built_year) // 3)


def queue_score(bridge):
    """Combined urgency score for one annotated bridge row."""
    base = risk_score(
        bridge,
        getattr(bridge, "critical_findings", 0),
        getattr(bridge, "high_findings", 0),
    )
    return base + age_component(bridge)


def intervention_window(score):
    """Planning window label attached to a queue score."""
    if score >= 110:
        return "immediate"
    if score >= 80:
        return "this quarter"
    if score >= 50:
        return "this year"
    return "routine monitoring"


def risk_queue(limit=16, district=""):
    """Bridges ranked most urgent first, with score components exposed."""
    bridges = bridges_with_finding_counts()
    if district:
        bridges = bridges.filter(district=district)
    ranked = sorted(bridges, key=lambda bridge: (-queue_score(bridge), bridge.id))
    rows = []
    for position, bridge in enumerate(ranked[:limit], start=1):
        score = queue_score(bridge)
        row = bridge_summary_payload(bridge)
        row.update(
            {
                "queue_position": position,
                "queue_score": score,
                "queue_score_label": format_risk(score),
                "condition_band": condition_band(bridge.condition_score),
                "critical_findings": bridge.critical_findings,
                "high_findings": bridge.high_findings,
                "age_component": age_component(bridge),
                "intervention_window": intervention_window(score),
            }
        )
        rows.append(row)
    return rows


def queue_summary(rows):
    """Counts per intervention window across a ranked queue slice."""
    summary = {}
    for row in rows:
        window = row["intervention_window"]
        summary[window] = summary.get(window, 0) + 1
    return summary
