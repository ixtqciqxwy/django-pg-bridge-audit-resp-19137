"""Reviewer display preferences carried in a first party cookie.

Inspectors who review the same district every morning set a home district,
a table density and a preferred page size once. The values are advisory
only: an explicit query parameter always wins over the cookie, and any
value outside the catalogue falls back to the programme default.
"""

import json
from dataclasses import dataclass

from .domain import DISTRICTS

COOKIE_NAME = "bridge_review_prefs"
DENSITIES = ("comfortable", "compact")
THEMES = ("system", "light", "dark")
PAGE_SIZES = (10, 20, 50)


@dataclass(frozen=True)
class ReviewPreferences:
    """Validated reviewer preferences with programme defaults applied."""

    home_district: str = ""
    density: str = "comfortable"
    theme: str = "system"
    page_size: int = 20

    def as_dict(self):
        return {
            "home_district": self.home_district,
            "density": self.density,
            "theme": self.theme,
            "page_size": self.page_size,
        }


def _clean(raw):
    if not isinstance(raw, dict):
        return ReviewPreferences()
    district = raw.get("home_district", "")
    if district not in DISTRICTS:
        district = ""
    density = raw.get("density", "comfortable")
    if density not in DENSITIES:
        density = "comfortable"
    theme = raw.get("theme", "system")
    if theme not in THEMES:
        theme = "system"
    try:
        page_size = int(raw.get("page_size", 20))
    except (TypeError, ValueError):
        page_size = 20
    if page_size not in PAGE_SIZES:
        page_size = 20
    return ReviewPreferences(
        home_district=district,
        density=density,
        theme=theme,
        page_size=page_size,
    )


def preferences_from_request(request):
    """Read and validate the preferences cookie attached to a request."""
    raw = request.COOKIES.get(COOKIE_NAME, "")
    if not raw:
        return ReviewPreferences()
    try:
        decoded = json.loads(raw)
    except ValueError:
        return ReviewPreferences()
    return _clean(decoded)


def preferences_from_payload(payload):
    """Validate a preferences update submitted by the settings form."""
    return _clean(payload if isinstance(payload, dict) else {})


def encode_preferences(preferences):
    """Serialise preferences for storage in the cookie value."""
    return json.dumps(preferences.as_dict(), separators=(",", ":"), sort_keys=True)


def apply_preferences(response, preferences):
    """Attach the preferences cookie to a response for thirty days."""
    response.set_cookie(
        COOKIE_NAME,
        encode_preferences(preferences),
        max_age=30 * 24 * 60 * 60,
        httponly=True,
        samesite="Lax",
    )
    return response
