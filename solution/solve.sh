#!/usr/bin/env bash
# Apply the reference adaptation to a workspace copy.
# Usage: bash solution/solve.sh [workspace-dir]   (default: repo workspace)
set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-$ROOT/workspace}"
case "$TARGET" in
  /*) ;;
  *) TARGET="$ROOT/$TARGET" ;;
esac
patch -p2 -d "$TARGET" < "$ROOT/solution/reference.patch"
echo "reference adaptation applied to $TARGET"
