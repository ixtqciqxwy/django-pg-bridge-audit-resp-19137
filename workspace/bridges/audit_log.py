"""Programme activity log recording and retrieval.

Exports, import checks and recorded findings leave an event row so the
office can answer who exported what, and when a finding entered the
register, without scraping web server logs. Recording is best effort: a
log failure must never block the underlying inspection work.
"""

import logging

from .domain import EVENT_KINDS
from .models import InspectionEvent
from .queries import event_kind_totals, recent_events
from .serializers import event_payload

logger = logging.getLogger("bridges.audit")


def record_event(kind, summary, bridge=None, actor="portal"):
    """Persist one activity event, returning the row or None on failure."""
    if kind not in EVENT_KINDS:
        logger.warning("unknown event kind %s", kind)
        return None
    try:
        return InspectionEvent.objects.create(
            kind=kind,
            summary=str(summary)[:240],
            bridge=bridge,
            actor=str(actor)[:60],
        )
    except Exception:
        logger.exception("activity log write failed for %s", kind)
        return None


def event_history(limit=50, kind=""):
    """Recent events as payload dictionaries plus per kind totals."""
    rows = [event_payload(event) for event in recent_events(limit=limit, kind=kind)]
    return {
        "count": len(rows),
        "kind": kind or None,
        "totals_by_kind": event_kind_totals(),
        "results": rows,
    }
