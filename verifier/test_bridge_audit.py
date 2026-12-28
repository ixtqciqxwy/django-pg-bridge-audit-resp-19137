"""Behaviour only verifier for the bridge audit adaptation task.

Drives the HTTP contract through the Django test client against a throwaway
SQLite database seeded with the deterministic fixtures, and inspects the
shipped CSS, JS and template for the responsive contracts. It accepts media
queries or container queries, and localStorage or IndexedDB offline queues,
so structurally different correct implementations pass. It rejects fixed
wide layouts, sub 44px controls, missing ARIA drawer wiring, missing
offline queues, non idempotent sync and wrong validation status codes.

Target workspace comes from the TARGET_WORKSPACE environment variable.
"""
import json
import os
import re
import statistics
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TARGET = Path(os.environ.get("TARGET_WORKSPACE", "workspace")).resolve()
sys.path.insert(0, str(TARGET))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
_TMP = tempfile.mkdtemp(prefix="bridge-verifier-")
os.environ["BRIDGE_SQLITE_PATH"] = str(Path(_TMP) / "verifier.sqlite3")
os.environ.pop("POSTGRES_HOST", None)

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402
from django.test import Client  # noqa: E402

call_command("migrate", run_syncdb=True, verbosity=0)
from bridges.models import Bridge, Finding, SpanChecklist  # noqa: E402
from bridges.seed_data import seed_all  # noqa: E402

seed_all()

CSS = (TARGET / "bridges/static/css/audit.css").read_text(encoding="utf-8")
JS = (TARGET / "bridges/static/js/audit.js").read_text(encoding="utf-8")
TEMPLATE = (TARGET / "bridges/templates/audit.html").read_text(encoding="utf-8")


def post_finding(client, payload, key=None):
    headers = {}
    if key is not None:
        headers["HTTP_X_IDEMPOTENCY_KEY"] = key
    return client.post(
        "/api/v1/findings/",
        data=json.dumps(payload),
        content_type="application/json",
        **headers,
    )


class FixtureAndDesktopParityTests(unittest.TestCase):
    def test_seed_counts_are_deterministic(self):
        self.assertEqual(Bridge.objects.count(), 16)
        self.assertEqual(SpanChecklist.objects.count(), 96)
        self.assertGreaterEqual(Finding.objects.count(), 72)

    def test_seed_rerun_is_idempotent(self):
        before = (Bridge.objects.count(), SpanChecklist.objects.count())
        seed_all()
        self.assertEqual((Bridge.objects.count(), SpanChecklist.objects.count()), before)

    def test_bridges_list_desktop_parity(self):
        response = Client().get("/api/v1/bridges/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], 16)
        first = body["results"][0]
        for field in ("id", "name", "district", "river", "condition_score", "open_findings"):
            self.assertIn(field, first)

    def test_district_filter(self):
        body = Client().get("/api/v1/bridges/", {"district": "Northbank"}).json()
        self.assertEqual(body["count"], 4)
        self.assertTrue(all(row["district"] == "Northbank" for row in body["results"]))

    def test_severity_filter_actually_filters(self):
        expected = (
            Bridge.objects.filter(findings__severity="critical").distinct().count()
        )
        body = Client().get("/api/v1/bridges/", {"severity": "critical"}).json()
        self.assertEqual(body["count"], expected)
        self.assertLess(body["count"], 16)

    def test_combined_filters(self):
        expected = (
            Bridge.objects.filter(district="Eastvale", findings__severity="high")
            .distinct()
            .count()
        )
        body = Client().get(
            "/api/v1/bridges/", {"district": "Eastvale", "severity": "high"}
        ).json()
        self.assertEqual(body["count"], expected)

    def test_audit_page_keeps_review_table(self):
        response = Client().get("/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        for column in ("Bridge", "District", "River", "Condition", "Open findings"):
            self.assertIn(column, html)
        self.assertIn('name="viewport"', html)

    def test_bridges_list_p95_under_120ms(self):
        client = Client()
        for _ in range(3):
            client.get("/api/v1/bridges/")
        samples = []
        for _ in range(30):
            start = time.perf_counter()
            response = client.get("/api/v1/bridges/")
            samples.append((time.perf_counter() - start) * 1000)
            self.assertEqual(response.status_code, 200)
        p95 = statistics.quantiles(samples, n=20)[18]
        print(f"bridges list p95_ms={p95:.2f} median_ms={statistics.median(samples):.2f}")
        self.assertLess(p95, 120)


class IdempotentSyncTests(unittest.TestCase):
    def test_first_submission_created_then_duplicate_replays(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        payload = {"bridge_id": bridge_id, "severity": "high", "note": "Verifier sync probe"}
        first = post_finding(client, payload, key="verifier-key-alpha")
        self.assertEqual(first.status_code, 201)
        self.assertFalse(first.json()["duplicate"])
        replay = post_finding(client, payload, key="verifier-key-alpha")
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.json()["duplicate"])
        self.assertEqual(replay.json()["id"], first.json()["id"])
        self.assertEqual(
            Finding.objects.filter(idempotency_key="verifier-key-alpha").count(), 1
        )

    def test_different_key_creates_new_row(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        payload = {"bridge_id": bridge_id, "severity": "low", "note": "Second probe"}
        one = post_finding(client, payload, key="verifier-key-beta")
        two = post_finding(client, payload, key="verifier-key-gamma")
        self.assertEqual(one.status_code, 201)
        self.assertEqual(two.status_code, 201)
        self.assertNotEqual(one.json()["id"], two.json()["id"])

    def test_concurrent_retries_store_one_row(self):
        bridge_id = Bridge.objects.first().id
        payload = {"bridge_id": bridge_id, "severity": "medium", "note": "Concurrent probe"}

        def attempt(_):
            response = post_finding(Client(), payload, key="verifier-key-concurrent")
            return response.status_code, response.json().get("id")

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(attempt, range(6)))
        self.assertTrue(all(code in (200, 201) for code, _ in results), results)
        self.assertEqual(len({row_id for _, row_id in results}), 1, results)
        self.assertEqual(
            Finding.objects.filter(idempotency_key="verifier-key-concurrent").count(), 1
        )


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.client = Client()
        self.bridge_id = Bridge.objects.first().id
        self.before = Finding.objects.count()

    def assert_rejected_422(self, response):
        self.assertEqual(response.status_code, 422, response.content[:200])
        self.assertEqual(Finding.objects.count(), self.before)

    def test_invalid_severity_is_422_with_field_errors(self):
        response = post_finding(
            self.client,
            {"bridge_id": self.bridge_id, "severity": "urgent", "note": "Bad severity"},
            key="verifier-key-bad-severity",
        )
        self.assert_rejected_422(response)
        self.assertIn("severity", json.dumps(response.json()))

    def test_missing_note_is_422(self):
        response = post_finding(
            self.client,
            {"bridge_id": self.bridge_id, "severity": "low", "note": "  "},
            key="verifier-key-no-note",
        )
        self.assert_rejected_422(response)

    def test_unknown_bridge_is_422(self):
        response = post_finding(
            self.client,
            {"bridge_id": 999999, "severity": "low", "note": "Ghost bridge"},
            key="verifier-key-ghost",
        )
        self.assert_rejected_422(response)

    def test_missing_idempotency_key_is_422(self):
        response = post_finding(
            self.client,
            {"bridge_id": self.bridge_id, "severity": "low", "note": "No key"},
            key=None,
        )
        self.assert_rejected_422(response)

    def test_malformed_json_is_422(self):
        response = self.client.post(
            "/api/v1/findings/",
            data="{not json",
            content_type="application/json",
            HTTP_X_IDEMPOTENCY_KEY="verifier-key-malformed",
        )
        self.assert_rejected_422(response)


class ResponsiveContractTests(unittest.TestCase):
    def test_no_fixed_wide_layout(self):
        offenders = []
        for line in CSS.splitlines():
            stripped = line.strip()
            if stripped.startswith(("@media", "@container")):
                continue
            for match in re.finditer(r"(?<!max-)(?<!min-)\bwidth\s*:\s*(\d+)px", stripped):
                if int(match.group(1)) >= 700:
                    offenders.append(stripped)
            for match in re.finditer(r"\bmin-width\s*:\s*(\d+)px", stripped):
                if int(match.group(1)) >= 700:
                    offenders.append(stripped)
        self.assertEqual(offenders, [], f"fixed wide rules force overflow: {offenders}")

    def test_breakpoints_cover_drawer_and_card_widths(self):
        widths = [
            int(value)
            for value in re.findall(r"@(?:media|container)[^{]*max-width\s*:\s*(\d+)px", CSS)
        ]
        self.assertTrue(any(900 <= w <= 1024 for w in widths), widths)
        self.assertTrue(any(390 <= w <= 820 for w in widths), widths)

    def test_table_reflows_to_cards(self):
        self.assertTrue("grid-template-columns" in CSS, "card grid columns missing")
        self.assertRegex(CSS, r"(?:tbody\s+tr|\.defect-table\s+tr|tr)\s*\{[^}]*display\s*:\s*(grid|block|flex)")
        self.assertRegex(CSS, r"thead\s*\{[^}]*display\s*:\s*none")

    def test_overflow_mask_alone_is_not_enough(self):
        if "overflow-x" in CSS and "hidden" in CSS:
            self.assertTrue(
                "grid-template-columns" in CSS,
                "overflow-x hidden without card reflow is a clipping cheat",
            )

    def test_touch_targets_at_least_44px(self):
        self.assertRegex(CSS, r"min-height\s*:\s*(4[4-9]|[5-9]\d|\d{3,})px")
        self.assertRegex(CSS, r"min-width\s*:\s*(4[4-9]|[5-9]\d|\d{3,})px")
        small = [
            int(v)
            for v in re.findall(r"\.btn\s*\{[^}]*?(?<!min-)height\s*:\s*(\d+)px", CSS)
            if int(v) < 44
        ]
        self.assertEqual(small, [], "button height below 44px touch target")

    def test_fluid_sizing_primitives(self):
        self.assertTrue("box-sizing: border-box" in CSS.replace("box-sizing:border-box", "box-sizing: border-box"), "border-box sizing missing")
        self.assertRegex(CSS, r"max-width\s*:\s*100%")

    def test_drawer_aria_markup(self):
        self.assertTrue("aria-expanded" in TEMPLATE, "drawer button aria-expanded missing")
        self.assertTrue("aria-controls" in TEMPLATE, "drawer button aria-controls missing")
        html = Client().get("/").content.decode("utf-8")
        self.assertTrue("aria-expanded" in html, "rendered drawer aria-expanded missing")
        self.assertTrue("aria-controls" in html, "rendered drawer aria-controls missing")

    def test_drawer_js_escape_and_aria_toggle(self):
        self.assertTrue("Escape" in JS, "Escape key drawer close missing")
        self.assertTrue("aria-expanded" in JS, "aria-expanded toggle missing")

    def test_offline_queue_with_idempotency_header(self):
        self.assertTrue(
            "localStorage" in JS or "indexedDB" in JS,
            "offline findings must queue in localStorage or IndexedDB",
        )
        self.assertTrue("X-Idempotency-Key" in JS, "idempotency header missing")
        self.assertRegex(JS, r"addEventListener\(\s*[\"']online[\"']")
        self.assertTrue("/api/v1/findings/" in JS, "findings endpoint missing")


class SyncSemanticsExtraTests(unittest.TestCase):
    def test_duplicate_key_with_different_payload_replays_original(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        first = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "critical", "note": "Original note"},
            key="verifier-key-replay",
        )
        self.assertEqual(first.status_code, 201)
        replay = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "low", "note": "Changed note"},
            key="verifier-key-replay",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["id"], first.json()["id"])
        stored = Finding.objects.get(idempotency_key="verifier-key-replay")
        self.assertEqual(stored.note, "Original note")
        self.assertEqual(stored.severity, "critical")

    def test_idempotency_key_is_stored_on_the_row(self):
        bridge_id = Bridge.objects.first().id
        response = post_finding(
            Client(),
            {"bridge_id": bridge_id, "severity": "medium", "note": "Key storage probe"},
            key="verifier-key-stored",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            Finding.objects.filter(
                id=response.json()["id"], idempotency_key="verifier-key-stored"
            ).exists()
        )

    def test_severity_filter_state_survives_in_rendered_page(self):
        html = Client().get("/", {"severity": "high"}).content.decode("utf-8")
        self.assertTrue('value="high" selected' in html or "value='high' selected" in html,
                        "severity filter selection not rendered back")

    def test_bridges_ordered_and_typed(self):
        body = Client().get("/api/v1/bridges/").json()
        ids = [row["id"] for row in body["results"]]
        self.assertEqual(ids, sorted(ids))
        self.assertTrue(all(isinstance(row["condition_score"], int) for row in body["results"]))
        self.assertTrue(all(isinstance(row["open_findings"], int) for row in body["results"]))

    def test_findings_endpoint_rejects_get(self):
        self.assertEqual(Client().get("/api/v1/findings/").status_code, 405)


if __name__ == "__main__":
    unittest.main(verbosity=2)
