# Requirement traceability

Each acceptance clause maps to the files that implement it and the checks
that prove it. Test names refer to `verifier/test_bridge_audit.py` (30
tests). Geometry rows refer to `verifier/playwright_geometry.py` with the
executed log in `audit/playwright_geometry.txt`.

## AC1 complete task package

Files: `task.yaml`, `instruction.md`, `workspace/`, `solution/solve.sh`,
`solution/reference.patch`, `solution/alt_impl/apply_alt_impl.sh`,
`solution/alt_impl/alt_impl.patch`, `verifier/run_verifier.sh`.
Check: `audit/run_audit.sh` applies both patches to pristine workspace
copies and runs the verifier on each; logs in `audit/oracle_result.txt`
and `audit/alt_impl_result.txt`.

## AC2 independent reproducible environment

Files: `Dockerfile`, `docker-compose.yml`, `requirements.txt`,
`workspace/config/settings.py`, `workspace/bridges/seed_data.py`,
`workspace/seed_bridges.py`.
Checks: `test_seed_counts_are_deterministic` (16 bridges, 96 checklists,
72 findings), `test_seed_rerun_is_idempotent`, and
`verifier/check_postgres_backend.py` proving the django_pg8000 engine and
unique idempotency column load under Postgres settings. Seed value 619137
is pinned in `task.yaml` and `seed_data.py`.

## AC3 verifier coverage

Responsive geometry: `test_no_fixed_wide_layout`,
`test_breakpoints_cover_drawer_and_card_widths`,
`test_table_reflows_to_cards`, `test_overflow_mask_alone_is_not_enough`,
`test_fluid_sizing_primitives`, plus Playwright scrollWidth measurements
at 1440x900, 768x1024 and 390x844.
Touch and drawer: `test_touch_targets_at_least_44px`,
`test_drawer_aria_markup`, `test_drawer_js_escape_and_aria_toggle`, plus
Playwright minimum target height and drawer visibility per viewport.
Sync correctness: `test_first_submission_created_then_duplicate_replays`,
`test_different_key_creates_new_row`,
`test_concurrent_retries_store_one_row`,
`test_duplicate_key_with_different_payload_replays_original`,
`test_idempotency_key_is_stored_on_the_row`,
`test_offline_queue_with_idempotency_header`.
Validation: five 422 tests covering severity, note, bridge, missing key
and malformed JSON, each asserting nothing was stored.
Regression and performance: `test_bridges_list_desktop_parity`,
`test_district_filter`, `test_severity_filter_actually_filters`,
`test_combined_filters`, `test_audit_page_keeps_review_table`,
`test_severity_filter_state_survives_in_rendered_page`,
`test_bridges_ordered_and_typed`, `test_findings_endpoint_rejects_get`,
`test_bridges_list_p95_under_120ms`.

## AC4 incomplete and cheating implementations fail

Executed matrix in `audit/nop_result.txt` and
`audit/negative_controls.txt`: unmodified workspace, overflow mask cheat,
responsive UI only cheat and backend only cheat all exit 1; reference and
alternate implementations exit 0 with all 30 tests passing. The verifier
accepts media queries or container queries and localStorage or IndexedDB,
so the pass is behavioural, not patch shaped.

## AC5 provenance and licensing

Files: `LICENSE`, `LICENSE_AND_PROVENANCE.md`,
`audit/spdx_inventory.json`, `audit/compliance_scan.txt`. The scan is
executed by `audit/run_audit.sh`: dependency pins contain no copyleft
licence strings, the SPDX inventory lists 9 dependencies with 0 copyleft
entries, and the repository text contains no secret patterns. Fixtures
are synthetic from seed 619137 with zero real personal data.
