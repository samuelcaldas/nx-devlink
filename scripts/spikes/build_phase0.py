#!/usr/bin/env python3
"""Test and build the phase 0 spike and lay out its SD card folder. Never touches a console.

Usage:   python3 scripts/spikes/build_phase0.py [--skip-tests]
Env:     NXDL_PROJECTS        folder names below /switch, with commas, that the agent may use (kit's projects.txt)
         NXDL_DOCKER_CONTEXT  Docker context of the build (default: docker-dev)
Output:  build/phase0/ (objects), build/phase0-kit/ (copy its content to the SD root; holds a random token, so it is
         never committed), outputs/build_phase0/<timestamp>.{log,json} (build log; SHA-256 of each kit file).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPIKE = ROOT / "spikes/phase0"
BUILD = ROOT / "build/phase0"
KIT = ROOT / "build/phase0-kit"
OUTPUTS = ROOT / "outputs/build_phase0"
IMAGE = "devkitpro/devkita64@sha256:1fc388c3a0d34bd2045a6dadcb1020e069d5f876a187fd705de14b4440c00282"
ICON = SPIKE / "launcher/icon.jpg"
APP_FOLDER = "switch/nx-devlink-spike"
KIT_FILES = {
    "exefs.nsp": "atmosphere/contents/00FF00004E58444C/exefs.nsp",
    "launcher.nro": f"{APP_FOLDER}/launcher.nro",
    "victim.nro": f"{APP_FOLDER}/victim.nro",
}


def run_logged(command: list[str], log: Path) -> None:
    with log.open("a", encoding="utf-8") as stream:
        result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode != 0:
        raise SystemExit(f"failed: {' '.join(command[:4])} ... see {log}")


def compile_spike(log: Path) -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    run_logged([sys.executable, str(SPIKE / "build_npdm.py"), str(BUILD / "agent.json")], log)
    context = os.environ.get("NXDL_DOCKER_CONTEXT", "docker-dev")
    run_logged(["docker", "--context", context, "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
                "--env", "TZ=America/Sao_Paulo", "--volume", f"{ROOT}:/work", "--workdir", "/work/spikes/phase0",
                IMAGE, "make", "--always-make", "BUILD=/work/build/phase0"], log)


def check_icons() -> None:
    icon = ICON.read_bytes()
    if b"\x01\x22\x00\x02\x11" not in icon:
        raise SystemExit(f"failed: {ICON.name} is not a JPEG with 4:2:0 colour; the home menu may never show it (docs/home-menu-icon.md)")
    missing = [name for name in KIT_FILES if name.endswith(".nro") and icon not in (BUILD / name).read_bytes()]
    if missing:
        raise SystemExit(f"failed: {ICON.name} is not inside {', '.join(missing)}")


def stage_kit() -> dict[str, str]:
    hashes = {}
    for source, target in KIT_FILES.items():
        path = KIT / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BUILD / source, path)
        hashes[target] = hashlib.sha256(path.read_bytes()).hexdigest()
    names = [name.strip() for name in os.environ.get("NXDL_PROJECTS", "").split(",") if name.strip()]
    if names:
        (KIT / APP_FOLDER / "projects.txt").write_text("".join(name + "\n" for name in names), encoding="ascii")
    token = KIT / APP_FOLDER / "token.txt"
    if not token.exists():
        token.touch(mode=0o600)
        token.write_text(secrets.token_hex(24) + "\n", encoding="ascii")
    return hashes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-tests", action="store_true")
    arguments = parser.parse_args()
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    log = OUTPUTS / f"{datetime.now():%Y-%m-%d_%H%M%S}.log"
    if not arguments.skip_tests:
        run_logged([sys.executable, "-m", "unittest", "discover", "-s", str(SPIKE / "tests")], log)
    compile_spike(log)
    check_icons()
    report = log.with_suffix(".json")
    report.write_text(json.dumps(stage_kit(), indent=2) + "\n", encoding="utf-8")
    print(f"kit: {KIT}\nreport: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
