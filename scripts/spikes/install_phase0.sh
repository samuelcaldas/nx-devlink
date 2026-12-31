#!/usr/bin/env bash
# Copy the phase 0 kit to a console that shows its SD card over MTP, then read every file back and compare.
# Usage:  scripts/spikes/install_phase0.sh 'mtp://<device>/SD Card'     (see `gio mount -l`)
# Env:    none. Needs gio (gvfs) and a kit from scripts/spikes/build_phase0.py.
# Writes: only the kit's files, in atmosphere/contents/00FF00004E58444C and switch/nx-devlink-spike. Deletes nothing.
#         Files it replaces are first copied to outputs/install_phase0/<timestamp>-previous/; without that copy it stops.
# Output: outputs/install_phase0/<timestamp>.log. Exit 1 when a copy fails or differs.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
kit="${root}/build/phase0-kit"
card="${1:?usage: install_phase0.sh 'mtp://<device>/SD Card'}"
log="${root}/outputs/install_phase0/$(date +%Y-%m-%d_%H%M%S).log"
previous="${log%.log}-previous"
readback="$(mktemp -d)"
trap 'rm -r "${readback}"' EXIT

make_folder() {
    gio info "${card}/$1" >/dev/null 2>&1 || gio mkdir "${card}/$1"
}

keep_previous() {
    gio info "${card}/$1" >/dev/null 2>&1 || return 0
    mkdir -p "$(dirname "${previous}/$1")"
    gio copy "${card}/$1" "${previous}/$1"
    [[ -s "${previous}/$1" ]] || { echo "cannot keep the previous $1" >&2; exit 1; }
}

install_file() {
    local name="$1"
    keep_previous "${name}"
    gio copy "${kit}/${name}" "${card}/${name}"
    gio copy "${card}/${name}" "${readback}/file"
    cmp "${kit}/${name}" "${readback}/file"
    rm "${readback}/file"
    echo "ok ${name}"
}

main() {
    gio info "${card}/atmosphere/contents" >/dev/null
    make_folder atmosphere/contents/00FF00004E58444C
    make_folder switch/nx-devlink-spike
    install_file switch/nx-devlink-spike/token.txt
    [ ! -f "$kit/switch/nx-devlink-spike/projects.txt" ] || install_file switch/nx-devlink-spike/projects.txt
    install_file switch/nx-devlink-spike/launcher.nro
    install_file switch/nx-devlink-spike/victim.nro
    install_file atmosphere/contents/00FF00004E58444C/exefs.nsp
}

mkdir -p "$(dirname "${log}")"
main 2>&1 | tee "${log}"
echo "log: ${log}"
