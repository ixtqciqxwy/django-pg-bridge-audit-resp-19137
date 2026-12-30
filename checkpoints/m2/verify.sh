#!/bin/sh
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/../.." || exit 1
tmp_dir="$(mktemp -d)"
tmp_file="$(mktemp)"
python3 -B audit/compliance_scan.py --out-dir "$tmp_dir" >"$tmp_file" 2>&1
status=$?
cat "$tmp_file"
rm -f "$tmp_file"
rm -rf "$tmp_dir"
if [ "$status" -ne 0 ]; then
  exit 1
fi
exit 0
