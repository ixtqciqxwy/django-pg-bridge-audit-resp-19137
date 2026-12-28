#!/usr/bin/env bash
# Apply the alternate adaptation (container queries, IndexedDB queue,
# insert-first idempotency) to a workspace copy.
# Usage: bash solution/alt_impl/apply_alt_impl.sh [workspace-dir]
set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TARGET="${1:-$ROOT/workspace}"
case "$TARGET" in
  /*) ;;
  *) TARGET="$ROOT/$TARGET" ;;
esac
patch -p2 -d "$TARGET" < "$ROOT/solution/alt_impl/alt_impl.patch"
echo "alternate adaptation applied to $TARGET"
