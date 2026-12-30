#!/bin/sh
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/../.." || exit 1
tmp_file="$(mktemp)"
if [ -n "${API_BASE_URL:-}" ]; then
  python3 -B verifier/live_http_check.py >"$tmp_file" 2>&1
  status=$?
  if [ "$status" -eq 0 ] && [ -n "${REDIS_HOST:-}" ]; then
    python3 -B verifier/live_infra_check.py >>"$tmp_file" 2>&1
    status=$?
  fi
else
  "${PYTHON:-python3}" -B verifier/postgres_live_check.py >"$tmp_file" 2>&1
  status=$?
fi
cat "$tmp_file"
rm -f "$tmp_file"
if [ "$status" -ne 0 ]; then
  exit 1
fi
exit 0
