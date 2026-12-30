"""Measure list endpoint latency, payload size and query count.

Runs against a target workspace copy on a throwaway SQLite database:
50 timed GET /api/v1/bridges/ calls after warmup, plus one filtered
request, printing one JSON line with p50, p95, payload bytes and query
counts. Used by audit/run_audit.sh for broken, reference and alternate
variants so the before and after numbers are comparable.

Usage: python3 verifier/benchmark.py [workspace-dir]
"""
import json
import os
import statistics
import sys

sys.dont_write_bytecode = True
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "workspace"
sys.path.insert(0, str(TARGET))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
_TMP = tempfile.mkdtemp(prefix="bridge-benchmark-")
os.environ["BRIDGE_SQLITE_PATH"] = str(Path(_TMP) / "benchmark.sqlite3")
os.environ.pop("POSTGRES_HOST", None)

import django

django.setup()

from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

call_command("migrate", run_syncdb=True, verbosity=0)
from bridges.seed_data import seed_all

seed_all()
client = Client()
for _ in range(5):
    client.get("/api/v1/bridges/")
samples = []
payload_bytes = 0
for _ in range(50):
    start = time.perf_counter()
    response = client.get("/api/v1/bridges/")
    samples.append((time.perf_counter() - start) * 1000)
    payload_bytes = len(response.content)
with CaptureQueriesContext(connection) as plain:
    client.get("/api/v1/bridges/")
with CaptureQueriesContext(connection) as filtered:
    client.get("/api/v1/bridges/", {"district": "Northbank", "severity": "high"})
print(
    json.dumps(
        {
            "samples": len(samples),
            "p50_ms": round(statistics.median(samples), 2),
            "p95_ms": round(statistics.quantiles(samples, n=20)[18], 2),
            "payload_bytes": payload_bytes,
            "queries_plain": len(plain.captured_queries),
            "queries_filtered": len(filtered.captured_queries),
        }
    )
)
