"""Ranked register search for the programme office lookup tool.

Office staff remember a river name or half a bridge name, not an id. The
search tokenises the query, scores exact and partial matches across name,
river and district, and returns the best candidates first with the
matched fields named so the caller can explain the ranking.
"""

import re

from .queries import bridges_with_finding_counts
from .serializers import bridge_summary_payload

TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
FIELD_WEIGHTS = {"name": 5, "river": 3, "district": 2}
MAX_RESULTS = 25


def tokenise(query):
    """Lowercase alphanumeric tokens from a free text query."""
    return TOKEN_PATTERN.findall(str(query).lower())


def _field_score(value, tokens):
    text = value.lower()
    score = 0
    for token in tokens:
        if token == text:
            score += 4
        elif text.startswith(token):
            score += 3
        elif token in text:
            score += 2
    return score


def score_bridge(bridge, tokens):
    """Weighted match score and matched field names for one bridge."""
    fields = {
        "name": bridge.name,
        "river": bridge.river,
        "district": bridge.district,
    }
    total = 0
    matched = []
    for field, value in fields.items():
        field_score = _field_score(value, tokens)
        if field_score:
            matched.append(field)
            total += field_score * FIELD_WEIGHTS[field]
    return total, matched


def search_bridges(query, limit=MAX_RESULTS):
    """Ranked bridge matches for a query, best score first."""
    tokens = tokenise(query)
    if not tokens:
        return {"query": query, "tokens": [], "count": 0, "results": []}
    scored = []
    for bridge in bridges_with_finding_counts():
        score, matched = score_bridge(bridge, tokens)
        if score:
            row = bridge_summary_payload(bridge)
            row["match_score"] = score
            row["matched_fields"] = matched
            scored.append(row)
    scored.sort(key=lambda row: (-row["match_score"], row["id"]))
    capped = scored[: max(1, min(limit, MAX_RESULTS))]
    return {
        "query": query,
        "tokens": tokens,
        "count": len(capped),
        "total_matches": len(scored),
        "results": capped,
    }
