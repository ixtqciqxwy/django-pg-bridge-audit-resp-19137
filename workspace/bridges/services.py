"""Write side services for the inspection register.

Views delegate write operations here so the portal form, the JSON endpoint and
management commands share one creation path, one activity log entry and
one note normalisation rule. Reads stay in the query and reporting
modules; this module owns the writes.
"""

from django.db import transaction

from .audit_log import record_event
from .formatting import truncate_note
from .models import Finding, SpanChecklist


def normalise_note(note):
    """Trim surrounding whitespace from a finding note for storage."""
    return str(note).strip()


@transaction.atomic
def record_finding(bridge, severity, note, checklist=None, actor="portal"):
    """Create one finding and its activity log entry in a transaction."""
    finding = Finding.objects.create(
        bridge=bridge,
        checklist=checklist,
        severity=severity,
        note=normalise_note(note),
    )
    record_event(
        "finding_recorded",
        f"{severity} finding on {bridge.name}: {truncate_note(finding.note, 80)}",
        bridge=bridge,
        actor=actor,
    )
    return finding


@transaction.atomic
def set_checklist_status(checklist, status, actor="portal"):
    """Move a span checklist to a new inspection status with logging."""
    previous = checklist.status
    checklist.status = status
    checklist.save(update_fields=["status"])
    if status == "flagged":
        record_event(
            "checklist_flagged",
            f"{checklist.element} checklist flagged on {checklist.bridge.name} "
            f"(was {previous})",
            bridge=checklist.bridge,
            actor=actor,
        )
    return checklist


def checklist_for_span(bridge, span_no):
    """The checklist covering one span of a bridge, or None."""
    return SpanChecklist.objects.filter(bridge=bridge, span_no=span_no).first()
