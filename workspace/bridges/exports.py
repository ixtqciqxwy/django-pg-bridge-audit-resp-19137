"""CSV and JSON export builders for review packs.

District engineers take the bridge register into spreadsheet tools for
budget meetings. Exports reuse the serialiser dictionaries, quote fields
through the csv module, and name files with the district and reference
date so two packs never overwrite each other in a downloads folder.
"""

import csv
import io
import json

from .formatting import slugify_label
from .scheduling import REFERENCE_DATE
from .serializers import bridge_summary_payload, finding_payload

BRIDGE_COLUMNS = (
    "id",
    "name",
    "district",
    "river",
    "built_year",
    "length_m",
    "condition_score",
    "condition_band",
    "open_findings",
)

FINDING_COLUMNS = (
    "id",
    "bridge_id",
    "checklist_id",
    "severity",
    "response_days",
    "note",
    "created_at",
)


def _csv_text(rows, columns):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in columns})
    return buffer.getvalue()


def bridges_csv(bridges):
    """Bridge register as CSV text with a stable column order."""
    rows = [bridge_summary_payload(bridge) for bridge in bridges]
    return _csv_text(rows, BRIDGE_COLUMNS)


def findings_csv(findings):
    """Finding register as CSV text with a stable column order."""
    rows = [finding_payload(finding) for finding in findings]
    return _csv_text(rows, FINDING_COLUMNS)


def bridges_json(bridges):
    """Bridge register as pretty printed JSON text."""
    rows = [bridge_summary_payload(bridge) for bridge in bridges]
    return json.dumps({"count": len(rows), "results": rows}, indent=2) + "\n"


def export_filename(kind, district="", fmt="csv"):
    """Deterministic download file name for one export pack."""
    scope = slugify_label(district) if district else "all-districts"
    stamp = REFERENCE_DATE.isoformat()
    return f"bridge-{kind}-{scope}-{stamp}.{fmt}"


def build_export(kind, bridges, findings, district="", fmt="csv"):
    """Return file name, content type and body for an export request."""
    if kind == "findings":
        body = findings_csv(findings)
        return export_filename(kind, district, "csv"), "text/csv", body
    if fmt == "json":
        body = bridges_json(bridges)
        return export_filename(kind, district, "json"), "application/json", body
    body = bridges_csv(bridges)
    return export_filename(kind, district, "csv"), "text/csv", body
