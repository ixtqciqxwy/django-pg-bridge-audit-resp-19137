"""Input validation for report queries and bulk import rows.

Report endpoints accept a small, closed set of parameters. Validating
them in one place gives every endpoint the same trimming, casing and
error vocabulary, and keeps unknown districts or severities from turning
into silent empty reports that look like real zeroes.
"""

from .domain import DISTRICTS, SEVERITIES

SORT_FIELDS = ("id", "name", "condition_score", "built_year", "length_m")
EXPORT_FORMATS = ("csv", "json")
MAX_NOTE_CHARS = 2000
MAX_IMPORT_ROWS = 500


class ParameterError(ValueError):
    """A report parameter failed validation, with field level detail."""

    def __init__(self, errors):
        super().__init__("invalid parameters")
        self.errors = errors


def clean_text(raw, limit=120):
    """Trim a query value and cap its length for safe downstream use."""
    if raw is None:
        return ""
    return str(raw).strip()[:limit]


def parse_district(params, required=False):
    """Validate an optional district parameter against the catalogue."""
    value = clean_text(params.get("district", ""))
    if not value:
        if required:
            raise ParameterError({"district": "district is required"})
        return ""
    if value not in DISTRICTS:
        raise ParameterError({"district": "unknown district"})
    return value


def parse_severity(params, required=False):
    """Validate an optional severity parameter, case sensitively."""
    value = clean_text(params.get("severity", ""))
    if not value:
        if required:
            raise ParameterError({"severity": "severity is required"})
        return ""
    if value not in SEVERITIES:
        raise ParameterError({"severity": "unknown severity"})
    return value


def parse_sort(params, default="id"):
    """Validate a sort field and direction pair for report listings."""
    raw = clean_text(params.get("sort", default)) or default
    descending = raw.startswith("-")
    field = raw[1:] if descending else raw
    if field not in SORT_FIELDS:
        raise ParameterError({"sort": "unknown sort field"})
    return ("-" if descending else "") + field


def parse_export_format(params):
    """Validate the requested export format, defaulting to CSV."""
    value = clean_text(params.get("format", "csv")).lower() or "csv"
    if value not in EXPORT_FORMATS:
        raise ParameterError({"format": "format must be csv or json"})
    return value


def parse_year_range(params):
    """Validate an optional built year window for the renewal report."""
    errors = {}
    bounds = {}
    for key in ("built_from", "built_to"):
        raw = clean_text(params.get(key, ""))
        if not raw:
            bounds[key] = None
            continue
        try:
            year = int(raw)
        except ValueError:
            errors[key] = "year must be an integer"
            continue
        if year < 1800 or year > 2100:
            errors[key] = "year is outside the supported range"
            continue
        bounds[key] = year
    if errors:
        raise ParameterError(errors)
    if (
        bounds["built_from"] is not None
        and bounds["built_to"] is not None
        and bounds["built_from"] > bounds["built_to"]
    ):
        raise ParameterError({"built_from": "built_from must not exceed built_to"})
    return bounds["built_from"], bounds["built_to"]


def validate_import_row(row, line_number):
    """Validate one bulk import row, returning cleaned values or errors."""
    errors = {}
    if not isinstance(row, dict):
        return None, {f"row_{line_number}": "row must be an object"}
    bridge_name = clean_text(row.get("bridge_name", ""), limit=80)
    if not bridge_name:
        errors["bridge_name"] = "bridge_name is required"
    severity = clean_text(row.get("severity", ""))
    if severity not in SEVERITIES:
        errors["severity"] = "severity must be one of low, medium, high, critical"
    note = clean_text(row.get("note", ""), limit=MAX_NOTE_CHARS)
    if not note:
        errors["note"] = "note must not be empty"
    span_raw = row.get("span_no")
    span_no = None
    if span_raw is not None and span_raw != "":
        if isinstance(span_raw, bool) or not isinstance(span_raw, int):
            errors["span_no"] = "span_no must be an integer"
        elif span_raw < 1 or span_raw > 6:
            errors["span_no"] = "span_no must be between 1 and 6"
        else:
            span_no = span_raw
    if errors:
        return None, errors
    cleaned = {
        "bridge_name": bridge_name,
        "severity": severity,
        "note": note,
        "span_no": span_no,
    }
    return cleaned, {}
