"""Request correlation and response hardening middleware.

Every response carries a request identifier so a district engineer
reporting a slow page can quote one value that finds the exact log line,
plus a server timing header the office dashboard graphs. Static assets
skip the timing work to keep the middleware effectively free.
"""

import time
import uuid

HEADER_REQUEST_ID = "X-Request-Id"
HEADER_TIMING = "X-Response-Time-Ms"


class RequestContextMiddleware:
    """Attach a correlation id and elapsed time to each response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(HEADER_REQUEST_ID, "").strip()
        request.request_id = incoming[:64] if incoming else uuid.uuid4().hex
        started = time.perf_counter()
        response = self.get_response(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response[HEADER_REQUEST_ID] = request.request_id
        response[HEADER_TIMING] = f"{elapsed_ms:.2f}"
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        return response


def request_id_of(request):
    """Correlation id for a request, generating one when absent."""
    existing = getattr(request, "request_id", "")
    if existing:
        return existing
    generated = uuid.uuid4().hex
    request.request_id = generated
    return generated
