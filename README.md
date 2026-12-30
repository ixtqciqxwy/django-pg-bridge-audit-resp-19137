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
- `solution/alt_impl.patch` second valid implementation patch, applied by
  `solution/alt_impl/apply_alt_impl.sh`
- `verifier/run_verifier.sh` behaviour only verifier, 82 tests, optional target argument
- `verifier/playwright_geometry.py` browser geometry, drawer, resize and offline sync drive
- `verifier/postgres_live_check.py` full verifier against a real PostgreSQL 16 server
- `verifier/live_infra_check.py` direct live PostgreSQL row probe and Redis write read delete cycle
- `verifier/benchmark.py` per variant latency, payload and query counts
- `verifier/test_e2e_playwright.py` browser end to end entry point
- `docs/TRACEABILITY.md` acceptance clause to file and test mapping
- `audit/` executed logs, metrics.json, quality_gates.txt, SPDX inventory, SHA256SUMS
- `Dockerfile`, `docker-compose.yml`, `requirements.lock` live stack with
  db, cache, api, solve and verify services on an internal network, real
  pg8000 driver against PostgreSQL 16.4 and real redis driver against
  Redis 7.2, solve isolated with no network
- `milestones/DAG.json`, `checkpoints/` milestone checkpoints m1 to m3
- `audit/compliance_scan.py` read only compliance scan with `--out-dir`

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
The run against the reference adaptation is expected to pass all 82 checks.
`bash audit/run_audit.sh` regenerates every audit log, including the five
negative controls, the Postgres backend check and the browser drive.

## Container run

```bash
docker compose up --build
```

This starts the db, cache and api services on an internal network. The api
service applies migrations and seeds the deterministic fixtures on first
boot, then serves through gunicorn backed by PostgreSQL 16.4 through the
pg8000 driver, with the health probe writing and reading back a Redis key
through the redis driver. Run the full live verification, behaviour suite
against the real database plus HTTP and live infrastructure checks against
the api, database and cache services, with `docker compose run --rm verify`.
