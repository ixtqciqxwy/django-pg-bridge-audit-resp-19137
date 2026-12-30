"""Annotated querysets for the portal and reporting endpoints.

Every aggregate the pages need is computed in the database with filtered
counts, so a district report over sixteen bridges costs the same small
number of queries as a report over sixteen hundred. Views compose these
builders instead of hand rolling annotations per endpoint.
"""

from django.db.models import Count, Prefetch, Q

from .models import Bridge, Finding, InspectionEvent, SpanChecklist


def bridges_with_finding_counts():
    """Bridges annotated with total and per severity finding counts."""
    return Bridge.objects.annotate(
        open_findings=Count("findings", distinct=True),
        critical_findings=Count(
            "findings", filter=Q(findings__severity="critical"), distinct=True
        ),
        high_findings=Count(
            "findings", filter=Q(findings__severity="high"), distinct=True
        ),
        medium_findings=Count(
            "findings", filter=Q(findings__severity="medium"), distinct=True
        ),
        low_findings=Count(
            "findings", filter=Q(findings__severity="low"), distinct=True
        ),
    ).order_by("id")


def bridges_in_district(district):
    """Annotated bridges restricted to one district, ordered by id."""
    return bridges_with_finding_counts().filter(district=district)


def bridge_detail_queryset():
    """Bridges with checklists and findings prefetched for detail views."""
    return Bridge.objects.prefetch_related(
        Prefetch("checklists", queryset=SpanChecklist.objects.order_by("span_no")),
        Prefetch(
            "findings",
            queryset=Finding.objects.select_related("checklist").order_by("id"),
        ),
    )


def findings_for_bridge(bridge_id, severity=""):
    """Findings of one bridge, optionally narrowed to a single severity."""
    rows = Finding.objects.select_related("bridge", "checklist").filter(
        bridge_id=bridge_id
    )
    if severity:
        rows = rows.filter(severity=severity)
    return rows.order_by("id")


def recent_findings(limit=72):
    """Most recently recorded findings across the whole programme."""
    return (
        Finding.objects.select_related("bridge", "checklist")
        .order_by("-id")[:limit]
    )


def severity_totals():
    """Programme wide finding counts grouped by severity name."""
    rows = Finding.objects.values("severity").annotate(total=Count("id"))
    totals = {row["severity"]: row["total"] for row in rows}
    return totals


def checklist_status_totals():
    """Programme wide checklist counts grouped by inspection status."""
    rows = SpanChecklist.objects.values("status").annotate(total=Count("id"))
    return {row["status"]: row["total"] for row in rows}


def element_totals():
    """Checklist counts per structural element across all bridges."""
    rows = (
        SpanChecklist.objects.values("element")
        .annotate(
            total=Count("id"),
            flagged=Count("id", filter=Q(status="flagged")),
            done=Count("id", filter=Q(status="done")),
        )
        .order_by("element")
    )
    return list(rows)


def district_finding_totals():
    """Finding counts per district and severity for the district report."""
    rows = (
        Finding.objects.values("bridge__district", "severity")
        .annotate(total=Count("id"))
        .order_by("bridge__district", "severity")
    )
    return list(rows)


def recent_events(limit=50, kind=""):
    """Latest programme events, optionally narrowed to one event kind."""
    rows = InspectionEvent.objects.select_related("bridge").order_by("-id")
    if kind:
        rows = rows.filter(kind=kind)
    return rows[:limit]


def event_kind_totals():
    """Event counts grouped by kind for the activity summary."""
    rows = InspectionEvent.objects.values("kind").annotate(total=Count("id"))
    return {row["kind"]: row["total"] for row in rows}
