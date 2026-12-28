"""Settings for the bridge inspection audit portal.

PostgreSQL is used when POSTGRES_HOST is set (the Docker Compose stack).
Otherwise a local SQLite file keeps the workspace runnable for the verifier
and for offline development. The Postgres driver is pg8000 (BSD-3-Clause)
through django_pg8000 (MIT) so the dependency set stays free of copyleft
licences; psycopg would introduce LGPL-3.0.
"""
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
    "bridges",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

import importlib.util  # noqa: E402

if importlib.util.find_spec("whitenoise") is not None:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]

if os.environ.get("POSTGRES_HOST"):
    _pg_host = os.environ["POSTGRES_HOST"]
    _pg_port = os.environ.get("POSTGRES_PORT", "5432")
    _pg_options = {}
    if _pg_host.startswith("/"):
        # Unix socket directory, used by the live PostgreSQL check.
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
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
