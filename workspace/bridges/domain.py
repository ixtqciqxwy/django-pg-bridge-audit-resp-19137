"""Shared vocabulary for the bridge inspection programme.

The portal, the reporting endpoints and the seed generator all speak about
the same districts, rivers, structural elements, checklist states and
finding severities. Keeping those catalogues in one module stops the API
layer, the templates and the analytics helpers from drifting apart when a
district is renamed or a severity weight is retuned by the programme board.
"""

from dataclasses import dataclass

DISTRICTS = ("Northbank", "Eastvale", "Southmere", "Westford")

DISTRICT_CODES = {
    "Northbank": "NB",
    "Eastvale": "EV",
    "Southmere": "SM",
    "Westford": "WF",
}

RIVERS = (
    "River Alder",
    "River Bex",
    "River Corin",
    "River Dace",
    "River Esk",
    "River Fenn",
)

ELEMENTS = ("deck", "girder", "bearing", "pier", "abutment", "railing")

ELEMENT_LABELS = {
    "deck": "Deck surface",
    "girder": "Main girder",
    "bearing": "Bearings",
    "pier": "Piers",
    "abutment": "Abutments",
    "railing": "Railings and parapets",
}

ELEMENT_CRITICALITY = {
    "deck": 3,
    "girder": 5,
    "bearing": 4,
    "pier": 5,
    "abutment": 4,
    "railing": 2,
}

CHECKLIST_STATUSES = ("pending", "done", "flagged")

STATUS_LABELS = {
    "pending": "Awaiting inspection",
    "done": "Inspection complete",
    "flagged": "Flagged for follow up",
}

SEVERITIES = ("low", "medium", "high", "critical")

SEVERITY_LABELS = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    "critical": "Critical",
}

SEVERITY_WEIGHTS = {
    "low": 1,
    "medium": 3,
    "high": 7,
    "critical": 15,
}

SEVERITY_RESPONSE_DAYS = {
    "low": 180,
    "medium": 90,
    "high": 30,
    "critical": 7,
}

EVENT_KINDS = (
    "seeded",
    "finding_recorded",
    "checklist_flagged",
    "report_exported",
    "import_validated",
    "review_opened",
)


@dataclass(frozen=True)
class SeverityProfile:
    """Programme policy attached to one finding severity."""

    name: str
    label: str
    weight: int
    response_days: int

    @property
    def urgent(self):
        return self.response_days <= 30


def severity_profile(name):
    """Return the policy profile for a severity name, or None if unknown."""
    if name not in SEVERITY_WEIGHTS:
        return None
    return SeverityProfile(
        name=name,
        label=SEVERITY_LABELS[name],
        weight=SEVERITY_WEIGHTS[name],
        response_days=SEVERITY_RESPONSE_DAYS[name],
    )


def severity_rank(name):
    """Ordinal rank where critical outranks high, medium and low."""
    try:
        return SEVERITIES.index(name)
    except ValueError:
        return -1


def worse_severity(left, right):
    """Return whichever of two severity names carries the larger weight."""
    if SEVERITY_WEIGHTS.get(left, 0) >= SEVERITY_WEIGHTS.get(right, 0):
        return left
    return right


def district_code(district):
    """Short programme code for a district, derived when not catalogued."""
    if district in DISTRICT_CODES:
        return DISTRICT_CODES[district]
    letters = [char for char in district if char.isalpha()]
    return "".join(letters[:2]).upper() or "XX"


def element_label(element):
    """Human readable label for a structural element key."""
    return ELEMENT_LABELS.get(element, element.replace("_", " ").title())


def element_criticality(element):
    """Relative structural importance of an element, 1 to 5."""
    return ELEMENT_CRITICALITY.get(element, 3)


def status_label(status):
    """Human readable label for a checklist status key."""
    return STATUS_LABELS.get(status, status.replace("_", " ").title())


def known_district(value):
    """True when a value names one of the four programme districts."""
    return value in DISTRICTS


def known_severity(value):
    """True when a value is one of the four finding severities."""
    return value in SEVERITY_WEIGHTS


def catalogue_payload():
    """JSON ready catalogue of the programme vocabulary for API clients."""
    return {
        "districts": [
            {"name": name, "code": DISTRICT_CODES[name]} for name in DISTRICTS
        ],
        "rivers": list(RIVERS),
        "elements": [
            {
                "name": element,
                "label": ELEMENT_LABELS[element],
                "criticality": ELEMENT_CRITICALITY[element],
            }
            for element in ELEMENTS
        ],
        "checklist_statuses": [
            {"name": status, "label": STATUS_LABELS[status]}
            for status in CHECKLIST_STATUSES
        ],
        "severities": [
            {
                "name": name,
                "label": SEVERITY_LABELS[name],
                "weight": SEVERITY_WEIGHTS[name],
                "response_days": SEVERITY_RESPONSE_DAYS[name],
            }
            for name in SEVERITIES
        ],
    }
