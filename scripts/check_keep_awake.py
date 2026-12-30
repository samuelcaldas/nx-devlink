#!/usr/bin/env python3
"""Test scripts/keep_awake.py and the USB lock without a console.

Usage: .venv/bin/python scripts/check_keep_awake.py    Output: PASS on stdout, or an assertion error.
"""
import argparse
import os
import tempfile
from pathlib import Path

import keep_awake as K
from keep_awake import link


class Console:
    """A console, a clock and a disk that the test controls."""

    def __init__(self):
        self.error, self.ftp, self.now, self.wait, self.presses = None, False, 0.0, 0.0, 0
        self.disk_ok, self.lines, self.alerts, self.shown = True, [], [], []
        self.keeper = K.Keeper(self.press, lambda: self.ftp, self.lines.append, self.alert, 240, 15,
                               lambda: self.now, self.shown.append)

    def press(self):
        self.presses += 1
        if self.error:
            raise self.error

    def alert(self, line):
        if self.disk_ok:
            self.alerts.append(line.split()[3])
        return self.disk_ok

    def tick(self, error=None, ftp=False, after=None):
        """Lets time pass (default: what the keeper asked for); returns the next wait and the new alerts."""
        self.error, self.ftp = error, ftp
        self.now += self.wait if after is None else after
        self.alerts.clear()
        self.wait = self.keeper.tick()
        return self.wait, list(self.alerts)


def check_states():
    console = Console()
    assert console.tick() == (240, ["awake"])
    assert console.tick(after=240) == (240, [])
    assert console.tick(link.UsbBusy("busy"), after=240) == (15, []), "a short busy time is no alarm"
    assert console.tick(link.UsbBusy("busy"), after=130) == (15, ["busy"])
    assert console.tick() == (240, ["awake"])
    assert console.tick(link.LinkError("gone")) == (15, ["away"])
    assert console.tick(link.LinkError("gone")) == (15, []), "a state is reported once"
    assert console.tick(OSError("usb"), ftp=True) == (15, ["ftp-only"])
    assert console.tick(link.CommandError(0x20F)) == (15, ["agent-error"])
    assert console.tick() == (240, ["awake"])


def check_press_recovers_a_stale_pad():
    calls, plan = [], [link.CommandError(0x20F), None]

    class Client:
        def __init__(self, stream): pass
        def hello(self): calls.append("hello")
        def close(self): calls.append("close")

        def call(self, message, payload=b""):
            calls.append(message)
            error = plan.pop(0) if message == link.INPUT else None
            if error:
                raise error

    real = link.Client, link.UsbStream
    pause, K.spike.time.sleep = K.spike.time.sleep, lambda seconds: calls.append("pause")
    link.Client, link.UsbStream = Client, lambda **_: None
    try:
        K.press_over_usb(b"step")
    finally:
        link.Client, link.UsbStream = real
        K.spike.time.sleep = pause
    assert calls == ["hello", link.INPUT, link.INPUT_OFF, "pause", link.INPUT, "close"], calls


def check_lock():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["XDG_RUNTIME_DIR"] = folder
        first = link.UsbLock(0)
        try:
            link.UsbLock(0.2)
        except link.UsbBusy:
            pass
        else:
            raise AssertionError("two owners of the lock")
        first.release()
        link.UsbLock(0).release()


def check_alert():
    with tempfile.TemporaryDirectory() as folder:
        events = Path(folder) / "new/events.log"
        assert K.alert("STATE away", events) and K.alert("STATE awake", events)
        assert events.read_text().splitlines() == ["STATE away", "STATE awake"]
        assert not K.alert("STATE away", Path(folder)), "a failed write is reported, not raised"


def check_failed_alerts_wait_in_order():
    console = Console()
    console.disk_ok = False
    assert console.tick() == (15, []) and console.presses == 1
    for _ in range(15):
        assert console.tick() == (15, [])
    assert console.presses == 1, "a write retry must not press"
    assert console.tick(link.LinkError("gone")) == (15, []) and console.presses == 2, "pressed at 240 s"
    assert console.tick() == (15, []) and console.presses == 3
    assert console.shown == ["STATE awake", "STATE away gone", "STATE awake"], "one desktop notification each"
    console.disk_ok = True
    assert console.tick() == (225, ["awake", "away", "awake"]), "nothing lost, and the press time is kept"
    assert console.presses == 3
    assert console.tick() == (240, []) and console.presses == 4


def check_buttons():
    assert K.button_name("lstick") == "LSTICK"
    for bad in ("HOME", "capture", "TURBO"):
        try:
            K.button_name(bad)
        except argparse.ArgumentTypeError:
            continue
        raise AssertionError(f"accepted {bad}")


if __name__ == "__main__":
    check_states()
    check_press_recovers_a_stale_pad()
    check_lock()
    check_alert()
    check_failed_alerts_wait_in_order()
    check_buttons()
    print("PASS")
