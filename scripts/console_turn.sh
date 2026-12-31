#!/usr/bin/env bash
# console_turn.sh: whose turn it is on the one shared test console.
#
# Purpose: several sessions test programs on the same console; only the holder of the turn may use it (USB agent, buttons, SD card).
# Usage:   console_turn.sh status | start NAME | done NAME "RESULT" | add NAME
#          start fails (exit 1) unless NAME is first in the queue and not testing yet; done fails unless NAME is testing,
#          and hands the turn to the next name; add puts NAME at the end, once.
#          done is refused while an action of the MCP server (plugin/) or a copy still runs on the device (operation.lock).
#          status also shows the last console state of the keep-awake service, or warns when it is not running.
# Env:     CONSOLE_TURN_DIR  state folder (default: outputs/console_turn of this repo)
# Output:  queue.txt (names in order; "*" before the first one = testing now), history.log
#          queue.txt is the only state and is replaced in one rename, so an interrupted command never loses a turn.
# Example: scripts/console_turn.sh start red; scripts/console_turn.sh done red "boots, 30 FPS, no crash"
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state="${CONSOLE_TURN_DIR:-$root/outputs/console_turn}"
mkdir -p "$state"
touch "$state/queue.txt" "$state/history.log"
if [[ "${1:-}" == "done" ]]; then
    exec 8>"$state/operation.lock"
    flock -n 8 || { echo "console_turn: an action or copy still runs on this device; wait for its end" >&2; exit 1; }
fi
exec 9>"$state/lock"
flock 9

first() { head -n 1 "$state/queue.txt"; }
record() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" | tee -a "$state/history.log"; }
fail() { echo "console_turn: $1" >&2; exit 1; }


# Replaces the queue with the given text in one step, only after the whole text is on disk.
replace_queue() {
    printf '%s' "${1:+$1$'\n'}" >"$state/queue.new" || fail "cannot write the queue"
    [[ "$(<"$state/queue.new")" == "$1" ]] || fail "the new queue was not written completely"
    mv -f "$state/queue.new" "$state/queue.txt" || fail "cannot replace the queue"
}

show_status() {
    echo "queue (* = testing now): $(paste -sd' ' "$state/queue.txt")"
    tail -n 5 "$state/history.log"
    [[ "$state" == "$root/outputs/console_turn" ]] || return 0   # the keep-awake service serves the first console only
    local events="$root/outputs/keep_awake/events.log"
    [[ ! -s "$events" ]] || echo "console: $(tail -n 1 "$events")"
    systemctl --user --quiet is-active nxdl-keep-awake 2>/dev/null || echo "WARNING: the keep-awake service is not running"
}

start_turn() {
    [[ "$(first)" != "*$1" ]] || fail "'$1' already started its turn"
    [[ "$(first)" == "$1" ]] || fail "not the turn of '$1' (next: $(first))"
    local rest
    rest="$(tail -n +2 "$state/queue.txt")" || fail "cannot read the queue"
    replace_queue "*$1${rest:+$'\n'$rest}"
    record "START $1"
}

finish_turn() {
    [[ "$(first)" == "*$1" ]] || fail "'$1' does not hold the console (first: $(first))"
    local rest
    rest="$(tail -n +2 "$state/queue.txt")" || fail "cannot read the queue"
    replace_queue "$rest"
    record "DONE $1: $2"
    echo "next: $(first)"
}

add_name() {
    [[ "$1" =~ ^[A-Za-z0-9_-]+$ ]] || fail "bad name '$1'"
    local queue
    queue="$(<"$state/queue.txt")" || fail "cannot read the queue"
    ! grep -qxF -- "$1" <<<"${queue#\*}" || fail "'$1' already waits in the queue"
    replace_queue "${queue:+$queue$'\n'}$1"
    record "ADD $1"
}

case "${1:-status}" in
    status) show_status ;;
    start) start_turn "${2:?name}" ;;
    done) finish_turn "${2:?name}" "${3:?result}" ;;
    add) add_name "${2:?name}" ;;
    *) fail "unknown command '$1'" ;;
esac
