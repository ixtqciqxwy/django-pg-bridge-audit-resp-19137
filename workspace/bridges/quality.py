"""Data quality checks over the inspection register.

Field teams occasionally record a finding against the wrong span or leave
a checklist flagged with no supporting finding. These checks surface such
inconsistencies as a short issue list instead of letting them quietly
distort the district reports.
"""

from collections import Counter

from .domain import DISTRICTS, ELEMENTS, SEVERITIES
from .models import Bridge, Finding, SpanChecklist

EXPECTED_SPANS_PER_BRIDGE = 6


def _issue(code, message, bridge_id=None):
    return {"code": code, "message": message, "bridge_id": bridge_id}


def bridge_register_issues(bridges):
    """Structural problems in the bridge register itself."""
    issues = []
    names = Counter(bridge.name for bridge in bridges)
    for bridge in bridges:
        if names[bridge.name] > 1:
            issues.append(
                _issue("duplicate_name", f"duplicate bridge name {bridge.name}", bridge.id)
            )
        if bridge.district not in DISTRICTS:
            issues.append(
                _issue("unknown_district", f"unknown district {bridge.district}", bridge.id)
            )
        if bridge.condition_score < 0 or bridge.condition_score > 100:
            issues.append(
                _issue("score_range", "condition score outside 0 to 100", bridge.id)
            )
        if bridge.length_m <= 0:
            issues.append(_issue("length_positive", "length must be positive", bridge.id))
    return issues


def checklist_issues(checklists):
    """Coverage and vocabulary problems across span checklists."""
    issues = []
    per_bridge = Counter(item.bridge_id for item in checklists)
    elements_seen = {}
    for item in checklists:
        elements_seen.setdefault(item.bridge_id, set()).add(item.element)
        if item.element not in ELEMENTS:
            issues.append(
                _issue("unknown_element", f"unknown element {item.element}", item.bridge_id)
            )
        if item.span_no < 1 or item.span_no > EXPECTED_SPANS_PER_BRIDGE:
            issues.append(
                _issue("span_range", "span number outside 1 to 6", item.bridge_id)
            )
    for bridge_id, count in sorted(per_bridge.items()):
        if count != EXPECTED_SPANS_PER_BRIDGE:
            issues.append(
                _issue(
                    "span_coverage",
                    f"bridge has {count} checklists, expected 6",
                    bridge_id,
                )
            )
        missing = set(ELEMENTS) - elements_seen.get(bridge_id, set())
        if missing:
            issues.append(
                _issue(
                    "element_coverage",
                    "missing elements " + ", ".join(sorted(missing)),
                    bridge_id,
                )
            )
    return issues


def finding_issues(findings):
    """Vocabulary and linkage problems across recorded findings."""
    issues = []
    for finding in findings:
        if finding.severity not in SEVERITIES:
            issues.append(
                _issue(
                    "unknown_severity",
                    f"unknown severity {finding.severity}",
                    finding.bridge_id,
                )
            )
        if not finding.note.strip():
            issues.append(
                _issue("empty_note", "finding note is empty", finding.bridge_id)
            )
        if (
            finding.checklist_id is not None
            and finding.checklist.bridge_id != finding.bridge_id
        ):
            issues.append(
                _issue(
                    "checklist_bridge_mismatch",
                    "checklist belongs to another bridge",
                    finding.bridge_id,
                )
            )
    return issues


def flagged_without_findings(checklists, findings):
    """Flagged checklists that no finding references yet."""
    referenced = {
        finding.checklist_id for finding in findings if finding.checklist_id
    }
    issues = []
    for item in checklists:
        if item.status == "flagged" and item.id not in referenced:
            issues.append(
                _issue(
                    "flagged_without_finding",
                    f"flagged {item.element} checklist has no finding",
                    item.bridge_id,
                )
            )
    return issues


def quality_report():
    """Full register quality sweep with counts and the issue list."""
    bridges = list(Bridge.objects.all())
    checklists = list(SpanChecklist.objects.select_related("bridge"))
    findings = list(Finding.objects.select_related("bridge", "checklist"))
    issues = []
    issues.extend(bridge_register_issues(bridges))
    issues.extend(checklist_issues(checklists))
    issues.extend(finding_issues(findings))
    issues.extend(flagged_without_findings(checklists, findings))
    by_code = Counter(issue["code"] for issue in issues)
    return {
        "bridges_checked": len(bridges),
        "checklists_checked": len(checklists),
        "findings_checked": len(findings),
        "issue_count": len(issues),
        "issues_by_code": dict(sorted(by_code.items())),
        "issues": issues,
        "clean": not issues,
    }
