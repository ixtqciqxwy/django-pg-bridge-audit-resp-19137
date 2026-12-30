#!/bin/sh
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/../.." || exit 1
tmp_file="$(mktemp)"
PYTHON="${PYTHON:-python3}" bash verifier/run_verifier.sh workspace >"$tmp_file" 2>&1
status=$?
tail -n 60 "$tmp_file"
rm -f "$tmp_file"
if [ "$status" -ne 0 ]; then
  exit 1
fi
exit 0
