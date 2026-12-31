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
printf 'red\nblue\ngreen\n' >"$CONSOLE_TURN_DIR/queue.txt"
refuse start blue
refuse "done" red early
accept start red
refuse start red
refuse start blue
refuse "done" blue wrong
expect "*red blue green"
accept "done" red ok
refuse "done" red retry
expect "blue green"
echo "half written" >"$CONSOLE_TURN_DIR/queue.new"   # an interrupted replace
accept start blue
accept "done" blue ok
accept start green
accept "done" green ok
refuse start red
expect ""

# A producer that prints part of the queue and fails must leave the queue as it was.
fake="$CONSOLE_TURN_DIR/bin"
mkdir "$fake"
printf '#!/bin/sh\necho blue\nexit 1\n' >"$fake/tail"
chmod +x "$fake/tail"
printf 'red\nblue\ngreen\n' >"$CONSOLE_TURN_DIR/queue.txt"
PATH="$fake:$PATH" refuse start red
expect "red blue green"
accept start red
PATH="$fake:$PATH" refuse "done" red ok
expect "*red blue green"

# add: at the end, only once, also while the same name is testing.
refuse add blue
refuse add "a b"
refuse add red
accept add gold
expect "*red blue green gold"

# done waits for a running action.
exec 7>"$CONSOLE_TURN_DIR/operation.lock"
flock 7
refuse "done" red ok
exec 7>&-
accept "done" red ok
expect "blue green gold"
printf '' >"$CONSOLE_TURN_DIR/queue.txt"
accept add red
expect "red"
echo PASS
