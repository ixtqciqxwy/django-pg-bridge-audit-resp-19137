# Bridge inspection portal cross viewport adaptation

## Starting point

The `workspace/` directory holds a working desktop only Django 5 portal for a
municipal bridge inspection programme. It lists 16 seeded bridges, 96 span
checklists and 72 defect findings (deterministic seed 619137). Alongside the
review pages it already serves reporting endpoints for programme overview,
district and element rollups, severity backlog, risk queue, inspection
schedule, renewal candidates, data quality, ranked search, morning digest,
activity events, register export, bulk import validation, reviewer
preferences and checklist status updates, plus a `/healthz/` readiness probe.
Those reporting surfaces must keep working while the review flow below is
adapted. On a 1440x900 desktop it behaves. On a 768x1024 tablet and a
390x844 phone the fixed width layout overflows horizontally, controls are too
small to tap reliably, the sidebar cannot be collapsed, and defect findings
queued while offline can be stored twice when a sync retry repeats.

## Required outcome

Adapt the portal so all of the following hold at the same time, without
regressing the desktop review flow.

1. Zero horizontal overflow at 1440x900, 768x1024 and 390x844. The defect
   table reflows into a two column card grid at tablet width and stacked cards
   at phone width. Masking overflow with a lone `overflow-x: hidden` rule does
   not count; content and controls must remain reachable and unclipped.
2. The sidebar collapses below 1024px into a drawer controlled by a button
   that exposes `aria-expanded` and `aria-controls`. Pressing Escape closes
   the drawer, returns `aria-expanded` to false and returns focus to the
   toggle; while the drawer is open, Tab focus stays inside it. Reduced
   motion, dark colour scheme and print layouts are respected.
3. Every interactive control, including severity toggles, the drawer button
   and the submit button, has a hit box of at least 44x44 CSS pixels.
4. Defect findings recorded offline are queued on the device (localStorage or
   IndexedDB) with a client generated key and flushed in queue order to
   `POST /api/v1/findings/` carrying an `X-Idempotency-Key` header when
   connectivity returns. A failed flush retries with capped exponential
   backoff, a queue entry is removed only after the server acknowledges
   it, and a polite live region announces queued and synced states.
   Repeating the same key, including concurrent retries, stores exactly
   one database row and returns the original finding.
5. Invalid finding payloads are rejected with HTTP 422 and field level error
   detail. A missing idempotency key is also a 422. Nothing is stored for a
   rejected payload.
6. District, severity and search (`q`, matching name, river or district,
   case insensitive) filters supplied as URL query parameters compose,
   keep working and survive viewport changes, because filter state lives
   in the URL rather than in layout dependent DOM state. Bridge names
   link to a detail page, and every list row carries a `condition_band`
   from the rubric in `bridges/analytics.py` (good from 80, fair from
   65, poor from 50, critical below).
7. Desktop parity: `GET /api/v1/bridges/` returns 200 with all seeded
   bridges, the review table keeps its columns, the list endpoint p95
   latency stays under 120 ms in the verifier environment, and the list
   query stays within a small constant query budget with or without
   filters, with no per bridge query growth.

## Data contract

`GET /api/v1/bridges/` accepts optional `district`, `severity` and `q`
query parameters and returns `{"count": n, "results": [...]}` where each
result has `id`, `name`, `district`, `river`, `condition_score`,
`condition_band` and `open_findings`. `GET /api/v1/bridges/<id>/`
returns the bridge with its six span checklists, its findings,
`condition_band`, `open_findings` and `risk_score`, or 404 with an
`errors` object for an unknown id; `GET /bridges/<id>/` renders the
same detail as a page that must also fit every viewport.

`POST /api/v1/findings/` accepts JSON with `bridge_id`, `severity` (one of
`low`, `medium`, `high`, `critical`), `note` and an optional
`checklist_id` naming the span checklist the finding came from. A
`checklist_id` must belong to the named bridge; a checklist from another
bridge, an unknown id or a non-integer id is a 422 that stores nothing
and leaves the key usable. The response echoes `id`, `duplicate`,
`bridge_id`, `checklist_id` and `severity`. A first submission returns
201 with `{"id": ..., "duplicate": false}`. A repeat of the same
`X-Idempotency-Key` returns 200 with the same `id` and `"duplicate": true`,
replaying the original row even if the repeated payload differs.

Boundary rules that the verifier pins down: the key is required, at most 80
characters, and a key of exactly 80 characters is accepted. `bridge_id`
must be a JSON integer naming an existing bridge; booleans, strings and
floats are rejected. Severity is case sensitive. `note` must be a string
that is non-empty after trimming, and the trimmed text is what gets stored;
long and unicode notes round trip intact. A rejected payload returns 422
with an `errors` object, stores nothing, and does not consume the key, so a
corrected retry with the same key still creates the row. An invalid replay
against an existing key is also 422 and leaves the original row untouched.
A partial queue flush therefore keeps the rows that landed, and retrying
the corrected remainder with its original key completes the batch exactly
once. Filter values are whitespace trimmed, an unknown district returns an
empty result rather than an error, and `open_findings` always reports the
bridge total, never a count narrowed or inflated by the severity join.

## Verification

Run `bash verifier/run_verifier.sh` against a candidate workspace. The
verifier is behaviour only, 82 tests: it drives the HTTP endpoints through
the Django test client and inspects the shipped CSS, JS and template for
the geometry, touch target, drawer and offline queue contracts, accepting
either media queries or container queries and either localStorage or
IndexedDB queues. The unmodified workspace must fail. A correct adaptation
must pass every check. `solution/solve.sh` applies one reference adaptation
from `solution/reference.patch` and `solution/alt_impl/apply_alt_impl.sh`
applies a second, structurally different one from
`solution/alt_impl.patch`; both pass the same verifier.

## Runtime stack

The application runs on Django 5.1.4 with gunicorn and whitenoise. The
database is PostgreSQL 16 reached through the real pg8000 driver and the
django_pg8000 backend, both pinned with every transitive dependency in
`requirements.lock` and installed by the `Dockerfile`. The
`docker-compose.yml` stack runs five services on an internal network: `db`
(PostgreSQL 16.4), `cache` (Redis 7.2, probed with a real write and read
back on every `/healthz/` call through the pinned redis driver), `api`
(the Django application, health checked on `/healthz/`), `solve` (an
isolated shell with only the candidate workspace mounted, no network)
and `verify` (the behaviour suite plus live HTTP and live infrastructure
checks against `api`, sharing the real database and cache). Run it with `docker compose up --build` and
`docker compose run --rm verify`. Milestones in `milestones/DAG.json` map
to the checkpoint scripts under `checkpoints/`.

## Constraints

Zero GPL, AGPL, LGPL or MPL dependencies. Zero real personal data, zero real
access keys, zero external network calls in the workspace. All fixtures are
synthetic and generated from seed 619137.
