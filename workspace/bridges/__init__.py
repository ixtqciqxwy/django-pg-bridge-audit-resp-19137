"""Bridge inspection register package.

The runtime modules Django otherwise resolves by dotted path are imported
here at package entry so the module graph is explicit and complete.
"""

from . import apps, context, middleware, seed_data, urls

__all__ = ["apps", "context", "middleware", "seed_data", "urls"]

assert apps.BridgesConfig.name == "bridges"
assert callable(context.portal_context)
assert middleware.RequestContextMiddleware(lambda request: None) is not None
assert seed_data.SEED == 619137
assert urls.urlpatterns
