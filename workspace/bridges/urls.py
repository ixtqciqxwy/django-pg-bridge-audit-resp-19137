"""URL routes for the review pages and the JSON reporting endpoints."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.audit_page, name="audit-page"),
    path("bridges/<int:bridge_id>/", views.bridge_detail_page, name="bridge-detail"),
    path("healthz/", views.healthz, name="healthz"),
    path("api/v1/bridges/", views.api_bridges, name="api-bridges"),
    path(
        "api/v1/bridges/<int:bridge_id>/",
        views.api_bridge_detail,
        name="api-bridge-detail",
    ),
    path("api/v1/findings/", views.api_findings, name="api-findings"),
    path("api/v1/catalogue/", views.api_catalogue, name="api-catalogue"),
    path("api/v1/reports/overview/", views.api_overview, name="api-overview"),
    path("api/v1/reports/districts/", views.api_district_report, name="api-districts"),
    path("api/v1/reports/elements/", views.api_element_report, name="api-elements"),
    path("api/v1/reports/backlog/", views.api_backlog, name="api-backlog"),
    path("api/v1/reports/risk-queue/", views.api_risk_queue, name="api-risk-queue"),
    path("api/v1/reports/schedule/", views.api_schedule, name="api-schedule"),
    path("api/v1/reports/renewal/", views.api_renewal, name="api-renewal"),
    path("api/v1/reports/quality/", views.api_quality, name="api-quality"),
    path("api/v1/search/", views.api_search, name="api-search"),
    path("api/v1/digest/", views.api_digest, name="api-digest"),
    path("api/v1/events/", views.api_events, name="api-events"),
    path("api/v1/export/", views.api_export, name="api-export"),
    path("api/v1/imports/validate/", views.api_import_validate, name="api-import"),
    path("api/v1/preferences/", views.api_preferences, name="api-preferences"),
    path(
        "api/v1/checklists/<int:checklist_id>/status/",
        views.api_checklist_status,
        name="api-checklist-status",
    ),
]
