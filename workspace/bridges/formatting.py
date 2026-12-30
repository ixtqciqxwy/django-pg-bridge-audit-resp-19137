"""Display formatting helpers shared by pages, exports and digests.

Lengths arrive as Decimal metres, condition scores as integers and ages
derive from the build year. Centralising the rendering rules keeps the
review table, the detail page, CSV exports and the notification digest
telling the same story about the same bridge.
"""

from decimal import ROUND_HALF_UP, Decimal

REFERENCE_YEAR = 2026


def format_length(length_m):
    """Render a Decimal length in metres with one decimal place."""
    value = Decimal(str(length_m)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{value} m"


def format_length_km(length_m):
    """Render a length in kilometres for programme level summaries."""
    value = (Decimal(str(length_m)) / Decimal(1000)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return f"{value} km"


def bridge_age_years(built_year, reference_year=REFERENCE_YEAR):
    """Whole years between construction and the reference year."""
    return max(0, reference_year - int(built_year))


def age_band(built_year, reference_year=REFERENCE_YEAR):
    """Coarse age cohort used by the renewal planning report."""
    age = bridge_age_years(built_year, reference_year)
    if age >= 60:
        return "heritage"
    if age >= 40:
        return "mature"
    if age >= 20:
        return "established"
    return "modern"


def format_score(score):
    """Render a condition score as a whole number out of one hundred."""
    return f"{int(score)} / 100"


def format_percent(part, whole, places=1):
    """Render a share as a percentage, guarding the empty denominator."""
    if not whole:
        return "0.0%"
    share = (Decimal(part) * Decimal(100) / Decimal(whole)).quantize(
        Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP
    )
    return f"{share}%"


def pluralise(count, singular, plural=None):
    """Pick the singular or plural noun form for a count."""
    if count == 1:
        return singular
    return plural if plural is not None else singular + "s"


def count_label(count, singular, plural=None):
    """Render a count together with its correctly pluralised noun."""
    return f"{count} {pluralise(count, singular, plural)}"


def truncate_note(note, limit=120):
    """Shorten a finding note for list views without splitting a word."""
    text = " ".join(str(note).split())
    if len(text) <= limit:
        return text
    head = text[:limit].rsplit(" ", 1)[0]
    return head + "..."


def slugify_label(value):
    """Lowercase hyphenated label safe for file names and anchors."""
    pieces = []
    current = []
    for char in str(value).lower():
        if char.isalnum():
            current.append(char)
        elif current:
            pieces.append("".join(current))
            current = []
    if current:
        pieces.append("".join(current))
    return "-".join(pieces) or "item"


def join_names(names, limit=4):
    """Join display names, summarising the tail beyond a small limit."""
    names = list(names)
    if len(names) <= limit:
        return ", ".join(names)
    shown = ", ".join(names[:limit])
    return f"{shown} and {len(names) - limit} more"


def format_risk(risk):
    """Render a risk score with its urgency word for digest readers."""
    if risk >= 90:
        word = "severe"
    elif risk >= 60:
        word = "elevated"
    elif risk >= 35:
        word = "moderate"
    else:
        word = "routine"
    return f"{risk} ({word})"


def signed_delta(value):
    """Render a numeric change with an explicit sign for trend columns."""
    number = int(value)
    if number > 0:
        return f"+{number}"
    return str(number)
