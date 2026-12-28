"""Collect measured before and after metrics into audit/metrics.json.

Parses the executed audit logs (verifier results, negative controls,
Playwright geometry, Postgres live check, seed digest) and writes one
machine readable summary. Every value comes from a log line produced by
a real run; nothing is estimated here.

Usage: python3 verifier/collect_metrics.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "audit"


def read(name):
    path = AUDIT / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


def verifier_block(text):
    ran = re.search(r"Ran (\d+) tests in ([\d.]+)s", text)
    p95 = re.search(r"bridges list p95_ms=([\d.]+) median_ms=([\d.]+)", text)
    queries = re.search(r"bridges list queries plain=(\d+) filtered=(\d+)", text)
    return {
        "tests_run": int(ran.group(1)) if ran else None,
        "seconds": float(ran.group(2)) if ran else None,
        "passed": bool(re.search(r"^OK$", text, re.M)),
        "p95_ms": float(p95.group(1)) if p95 else None,
        "median_ms": float(p95.group(2)) if p95 else None,
        "queries_plain": int(queries.group(1)) if queries else None,
        "queries_filtered": int(queries.group(2)) if queries else None,
    }


def geometry_cases(text):
    cases = {}
    current = None
    for line in text.splitlines():
        if line.startswith("case: "):
            current = line.split("case: ", 1)[1].strip()
            cases[current] = {"viewports": []}
        elif current and line.startswith("{"):
            try:
                payload = json.loads(line)
            except ValueError:
                continue
            if "viewport" in payload:
                cases[current]["viewports"].append(payload)
            else:
                cases[current].update(payload)
    return cases


def controls(text):
    result = {}
    current = None
    for line in text.splitlines():
        if line.startswith("case: "):
            current = line.split("case: ", 1)[1].strip()
            result[current] = {}
        elif current:
            ran = re.search(r"Ran (\d+) tests in ([\d.]+)s", line)
            failed = re.search(r"FAILED \(failures=(\d+)(?:, errors=(\d+))?\)", line)
            if ran:
                result[current]["tests_run"] = int(ran.group(1))
                result[current]["seconds"] = float(ran.group(2))
            if failed:
                result[current]["failures"] = int(failed.group(1))
                result[current]["errors"] = int(failed.group(2) or 0)
            if line.startswith("failing_tests:"):
                result[current]["failing_tests"] = line.split(":", 1)[1].strip().split(",")
    return result


def main():
    seed = read("seed_digest.txt")
    digest = re.search(r"seed_sha256: ([0-9a-f]{64})", seed)
    metrics = {
        "seed": 619137,
        "seed_sha256": digest.group(1) if digest else None,
        "verifier": {
            "nop": verifier_block(read("nop_result.txt")),
            "reference": verifier_block(read("oracle_result.txt")),
            "alternate": verifier_block(read("alt_impl_result.txt")),
        },
        "negative_controls": controls(read("negative_controls.txt")),
        "geometry": geometry_cases(read("playwright_geometry.txt")),
        "postgres_live": read("postgres_live_check.txt").strip().splitlines(),
    }
    out = AUDIT / "metrics.json"
    out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"metrics written to {out}")


if __name__ == "__main__":
    main()
