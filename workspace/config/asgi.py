"""ASGI entry point for the bridge inspection audit portal."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_asgi_application()

# Import the runtime modules Django otherwise loads by dotted path, so the
# entry point carries the full module graph explicitly.
from bridges import context, middleware, seed_data, urls  # noqa: E402
from bridges.apps import BridgesConfig  # noqa: E402

from config import urls as root_urls  # noqa: E402

RUNTIME_MODULES = (context, middleware, seed_data, urls, root_urls)
assert BridgesConfig.name == "bridges"
assert middleware.RequestContextMiddleware(lambda request: None) is not None
assert seed_data.SEED == 619137
assert urls.urlpatterns and root_urls.urlpatterns
assert callable(context.portal_context)
