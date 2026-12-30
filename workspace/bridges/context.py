"""Template context shared by every portal page.

The sidebar district navigation, the programme headline counts and the
reviewer preferences appear on both the review page and the detail page.
A context processor supplies them once instead of each view repeating the
same three queries and preference decoding.
"""

from .domain import DISTRICTS, district_code
from .preferences import preferences_from_request


def portal_context(request):
    """District navigation, headline counts and preferences for templates."""
    from .models import Bridge
    from .queries import severity_totals

    district_rows = []
    counts = {}
    for row in Bridge.objects.values("district"):
        counts[row["district"]] = counts.get(row["district"], 0) + 1
    for name in DISTRICTS:
        district_rows.append(
            {"name": name, "code": district_code(name), "bridges": counts.get(name, 0)}
        )
    totals = severity_totals()
    return {
        "nav_districts": district_rows,
        "programme_bridge_count": sum(counts.values()),
        "programme_open_findings": sum(totals.values()),
        "programme_urgent_findings": totals.get("critical", 0) + totals.get("high", 0),
        "review_preferences": preferences_from_request(request).as_dict(),
    }
