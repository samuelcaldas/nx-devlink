#!/usr/bin/env python3
"""Use the console and the phone while they are attached to another computer (USB/IP over the VPN).

Usage:   scripts/remote_usb/remote_usb.py status | attach | detach | watch [--seconds 5] | setup-command [--tunnel]
         status         what the other computer shares and what is attached here
         attach         attach every allowed device once
         watch          attach allowed devices again whenever they are back; runs until it is stopped
         detach         give all devices of that computer back (stop `watch` first, or it takes them again)
         setup-command  print the PowerShell command for the laptop, with the VPN addresses of this PC;
                        --tunnel adds an SSH server that this PC may use only to tunnel (own key, made when missing)
Env:     NXDL_USB_HOST  VPN name or address of the other computer (never in Git)
Options: --host NAME, --tcp-port N (default 3240), --allow FILE (default allowed_devices.txt beside this file)
Output:  outputs/remote_usb/<date>.log (every change of state) and stdout
Exit:    0 good, 1 something is missing or failed, 2 bad arguments
Example: NXDL_USB_HOST=laptop scripts/remote_usb/remote_usb.py watch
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import usbip  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = ROOT / "outputs/remote_usb"
ALLOWED = Path(__file__).resolve().with_name("allowed_devices.txt")
SETUP_URL = "https://raw.githubusercontent.com/samuelcaldas/nx-devlink/main/scripts/remote_usb/laptop_setup.ps1"
TUNNEL_KEY = Path.home() / ".ssh" / "nxdl_laptop"
LOST_ROUNDS = 6  # rounds without an answer before our side is given up, so that the other side is free again


def read_allowed(path: Path) -> dict[str, str]:
    """Hardware id -> name."""
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    pairs = (line.split(maxsplit=1) for line in lines if line and not line.startswith("#"))
    return {hardware_id.lower(): name for hardware_id, name in pairs}


def local_ids() -> list[str]:
    """Hardware ids of all USB devices this PC sees, attached ones included."""
    text = subprocess.run(["lsusb"], capture_output=True, text=True, check=True).stdout
    return [line.split()[5] for line in text.splitlines() if len(line.split()) > 5]


def plan(shared: list, attached: list, allowed: dict[str, str], local: list[str]) -> tuple[list, list[str]]:
    """What to attach, and notes for the person. usbipd-win goes on offering a device that is in use, Linux does not."""
    offered = [device for device in shared if device.hardware_id in allowed]
    notes, wanted = [], []
    for hardware_id, name in allowed.items():
        same = [device for device in offered if device.hardware_id == hardware_id]
        if not same or any(held.hardware_id == hardware_id for held in attached):
            continue
        if len(same) > 1 or hardware_id in local:
            notes.append(f"{hardware_id} {name}: more than one is present, none is attached")
            continue
        wanted.append(same[0])
    return wanted, notes


class Log:
    """Prints and keeps each state once."""

    def __init__(self) -> None:
        OUTPUTS.mkdir(parents=True, exist_ok=True)
        self.path = OUTPUTS / f"{datetime.now():%Y-%m-%d_%H%M%S}.log"
        self._last: dict[str, str] = {}

    def say(self, topic: str, text: str) -> None:
        if self._last.get(topic) == text:
            return
        self._last[topic] = text
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {topic}: {text}"
        print(line, flush=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")


def reconcile(computer: usbip.Computer, allowed: dict[str, str], log: Log, local=local_ids) -> bool:
    """One round. True when the other computer answered."""
    try:
        shared = computer.shared()
    except usbip.UsbipError as error:
        log.say("computer", f"no answer ({error})")
        return False
    log.say("computer", "answers")
    wanted, notes = plan(shared, computer.attached(), allowed, local())
    log.say("notes", "; ".join(notes) or "none")
    for device in wanted:
        attach_one(computer, device, allowed[device.hardware_id], log)
    return True


def attach_one(computer: usbip.Computer, device: usbip.RemoteDevice, name: str, log: Log) -> None:
    try:
        computer.attach(device)
        log.say(device.hardware_id, f"attached: {name}")
    except usbip.UsbipError as error:
        log.say(device.hardware_id, f"attach failed, a program on the other computer may hold it ({error})")


def release_all(computer: usbip.Computer, log: Log) -> None:
    for device in computer.attached():
        computer.detach(device)
        log.say(device.hardware_id, "detached")


def report_gone(computer: usbip.Computer, before: set[str], log: Log) -> set[str]:
    now = {device.hardware_id for device in computer.attached()}
    for hardware_id in before - now:
        log.say(hardware_id, "gone, waiting for it")
    return now


def watch(computer: usbip.Computer, allowed: dict[str, str], log: Log, seconds: float) -> None:
    silent, held = 0, set()
    while True:
        try:
            silent = 0 if reconcile(computer, allowed, log) else silent + 1
            if silent == LOST_ROUNDS:
                release_all(computer, log)
            held = report_gone(computer, held, log)
        except usbip.UsbipError as error:
            log.say("this PC", f"usbip failed ({error})")
        time.sleep(seconds)


def status(computer: usbip.Computer, allowed: dict[str, str]) -> int:
    attached = computer.attached()
    for device in attached:
        print(f"attached  {device.hardware_id} {allowed.get(device.hardware_id, '?')}")
    try:
        shared = computer.shared()
    except usbip.UsbipError as error:
        print(f"no answer from the other computer: {error}")
        return 1
    for device in shared:
        print(f"offered   {device.hardware_id} {allowed.get(device.hardware_id, 'NOT on the allowlist')}")
    return 0 if attached else 1


def tunnel_key() -> str:
    """Public key that the laptop accepts for tunnels only."""
    if not TUNNEL_KEY.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "nx-devlink", "-f", str(TUNNEL_KEY)], check=True)
    return TUNNEL_KEY.with_suffix(".pub").read_text(encoding="utf-8").strip()


def setup_command(allowed: dict[str, str], tunnel: bool = False) -> str:
    addresses = subprocess.run(["tailscale", "ip"], capture_output=True, text=True, check=True).stdout.split()
    return (f"$f = \"$env:TEMP\\laptop_setup.ps1\"; Invoke-WebRequest {SETUP_URL} -OutFile $f; "
            f"powershell -ExecutionPolicy Bypass -File $f -PcAddress {','.join(addresses)} "
            f"-HardwareId {','.join(allowed)}" + (f" -Ssh '{tunnel_key()}'" if tunnel else ""))


def vpn_address(name: str) -> str:
    """The VPN address of a computer whose name this PC's DNS does not know; otherwise the name itself."""
    try:
        socket.getaddrinfo(name, None)
        return name
    except socket.gaierror:
        found = subprocess.run(["tailscale", "ip", "-4", name], capture_output=True, text=True, check=False).stdout.split()
        return found[0] if found else name


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("status", "attach", "watch", "detach", "setup-command"))
    parser.add_argument("--host", default=os.environ.get("NXDL_USB_HOST", ""))
    parser.add_argument("--tcp-port", type=int, default=usbip.DEFAULT_PORT)
    parser.add_argument("--allow", type=Path, default=ALLOWED)
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--tunnel", action="store_true")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    allowed = read_allowed(arguments.allow)
    if arguments.command == "setup-command":
        print(setup_command(allowed, arguments.tunnel))
        return 0
    try:
        computer = usbip.Computer(vpn_address(arguments.host) if arguments.host else "", arguments.tcp_port)
    except ValueError as error:
        print(f"{error}: set NXDL_USB_HOST or --host", file=sys.stderr)
        return 2
    computer.prepare()
    if arguments.command == "status":
        return status(computer, allowed)
    log = Log()
    if arguments.command == "watch":
        watch(computer, allowed, log, arguments.seconds)
    if arguments.command == "detach":
        release_all(computer, log)
        return 0
    return 0 if reconcile(computer, allowed, log) and computer.attached() else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except usbip.UsbipError as error:
        sys.exit(f"usbip: {error}")
