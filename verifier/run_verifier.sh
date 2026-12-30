#!/usr/bin/env bash
# Behaviour only verifier. Usage: bash verifier/run_verifier.sh [workspace-dir]
# PYTHON may point at an interpreter with Django 5.1.4 installed.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-$ROOT/workspace}"
case "$TARGET" in
  /*) ;;
  *) TARGET="$ROOT/$TARGET" ;;
esac
PYTHON_BIN="${PYTHON:-python3}"
echo "verifier target: $TARGET"
echo "verifier python: $PYTHON_BIN"
TARGET_WORKSPACE="$TARGET" "$PYTHON_BIN" -B "$ROOT/verifier/test_bridge_audit.py"
