#!/usr/bin/env bash
# check_console_turn.sh: tests console_turn.sh in a temporary state folder.
# Args/env: none. Output: PASS or the failing step; exit 0 or 1. Example: scripts/check_console_turn.sh
set -euo pipefail
turn="$(dirname "${BASH_SOURCE[0]}")/console_turn.sh"
CONSOLE_TURN_DIR="$(mktemp -d)"
export CONSOLE_TURN_DIR
trap 'rm -rf "$CONSOLE_TURN_DIR"' EXIT
accept() { "$turn" "$@" >/dev/null || { echo "FAIL: refused: $*"; exit 1; }; }
refuse() { if "$turn" "$@" >/dev/null 2>&1; then echo "FAIL: accepted: $*"; exit 1; fi; }
expect() { [[ "$(paste -sd' ' "$CONSOLE_TURN_DIR/queue.txt")" == "$1" ]] || { echo "FAIL: queue is not '$1'"; exit 1; }; }
printf 'fish\naoe\nsims2\n' >"$CONSOLE_TURN_DIR/queue.txt"
refuse start aoe
refuse done fish early
accept start fish
refuse start fish
refuse start aoe
refuse done aoe wrong
expect "*fish aoe sims2"
accept done fish ok
refuse done fish retry
expect "aoe sims2"
echo "half written" >"$CONSOLE_TURN_DIR/queue.new"   # an interrupted replace
accept start aoe
accept done aoe ok
accept start sims2
accept done sims2 ok
refuse start fish
expect ""
echo PASS
