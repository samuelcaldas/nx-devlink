#!/usr/bin/env python3
"""Drive the phase 0 spike agent from the PC.

Usage:
    spike.py (--tcp HOST | --usb) status | ring | terminate | input-off
    spike.py (--tcp HOST | --usb) echo [--megabytes 32]
    spike.py (--tcp HOST | --usb) run {return,exit-process,relaunch,crash,hang}
    spike.py (--tcp HOST | --usb) launch-pm PROGRAM_ID [--storage N]
    spike.py (--tcp HOST | --usb) input STEP [STEP ...]      STEP = BUTTONS[:HOLD_MS[:WAIT_MS]], e.g. HOME A:100:2000 L+R
    spike.py (--tcp HOST | --usb) screenshot

Environment:
    NXDL_TOKEN_FILE   token for --tcp (default: build/phase0-kit/switch/nx-devlink-spike/token.txt)

Output: outputs/phase0_spike/<timestamp>-<command>.{json,txt,jpg}; the path is printed at the end. Exit 0, or 1 on error.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

import spike_link as link

ROOT = Path(__file__).resolve().parents[3]
OUTPUTS = ROOT / "outputs/phase0_spike"
TOKEN = ROOT / "build/phase0-kit/switch/nx-devlink-spike/token.txt"
MODES = {"return": 1, "exit-process": 2, "relaunch": 3, "crash": 4, "hang": 5}
BUTTONS = {name: 1 << bit for bit, name in enumerate(
    "A B X Y LSTICK RSTICK L R ZL ZR PLUS MINUS LEFT UP RIGHT DOWN".split())} | {"HOME": 1 << 18, "CAPTURE": 1 << 19}
ECHO_BYTES = 0x10000


def parse_step(text: str) -> bytes:
    names, *times = text.split(":")
    unknown = [name for name in names.upper().split("+") if name not in BUTTONS]
    if unknown or len(times) > 2:
        raise argparse.ArgumentTypeError(f"bad step {text!r}")
    hold, wait = [int(value) for value in times] + [100, 500][len(times):]
    return struct.pack("<QII", sum(BUTTONS[name] for name in names.upper().split("+")), hold, wait)


def echo(client: link.Client, megabytes: int) -> dict:
    block = os.urandom(ECHO_BYTES)
    count = megabytes * (1 << 20) // ECHO_BYTES
    start = time.monotonic()
    for _ in range(count):
        if client.call(link.ECHO, block) != block:
            raise link.LinkError("echo differs")
    seconds = time.monotonic() - start
    return {"megabytes_each_way": megabytes, "seconds": round(seconds, 3),
            "megabytes_per_second_each_way": round(megabytes / seconds, 2)}


def run(client: link.Client, arguments: argparse.Namespace) -> tuple[str, bytes]:
    """Returns the output file suffix and its content."""
    command = arguments.command
    if command == "screenshot":
        return "jpg", client.call(link.SCREENSHOT)
    if command in ("status", "ring"):
        return "txt", client.call({"status": link.STATUS, "ring": link.RING}[command])
    if command == "echo":
        return "json", json.dumps(echo(client, arguments.megabytes)).encode()
    if command == "input":
        for step in arguments.steps:
            client.call(link.INPUT, step)
    if command == "run":
        client.call(link.RUN, struct.pack("<I", MODES[arguments.mode]))
    if command == "launch-pm":
        client.call(link.LAUNCH_PM, struct.pack("<QB", int(arguments.program, 16), arguments.storage))
    if command in ("terminate", "input-off"):
        client.call({"terminate": link.TERMINATE, "input-off": link.INPUT_OFF}[command])
    return "json", b'{"ok": true}'


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    transport = parser.add_mutually_exclusive_group(required=True)
    transport.add_argument("--tcp", metavar="HOST")
    transport.add_argument("--usb", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "ring", "terminate", "input-off", "screenshot"):
        commands.add_parser(name)
    commands.add_parser("echo").add_argument("--megabytes", type=int, default=32)
    commands.add_parser("run").add_argument("mode", choices=MODES)
    launch = commands.add_parser("launch-pm")
    launch.add_argument("program")
    launch.add_argument("--storage", type=int, default=5, help="NcmStorageId: 4 NAND user, 5 SD card")
    commands.add_parser("input").add_argument("steps", nargs="+", type=parse_step)
    return parser.parse_args()


def connect(arguments: argparse.Namespace) -> link.Client:
    if arguments.usb:
        client = link.Client(link.UsbStream())
        client.hello()
        return client
    token = Path(os.environ.get("NXDL_TOKEN_FILE", TOKEN)).read_text(encoding="ascii").strip()
    client = link.Client(link.TcpStream(arguments.tcp))
    client.hello(token)
    return client


def save(command: str, suffix: str, content: bytes) -> Path:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    path = OUTPUTS / f"{datetime.now():%Y-%m-%d_%H%M%S}-{command}.{suffix}"
    path.write_bytes(content)
    return path


def main() -> int:
    arguments = parse_arguments()
    try:
        client = connect(arguments)
        try:
            suffix, content = run(client, arguments)
        finally:
            client.close()
    except (link.LinkError, link.CommandError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if suffix != "jpg":
        print(content.decode(errors="replace"))
    print(save(arguments.command, suffix, content))
    return 0


if __name__ == "__main__":
    sys.exit(main())
