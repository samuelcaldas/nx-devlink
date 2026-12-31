#!/usr/bin/env python3
"""Drive the phase 0 spike agent from the PC.

Usage:
    spike.py (--tcp HOST | --usb) status | ring | terminate | input-off
    spike.py (--tcp HOST | --usb) echo [--megabytes 32]
    spike.py (--tcp HOST | --usb) run {return,exit-process,relaunch,crash,hang}
    spike.py (--tcp HOST | --usb) launch-pm PROGRAM_ID [--storage N]
    spike.py (--tcp HOST | --usb) input STEP [STEP ...]      STEP = BUTTONS[:HOLD_MS[:WAIT_MS]], e.g. HOME A:100:2000 L+R
                                                             (at most 10000 ms each)
        sticks: "LS(0.5,-0.3)+A:400:200" or RS(x,y), from -1 to 1, x right, y up; needs agent phase0-3; quote it in the shell
    spike.py (--tcp HOST | --usb) screenshot
    spike.py (--tcp HOST | --usb) push LOCAL.nro /switch/PORT/NAME.nro
    spike.py (--tcp HOST | --usb) pull /switch/PORT/NAME.log
    spike.py (--tcp HOST | --usb) ls /switch/PORT

The agent writes only .nro files of the registered ports (and its own kit), checks the SHA-256 on the card before the
swap and keeps the old file as NAME.nro.nxdl-previous. It reads only logs, settings and Atmosphere reports
(common/file_policy.c holds the lists).

Environment:
    NXDL_TOKEN_FILE   token for --tcp (default: build/phase0-kit/switch/nx-devlink-spike/token.txt)

Output: outputs/phase0_spike/<timestamp>-<command>.{json,txt,jpg} (pull: the file's own name); the path is printed at the end. Exit 0, or 1 on error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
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
FILE_COMMANDS = ("push", "pull", "ls")
RESULT_BAD_INPUT = 0x1759  # an unknown command, or input the agent refuses
STICK = re.compile(r"(LS|RS)\((-?\d*\.?\d+),(-?\d*\.?\d+)\)")
STICK_MAX = 0x7FFF
BUTTON_STEP_BYTES = 16
MAX_STEP_MS = 10000  # the agent refuses more (common/input_step.h)
BLOCK_BYTES = 0x10000 - 8


def parse_stick(text: str) -> tuple[str, list[int]] | None:
    """LS(x,y) or RS(x,y) with values from -1 to 1; None when the text is no stick."""
    match = STICK.fullmatch(text)
    if not match:
        return None
    values = [float(value) for value in match.group(2, 3)]
    if any(abs(value) > 1 for value in values):
        raise argparse.ArgumentTypeError(f"stick {text!r}: x and y go from -1 to 1")
    return match.group(1), [round(value * STICK_MAX) for value in values]


def parse_step(text: str) -> bytes:
    names, *times = text.upper().split(":")
    parts = names.split("+")
    sticks = dict(stick for stick in map(parse_stick, parts) if stick)
    buttons = [name for name in parts if not STICK.fullmatch(name)]
    if any(name not in BUTTONS for name in buttons) or len(times) > 2 or len(buttons) + len(sticks) != len(parts):
        raise argparse.ArgumentTypeError(f"bad step {text!r}")
    try:
        hold, wait = [int(value) for value in times] + [100, 500][len(times):]
    except ValueError:
        raise argparse.ArgumentTypeError(f"bad time in step {text!r}") from None
    if not all(0 <= value <= MAX_STEP_MS for value in (hold, wait)):
        raise argparse.ArgumentTypeError(f"step {text!r}: hold and wait go from 0 to {MAX_STEP_MS} ms; use more steps")
    step = struct.pack("<QII", sum({BUTTONS[name] for name in buttons}), hold, wait)
    # Only steps with a stick use the longer form, so buttons still work with agents before phase0-3.
    return step + struct.pack("<4i", *sticks.get("LS", (0, 0)), *sticks.get("RS", (0, 0))) if sticks else step


def press(client: link.Client, step: bytes, pause: float = 1.0) -> None:
    """Sends one input step. A virtual controller that went stale (0x1c24ca) is removed and attached again, once."""
    try:
        client.call(link.INPUT, step)
    except link.CommandError as error:
        if error.result == RESULT_BAD_INPUT:
            raise
        print(f"input failed ({error}); attaching the virtual controller again", file=sys.stderr)
        client.call(link.INPUT_OFF)
        time.sleep(pause)
        client.call(link.INPUT, step)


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


def push(client: link.Client, source: Path, target: str) -> dict:
    data = source.read_bytes()
    start = time.monotonic()
    client.call(link.FILE_OPEN, target.encode("ascii"))
    for offset in range(0, len(data), BLOCK_BYTES):
        client.call(link.FILE_BLOCK, struct.pack("<Q", offset) + data[offset:offset + BLOCK_BYTES])
    digest = hashlib.sha256(data)
    client.call(link.FILE_COMMIT, struct.pack("<Q", len(data)) + digest.digest())
    return {"target": target, "bytes": len(data), "sha256": digest.hexdigest(),
            "seconds": round(time.monotonic() - start, 3)}


def pull(client: link.Client, path: str) -> bytes:
    data = bytearray()
    while block := client.call(link.FILE_READ, struct.pack("<Q", len(data)) + path.encode("ascii")):
        data += block
    return bytes(data)


def run(client: link.Client, arguments: argparse.Namespace) -> tuple[str, bytes]:
    """Returns the output file suffix and its content."""
    command = arguments.command
    if command == "screenshot":
        return "jpg", client.call(link.SCREENSHOT)
    if command in ("status", "ring"):
        return "txt", client.call({"status": link.STATUS, "ring": link.RING}[command])
    if command == "ls":
        return "txt", client.call(link.FILE_LIST, arguments.path.rstrip("/").encode("ascii"))
    if command == "pull":
        return Path(arguments.path).name, pull(client, arguments.path)
    if command == "push":
        return "json", json.dumps(push(client, arguments.source, arguments.target)).encode()
    if command == "echo":
        return "json", json.dumps(echo(client, arguments.megabytes)).encode()
    if command == "input":
        for step in arguments.steps:
            press(client, step)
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
    transport.add_argument("--tcp", metavar="HOST[:PORT]")
    transport.add_argument("--usb", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "ring", "terminate", "input-off", "screenshot"):
        commands.add_parser(name)
    commands.add_parser("echo").add_argument("--megabytes", type=int, default=32)
    commands.add_parser("run").add_argument("mode", choices=MODES)
    launch = commands.add_parser("launch-pm")
    launch.add_argument("program")
    launch.add_argument("--storage", type=int, default=5, help="NcmStorageId: 4 NAND user, 5 SD card")
    upload = commands.add_parser("push")
    upload.add_argument("source", type=Path)
    upload.add_argument("target")
    commands.add_parser("pull").add_argument("path")
    commands.add_parser("ls").add_argument("path")
    commands.add_parser("input").add_argument("steps", nargs="+", type=parse_step)
    return parser.parse_args()


def connect(arguments: argparse.Namespace) -> link.Client:
    if arguments.usb:
        client = link.Client(link.UsbStream())
        client.hello()
        return client
    token = Path(os.environ.get("NXDL_TOKEN_FILE", TOKEN)).read_text(encoding="ascii").strip()
    host, _, port = arguments.tcp.partition(":")
    client = link.Client(link.TcpStream(host, int(port or link.TCP_PORT)))
    client.hello(token)
    return client


def needed_version(arguments: argparse.Namespace) -> str:
    """Explains a refusal that an older agent on the console would give."""
    if arguments.command in FILE_COMMANDS:
        return " (this command needs agent phase0-2 on the console)"
    if arguments.command == "input" and any(len(step) > BUTTON_STEP_BYTES for step in arguments.steps):
        return " (sticks need agent phase0-3 on the console)"
    return ""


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
    except link.CommandError as error:
        hint = needed_version(arguments) if error.result == RESULT_BAD_INPUT else ""
        print(f"error: {error}{hint}", file=sys.stderr)
        return 1
    except (link.LinkError, link.FileError, UnicodeEncodeError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if arguments.command not in ("screenshot", "pull"):
        print(content.decode(errors="replace"))
    print(save(arguments.command, suffix, content))
    return 0


if __name__ == "__main__":
    sys.exit(main())
