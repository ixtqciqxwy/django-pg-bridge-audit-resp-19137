"""Liveness and readiness probes for the container stack.

The compose healthcheck and the load balancer both need a cheap answer
that distinguishes a dead process from a live process whose database is
unreachable. Readiness runs one round trip query and reports the register
counts, so an empty database is visible before traffic arrives.
"""

import os
import time
import uuid

from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from .models import Bridge, Finding, SpanChecklist


def database_round_trip():
    """Run a trivial query and return the measured latency in ms."""
    started = time.perf_counter()
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        row = cursor.fetchone()
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return {"ok": bool(row and row[0] == 1), "latency_ms": elapsed_ms}


def cache_round_trip():
    """Write and read back a probe key on the live Redis cache."""
    import redis

    client = redis.Redis(
        host=os.environ["REDIS_HOST"],
        port=int(os.environ.get("REDIS_PORT", "6379")),
        socket_connect_timeout=2,
        socket_timeout=2,
        decode_responses=True,
    )
    key = "bridge:health:probe"
    value = uuid.uuid4().hex
    started = time.perf_counter()
    client.set(key, value, ex=30)
    stored = client.get(key)
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    return {"ok": stored == value, "latency_ms": latency_ms}


def pending_migrations():
    """Names of migrations the database has not applied yet."""
    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    plan = executor.migration_plan(targets)
    return [migration.name for migration, _backwards in plan]


def register_counts():
    """Row counts for the three register tables."""
    return {
        "bridges": Bridge.objects.count(),
        "checklists": SpanChecklist.objects.count(),
        "findings": Finding.objects.count(),
    }


def readiness_payload():
    """Combined readiness report for the health endpoint."""
    checks = {}
    try:
        checks["database"] = database_round_trip()
    except Exception as error:  # probe must report, never raise
        checks["database"] = {"ok": False, "error": type(error).__name__}
    try:
        pending = pending_migrations()
        checks["migrations"] = {"ok": not pending, "pending": pending}
    except Exception as error:
        checks["migrations"] = {"ok": False, "error": type(error).__name__}
    if os.environ.get("REDIS_HOST"):
        try:
            checks["cache"] = cache_round_trip()
        except Exception as error:  # probe must report, never raise
            checks["cache"] = {"ok": False, "error": type(error).__name__}
    counts = {}
    if checks["database"]["ok"]:
        try:
            counts = register_counts()
        except Exception as error:
            checks["register"] = {"ok": False, "error": type(error).__name__}
    ready = all(check.get("ok") for check in checks.values())
    return {
        "status": "ready" if ready else "degraded",
        "ready": ready,
        "vendor": connection.vendor,
        "checks": checks,
        "counts": counts,
    }
