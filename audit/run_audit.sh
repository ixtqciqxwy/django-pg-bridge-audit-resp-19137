#!/usr/bin/env bash
# Regenerate every audit log from real executions.
# Usage: PYTHON=/path/to/python-with-django bash audit/run_audit.sh
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON:-python3}"
export PYTHON="$PYTHON_BIN"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cd "$ROOT"

run_case() {
  local name="$1" target="$2" log="$3"
  {
    echo "case: $name"
    echo "command: PYTHON=$PYTHON_BIN bash verifier/run_verifier.sh $target"
    echo "started_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    bash verifier/run_verifier.sh "$target" 2>&1
    echo "exit_code: $?"
  } > "$log" 2>&1
  grep -E "^(case|exit_code):" "$log"
  grep -E "^(Ran|OK|FAILED)" "$log" || true
}

cp -r workspace "$WORK/nop"
run_case "nop unmodified workspace" "$WORK/nop" audit/nop_result.txt

cp -r workspace "$WORK/oracle"
bash solution/solve.sh "$WORK/oracle" > "$WORK/oracle-apply.txt"
run_case "oracle reference adaptation" "$WORK/oracle" audit/oracle_result.txt

cp -r workspace "$WORK/alt"
bash solution/alt_impl/apply_alt_impl.sh "$WORK/alt" > "$WORK/alt-apply.txt"
run_case "alternate implementation" "$WORK/alt" audit/alt_impl_result.txt

# Negative control 1: clipping cheat, overflow mask on the broken layout.
cp -r workspace "$WORK/cheat-clip"
printf '\nbody { overflow-x: hidden; }\n' >> "$WORK/cheat-clip/bridges/static/css/audit.css"
# Negative control 2: responsive UI only, sync backend left broken.
cp -r workspace "$WORK/cheat-ui"
cp "$WORK/oracle/bridges/static/css/audit.css" "$WORK/cheat-ui/bridges/static/css/audit.css"
cp "$WORK/oracle/bridges/static/js/audit.js" "$WORK/cheat-ui/bridges/static/js/audit.js"
cp "$WORK/oracle/bridges/templates/audit.html" "$WORK/cheat-ui/bridges/templates/audit.html"
# Negative control 3: backend only, desktop layout left broken.
cp -r workspace "$WORK/cheat-backend"
cp "$WORK/oracle/bridges/views.py" "$WORK/cheat-backend/bridges/views.py"

{
  echo "negative controls, each must fail the verifier"
  for cheat in cheat-clip cheat-ui cheat-backend; do
    echo "case: $cheat"
    bash verifier/run_verifier.sh "$WORK/$cheat" 2>&1 | grep -E "^(Ran|OK|FAILED|bridges list)"
    echo "exit_code: ${PIPESTATUS[0]}"
  done
} > audit/negative_controls.txt 2>&1
cat audit/negative_controls.txt

{
  echo "compliance scan $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "pinned runtime requirements:"
  cat requirements.txt
  echo "pinned verifier requirements:"
  cat requirements-verifier.txt
  echo "copyleft licence strings in dependency pins (expect none):"
  grep -iE "gpl|agpl|lgpl|mpl|psycopg" requirements.txt requirements-verifier.txt || echo "none found"
  echo "spdx inventory copyleft count:"
  "$PYTHON_BIN" -c "import json; d=json.load(open('audit/spdx_inventory.json')); bad=[x for x in d['dependencies'] if any(k in x['spdx'] for k in ('GPL','MPL'))]; print('dependencies:', len(d['dependencies']), 'copyleft:', len(bad))"
  echo "secret pattern scan over repository text files (expect none):"
  grep -rInE "(ghp|gho|github_pat|cph)_[A-Za-z0-9_]{12,}|BEGIN (OPENSSH|RSA|EC) PRIVATE KEY" \
    --exclude-dir=.git --exclude=SHA256SUMS --exclude=compliance_scan.txt . || echo "none found"
  echo "seed determinism markers:"
  grep -rn "619137" workspace/bridges/seed_data.py task.yaml | head -5
} > audit/compliance_scan.txt 2>&1
cat audit/compliance_scan.txt
echo "audit logs regenerated in $ROOT/audit"
