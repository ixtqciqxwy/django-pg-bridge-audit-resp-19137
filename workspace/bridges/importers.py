"""Dry run validation for bulk finding imports from field tablets.

Crews returning from a week on the river upload a batch of findings at
once. The import endpoint validates the whole batch first and reports
every bad row with its line number, so a crew fixes the file once instead
of discovering errors one upload at a time. Nothing is stored here.
"""

from .models import Bridge
from .validation import MAX_IMPORT_ROWS, validate_import_row


def _bridge_index():
    return {bridge.name: bridge for bridge in Bridge.objects.all()}


def validate_import_batch(rows):
    """Validate a list of import rows against the live register."""
    if not isinstance(rows, list):
        return {
            "accepted": 0,
            "rejected": 0,
            "errors": [{"line": 0, "errors": {"rows": "rows must be a list"}}],
            "cleaned": [],
        }
    if len(rows) > MAX_IMPORT_ROWS:
        return {
            "accepted": 0,
            "rejected": len(rows),
            "errors": [
                {
                    "line": 0,
                    "errors": {"rows": f"batch exceeds {MAX_IMPORT_ROWS} rows"},
                }
            ],
            "cleaned": [],
        }
    bridges = _bridge_index()
    cleaned_rows = []
    error_rows = []
    for index, row in enumerate(rows, start=1):
        cleaned, errors = validate_import_row(row, index)
        if cleaned is not None:
            bridge = bridges.get(cleaned["bridge_name"])
            if bridge is None:
                errors = {"bridge_name": "unknown bridge name"}
                cleaned = None
            else:
                cleaned["bridge_id"] = bridge.id
                if cleaned["span_no"] is not None:
                    checklist = bridge.checklists.filter(
                        span_no=cleaned["span_no"]
                    ).first()
                    cleaned["checklist_id"] = checklist.id if checklist else None
                else:
                    cleaned["checklist_id"] = None
        if cleaned is None:
            error_rows.append({"line": index, "errors": errors})
        else:
            cleaned_rows.append(cleaned)
    return {
        "accepted": len(cleaned_rows),
        "rejected": len(error_rows),
        "errors": error_rows,
        "cleaned": cleaned_rows,
    }


def import_summary(result):
    """Compact counts for the activity log entry of one import check."""
    return (
        f"import validation accepted {result['accepted']} "
        f"rejected {result['rejected']}"
    )
