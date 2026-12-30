"""Settings for the bridge inspection audit portal.

PostgreSQL is used when POSTGRES_HOST is set, which is how the Docker
Compose stack runs the application against the real database container.
Otherwise a local SQLite file keeps the workspace runnable for offline
development and the behaviour verifier. The Postgres driver is pg8000
through the django_pg8000 backend, both permissively licensed.
"""

import importlib.util
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "local-dev-placeholder-not-a-credential")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "bridges.apps.BridgesConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "bridges.middleware.RequestContextMiddleware",
    "django.middleware.common.CommonMiddleware",
]

if importlib.util.find_spec("whitenoise") is not None:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "bridges.context.portal_context",
            ]
        },
    }
]

if os.environ.get("POSTGRES_HOST"):
    _pg_host = os.environ["POSTGRES_HOST"]
    _pg_port = os.environ.get("POSTGRES_PORT", "5432")
    _pg_options = {}
    if _pg_host.startswith("/"):
        _pg_options["unix_sock"] = f"{_pg_host}/.s.PGSQL.{_pg_port}"
        _pg_host, _pg_port = "", ""
    DATABASES = {
        "default": {
            "ENGINE": "django_pg8000",
            "NAME": os.environ.get("POSTGRES_DB", "bridge_audit"),
            "USER": os.environ.get("POSTGRES_USER", "bridge_audit"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": _pg_host,
            "PORT": _pg_port,
            "OPTIONS": _pg_options,
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("BRIDGE_SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
            "OPTIONS": {"timeout": 20},
        }
    }

STATIC_URL = "static/"
STATIC_ROOT = Path(os.environ.get("STATIC_ROOT", BASE_DIR / "staticfiles"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en-gb"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "portal": {
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "portal",
        }
    },
    "loggers": {
        "bridges": {
            "handlers": ["console"],
            "level": os.environ.get("BRIDGE_LOG_LEVEL", "INFO"),
            "propagate": False,
        }
    },
}
