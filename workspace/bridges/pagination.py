"""Page parameter parsing and slicing for the reporting endpoints.

Report clients page through district summaries, risk queues and event
history with one based page numbers. The parser clamps hostile or sloppy
input into a safe window instead of erroring, because a dashboard widget
asking for page zero should still render the first page of results.
"""

from dataclasses import dataclass

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MIN_PAGE_SIZE = 1


@dataclass(frozen=True)
class PageWindow:
    """A validated one based page request."""

    page: int
    page_size: int

    @property
    def offset(self):
        return (self.page - 1) * self.page_size

    @property
    def limit(self):
        return self.offset + self.page_size


def _coerce_int(raw, fallback):
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return fallback


def parse_page_window(params, default_size=DEFAULT_PAGE_SIZE):
    """Build a PageWindow from query parameters with clamping applied."""
    page = _coerce_int(params.get("page", 1), 1)
    size = _coerce_int(params.get("page_size", default_size), default_size)
    page = max(1, page)
    size = min(MAX_PAGE_SIZE, max(MIN_PAGE_SIZE, size))
    return PageWindow(page=page, page_size=size)


def page_count(total, page_size):
    """Number of pages needed for a total at the given page size."""
    if total <= 0:
        return 0
    return (total + page_size - 1) // page_size


def slice_page(rows, window):
    """Return the rows inside a window plus pagination metadata."""
    rows = list(rows)
    total = len(rows)
    pages = page_count(total, window.page_size)
    page = window.page
    if pages and page > pages:
        page = pages
    start = (page - 1) * window.page_size
    chunk = rows[start:start + window.page_size]
    meta = {
        "page": page,
        "page_size": window.page_size,
        "total": total,
        "pages": pages,
        "has_previous": page > 1,
        "has_next": page < pages,
        "first_index": start + 1 if chunk else 0,
        "last_index": start + len(chunk),
    }
    return chunk, meta


def paginate_queryset(queryset, window):
    """Slice a queryset with one count query and one page query."""
    total = queryset.count()
    pages = page_count(total, window.page_size)
    page = window.page
    if pages and page > pages:
        page = pages
    start = (page - 1) * window.page_size
    chunk = list(queryset[start:start + window.page_size])
    meta = {
        "page": page,
        "page_size": window.page_size,
        "total": total,
        "pages": pages,
        "has_previous": page > 1,
        "has_next": page < pages,
        "first_index": start + 1 if chunk else 0,
        "last_index": start + len(chunk),
    }
    return chunk, meta
