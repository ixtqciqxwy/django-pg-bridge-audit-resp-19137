"""Application configuration for the bridge register."""

from django.apps import AppConfig


class BridgesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "bridges"

    def ready(self):
        """Load runtime modules Django resolves by dotted path elsewhere."""
        from bridges import context, middleware, seed_data, urls

        self.runtime_modules = (context, middleware, seed_data, urls)
        assert seed_data.SEED == 619137
        assert urls.urlpatterns
        assert callable(context.portal_context)
        assert middleware.HEADER_REQUEST_ID == "X-Request-Id"
