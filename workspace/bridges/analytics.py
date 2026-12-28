"""Condition analytics shared by the list and detail endpoints.

The band thresholds mirror the municipal inspection rubric: a bridge
scoring 80 or more is in good condition, 65 to 79 is fair, 50 to 64 is
poor, and anything below 50 is critical and due for intervention. The
risk score combines condition with open critical and high findings so
review queues can sort by urgency rather than by raw score alone.
"""

BANDS = (
    (80, "good"),
    (65, "fair"),
    (50, "poor"),
    (0, "critical"),
)


def condition_band(score):
    """Return the rubric band name for a 0 to 100 condition score."""
    for floor, name in BANDS:
        if score >= floor:
            return name
    return "critical"


def risk_score(bridge, critical_open, high_open):
    """Higher means more urgent: poor condition plus severe open findings."""
    return (100 - bridge.condition_score) + 10 * critical_open + 4 * high_open


def district_summary(bridges):
    """Aggregate count, mean condition and worst band per district."""
    summary = {}
    for bridge in bridges:
        entry = summary.setdefault(
            bridge.district, {"bridges": 0, "condition_total": 0, "worst_score": 100}
        )
        entry["bridges"] += 1
        entry["condition_total"] += bridge.condition_score
        entry["worst_score"] = min(entry["worst_score"], bridge.condition_score)
    for entry in summary.values():
        entry["mean_condition"] = round(entry["condition_total"] / entry["bridges"], 1)
        entry["worst_band"] = condition_band(entry.pop("worst_score"))
        del entry["condition_total"]
    return summary
