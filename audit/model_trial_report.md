# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gpt-6.3-astra | 20301 / 5998 | 124.383 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2 | gpt-6.3-astra | 20675 / 101 | 5.537 s | edited 1 file(s) |
| 3 | blind_model_attempt_m3 | gpt-6.3-astra | 20465 / 3586 | 75.849 s | edited 3 file(s) |
| 4 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 47.476 s | exit 1; bridges list p95_ms=8.86 median_ms=2.22 / bridges list queries plain=1 filtered=1 |

## Calibration Summary

- Total API-metered tokens consumed: `61441` input tokens, `9685` output tokens.
- Distinct files modified autonomously by the blind model: `5` (`workspace/bridges/health.py, workspace/bridges/models.py, workspace/bridges/services.py, workspace/bridges/static/js/audit.js, workspace/config/urls.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`35843` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; bridges list p95_ms=8.86 median_ms=2.22 | bridges list queries plain=1 filtered=1`).
