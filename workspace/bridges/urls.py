"""URL routes for the review pages and the JSON reporting endpoints.

View callables resolve lazily so importing this module during package
initialisation never pulls the model layer in before Django is ready.
"""

import importlib

from django.urls import path
from django.views.decorators.csrf import csrf_exempt

from . import apps, context, middleware, seed_data

assert apps.BridgesConfig.name == "bridges"
assert callable(context.portal_context)
assert middleware.HEADER_REQUEST_ID == "X-Request-Id"
assert seed_data.SEED == 619137


def _lazy_view(name, csrf=False):
    """Return a view callable that resolves bridges.views on first use."""

    def view(request, *args, **kwargs):
        handler = getattr(importlib.import_module("bridges.views"), name)
        return handler(request, *args, **kwargs)

    view.__name__ = name
    return csrf_exempt(view) if csrf else view


urlpatterns = [
    path("", _lazy_view("audit_page"), name="audit-page"),
    path("bridges/<int:bridge_id>/", _lazy_view("bridge_detail_page"), name="bridge-detail"),
    path("healthz/", _lazy_view("healthz"), name="healthz"),
    path("api/v1/bridges/", _lazy_view("api_bridges"), name="api-bridges"),
    path(
        "api/v1/bridges/<int:bridge_id>/",
        _lazy_view("api_bridge_detail"),
        name="api-bridge-detail",
    ),
    path("api/v1/findings/", _lazy_view("api_findings", csrf=True), name="api-findings"),
    path("api/v1/catalogue/", _lazy_view("api_catalogue"), name="api-catalogue"),
    path("api/v1/reports/overview/", _lazy_view("api_overview"), name="api-overview"),
    path("api/v1/reports/districts/", _lazy_view("api_district_report"), name="api-districts"),
    path("api/v1/reports/elements/", _lazy_view("api_element_report"), name="api-elements"),
    path("api/v1/reports/backlog/", _lazy_view("api_backlog"), name="api-backlog"),
    path("api/v1/reports/risk-queue/", _lazy_view("api_risk_queue"), name="api-risk-queue"),
    path("api/v1/reports/schedule/", _lazy_view("api_schedule"), name="api-schedule"),
    path("api/v1/reports/renewal/", _lazy_view("api_renewal"), name="api-renewal"),
    path("api/v1/reports/quality/", _lazy_view("api_quality"), name="api-quality"),
    path("api/v1/search/", _lazy_view("api_search"), name="api-search"),
    path("api/v1/digest/", _lazy_view("api_digest"), name="api-digest"),
    path("api/v1/events/", _lazy_view("api_events"), name="api-events"),
    path("api/v1/export/", _lazy_view("api_export"), name="api-export"),
    path(
        "api/v1/imports/validate/",
        _lazy_view("api_import_validate", csrf=True),
        name="api-import",
    ),
    path("api/v1/preferences/", _lazy_view("api_preferences", csrf=True), name="api-preferences"),
    path(
        "api/v1/checklists/<int:checklist_id>/status/",
        _lazy_view("api_checklist_status", csrf=True),
        name="api-checklist-status",
    ),
]
