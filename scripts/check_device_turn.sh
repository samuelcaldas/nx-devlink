#!/usr/bin/env bash
# Test of device_turn.sh in a temporary folder. Usage: scripts/check_device_turn.sh   Output: PASS, or the failed step and exit 1.
set -euo pipefail
tool="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/device_turn.sh"
base="$(mktemp -d)"; trap 'rm -rf "$base"' EXIT
export DEVICE_TURN_DIR="$base/devices" CONSOLE_TURN_DIR="$base/console"
mkdir "$CONSOLE_TURN_DIR"; touch "$CONSOLE_TURN_DIR/queue.txt"
accept() { "$tool" "$@" >/dev/null 2>&1 || { echo "FAIL refused: $*"; exit 1; }; }
refuse() { ! "$tool" "$@" >/dev/null 2>&1 || { echo "FAIL accepted: $*"; exit 1; }; }
accept new lite; accept new moto-g30
refuse new lite; refuse new v2; refuse new "../x"; refuse tablet status
refuse all start blue; refuse all status; refuse new tablet start blue; refuse new; refuse tablet status
accept all
accept v2 add red; accept lite add blue; accept moto-g30 add red; accept moto-g30 add blue
accept v2 start red; accept lite start blue     # two devices at the same time
accept moto-g30 start red                      # one session on two devices
refuse moto-g30 start blue
accept moto-g30 "done" red ok; accept moto-g30 start blue
expected=$'v2           *red\nlite         *blue\nmoto-g30     *blue'
[[ "$("$tool" all)" == "$expected" ]] || { echo "FAIL list:"; "$tool" all; exit 1; }
echo PASS
