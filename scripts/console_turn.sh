#!/usr/bin/env bash
# console_turn.sh: whose turn it is on the one shared test console.
#
# Purpose: several sessions test ports on the same console; only the holder of the turn may use it (USB agent, buttons, SD card).
# Usage:   console_turn.sh status | start NAME | done NAME "RESULT"
#          start fails (exit 1) unless NAME is first in the queue and not testing yet; done fails unless NAME is testing,
#          and hands the turn to the next name.
# Env:     CONSOLE_TURN_DIR  state folder (default: outputs/console_turn of this repo)
# Output:  queue.txt (names in order; "*" before the first one = testing now), history.log
#          queue.txt is the only state and is replaced in one rename, so an interrupted command never loses a turn.
# Example: scripts/console_turn.sh start fish; scripts/console_turn.sh done fish "boots, 30 FPS, no crash"
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state="${CONSOLE_TURN_DIR:-$root/outputs/console_turn}"
mkdir -p "$state"
touch "$state/queue.txt" "$state/history.log"
exec 9>"$state/lock"
flock 9

first() { head -n 1 "$state/queue.txt"; }
record() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" | tee -a "$state/history.log"; }
fail() { echo "console_turn: $1" >&2; exit 1; }


# Replaces the queue with stdin in one step.
replace_queue() { cat >"$state/queue.new"; mv -f "$state/queue.new" "$state/queue.txt"; }

show_status() {
    echo "queue (* = testing now): $(paste -sd' ' "$state/queue.txt")"
    tail -n 5 "$state/history.log"
}

start_turn() {
    [[ "$(first)" != "*$1" ]] || fail "'$1' already started its turn"
    [[ "$(first)" == "$1" ]] || fail "not the turn of '$1' (next: $(first))"
    { echo "*$1"; tail -n +2 "$state/queue.txt"; } | replace_queue
    record "START $1"
}

finish_turn() {
    [[ "$(first)" == "*$1" ]] || fail "'$1' does not hold the console (first: $(first))"
    tail -n +2 "$state/queue.txt" | replace_queue
    record "DONE $1: $2"
    echo "next: $(first)"
}

case "${1:-status}" in
    status) show_status ;;
    start) start_turn "${2:?name}" ;;
    done) finish_turn "${2:?name}" "${3:?result}" ;;
    *) fail "unknown command '$1'" ;;
esac
