"""Programme level reports assembled from annotated querysets.

District engineers open the morning review with three questions: which
district carries the worst condition, which structural element collects
the most flagged checklists, and how the finding backlog splits by
severity. Each report here answers one of those questions from live rows.
"""

from .analytics import band_distribution, checklist_completion, condition_statistics
from .domain import DISTRICTS, SEVERITIES
from .queries import (
    bridges_with_finding_counts,
    checklist_status_totals,
    district_finding_totals,
    element_totals,
    severity_totals,
)
from .serializers import district_payload


def programme_overview():
    """Headline counts and condition shape for the whole programme."""
    bridges = list(bridges_with_finding_counts())
    totals = severity_totals()
    return {
        "bridges": len(bridges),
        "districts": len({bridge.district for bridge in bridges}),
        "open_findings": sum(totals.values()),
        "findings_by_severity": {name: totals.get(name, 0) for name in SEVERITIES},
        "condition": condition_statistics(bridges),
        "bands": band_distribution(bridges),
        "checklists": checklist_status_totals(),
    }


def district_report():
    """One rollup row per district, in catalogue order."""
    bridges = list(bridges_with_finding_counts())
    grouped = {name: [] for name in DISTRICTS}
    for bridge in bridges:
        grouped.setdefault(bridge.district, []).append(bridge)
    finding_map = {name: {severity: 0 for severity in SEVERITIES} for name in DISTRICTS}
    for row in district_finding_totals():
        district = row["bridge__district"]
        bucket = finding_map.setdefault(
            district, {severity: 0 for severity in SEVERITIES}
        )
        bucket[row["severity"]] = row["total"]
    return [
        district_payload(name, grouped.get(name, []), finding_map.get(name, {}))
        for name in DISTRICTS
    ]


def element_report():
    """Flagged and completed checklist counts per structural element."""
    rows = []
    for row in element_totals():
        total = row["total"]
        rows.append(
            {
                "element": row["element"],
                "checklists": total,
                "flagged": row["flagged"],
                "done": row["done"],
                "pending": total - row["flagged"] - row["done"],
                "flagged_share": round(row["flagged"] / total, 3) if total else 0.0,
            }
        )
    return rows


def severity_backlog():
    """Finding backlog split by severity with cumulative urgent share."""
    totals = severity_totals()
    grand = sum(totals.values())
    rows = []
    urgent = 0
    for name in reversed(SEVERITIES):
        count = totals.get(name, 0)
        if name in ("critical", "high"):
            urgent += count
        rows.append(
            {
                "severity": name,
                "findings": count,
                "share": round(count / grand, 3) if grand else 0.0,
            }
        )
    return {
        "total": grand,
        "urgent": urgent,
        "urgent_share": round(urgent / grand, 3) if grand else 0.0,
        "rows": rows,
    }


def checklist_progress():
    """Inspection completion across every span checklist in the programme."""
    from .models import SpanChecklist

    return checklist_completion(list(SpanChecklist.objects.all()))


def renewal_candidates(built_from=None, built_to=None, limit=10):
    """Oldest and poorest bridges first, for renewal planning discussions."""
    bridges = bridges_with_finding_counts()
    if built_from is not None:
        bridges = bridges.filter(built_year__gte=built_from)
    if built_to is not None:
        bridges = bridges.filter(built_year__lte=built_to)
    ordered = sorted(
        bridges,
        key=lambda bridge: (bridge.condition_score, bridge.built_year, bridge.id),
    )
    return ordered[:limit]
