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
    """Raises the planned error of each press, or accepts it when the plan says None."""

    def __init__(self):
        self.error, self.ftp, self.now, self.lines, self.alerts = None, False, 0.0, [], []
        self.disk_ok, self.shown = True, []
        self.keeper = K.Keeper(self.press, lambda: self.ftp, self.lines.append, self.alert, 240, 15, lambda: self.now,
                               self.shown.append)

    def alert(self, text):
        if self.disk_ok:
            self.alerts.append(text)
        return self.disk_ok

    def press(self):
        if self.error:
            raise self.error

    def tick(self, error=None, ftp=False, after=0.0):
        self.error, self.ftp, self.now = error, ftp, self.now + after
        self.lines.clear()
        self.alerts.clear()
        wait = self.keeper.tick()
        assert self.alerts == [line for line in self.lines if line.startswith("STATE")], "each change is an alert"
        return wait, [line.split()[1] for line in self.lines if line.startswith("STATE")]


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
    link.Client, link.UsbStream = Client, lambda **_: None
    try:
        K.press_over_usb(b"step")
    finally:
        link.Client, link.UsbStream = real
    assert calls == ["hello", link.INPUT, link.INPUT_OFF, link.INPUT, "close"], calls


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
        assert [line.split(" ", 2)[2] for line in events.read_text().splitlines()] == ["STATE away", "STATE awake"]
        assert not K.alert("STATE away", Path(folder)), "a failed write is reported, not raised"


def check_failed_alert_is_sent_later():
    console = Console()
    console.disk_ok = False
    console.error = None
    assert console.keeper.tick() == 15 and console.alerts == [], "the press goes on without the file"
    assert console.keeper.tick() == 15 and console.shown == ["STATE awake"], "one desktop notification"
    console.disk_ok = True
    assert console.keeper.tick() == 240 and console.alerts == ["STATE awake"]
    assert console.keeper.tick() == 240 and console.alerts == ["STATE awake"], "sent once"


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
    check_failed_alert_is_sent_later()
    check_buttons()
    print("PASS")
