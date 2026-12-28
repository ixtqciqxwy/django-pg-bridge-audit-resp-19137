from django.urls import path

from . import views

urlpatterns = [
    path("", views.audit_page, name="audit-page"),
    path("api/v1/bridges/", views.api_bridges, name="api-bridges"),
    path("api/v1/findings/", views.api_findings, name="api-findings"),
]
