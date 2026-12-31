#!/usr/bin/env bash
# Apply one adaptation to a workspace copy.
# Usage: bash solution/solve.sh [workspace-dir]   (default: repo workspace)
# Set ALT=1 to apply solution/alt_impl.patch instead of the reference patch.
set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-$ROOT/workspace}"
case "$TARGET" in
  /*) ;;
  *) TARGET="$ROOT/$TARGET" ;;
esac
if [ "${ALT:-0}" = "1" ]; then
  PATCH="$ROOT/solution/alt_impl.patch"
  NAME="alternate"
else
  PATCH="$ROOT/solution/reference.patch"
  NAME="reference"
fi
patch -p2 -d "$TARGET" < "$PATCH"
echo "$NAME adaptation applied to $TARGET"
