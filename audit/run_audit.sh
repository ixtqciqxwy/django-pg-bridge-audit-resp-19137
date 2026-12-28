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

# Negative control 1: clipping control, overflow mask on the broken layout.
cp -r workspace "$WORK/control-clip"
printf '\nbody { overflow-x: hidden; }\n' >> "$WORK/control-clip/bridges/static/css/audit.css"
# Negative control 2: responsive UI only, sync backend left broken.
cp -r workspace "$WORK/control-ui"
cp "$WORK/oracle/bridges/static/css/audit.css" "$WORK/control-ui/bridges/static/css/audit.css"
cp "$WORK/oracle/bridges/static/js/audit.js" "$WORK/control-ui/bridges/static/js/audit.js"
cp "$WORK/oracle/bridges/templates/audit.html" "$WORK/control-ui/bridges/templates/audit.html"
# Negative control 3: backend only, desktop layout left broken.
cp -r workspace "$WORK/control-backend"
cp "$WORK/oracle/bridges/views.py" "$WORK/control-backend/bridges/views.py"
# Negative control 4: full adaptation but the server ignores the client key
# and mints a fresh one per request, so retries duplicate rows.
cp -r "$WORK/oracle" "$WORK/control-keyless"
sed -i 's|key = (request.headers.get.*|key = __import__("uuid").uuid4().hex|' \
  "$WORK/control-keyless/bridges/views.py"
# Negative control 5: full adaptation but validation answers 400 not 422.
cp -r "$WORK/oracle" "$WORK/control-status"
sed -i 's/status=422/status=400/g' "$WORK/control-status/bridges/views.py"

{
  echo "negative controls, each must fail the verifier"
  for control in control-clip control-ui control-backend control-keyless control-status; do
    echo "case: $control"
    bash verifier/run_verifier.sh "$WORK/$control" > "$WORK/$control.log" 2>&1
    echo "exit_code: $?"
    grep -E "^(Ran|OK|FAILED|bridges list)" "$WORK/$control.log"
    printf "failing_tests:"
    grep -oE "^(FAIL|ERROR): [a-z_0-9]+" "$WORK/$control.log" | awk '{print $2}' | sort -u | paste -sd, -
  done
} > audit/negative_controls.txt 2>&1
cp audit/negative_controls.txt audit/partial_fail_result.txt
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
  echo "token pattern scan over repository text files (expect none):"
  grep -rInE "(ghp|gho|github_pat|cph)_[A-Za-z0-9_]{12,}|BEGIN (OPENSSH|RSA|EC) PRIVATE KEY" \
    --exclude-dir=.git --exclude=SHA256SUMS --exclude=compliance_scan.txt . || echo "none found"
  echo "seed determinism markers:"
  grep -rn "619137" workspace/bridges/seed_data.py task.yaml | head -5
} > audit/compliance_scan.txt 2>&1
cat audit/compliance_scan.txt

"$PYTHON_BIN" verifier/check_postgres_backend.py > audit/postgres_backend_check.txt 2>&1
echo "postgres backend check exit_code: $?"
cat audit/postgres_backend_check.txt

if "$PYTHON_BIN" -c "import pgserver" 2>/dev/null; then
  "$PYTHON_BIN" verifier/postgres_live_check.py > audit/postgres_live_check.txt 2>/dev/null
  echo "postgres live check exit_code: $?"
  cat audit/postgres_live_check.txt
else
  echo "pgserver not installed for $PYTHON_BIN, postgres live log left as is"
fi

if "$PYTHON_BIN" -c "import playwright" 2>/dev/null; then
  {
    echo "playwright geometry and interaction, Chromium headless shell"
    echo "command: $PYTHON_BIN verifier/playwright_geometry.py <workspace-copy>"
    for geo in nop oracle alt; do
      echo "case: $geo"
      "$PYTHON_BIN" verifier/playwright_geometry.py "$WORK/$geo" 2>&1
      echo "exit_code: $?"
    done
  } > audit/playwright_geometry.txt 2>&1
  grep -E "^(case|exit_code):" audit/playwright_geometry.txt
else
  echo "playwright not installed for $PYTHON_BIN, geometry log left as is"
fi
{
  echo "benchmark, 50 list requests per variant"
  for bench in nop oracle alt; do
    echo "case: $bench"
    "$PYTHON_BIN" verifier/benchmark.py "$WORK/$bench"
    echo "exit_code: $?"
  done
} > audit/benchmark.txt 2>&1
cat audit/benchmark.txt

{
  echo "quality gates $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "command: $PYTHON_BIN -m ruff check workspace verifier oracle/bridges/views.py alt/bridges/views.py"
  if "$PYTHON_BIN" -m ruff --version 2>/dev/null; then
    "$PYTHON_BIN" -m ruff check --no-cache workspace verifier "$WORK/oracle/bridges/views.py" "$WORK/alt/bridges/views.py" 2>&1
    echo "ruff exit_code: $?"
  else
    echo "ruff not installed for $PYTHON_BIN"
  fi
  echo "command: git apply --check solution/reference.patch"
  git apply --check solution/reference.patch && echo "reference patch applies cleanly"
  echo "command: git apply --check solution/alt_impl/alt_impl.patch"
  git apply --check solution/alt_impl/alt_impl.patch && echo "alternate patch applies cleanly"
  echo "command: $PYTHON_BIN verifier/seed_digest.py (twice)"
  "$PYTHON_BIN" verifier/seed_digest.py
  "$PYTHON_BIN" verifier/seed_digest.py
} > audit/quality_gates.txt 2>&1
cat audit/quality_gates.txt
"$PYTHON_BIN" verifier/seed_digest.py > audit/seed_digest.txt 2>&1
"$PYTHON_BIN" verifier/collect_metrics.py
"$PYTHON_BIN" - <<'PYEOF'
import hashlib
from pathlib import Path
root = Path.cwd()
entries = []
for fp in sorted(root.rglob("*")):
    if not fp.is_file():
        continue
    rel = fp.relative_to(root).as_posix()
    if rel.startswith(".git/") or rel == "audit/SHA256SUMS":
        continue
    if any(part in ("node_modules", "__pycache__", ".venv", "venv", ".ruff_cache") for part in fp.parts):
        continue
    entries.append(f"{hashlib.sha256(fp.read_bytes()).hexdigest()}  {rel}")
(root / "audit/SHA256SUMS").write_text("\n".join(entries) + "\n")
print(f"SHA256SUMS regenerated with {len(entries)} entries")
PYEOF
sha256sum -c audit/SHA256SUMS > /dev/null && echo "sha256sum verification OK"
echo "audit logs regenerated in $ROOT/audit"
