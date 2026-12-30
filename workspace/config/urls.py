"""Root URL configuration for the bridge inspection audit portal."""

from bridges import urls as bridge_urls
from django.urls import include, path

urlpatterns = [
    path("", include(bridge_urls)),
]
