#!/usr/bin/env bash
# device_turn.sh: one waiting queue per test device (consoles and phones), so that tests on different devices run at the same time.
#
# Usage:   device_turn.sh all                      every device with its queue
#          device_turn.sh new DEVICE               make the queue of a new device
#          device_turn.sh DEVICE status | start NAME | done NAME "RESULT" | add NAME      as in console_turn.sh
# Devices: "v2" is the first console and shares its queue with console_turn.sh. Other names are made with `new`.
#          Use names like lite or moto-g30, never serial numbers.
# Env:     DEVICE_TURN_DIR  folder of the queues (default: outputs/device_turn of this repo); CONSOLE_TURN_DIR for v2
# Output:  outputs/device_turn/DEVICE/{queue.txt,history.log}; exit 1 when a turn is refused: join your next command with "&&".
# Example: scripts/device_turn.sh lite start blue && echo "my turn"        Test: scripts/check_device_turn.sh
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
queues="${DEVICE_TURN_DIR:-$root/outputs/device_turn}"
first_console="${CONSOLE_TURN_DIR:-$root/outputs/console_turn}"
fail() { echo "device_turn: $1" >&2; exit 1; }

folder_of() {
    [[ "$1" =~ ^[a-z0-9][a-z0-9-]*$ ]] || fail "bad device name '$1'"
    if [[ "$1" == v2 ]]; then echo "$first_console"; return; fi
    echo "$queues/$1"
}

show_all() {
    local folder
    for folder in "$first_console" "$queues"/*/; do
        [[ -f "$folder/queue.txt" ]] || continue
        local name; name="$(basename "$folder")"
        [[ "$folder" != "$first_console" ]] || name=v2
        printf '%-12s %s\n' "$name" "$(paste -sd' ' "$folder/queue.txt")"
    done
}

make_device() {
    local folder; folder="$(folder_of "$1")"
    [[ "$1" != v2 && "$1" != all && "$1" != new ]] || fail "'$1' is a reserved name"
    [[ ! -e "$folder" ]] || fail "'$1' exists already"
    mkdir -p "$folder"
    touch "$folder/queue.txt" "$folder/history.log"
    echo "made: $1"
}

case "${1:-all}" in
    all) (($# <= 1)) || fail "'all' takes no more words; name one device"; show_all; exit 0 ;;
    new) (($# == 2)) || fail "usage: new DEVICE"; make_device "${2:?device}"; exit 0 ;;
esac
device="$1"; shift
folder="$(folder_of "$device")"
[[ -d "$folder" ]] || fail "unknown device '$device' (known: $(show_all | awk '{print $1}' | paste -sd' '))"
CONSOLE_TURN_DIR="$folder" exec "$root/scripts/console_turn.sh" "$@"
