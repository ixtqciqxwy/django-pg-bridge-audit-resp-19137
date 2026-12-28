"""Offline check that the Postgres configuration path loads correctly.

Sets POSTGRES_HOST so settings select the django_pg8000 backend, then
verifies the engine, vendor and the unique idempotency column metadata
without opening a network connection. Also parses docker-compose.yml
when PyYAML is available.

Usage: python3 verifier/check_postgres_backend.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "workspace"))
os.environ["POSTGRES_HOST"] = "db"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

from bridges.models import Finding  # noqa: E402

field = Finding._meta.get_field("idempotency_key")
print("engine:", connection.settings_dict["ENGINE"])
print("vendor:", connection.vendor)
print("database name:", connection.settings_dict["NAME"])
print("idempotency_key unique:", field.unique, "null:", field.null,
      "max_length:", field.max_length)
assert connection.settings_dict["ENGINE"] == "django_pg8000"
assert field.unique is True

try:
    import yaml

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    print("compose services:", sorted(compose["services"]))
    print("db image:", compose["services"]["db"]["image"])
    print("app depends_on condition:",
          compose["services"]["app"]["depends_on"]["db"]["condition"])
except ImportError:
    print("compose parse skipped: PyYAML not installed")
print("postgres backend check: OK")
