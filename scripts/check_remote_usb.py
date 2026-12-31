#!/usr/bin/env python3
"""Test of scripts/remote_usb: decisions with recorded output, then the real kernel path with a virtual device.

Usage:   scripts/check_remote_usb.py [--virtual]
         --virtual  loads usbip-vudc and g_serial as root, shares the virtual serial device on 127.0.0.1:3241, attaches it,
                    kills the server, starts it again, detaches, unloads. Never touches a real device.
Output:  stdout; exit 0 when everything passed.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/remote_usb"))
import remote_usb  # noqa: E402
import usbip  # noqa: E402

REMOTE = """Exportable USB devices
======================
 - laptop
        1-4: Nintendo Co., Ltd : unknown product (057e:3000)
           : USB\\VID_057E&PID_3000\\1
           : (Defined at Interface level) (00/00/00)

        2-1: Some Corp. : Keyboard (USB) (1234:abcd)
"""
PORTS = """Imported USB devices
====================
Port 00: <Port in Use> at High Speed(480Mbps)
       Nintendo Co., Ltd : SDK Debugger (057e:3000)
       3-1 -> usbip://laptop:3240/1-4
           -> remote bus/dev 001/004
Port 01: <Port in Use> at High Speed(480Mbps)
       unknown vendor : unknown product (04e8:6860)
       3-2 -> usbip://other:3240/1-1
           -> remote bus/dev 001/001
"""
ALLOWED = {"057e:3000": "console", "04e8:6860": "phone"}
CONSOLE = usbip.RemoteDevice("1-4", "057e:3000")
HELD = usbip.AttachedDevice(0, "057e:3000", "laptop", 3240, "1-4")
TEST_ID, TEST_PORT = "0525:a4a7", 3241


class Decisions(unittest.TestCase):
    def test_reads_the_remote_list(self):
        self.assertEqual(usbip.parse_remote(REMOTE), [CONSOLE, usbip.RemoteDevice("2-1", "1234:abcd")])
        self.assertEqual(usbip.parse_remote(""), [])

    def test_reads_the_ports_and_only_ours(self):
        self.assertEqual(usbip.parse_attached(PORTS)[0], HELD)
        computer = usbip.Computer("laptop", run=lambda arguments: PORTS)
        self.assertEqual(computer.attached(), [HELD])

    def test_attaches_only_allowed_devices(self):
        self.assertEqual(remote_usb.plan(usbip.parse_remote(REMOTE), [], ALLOWED, []), ([CONSOLE], []))

    def test_a_held_device_stays(self):
        self.assertEqual(remote_usb.plan([], [HELD], ALLOWED, ["057e:3000"]), ([], []))

    def test_a_held_device_stays_when_windows_still_offers_it(self):
        self.assertEqual(remote_usb.plan([CONSOLE], [HELD], ALLOWED, ["057e:3000"]), ([], []))

    def test_waits_while_a_new_device_settles(self):
        answers = [usbip.UsbipError("usbip: error: list imported devices"), PORTS]

        def run(_):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        usbip.PORT_WAIT_SECONDS = 0
        self.assertEqual(usbip.Computer("laptop", run=run).attached(), [HELD])

    def test_refuses_two_of_a_kind(self):
        twin = usbip.RemoteDevice("1-5", "057e:3000")
        self.assertEqual(remote_usb.plan([CONSOLE, twin], [], ALLOWED, [])[0], [])
        self.assertEqual(remote_usb.plan([CONSOLE], [], ALLOWED, ["057e:3000"])[0], [], "one is attached to this PC")

    def test_refuses_names_that_could_be_options_or_commands(self):
        for name in ("", "-x", "a b", "a;reboot", "$(x)"):
            with self.assertRaises(ValueError):
                usbip.Computer(name)

    def test_the_allowlist_file_is_readable(self):
        self.assertIn("057e:3000", remote_usb.read_allowed(remote_usb.ALLOWED))


def root(script: str) -> str:
    result = subprocess.run(["ssh", "-o", "BatchMode=yes", "root@localhost", "bash -s"], input=script,
                            capture_output=True, text=True, timeout=30, check=False)
    return result.stdout + result.stderr


def require(condition: bool, text: str) -> None:
    print(("PASS " if condition else "FAIL ") + text, flush=True)
    if not condition:
        raise SystemExit(1)


SERVER = f"usbipd --device -4 -t {TEST_PORT} -D"


def virtual() -> None:
    computer = usbip.Computer("127.0.0.1", TEST_PORT)
    with tempfile.TemporaryDirectory() as folder:
        remote_usb.OUTPUTS = Path(folder)
        log = remote_usb.Log()
        try:
            root(f"modprobe vhci-hcd; modprobe usbip-vudc num=1; modprobe g_serial; {SERVER}")
            time.sleep(1)
            remote_usb.reconcile(computer, {}, log)
            require(not computer.attached(), "a device that is not allowed stays where it is")
            remote_usb.reconcile(computer, {TEST_ID: "virtual"}, log)
            time.sleep(1)
            require(TEST_ID in remote_usb.local_ids(), "an allowed device is attached and visible")
            remote_usb.reconcile(computer, {TEST_ID: "virtual"}, log)
            require(len(computer.attached()) == 1, "a second round changes nothing")
            root("pkill -x usbipd; rmmod g_serial; sleep 1")
            require(not remote_usb.reconcile(computer, {TEST_ID: "virtual"}, log), "a missing server is noticed")
            root(f"modprobe g_serial; {SERVER}")
            for _ in range(5):
                time.sleep(1)
                remote_usb.reconcile(computer, {TEST_ID: "virtual"}, log)
            require(TEST_ID in remote_usb.local_ids(), "the device comes back by itself")
            remote_usb.release_all(computer, log)
            time.sleep(1)
            require(not computer.attached() and TEST_ID not in remote_usb.local_ids(), "detach gives it back")
        finally:
            for device in computer.attached():
                computer.detach(device)
            root("pkill -x usbipd; sleep 1; rmmod g_serial usbip_vudc")


if __name__ == "__main__":
    outcome = unittest.main(argv=sys.argv[:1], exit=False).result
    if not outcome.wasSuccessful():
        sys.exit(1)
    if "--virtual" in sys.argv:
        virtual()
