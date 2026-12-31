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
refuse "done" fish early
accept start fish
refuse start fish
refuse start aoe
refuse "done" aoe wrong
expect "*fish aoe sims2"
accept "done" fish ok
refuse "done" fish retry
expect "aoe sims2"
echo "half written" >"$CONSOLE_TURN_DIR/queue.new"   # an interrupted replace
accept start aoe
accept "done" aoe ok
accept start sims2
accept "done" sims2 ok
refuse start fish
expect ""

# A producer that prints part of the queue and fails must leave the queue as it was.
fake="$CONSOLE_TURN_DIR/bin"
mkdir "$fake"
printf '#!/bin/sh\necho aoe\nexit 1\n' >"$fake/tail"
chmod +x "$fake/tail"
printf 'fish\naoe\nsims2\n' >"$CONSOLE_TURN_DIR/queue.txt"
PATH="$fake:$PATH" refuse start fish
expect "fish aoe sims2"
accept start fish
PATH="$fake:$PATH" refuse "done" fish ok
expect "*fish aoe sims2"

# add: at the end, only once, also while the same name is testing.
refuse add aoe
refuse add "a b"
refuse add fish
accept add beat
expect "*fish aoe sims2 beat"

# done waits for a running action.
exec 7>"$CONSOLE_TURN_DIR/operation.lock"
flock 7
refuse "done" fish ok
exec 7>&-
accept "done" fish ok
expect "aoe sims2 beat"
printf '' >"$CONSOLE_TURN_DIR/queue.txt"
accept add fish
expect "fish"
echo PASS
