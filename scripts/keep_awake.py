#!/usr/bin/env python3
"""Keep the test console awake: press one harmless button through the USB agent before auto-sleep can start.

Usage:   .venv/bin/python scripts/keep_awake.py [--button LSTICK] [--interval 240] [--retry 15]
         Runs until stopped. It holds the USB lock only during a press, so other spike.py calls work in between.
         It cannot wake a console that already sleeps, and it does nothing without the agent on USB.
Env:     NXDL_FTP_HOST, NXDL_FTP_PORT (default 5000): optional, tells "agent missing" from "nothing answers".
Output:  outputs/keep_awake/<timestamp>.log and stdout. Every press is logged; a state change starts with "STATE":
         awake        the last press worked
         agent-error  the agent answers but refuses the press
         ftp-only     no agent, but sphaira's FTP answers: NOT protected, somebody must start the agent
         away         nothing answers: asleep, off or unplugged
         busy         another program held the USB lock so long that the last press is too old
Alerts:  each state change also goes to outputs/keep_awake/events.log, the one file every session watches
         (tail -n 1 -F), and to a desktop notification. console_turn.sh status shows its last line.
         A write that fails never stops the presses; failed alerts wait in order, with their own time,
         and are written again every --retry seconds without extra presses.
Test:    .venv/bin/python scripts/check_keep_awake.py
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "spikes/phase0/host"))

import spike  # noqa: E402
import spike_link as link  # noqa: E402

EVENTS = ROOT / "outputs/keep_awake/events.log"
BUSY_LIMIT_SECONDS = 360
FORBIDDEN_BUTTONS = {"HOME", "CAPTURE"}


def ftp_answers() -> bool:
    host = os.environ.get("NXDL_FTP_HOST")
    if not host:
        return False
    try:
        with socket.create_connection((host, int(os.environ.get("NXDL_FTP_PORT", "5000"))), timeout=3):
            return True
    except OSError:
        return False


def press_over_usb(step: bytes) -> None:
    client = link.Client(link.UsbStream(timeout=10.0, lock_timeout=5.0))
    try:
        client.hello()
        try:
            client.call(link.INPUT, step)
        except link.CommandError:
            # The virtual controller may be stale after sleep: remove it and attach it again, once.
            client.call(link.INPUT_OFF)
            client.call(link.INPUT, step)
    finally:
        client.close()


def notify_desktop(text: str) -> None:
    try:
        subprocess.run(["notify-send", "Switch test console", text], timeout=5, check=False, capture_output=True)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"no desktop notification: {error}", file=sys.stderr, flush=True)


def append_line(path: Path, line: str) -> bool:
    """Returns False when the line could not be written: files must never stop the presses."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
        return True
    except OSError as error:
        print(f"cannot write {path}: {error}", file=sys.stderr, flush=True)
        return False


def stamped(text: str) -> str:
    return f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}"


def alert(line: str, events: Path = EVENTS) -> bool:
    """Tells every session that watches the events file. Returns False when that failed."""
    return append_line(events, line)


class Keeper:
    def __init__(self, press, ftp, log, alert, interval: float, retry: float, clock=time.monotonic,
                 notify=notify_desktop) -> None:
        self._press, self._ftp, self._log, self._alert, self._clock = press, ftp, log, alert, clock
        self._interval, self._retry = interval, retry
        self._notify = notify
        self._state, self._last_press, self._next_try = "", clock(), clock()
        self._unsent: list[str] = []

    def tick(self) -> float:
        """Presses if it is time, sends waiting alerts and returns the seconds until there is work again."""
        if self._clock() >= self._next_try:
            wait = self._record(*self._attempt())
            self._next_try = self._clock() + wait
        self._send_alerts()
        until_press = max(0.0, self._next_try - self._clock())
        return min(until_press, self._retry) if self._unsent else until_press

    def _send_alerts(self) -> None:
        while self._unsent and self._alert(self._unsent[0]):
            self._unsent.pop(0)

    def _record(self, state: str, detail: str) -> float:
        if state == "waiting":
            return self._retry
        if state == "awake":
            self._last_press = self._clock()
            self._log("press ok")
        if state != self._state:
            self._state = state
            text = f"STATE {state} {detail}".rstrip()
            self._log(text)
            self._unsent.append(stamped(text))
            self._notify(text)
        return self._interval if state == "awake" else self._retry

    def _attempt(self) -> tuple[str, str]:
        try:
            self._press()
            return "awake", ""
        except link.UsbBusy as error:
            fresh = self._clock() - self._last_press < BUSY_LIMIT_SECONDS
            return ("waiting" if fresh else "busy"), str(error)
        except link.CommandError as error:
            return "agent-error", str(error)
        except (link.LinkError, OSError) as error:
            return ("ftp-only" if self._ftp() else "away"), str(error)

    def run_forever(self) -> None:
        while True:
            time.sleep(self.tick())


def open_log():
    path = EVENTS.parent / f"{datetime.now():%Y-%m-%d_%H%M%S}.log"

    def log(text: str) -> None:
        line = stamped(text)
        print(line, flush=True)
        append_line(path, line)

    return path, log


def button_name(text: str) -> str:
    name = text.upper()
    if name not in spike.BUTTONS or name in FORBIDDEN_BUTTONS:
        raise argparse.ArgumentTypeError(f"button {text!r} is unknown or not harmless")
    return name


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--button", type=button_name, default="LSTICK")
    parser.add_argument("--interval", type=float, default=240)
    parser.add_argument("--retry", type=float, default=15)
    arguments = parser.parse_args()
    step = spike.parse_step(f"{arguments.button}:100:0")
    path, log = open_log()
    log(f"START button={arguments.button} interval={arguments.interval:g}s log={path}")
    try:
        Keeper(lambda: press_over_usb(step), ftp_answers, log, alert,
               arguments.interval, arguments.retry).run_forever()
    except KeyboardInterrupt:
        log("STOP")
    return 0


if __name__ == "__main__":
    sys.exit(main())
