"""Live HTTP checks against the running Compose api service.

The verify container runs this after the behaviour suite, talking to the
api container over the internal Compose network while both share the real
PostgreSQL database. It proves the deployed stack, not only the test
client: health, the bridge list, composed filters, and an idempotent
finding sync replayed over HTTP storing exactly one row.

Usage: API_BASE_URL=http://api:8000 python3 verifier/live_http_check.py
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def call(method, path, payload=None, headers=None):
    data = None
    request_headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(
        BASE + path, data=data, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))


def main():
    failures = []

    def check(label, condition, detail=""):
        print(f"{'ok' if condition else 'FAIL'}: {label} {detail}".rstrip())
        if not condition:
            failures.append(label)

    status, health = call("GET", "/healthz/")
    check("healthz ready", status == 200 and health.get("ready") is True)
    check(
        "healthz counts",
        health.get("counts", {}).get("bridges") == 16,
        str(health.get("counts")),
    )
    check("database vendor is postgresql", str(health.get("vendor", "")).startswith("postgresql"))
    check(
        "live redis cache round trip",
        health.get("checks", {}).get("cache", {}).get("ok") is True,
        str(health.get("checks", {}).get("cache")),
    )

    status, listing = call("GET", "/api/v1/bridges/")
    check("bridge list", status == 200 and listing.get("count") == 16)
    first = listing["results"][0]
    check("list rows carry condition_band", "condition_band" in first)

    status, filtered = call(
        "GET", "/api/v1/bridges/?district=Northbank&severity=high"
    )
    check(
        "composed district and severity filter",
        status == 200
        and all(row["district"] == "Northbank" for row in filtered["results"]),
    )

    key = "live-check-" + uuid.uuid4().hex
    payload = {
        "bridge_id": first["id"],
        "severity": "high",
        "note": "Live compose sync probe",
    }
    status_one, created = call(
        "POST", "/api/v1/findings/", payload, {"X-Idempotency-Key": key}
    )
    status_two, replay = call(
        "POST", "/api/v1/findings/", payload, {"X-Idempotency-Key": key}
    )
    check("first sync creates", status_one == 201 and created.get("duplicate") is False)
    check(
        "replayed sync deduplicates",
        status_two == 200
        and replay.get("duplicate") is True
        and replay.get("id") == created.get("id"),
    )

    status, rejected = call(
        "POST",
        "/api/v1/findings/",
        {"bridge_id": first["id"], "severity": "urgent", "note": "Bad"},
        {"X-Idempotency-Key": "live-check-bad-" + uuid.uuid4().hex},
    )
    check("invalid finding is 422", status == 422 and "errors" in rejected)

    if failures:
        print("live http check: FAILED", failures)
        return 1
    print("live http check: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
