"""Morning digest assembly for district engineering teams.

The digest is plain text on purpose: it drops into email, chat and the
printed review pack without reformatting. It leads with the urgent queue,
then district backlog counts, then the inspections falling due soonest.
"""

from .formatting import count_label, format_risk, join_names
from .queries import bridges_with_finding_counts
from .reporting import district_report, severity_backlog
from .risk import risk_queue
from .scheduling import schedule_rows


def urgent_lines(limit=5):
    """Top of the risk queue rendered as digest lines."""
    lines = []
    for row in risk_queue(limit=limit):
        lines.append(
            f"{row['queue_position']}. {row['name']} ({row['district']}) "
            f"risk {format_risk(row['queue_score'])}, "
            f"{count_label(row['critical_findings'], 'critical finding')}, "
            f"window {row['intervention_window']}"
        )
    return lines


def district_lines():
    """Per district backlog lines in catalogue order."""
    lines = []
    for row in district_report():
        lines.append(
            f"{row['district']}: {count_label(row['bridges'], 'bridge')}, "
            f"mean condition {row['mean_condition']}, "
            f"{count_label(row['open_findings'], 'open finding')}"
        )
    return lines


def due_lines(limit=5):
    """Soonest routine inspections rendered as digest lines."""
    bridges = list(bridges_with_finding_counts())
    lines = []
    for row in schedule_rows(bridges)[:limit]:
        lines.append(
            f"{row['bridge_name']} ({row['district']}) due {row['next_due']} "
            f"on a {row['cycle_months']} month cycle"
        )
    return lines


def build_digest():
    """Assemble the full morning digest as text plus structured sections."""
    backlog = severity_backlog()
    urgent = urgent_lines()
    districts = district_lines()
    due = due_lines()
    header = (
        f"Bridge inspection digest: {count_label(backlog['total'], 'open finding')}, "
        f"{backlog['urgent']} urgent."
    )
    sections = [
        header,
        "",
        "Urgent queue",
        *urgent,
        "",
        "District backlog",
        *districts,
        "",
        "Inspections due soonest",
        *due,
    ]
    return {
        "subject": "Bridge inspection morning digest",
        "text": "\n".join(sections) + "\n",
        "urgent_bridges": join_names(
            [row["name"] for row in risk_queue(limit=3)]
        ),
        "backlog": backlog,
    }
