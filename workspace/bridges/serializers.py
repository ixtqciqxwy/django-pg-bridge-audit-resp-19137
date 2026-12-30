"""Payload builders turning model rows into API dictionaries.

Serialisers own the wire shape: field names, string rendering of Decimal
lengths, derived bands and risk figures. Views stay thin, and the export
and digest builders reuse the same dictionaries so every surface reports
identical values for a bridge.
"""

from .analytics import checklist_completion, condition_band, risk_score, severity_counts
from .domain import district_code, element_label, severity_profile, status_label
from .formatting import age_band, bridge_age_years, format_length, truncate_note


def bridge_summary_payload(bridge):
    """Compact bridge row for lists, search results and exports."""
    return {
        "id": bridge.id,
        "name": bridge.name,
        "district": bridge.district,
        "district_code": district_code(bridge.district),
        "river": bridge.river,
        "built_year": bridge.built_year,
        "age_years": bridge_age_years(bridge.built_year),
        "age_band": age_band(bridge.built_year),
        "length_m": str(bridge.length_m),
        "length_label": format_length(bridge.length_m),
        "condition_score": bridge.condition_score,
        "condition_band": condition_band(bridge.condition_score),
        "open_findings": getattr(bridge, "open_findings", None),
    }


def checklist_payload(item):
    """One span checklist row with its programme labels attached."""
    return {
        "id": item.id,
        "bridge_id": item.bridge_id,
        "span_no": item.span_no,
        "element": item.element,
        "element_label": element_label(item.element),
        "status": item.status,
        "status_label": status_label(item.status),
    }


def finding_payload(finding):
    """One finding row including severity policy and a short note form."""
    profile = severity_profile(finding.severity)
    return {
        "id": finding.id,
        "bridge_id": finding.bridge_id,
        "checklist_id": finding.checklist_id,
        "severity": finding.severity,
        "severity_label": profile.label if profile else finding.severity,
        "response_days": profile.response_days if profile else None,
        "note": finding.note,
        "note_short": truncate_note(finding.note),
        "created_at": finding.created_at.isoformat() if finding.created_at else None,
    }


def bridge_detail_payload(bridge, checklists, findings):
    """Full bridge record with checklists, findings and derived figures."""
    counts = severity_counts(findings)
    payload = bridge_summary_payload(bridge)
    payload["open_findings"] = len(findings)
    payload["severity_counts"] = counts
    payload["risk_score"] = risk_score(bridge, counts["critical"], counts["high"])
    payload["checklist_completion"] = checklist_completion(checklists)
    payload["checklists"] = [checklist_payload(item) for item in checklists]
    payload["findings"] = [finding_payload(finding) for finding in findings]
    return payload


def event_payload(event):
    """One programme activity event for the history endpoint."""
    return {
        "id": event.id,
        "kind": event.kind,
        "bridge_id": event.bridge_id,
        "bridge_name": event.bridge.name if event.bridge_id else None,
        "summary": event.summary,
        "actor": event.actor,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


def district_payload(district, bridges, finding_totals):
    """District rollup combining condition statistics and finding counts."""
    scores = [bridge.condition_score for bridge in bridges]
    return {
        "district": district,
        "district_code": district_code(district),
        "bridges": len(bridges),
        "mean_condition": round(sum(scores) / len(scores), 1) if scores else 0.0,
        "worst_score": min(scores) if scores else 0,
        "worst_band": condition_band(min(scores)) if scores else "critical",
        "findings_by_severity": finding_totals,
        "open_findings": sum(finding_totals.values()),
    }
