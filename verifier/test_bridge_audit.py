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

sys.dont_write_bytecode = True
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TARGET = Path(os.environ.get("TARGET_WORKSPACE", "workspace")).resolve()
sys.path.insert(0, str(TARGET))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
if os.environ.get("BRIDGE_USE_POSTGRES") == "1":
    # Caller supplies POSTGRES_HOST/PORT/DB/USER/PASSWORD for a real
    # PostgreSQL run; the same behaviour tests execute against it.
    pass
else:
    _TMP = tempfile.mkdtemp(prefix="bridge-verifier-")
    os.environ["BRIDGE_SQLITE_PATH"] = str(Path(_TMP) / "verifier.sqlite3")
    os.environ.pop("POSTGRES_HOST", None)

import django

django.setup()

from django.core.management import call_command
from django.test import Client

call_command("migrate", run_syncdb=True, verbosity=0)
from bridges.models import Bridge, Finding, SpanChecklist
from bridges.seed_data import seed_all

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
        self.assertRegex(
            CSS,
            r"(?:tbody\s+tr|\.defect-table\s+tr|tr)\s*\{[^}]*"
            r"display\s*:\s*(grid|block|flex)",
        )
        self.assertRegex(CSS, r"thead\s*\{[^}]*display\s*:\s*none")

    def test_overflow_mask_alone_is_not_enough(self):
        if "overflow-x" in CSS and "hidden" in CSS:
            self.assertTrue(
                "grid-template-columns" in CSS,
                "overflow-x hidden without card reflow is a clipping shortcut",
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
        normalized = CSS.replace("box-sizing:border-box", "box-sizing: border-box")
        self.assertTrue("box-sizing: border-box" in normalized, "border-box missing")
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


class CoupledSyncFaultTests(unittest.TestCase):
    """Fault coupling between the offline queue, the unique key column,
    validation order and the read side filters and counters."""

    def test_concurrent_distinct_keys_each_land_once(self):
        bridge_id = Bridge.objects.first().id
        keys = [f"verifier-distinct-{index}" for index in range(8)]

        def attempt(key):
            response = post_finding(
                Client(),
                {"bridge_id": bridge_id, "severity": "low", "note": f"Distinct {key}"},
                key=key,
            )
            return response.status_code, response.json().get("id")

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, keys))
        self.assertTrue(all(code == 201 for code, _ in results), results)
        self.assertEqual(len({row_id for _, row_id in results}), 8, results)
        stored = set(
            Finding.objects.filter(idempotency_key__in=keys).values_list(
                "idempotency_key", flat=True
            )
        )
        self.assertEqual(stored, set(keys))

    def test_mixed_duplicate_and_distinct_concurrent_retries(self):
        bridge_id = Bridge.objects.first().id
        jobs = [("verifier-mixed-shared", "Shared retry")] * 6 + [
            (f"verifier-mixed-solo-{index}", f"Solo {index}") for index in range(4)
        ]

        def attempt(job):
            key, note = job
            response = post_finding(
                Client(),
                {"bridge_id": bridge_id, "severity": "high", "note": note},
                key=key,
            )
            return key, response.status_code, response.json().get("id")

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(attempt, jobs))
        self.assertTrue(all(code in (200, 201) for _, code, _ in results), results)
        shared_ids = {row_id for key, _, row_id in results if key == "verifier-mixed-shared"}
        self.assertEqual(len(shared_ids), 1, results)
        self.assertEqual(
            Finding.objects.filter(idempotency_key__startswith="verifier-mixed-").count(), 5
        )

    def test_rejected_payload_does_not_consume_the_key(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        rejected = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "urgent", "note": "Fix me later"},
            key="verifier-key-reusable",
        )
        self.assertEqual(rejected.status_code, 422)
        self.assertFalse(
            Finding.objects.filter(idempotency_key="verifier-key-reusable").exists()
        )
        corrected = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "medium", "note": "Fix me later"},
            key="verifier-key-reusable",
        )
        self.assertEqual(corrected.status_code, 201)
        self.assertFalse(corrected.json()["duplicate"])

    def test_invalid_replay_is_422_and_original_row_untouched(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        first = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "critical", "note": "Keep this row"},
            key="verifier-key-guarded",
        )
        self.assertEqual(first.status_code, 201)
        invalid = post_finding(
            client,
            {"bridge_id": 999999, "severity": "low", "note": "Overwrite attempt"},
            key="verifier-key-guarded",
        )
        self.assertEqual(invalid.status_code, 422)
        stored = Finding.objects.get(idempotency_key="verifier-key-guarded")
        self.assertEqual(stored.note, "Keep this row")
        self.assertEqual(stored.severity, "critical")
        replay = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "critical", "note": "Keep this row"},
            key="verifier-key-guarded",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["id"], first.json()["id"])

    def test_partial_queue_flush_keeps_good_rows_and_retry_completes(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        queue = [
            ("verifier-flush-a", {"bridge_id": bridge_id, "severity": "low", "note": "Flush A"}),
            ("verifier-flush-b", {"bridge_id": bridge_id, "severity": "bogus", "note": "Flush B"}),
            ("verifier-flush-c", {"bridge_id": bridge_id, "severity": "high", "note": "Flush C"}),
        ]
        codes = [post_finding(client, payload, key=key).status_code for key, payload in queue]
        self.assertEqual(codes, [201, 422, 201])
        self.assertEqual(
            Finding.objects.filter(idempotency_key__startswith="verifier-flush-").count(), 2
        )
        retry = post_finding(
            client,
            {"bridge_id": bridge_id, "severity": "medium", "note": "Flush B"},
            key="verifier-flush-b",
        )
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(
            Finding.objects.filter(idempotency_key__startswith="verifier-flush-").count(), 3
        )

    def test_open_findings_counter_increments_once_despite_retries(self):
        client = Client()
        bridge_id = Bridge.objects.first().id

        def open_count():
            body = client.get("/api/v1/bridges/").json()
            return next(row["open_findings"] for row in body["results"] if row["id"] == bridge_id)

        before = open_count()
        payload = {"bridge_id": bridge_id, "severity": "low", "note": "Counter probe"}
        codes = [
            post_finding(client, payload, key="verifier-key-counter").status_code
            for _ in range(4)
        ]
        self.assertEqual(codes, [201, 200, 200, 200])
        self.assertEqual(open_count(), before + 1)

    def test_synced_finding_appears_once_in_severity_filter(self):
        client = Client()
        bridge = None
        severity = None
        for candidate in Bridge.objects.order_by("id"):
            present = set(candidate.findings.values_list("severity", flat=True))
            missing = [s for s in ("low", "medium", "high", "critical") if s not in present]
            if missing:
                bridge, severity = candidate, missing[0]
                break
        self.assertIsNotNone(bridge, "seed data leaves no bridge missing a severity")
        before_ids = [
            row["id"]
            for row in client.get("/api/v1/bridges/", {"severity": severity}).json()["results"]
        ]
        self.assertNotIn(bridge.id, before_ids)
        payload = {"bridge_id": bridge.id, "severity": severity, "note": "Filter coupling probe"}
        self.assertEqual(
            post_finding(client, payload, key="verifier-key-filter-coupling").status_code, 201
        )
        self.assertEqual(
            post_finding(client, payload, key="verifier-key-filter-coupling").status_code, 200
        )
        after_ids = [
            row["id"]
            for row in client.get("/api/v1/bridges/", {"severity": severity}).json()["results"]
        ]
        self.assertEqual(after_ids.count(bridge.id), 1)
        self.assertEqual(len(after_ids), len(before_ids) + 1)


class BoundaryValidationTests(unittest.TestCase):
    def test_boundary_payload_matrix_is_422_and_stores_nothing(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        valid = {"bridge_id": bridge_id, "severity": "low", "note": "Boundary probe"}
        cases = [
            ("boolean bridge_id", {**valid, "bridge_id": True}, "verifier-bound-bool"),
            ("string bridge_id", {**valid, "bridge_id": str(bridge_id)}, "verifier-bound-str"),
            ("float bridge_id", {**valid, "bridge_id": bridge_id + 0.5}, "verifier-bound-float"),
            ("null bridge_id", {**valid, "bridge_id": None}, "verifier-bound-null-bridge"),
            ("missing bridge_id", {"severity": "low", "note": "x"}, "verifier-bound-no-bridge"),
            ("uppercase severity", {**valid, "severity": "HIGH"}, "verifier-bound-case"),
            ("null severity", {**valid, "severity": None}, "verifier-bound-null-sev"),
            ("numeric note", {**valid, "note": 123}, "verifier-bound-note-num"),
            ("null note", {**valid, "note": None}, "verifier-bound-note-null"),
            ("empty object", {}, "verifier-bound-empty"),
            ("overlong key", valid, "k" * 81),
            ("whitespace key", valid, "   "),
        ]
        before = Finding.objects.count()
        for label, payload, key in cases:
            with self.subTest(case=label):
                response = post_finding(client, payload, key=key)
                self.assertEqual(response.status_code, 422, response.content[:200])
                self.assertIn("errors", response.json())
                self.assertEqual(Finding.objects.count(), before)
        raw_cases = [
            ("json array body", "[1, 2, 3]"),
            ("empty body", ""),
            ("json string body", '"finding"'),
        ]
        for label, raw in raw_cases:
            with self.subTest(case=label):
                response = client.post(
                    "/api/v1/findings/",
                    data=raw,
                    content_type="application/json",
                    HTTP_X_IDEMPOTENCY_KEY="verifier-bound-raw",
                )
                self.assertEqual(response.status_code, 422, response.content[:200])
                self.assertEqual(Finding.objects.count(), before)
        print(f"boundary rejection cases={len(cases) + len(raw_cases)}")

    def test_key_at_80_character_limit_is_accepted_and_replays(self):
        client = Client()
        bridge_id = Bridge.objects.first().id
        key = "k" * 80
        payload = {"bridge_id": bridge_id, "severity": "low", "note": "Limit key probe"}
        first = post_finding(client, payload, key=key)
        self.assertEqual(first.status_code, 201, first.content[:200])
        replay = post_finding(client, payload, key=key)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["id"], first.json()["id"])
        self.assertEqual(Finding.objects.filter(idempotency_key=key).count(), 1)

    def test_note_whitespace_is_trimmed_before_storage(self):
        bridge_id = Bridge.objects.first().id
        response = post_finding(
            Client(),
            {"bridge_id": bridge_id, "severity": "low", "note": "  padded field note  "},
            key="verifier-key-trimmed-note",
        )
        self.assertEqual(response.status_code, 201)
        stored = Finding.objects.get(idempotency_key="verifier-key-trimmed-note")
        self.assertEqual(stored.note, "padded field note")

    def test_long_and_unicode_notes_round_trip_intact(self):
        bridge_id = Bridge.objects.first().id
        long_note = "桥面铺装裂缝复查 " + ("detail " * 300)
        response = post_finding(
            Client(),
            {"bridge_id": bridge_id, "severity": "medium", "note": long_note.strip()},
            key="verifier-key-long-note",
        )
        self.assertEqual(response.status_code, 201, response.content[:200])
        stored = Finding.objects.get(idempotency_key="verifier-key-long-note")
        self.assertEqual(stored.note, long_note.strip())
        self.assertGreater(len(stored.note), 2000)


class FilterInvariantTests(unittest.TestCase):
    def test_every_severity_filter_matches_database_without_duplicates(self):
        client = Client()
        for severity in ("low", "medium", "high", "critical"):
            with self.subTest(severity=severity):
                expected_ids = list(
                    Bridge.objects.filter(findings__severity=severity)
                    .distinct()
                    .order_by("id")
                    .values_list("id", flat=True)
                )
                body = client.get("/api/v1/bridges/", {"severity": severity}).json()
                self.assertEqual([row["id"] for row in body["results"]], expected_ids)
                self.assertEqual(body["count"], len(expected_ids))

    def test_open_findings_not_inflated_by_the_severity_join(self):
        body = Client().get("/api/v1/bridges/", {"severity": "critical"}).json()
        self.assertGreater(body["count"], 0)
        for row in body["results"]:
            actual = Finding.objects.filter(bridge_id=row["id"]).count()
            self.assertEqual(row["open_findings"], actual, row)

    def test_filter_values_are_whitespace_trimmed(self):
        body = Client().get(
            "/api/v1/bridges/", {"district": "  Northbank  ", "severity": " high "}
        ).json()
        expected = (
            Bridge.objects.filter(district="Northbank", findings__severity="high")
            .distinct()
            .count()
        )
        self.assertEqual(body["count"], expected)
        self.assertTrue(all(row["district"] == "Northbank" for row in body["results"]))

    def test_unknown_district_returns_empty_api_and_page(self):
        body = Client().get("/api/v1/bridges/", {"district": "Nowhere"}).json()
        self.assertEqual(body, {"count": 0, "results": []})
        page = Client().get("/", {"district": "Nowhere"})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.content.decode("utf-8").count("severity-toggle"), 0)

    def test_district_page_renders_only_that_district_rows(self):
        html = Client().get("/", {"district": "Northbank"}).content.decode("utf-8")
        self.assertIn('value="Northbank"', html)
        self.assertEqual(html.count("severity-toggle"), 4)


class ResponsiveInteractionContractTests(unittest.TestCase):
    def test_aria_controls_points_at_an_existing_drawer_id(self):
        match = re.search(r'aria-controls="([^"]+)"', TEMPLATE)
        self.assertIsNotNone(match, "aria-controls attribute missing")
        self.assertIn(f'id="{match.group(1)}"', TEMPLATE)

    def test_escape_closes_drawer_and_returns_focus(self):
        self.assertIn("Escape", JS)
        self.assertRegex(JS, r"\.focus\(\)")

    def test_queue_entry_is_removed_only_after_server_acknowledgement(self):
        self.assertIn("response.ok", JS)
        self.assertIn("422", JS)
        self.assertRegex(
            JS,
            r"entry\.key !== item\.key|dequeue\(item\.key\)|delete\(key\)",
        )

    def test_phone_breakpoint_collapses_cards_to_one_column(self):
        self.assertRegex(
            CSS, r"grid-template-columns\s*:\s*(1fr|minmax\(\s*0\s*,\s*1fr\s*\))\s*;"
        )

    def test_client_key_is_generated_once_and_stored_with_the_queue_entry(self):
        self.assertIn("randomUUID", JS)
        self.assertRegex(JS, r"key\s*:\s*(newKey\(\)|key\b)")


class ChecklistCouplingTests(unittest.TestCase):
    """A finding may name the span checklist it came from; the checklist
    must belong to the same bridge, coupling sync payloads to the domain
    hierarchy instead of accepting dangling references."""

    def test_checklist_of_same_bridge_is_stored_and_echoed(self):
        bridge = Bridge.objects.first()
        checklist = bridge.checklists.first()
        response = post_finding(
            Client(),
            {
                "bridge_id": bridge.id,
                "checklist_id": checklist.id,
                "severity": "high",
                "note": "Checklist coupled probe",
            },
            key="verifier-key-checklist-ok",
        )
        self.assertEqual(response.status_code, 201, response.content[:200])
        body = response.json()
        self.assertEqual(body["bridge_id"], bridge.id)
        self.assertEqual(body["checklist_id"], checklist.id)
        self.assertEqual(body["severity"], "high")
        stored = Finding.objects.get(idempotency_key="verifier-key-checklist-ok")
        self.assertEqual(stored.checklist_id, checklist.id)

    def test_checklist_of_another_bridge_is_422_and_key_stays_usable(self):
        bridge = Bridge.objects.first()
        other_checklist = Bridge.objects.exclude(id=bridge.id).first().checklists.first()
        rejected = post_finding(
            Client(),
            {
                "bridge_id": bridge.id,
                "checklist_id": other_checklist.id,
                "severity": "low",
                "note": "Wrong bridge checklist",
            },
            key="verifier-key-checklist-wrong",
        )
        self.assertEqual(rejected.status_code, 422, rejected.content[:200])
        self.assertIn("checklist_id", json.dumps(rejected.json()))
        self.assertFalse(
            Finding.objects.filter(idempotency_key="verifier-key-checklist-wrong").exists()
        )
        corrected = post_finding(
            Client(),
            {
                "bridge_id": bridge.id,
                "checklist_id": bridge.checklists.first().id,
                "severity": "low",
                "note": "Wrong bridge checklist",
            },
            key="verifier-key-checklist-wrong",
        )
        self.assertEqual(corrected.status_code, 201)

    def test_unknown_or_boolean_checklist_is_422(self):
        bridge_id = Bridge.objects.first().id
        for label, checklist_id in (("unknown", 999999), ("boolean", True), ("string", "3")):
            with self.subTest(case=label):
                response = post_finding(
                    Client(),
                    {
                        "bridge_id": bridge_id,
                        "checklist_id": checklist_id,
                        "severity": "low",
                        "note": "Bad checklist probe",
                    },
                    key=f"verifier-key-checklist-{label}",
                )
                self.assertEqual(response.status_code, 422, response.content[:200])


class QueryBudgetTests(unittest.TestCase):
    def test_bridges_list_stays_within_query_budget(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client = Client()
        client.get("/api/v1/bridges/")
        with CaptureQueriesContext(connection) as plain:
            response = client.get("/api/v1/bridges/")
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(plain.captured_queries), 3, plain.captured_queries)
        with CaptureQueriesContext(connection) as filtered:
            response = client.get(
                "/api/v1/bridges/", {"district": "Northbank", "severity": "high"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(filtered.captured_queries), 3, filtered.captured_queries)
        print(
            f"bridges list queries plain={len(plain.captured_queries)} "
            f"filtered={len(filtered.captured_queries)}"
        )


class SyncStatusAndAdaptationContractTests(unittest.TestCase):
    def test_sync_status_live_region_is_rendered(self):
        self.assertIn('id="sync-status"', TEMPLATE)
        self.assertIn('aria-live="polite"', TEMPLATE)
        html = Client().get("/").content.decode("utf-8")
        self.assertIn('id="sync-status"', html)

    def test_js_announces_queue_and_sync_completion(self):
        self.assertIn("sync-status", JS)
        self.assertIn("textContent", JS)
        self.assertRegex(JS, r"queued for sync")
        self.assertRegex(JS, r"synced")

    def test_failed_flush_retries_with_capped_backoff(self):
        self.assertIn("setTimeout", JS)
        self.assertRegex(JS, r"Math\.min\([^)]*\*\s*2,\s*30000\)")

    def test_queue_flushes_in_fifo_order(self):
        self.assertRegex(JS, r"queue\[0\]|\.reduce\(")

    def test_drawer_traps_tab_focus_while_open(self):
        self.assertIn('"Tab"', JS)
        self.assertIn("shiftKey", JS)
        self.assertIn("preventDefault", JS)

    def test_reduced_motion_dark_scheme_and_print_styles_exist(self):
        self.assertIn("prefers-reduced-motion", CSS)
        self.assertIn("prefers-color-scheme: dark", CSS)
        self.assertRegex(CSS, r"@media print")


class BridgeDetailAndSearchTests(unittest.TestCase):
    def test_detail_api_returns_checklists_findings_and_band(self):
        bridge = Bridge.objects.first()
        response = Client().get(f"/api/v1/bridges/{bridge.id}/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], bridge.id)
        self.assertEqual(len(body["checklists"]), 6)
        self.assertEqual(
            [item["span_no"] for item in body["checklists"]], [1, 2, 3, 4, 5, 6]
        )
        self.assertEqual(body["open_findings"], len(body["findings"]))
        self.assertIn(body["condition_band"], ("good", "fair", "poor", "critical"))
        self.assertIsInstance(body["risk_score"], int)

    def test_detail_api_unknown_bridge_is_404(self):
        response = Client().get("/api/v1/bridges/999999/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("errors", response.json())

    def test_detail_page_renders_checklists_and_back_link(self):
        bridge = Bridge.objects.first()
        response = Client().get(f"/bridges/{bridge.id}/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn(bridge.name, html)
        self.assertIn("Span checklists", html)
        self.assertIn('href="/"', html)
        self.assertIn('name="viewport"', html)

    def test_list_rows_carry_condition_band_matching_score(self):
        body = Client().get("/api/v1/bridges/").json()
        for row in body["results"]:
            score = row["condition_score"]
            expected = (
                "good" if score >= 80 else
                "fair" if score >= 65 else
                "poor" if score >= 50 else
                "critical"
            )
            self.assertEqual(row["condition_band"], expected, row)

    def test_search_query_matches_name_river_and_district(self):
        client = Client()
        bridge = Bridge.objects.first()
        by_name = client.get("/api/v1/bridges/", {"q": bridge.name}).json()
        self.assertEqual([row["id"] for row in by_name["results"]], [bridge.id])
        river_word = bridge.river.split()[-1].lower()
        by_river = client.get("/api/v1/bridges/", {"q": river_word}).json()
        expected = Bridge.objects.filter(river__icontains=river_word).count()
        self.assertEqual(by_river["count"], expected)
        self.assertGreater(by_river["count"], 0)

    def test_search_composes_with_district_and_severity(self):
        body = Client().get(
            "/api/v1/bridges/",
            {"q": "bridge", "district": "Northbank", "severity": "high"},
        ).json()
        expected = (
            Bridge.objects.filter(district="Northbank", findings__severity="high")
            .distinct()
            .count()
        )
        self.assertEqual(body["count"], expected)
        self.assertTrue(all(row["district"] == "Northbank" for row in body["results"]))

    def test_search_with_no_match_returns_empty_and_page_keeps_query(self):
        body = Client().get("/api/v1/bridges/", {"q": "zzzz-no-match"}).json()
        self.assertEqual(body, {"count": 0, "results": []})
        html = Client().get("/", {"q": "Alder"}).content.decode("utf-8")
        self.assertIn('value="Alder"', html)
        self.assertIn('name="q"', html)

class ReportingEndpointTests(unittest.TestCase):
    """Programme reporting surfaces that ship with the starting portal."""

    def test_healthz_reports_ready_with_counts(self):
        response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ready"])
        self.assertEqual(body["counts"]["bridges"], 16)
        self.assertEqual(body["counts"]["checklists"], 96)
        self.assertIn("X-Request-Id", response.headers)

    def test_catalogue_lists_programme_vocabulary(self):
        body = Client().get("/api/v1/catalogue/").json()
        self.assertEqual(len(body["districts"]), 4)
        self.assertEqual(len(body["elements"]), 6)
        self.assertEqual(
            [row["name"] for row in body["severities"]],
            ["low", "medium", "high", "critical"],
        )

    def test_overview_and_district_report_agree(self):
        client = Client()
        overview = client.get("/api/v1/reports/overview/").json()
        districts = client.get("/api/v1/reports/districts/").json()["results"]
        self.assertEqual(overview["bridges"], 16)
        self.assertEqual(sum(row["bridges"] for row in districts), 16)
        self.assertEqual(
            sum(row["open_findings"] for row in districts),
            overview["open_findings"],
        )

    def test_element_and_backlog_reports(self):
        client = Client()
        elements = client.get("/api/v1/reports/elements/").json()["results"]
        self.assertEqual(sum(row["checklists"] for row in elements), 96)
        backlog = client.get("/api/v1/reports/backlog/").json()
        self.assertEqual(
            sum(row["findings"] for row in backlog["rows"]), backlog["total"]
        )
        self.assertGreaterEqual(backlog["total"], 72)

    def test_risk_queue_is_ranked_and_filterable(self):
        client = Client()
        body = client.get("/api/v1/reports/risk-queue/").json()
        scores = [row["queue_score"] for row in body["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        north = client.get(
            "/api/v1/reports/risk-queue/", {"district": "Northbank"}
        ).json()
        self.assertTrue(
            all(row["district"] == "Northbank" for row in north["results"])
        )
        bad = client.get("/api/v1/reports/risk-queue/", {"district": "Nowhere"})
        self.assertEqual(bad.status_code, 422)

    def test_schedule_and_renewal_reports(self):
        client = Client()
        schedule = client.get("/api/v1/reports/schedule/").json()
        self.assertEqual(schedule["pagination"]["total"], 16)
        dues = [row["next_due"] for row in schedule["results"]]
        self.assertEqual(dues, sorted(dues))
        renewal = client.get(
            "/api/v1/reports/renewal/", {"built_from": "1958", "built_to": "1980"}
        ).json()
        self.assertTrue(
            all(1958 <= row["built_year"] <= 1980 for row in renewal["results"])
        )
        bad = client.get("/api/v1/reports/renewal/", {"built_from": "soon"})
        self.assertEqual(bad.status_code, 422)

    def test_quality_report_checks_whole_register(self):
        body = Client().get("/api/v1/reports/quality/").json()
        self.assertEqual(body["bridges_checked"], 16)
        self.assertEqual(body["checklists_checked"], 96)
        self.assertGreaterEqual(body["findings_checked"], 72)
        self.assertEqual(body["issue_count"], len(body["issues"]))

    def test_ranked_search_matches_river_and_district(self):
        client = Client()
        bridge = Bridge.objects.first()
        river_word = bridge.river.split()[-1]
        body = client.get("/api/v1/search/", {"q": river_word}).json()
        self.assertGreater(body["count"], 0)
        self.assertTrue(
            all("river" in row["matched_fields"] for row in body["results"])
        )
        empty = client.get("/api/v1/search/", {"q": "zzzz"}).json()
        self.assertEqual(empty["count"], 0)

    def test_digest_and_events_endpoints(self):
        client = Client()
        digest = client.get("/api/v1/digest/").json()
        self.assertIn("Urgent queue", digest["text"])
        self.assertIn("District backlog", digest["text"])
        events = client.get("/api/v1/events/").json()
        self.assertGreater(events["count"], 0)
        self.assertIn("seeded", events["totals_by_kind"])

    def test_export_csv_and_json_downloads(self):
        client = Client()
        csv_response = client.get("/api/v1/export/", {"district": "Northbank"})
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("text/csv", csv_response.headers["Content-Type"])
        lines = csv_response.content.decode("utf-8").strip().splitlines()
        self.assertEqual(len(lines), 5)
        json_response = client.get("/api/v1/export/", {"format": "json"})
        self.assertEqual(json_response.json()["count"], 16)
        bad = client.get("/api/v1/export/", {"format": "xml"})
        self.assertEqual(bad.status_code, 422)

    def test_import_validation_reports_bad_rows(self):
        client = Client()
        bridge = Bridge.objects.first()
        payload = {
            "rows": [
                {
                    "bridge_name": bridge.name,
                    "severity": "high",
                    "note": "Imported crack note",
                    "span_no": 2,
                },
                {"bridge_name": "Ghost", "severity": "low", "note": "Nope"},
                {"bridge_name": bridge.name, "severity": "urgent", "note": "Bad"},
            ]
        }
        response = client.post(
            "/api/v1/imports/validate/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertEqual(body["accepted"], 1)
        self.assertEqual(body["rejected"], 2)
        self.assertEqual(body["cleaned"][0]["bridge_id"], bridge.id)

    def test_preferences_round_trip_through_cookie(self):
        client = Client()
        response = client.post(
            "/api/v1/preferences/",
            data=json.dumps(
                {"home_district": "Eastvale", "density": "compact", "page_size": 50}
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["home_district"], "Eastvale")
        fetched = client.get("/api/v1/preferences/").json()
        self.assertEqual(fetched["density"], "compact")
        self.assertEqual(fetched["page_size"], 50)

    def test_checklist_status_update_and_validation(self):
        client = Client()
        checklist = SpanChecklist.objects.first()
        response = client.post(
            f"/api/v1/checklists/{checklist.id}/status/",
            data=json.dumps({"status": "flagged"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "flagged")
        bad = client.post(
            f"/api/v1/checklists/{checklist.id}/status/",
            data=json.dumps({"status": "lost"}),
            content_type="application/json",
        )
        self.assertEqual(bad.status_code, 422)
        missing = client.post(
            "/api/v1/checklists/999999/status/",
            data=json.dumps({"status": "done"}),
            content_type="application/json",
        )
        self.assertEqual(missing.status_code, 404)

    def test_detail_payload_carries_completion_and_counts(self):
        bridge = Bridge.objects.first()
        body = Client().get(f"/api/v1/bridges/{bridge.id}/").json()
        self.assertEqual(body["checklist_completion"]["total"], 6)
        self.assertEqual(
            sum(body["severity_counts"].values()), body["open_findings"]
        )
        self.assertEqual(body["district_code"], body["district_code"].upper())


if __name__ == "__main__":
    unittest.main(verbosity=2)
