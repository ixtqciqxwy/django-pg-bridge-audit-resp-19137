# Requirement traceability

Each acceptance clause maps to the files that implement it and the checks
that prove it. Test names refer to `verifier/test_bridge_audit.py` (82
tests, including a 15 case boundary rejection matrix). Browser rows refer
to `verifier/playwright_geometry.py` with the executed log in
`audit/playwright_geometry.txt`.

## AC1 complete task package

Files: `task.yaml`, `instruction.md`, `workspace/`, `solution/solve.sh`,
`solution/reference.patch`, `solution/alt_impl/apply_alt_impl.sh`,
`solution/alt_impl.patch`, `verifier/run_verifier.sh`.
Check: `audit/run_audit.sh` applies both patches to pristine workspace
copies and runs the verifier on each; logs in `audit/oracle_result.txt`
and `audit/alt_impl_result.txt`. The two implementations differ in
structure, not just in names: media queries, a localStorage queue and
get_or_create replay in the reference, against container queries, an
IndexedDB queue, insert first replay and a correlated subquery for the
open findings total in the alternate.

## AC2 independent reproducible environment

Files: `Dockerfile`, `docker-compose.yml`, `requirements.txt`,
`workspace/config/settings.py`, `workspace/bridges/seed_data.py`,
`workspace/seed_bridges.py`.
Checks: `test_seed_counts_are_deterministic` (16 bridges, 96 checklists,
72 findings), `test_seed_rerun_is_idempotent`, and
`verifier/check_postgres_backend.py` proving the django_pg8000 engine and
unique idempotency column load under Postgres settings, logged in
`audit/postgres_backend_check.txt`, and `verifier/postgres_live_check.py`
running the full 82 test verifier for both implementations against a real
PostgreSQL 16.2 server through the django_pg8000 backend, logged in
`audit/postgres_live_check.txt`. Seed value 619137 is pinned in
`task.yaml` and `seed_data.py`.

## AC3 verifier coverage

Responsive geometry: `test_no_fixed_wide_layout`,
`test_breakpoints_cover_drawer_and_card_widths`,
`test_table_reflows_to_cards`, `test_overflow_mask_alone_is_not_enough`,
`test_fluid_sizing_primitives`,
`test_phone_breakpoint_collapses_cards_to_one_column`, plus Playwright
scrollWidth measurements at 1440x900, 768x1024 and 390x844 and a filtered
page resized across all three viewports with filter state intact.
Touch and drawer: `test_touch_targets_at_least_44px`,
`test_drawer_aria_markup`, `test_drawer_js_escape_and_aria_toggle`,
`test_aria_controls_points_at_an_existing_drawer_id`,
`test_escape_closes_drawer_and_returns_focus`, plus a Playwright drawer
open, Escape close and focus return drive at 390x844.
Sync correctness: `test_first_submission_created_then_duplicate_replays`,
`test_different_key_creates_new_row`,
`test_concurrent_retries_store_one_row`,
`test_concurrent_distinct_keys_each_land_once`,
`test_mixed_duplicate_and_distinct_concurrent_retries`,
`test_duplicate_key_with_different_payload_replays_original`,
`test_idempotency_key_is_stored_on_the_row`,
`test_offline_queue_with_idempotency_header`,
`test_queue_entry_is_removed_only_after_server_acknowledgement`,
`test_client_key_is_generated_once_and_stored_with_the_queue_entry`, plus
a Playwright offline record, reconnect and second flush round trip that
moves the server total from 72 to 73 and no further.
Coupled faults and partial failure:
`test_rejected_payload_does_not_consume_the_key`,
`test_invalid_replay_is_422_and_original_row_untouched`,
`test_partial_queue_flush_keeps_good_rows_and_retry_completes`,
`test_open_findings_counter_increments_once_despite_retries`,
`test_synced_finding_appears_once_in_severity_filter`.
Validation and boundaries: five 422 tests covering severity, note,
bridge, missing key and malformed JSON, each asserting nothing was
stored, plus `test_boundary_payload_matrix_is_422_and_stores_nothing`
(15 cases: boolean, string, float, null and missing bridge_id, uppercase
and null severity, numeric and null note, empty object, 81 character key,
whitespace key, array, string and empty bodies),
`test_key_at_80_character_limit_is_accepted_and_replays`,
`test_note_whitespace_is_trimmed_before_storage` and
`test_long_and_unicode_notes_round_trip_intact`.
Checklist coupling and query budget:
`test_checklist_of_same_bridge_is_stored_and_echoed`,
`test_checklist_of_another_bridge_is_422_and_key_stays_usable`,
`test_unknown_or_boolean_checklist_is_422`,
`test_bridges_list_stays_within_query_budget` (measured 1 query plain
and 1 filtered for both implementations).
Sync status and adaptation contracts:
`test_sync_status_live_region_is_rendered`,
`test_js_announces_queue_and_sync_completion`,
`test_failed_flush_retries_with_capped_backoff`,
`test_queue_flushes_in_fifo_order`,
`test_drawer_traps_tab_focus_while_open`,
`test_reduced_motion_dark_scheme_and_print_styles_exist`, plus the
browser drive checking Tab focus containment and a non-empty sync
status while offline.
Detail, search and band: `test_detail_api_returns_checklists_findings_and_band`,
`test_detail_api_unknown_bridge_is_404`,
`test_detail_page_renders_checklists_and_back_link`,
`test_list_rows_carry_condition_band_matching_score`,
`test_search_query_matches_name_river_and_district`,
`test_search_composes_with_district_and_severity`,
`test_search_with_no_match_returns_empty_and_page_keeps_query`, backed
by `workspace/bridges/analytics.py` and `verifier/benchmark.py` with
per variant latency, payload and query counts in `audit/benchmark.txt`.
Filter invariants and regression: `test_bridges_list_desktop_parity`,
`test_district_filter`, `test_severity_filter_actually_filters`,
`test_combined_filters`,
`test_every_severity_filter_matches_database_without_duplicates`,
`test_open_findings_not_inflated_by_the_severity_join`,
`test_filter_values_are_whitespace_trimmed`,
`test_unknown_district_returns_empty_api_and_page`,
`test_district_page_renders_only_that_district_rows`,
`test_audit_page_keeps_review_table`,
`test_severity_filter_state_survives_in_rendered_page`,
`test_bridges_ordered_and_typed`, `test_findings_endpoint_rejects_get`,
`test_bridges_list_p95_under_120ms`.

## AC4 incomplete and shortcut implementations fail

Executed matrix in `audit/nop_result.txt` and
`audit/negative_controls.txt`: the unmodified workspace and five
controls all exit 1, namely the overflow mask control, the responsive UI
only control, the backend only control, a keyless server control that mints a fresh
key per request so retries duplicate, and a full adaptation whose
validation answers 400 instead of 422. Reference and alternate
implementations exit 0 with all 82 tests passing. The verifier accepts
media queries or container queries and localStorage or IndexedDB, so the
pass is behavioural, not patch shaped.

## AC5 provenance and licensing

Files: `LICENSE`, `LICENSE_AND_PROVENANCE.md`,
`audit/spdx_inventory.json`, `audit/compliance_scan.txt`. The scan is
executed by `audit/run_audit.sh`: dependency pins contain no copyleft
licence strings, the SPDX inventory lists 26 components covering every
direct and transitive pin in `requirements.lock` and
`requirements-verifier.txt` with 0 copyleft entries, and the repository
text contains no token patterns. `audit/compliance_scan.py` also checks
source size and orphan modules, duplicate files and lines, patch
similarity and clean application, Dockerfile copy allowlist, Compose
internal network and healthchecks, milestone checkpoints and banned
documentation punctuation. Fixtures
are synthetic from seed 619137 with zero real personal data.
