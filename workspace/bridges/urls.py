from django.urls import path

from . import views

urlpatterns = [
    path("", views.audit_page, name="audit-page"),
    path("bridges/<int:bridge_id>/", views.bridge_detail_page, name="bridge-detail"),
    path("api/v1/bridges/", views.api_bridges, name="api-bridges"),
    path(
        "api/v1/bridges/<int:bridge_id>/",
        views.api_bridge_detail,
        name="api-bridge-detail",
    ),
    path("api/v1/findings/", views.api_findings, name="api-findings"),
]
