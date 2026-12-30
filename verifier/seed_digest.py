"""Print a deterministic SHA-256 digest of the seeded fixtures.

Seeds a throwaway SQLite database from seed 619137, serializes every
bridge, span checklist and finding row in id order as canonical JSON,
and prints the digest plus row counts. Two runs must print the same
digest, which is the fixture reproducibility evidence.

Usage: python3 verifier/seed_digest.py
"""
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "workspace"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
_TMP = tempfile.mkdtemp(prefix="bridge-seed-digest-")
os.environ["BRIDGE_SQLITE_PATH"] = str(Path(_TMP) / "digest.sqlite3")
os.environ.pop("POSTGRES_HOST", None)

import django

django.setup()

from django.core.management import call_command

call_command("migrate", run_syncdb=True, verbosity=0)
from bridges.models import Bridge, Finding, SpanChecklist
from bridges.seed_data import seed_all

seed_all()
rows = {
    "bridges": list(
        Bridge.objects.order_by("id").values(
            "id", "name", "district", "river", "built_year", "length_m", "condition_score"
        )
    ),
    "checklists": list(
        SpanChecklist.objects.order_by("id").values(
            "id", "bridge_id", "span_no", "element", "status"
        )
    ),
    "findings": list(
        Finding.objects.order_by("id").values(
            "id", "bridge_id", "checklist_id", "severity", "note", "idempotency_key"
        )
    ),
}
canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str)
print("seed: 619137")
print(
    f"bridges={len(rows['bridges'])} checklists={len(rows['checklists'])} "
    f"findings={len(rows['findings'])}"
)
print("seed_sha256:", hashlib.sha256(canonical.encode("utf-8")).hexdigest())
