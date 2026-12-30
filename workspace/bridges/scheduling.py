"""Inspection scheduling rules for span checklists and findings.

Routine inspections repeat on a cycle that shortens as condition worsens,
and each finding severity carries a response window. The scheduler turns
those policies into concrete due dates the district teams can plan crews
around, using a fixed reference date so reports stay reproducible.
"""

from datetime import date, timedelta

from .analytics import condition_band
from .domain import SEVERITY_RESPONSE_DAYS

REFERENCE_DATE = date(2026, 1, 5)

CYCLE_MONTHS_BY_BAND = {
    "good": 24,
    "fair": 18,
    "poor": 12,
    "critical": 6,
}


def cycle_months(condition_score):
    """Routine inspection interval in months for a condition score."""
    return CYCLE_MONTHS_BY_BAND[condition_band(condition_score)]


def add_months(start, months):
    """Add calendar months to a date, clamping the day to month length."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    month_lengths = [31, 29 if _is_leap(year) else 28, 31, 30, 31, 30,
                     31, 31, 30, 31, 30, 31]
    day = min(start.day, month_lengths[month - 1])
    return date(year, month, day)


def _is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def next_inspection_due(bridge, reference=REFERENCE_DATE):
    """Next routine inspection date implied by the condition cycle."""
    months = cycle_months(bridge.condition_score)
    stagger_days = (bridge.id % 28) if bridge.id else 0
    return add_months(reference, months) + timedelta(days=stagger_days)


def finding_response_due(severity, recorded_on=REFERENCE_DATE):
    """Date by which a finding of this severity should be answered."""
    days = SEVERITY_RESPONSE_DAYS.get(severity, 180)
    return recorded_on + timedelta(days=days)


def schedule_rows(bridges, reference=REFERENCE_DATE):
    """Due date rows for a bridge set, soonest inspection first."""
    rows = []
    for bridge in bridges:
        due = next_inspection_due(bridge, reference)
        rows.append(
            {
                "bridge_id": bridge.id,
                "bridge_name": bridge.name,
                "district": bridge.district,
                "condition_score": bridge.condition_score,
                "condition_band": condition_band(bridge.condition_score),
                "cycle_months": cycle_months(bridge.condition_score),
                "next_due": due.isoformat(),
                "days_until_due": (due - reference).days,
            }
        )
    rows.sort(key=lambda row: (row["next_due"], row["bridge_id"]))
    return rows


def overdue_windows(findings, reference=REFERENCE_DATE):
    """Findings whose severity response window closes within thirty days."""
    horizon = reference + timedelta(days=30)
    rows = []
    for finding in findings:
        due = finding_response_due(finding.severity, reference)
        if due <= horizon:
            rows.append(
                {
                    "finding_id": finding.id,
                    "bridge_id": finding.bridge_id,
                    "severity": finding.severity,
                    "response_due": due.isoformat(),
                }
            )
    return rows
