"""Condition analytics shared by the list, detail and report endpoints.

The band thresholds mirror the municipal inspection rubric: a bridge
scoring 80 or more is in good condition, 65 to 79 is fair, 50 to 64 is
poor, and anything below 50 is critical and due for intervention. The
risk score combines condition with open critical and high findings so
review queues can sort by urgency rather than by raw score alone.
"""

from statistics import mean, median

from .domain import SEVERITY_WEIGHTS

BANDS = (
    (80, "good"),
    (65, "fair"),
    (50, "poor"),
    (0, "critical"),
)

BAND_FLOORS = {name: floor for floor, name in BANDS}


def condition_band(score):
    """Return the rubric band name for a 0 to 100 condition score."""
    for floor, name in BANDS:
        if score >= floor:
            return name
    return "critical"


def band_rank(band):
    """Ordinal rank where good outranks fair, poor and critical."""
    order = [name for _floor, name in BANDS]
    try:
        return len(order) - order.index(band)
    except ValueError:
        return 0


def points_to_next_band(score):
    """Points needed to reach the next better band, zero when already good."""
    for floor, _name in reversed(BANDS):
        if score < floor:
            return floor - score
    return 0


def risk_score(bridge, critical_open, high_open):
    """Higher means more urgent: poor condition plus severe open findings."""
    return (100 - bridge.condition_score) + 10 * critical_open + 4 * high_open


def weighted_finding_load(findings):
    """Sum of severity weights across an iterable of finding rows."""
    return sum(SEVERITY_WEIGHTS.get(finding.severity, 0) for finding in findings)


def severity_counts(findings):
    """Count findings per severity, always reporting all four buckets."""
    counts = {name: 0 for name in SEVERITY_WEIGHTS}
    for finding in findings:
        if finding.severity in counts:
            counts[finding.severity] += 1
    return counts


def band_distribution(bridges):
    """Count bridges per condition band for the programme overview."""
    distribution = {name: 0 for _floor, name in BANDS}
    for bridge in bridges:
        distribution[condition_band(bridge.condition_score)] += 1
    return distribution


def condition_statistics(bridges):
    """Mean, median and extremes of condition across a bridge set."""
    scores = [bridge.condition_score for bridge in bridges]
    if not scores:
        return {"count": 0, "mean": 0.0, "median": 0.0, "min": 0, "max": 0}
    return {
        "count": len(scores),
        "mean": round(mean(scores), 1),
        "median": round(float(median(scores)), 1),
        "min": min(scores),
        "max": max(scores),
    }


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


def river_summary(bridges):
    """Aggregate bridge counts and mean condition per river crossing."""
    grouped = {}
    for bridge in bridges:
        grouped.setdefault(bridge.river, []).append(bridge)
    rows = []
    for river in sorted(grouped):
        members = grouped[river]
        stats = condition_statistics(members)
        rows.append(
            {
                "river": river,
                "bridges": stats["count"],
                "mean_condition": stats["mean"],
                "worst_score": stats["min"],
                "worst_band": condition_band(stats["min"]),
            }
        )
    return rows


def checklist_completion(checklists):
    """Completion share and flagged count across span checklists."""
    rows = list(checklists)
    done = sum(1 for item in rows if item.status == "done")
    flagged = sum(1 for item in rows if item.status == "flagged")
    pending = sum(1 for item in rows if item.status == "pending")
    total = len(rows)
    return {
        "total": total,
        "done": done,
        "flagged": flagged,
        "pending": pending,
        "completion_share": round(done / total, 3) if total else 0.0,
    }
