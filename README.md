# django-pg-bridge-audit-resp-19137

A B5 cross viewport adaptation task built on Django 5 and PostgreSQL 16.
The initial workspace is a desktop only municipal bridge inspection portal.
The task is to adapt it for 1440x900, 768x1024 and 390x844 viewports with
zero horizontal overflow, table to card reflow, 44px touch targets, an ARIA
drawer, and idempotent offline defect sync, while desktop reports stay
intact. See `instruction.md` for the full contract.

## Layout

- `task.yaml` and `task.toml` machine readable specification, difficulty hard
- `pyproject.toml` ruff quality gate configuration, zero warnings
- `instruction.md` candidate facing task statement and data contract
- `workspace/` initial desktop only Django project with seeded fixtures
- `solution/solve.sh` applies `solution/reference.patch` to the workspace
- `solution/alt_impl/` second valid implementation with its own patch
- `verifier/run_verifier.sh` behaviour only verifier, 68 tests, optional target argument
- `verifier/playwright_geometry.py` browser geometry, drawer, resize and offline sync drive
- `verifier/postgres_live_check.py` full verifier against a real PostgreSQL 16 server
- `verifier/benchmark.py` per variant latency, payload and query counts
- `verifier/test_e2e_playwright.py` browser end to end entry point
- `docs/TRACEABILITY.md` acceptance clause to file and test mapping
- `audit/` executed logs, metrics.json, quality_gates.txt, SPDX inventory, SHA256SUMS
- `Dockerfile`, `docker-compose.yml` two container app plus Postgres stack

## Quick check

```bash
python3 -m venv /tmp/bridge-venv
/tmp/bridge-venv/bin/pip install "django==5.1.4"
PYTHON=/tmp/bridge-venv/bin/python bash verifier/run_verifier.sh workspace
cp -r workspace /tmp/bridge-ref
bash solution/solve.sh /tmp/bridge-ref
PYTHON=/tmp/bridge-venv/bin/python bash verifier/run_verifier.sh /tmp/bridge-ref
```

The first verifier run against the unmodified workspace is expected to fail.
The run against the reference adaptation is expected to pass all 68 checks.
`bash audit/run_audit.sh` regenerates every audit log, including the five
negative controls, the Postgres backend check and the browser drive.

## Container run

```bash
docker compose up --build
```

This starts the Django app on port 8000 backed by PostgreSQL 16, applies
migrations and seeds the deterministic fixtures on first boot.
