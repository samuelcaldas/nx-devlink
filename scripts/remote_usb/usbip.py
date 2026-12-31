"""Reads and drives the kernel's USB/IP client. Commands run as root through `ssh root@localhost`."""
from __future__ import annotations

import re
import shlex
import subprocess
import time
from dataclasses import dataclass

DEFAULT_PORT = 3240
TIMEOUT_SECONDS = 20
PORT_TRIES = 4
PORT_WAIT_SECONDS = 1.0
SETTLING = ("list imported devices", "open vhci_driver")
HOST_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]*$")
BUS_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]*$")
REMOTE_LINE = re.compile(r"^\s*(?P<bus>[A-Za-z0-9.-]+): .*\((?P<id>[0-9a-f]{4}:[0-9a-f]{4})\)\s*$")
PORT_LINE = re.compile(r"^Port (?P<port>\d+): ")
DEVICE_LINE = re.compile(r"\((?P<id>[0-9a-f]{4}:[0-9a-f]{4})\)\s*$")
SOURCE_LINE = re.compile(r"-> usbip://(?P<host>[^/]+?):(?P<tcp>\d+)/(?P<bus>\S+)$")
VIRTUAL_PREFIX = "usbip-vudc"


class UsbipError(RuntimeError):
    """A usbip command failed or gave no answer in time."""


@dataclass(frozen=True)
class RemoteDevice:
    bus: str
    hardware_id: str


@dataclass(frozen=True)
class AttachedDevice:
    port: int
    hardware_id: str
    host: str
    tcp_port: int
    bus: str


def parse_remote(text: str) -> list[RemoteDevice]:
    """Devices in the answer of `usbip list --remote`."""
    matches = (REMOTE_LINE.match(line) for line in text.splitlines())
    return [RemoteDevice(match["bus"], match["id"]) for match in matches if match]


def parse_attached(text: str) -> list[AttachedDevice]:
    """Devices in the answer of `usbip port`."""
    devices, port, hardware_id = [], -1, ""
    for line in text.splitlines():
        if match := PORT_LINE.match(line):
            port, hardware_id = int(match["port"]), ""
        elif match := SOURCE_LINE.search(line):
            devices.append(AttachedDevice(port, hardware_id, match["host"], int(match["tcp"]), match["bus"]))
        elif match := DEVICE_LINE.search(line):
            hardware_id = match["id"]
    return devices


def run_as_root(arguments: list[str]) -> str:
    command = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "root@localhost", shlex.join(arguments)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired as error:
        raise UsbipError(f"no answer within {TIMEOUT_SECONDS} s: {arguments[0]} {arguments[-1]}") from error
    if result.returncode != 0:
        raise UsbipError((result.stderr.strip() or result.stdout.strip() or "failed").splitlines()[-1])
    return result.stdout


class Computer:
    """The computer that shares its USB devices."""

    def __init__(self, host: str, tcp_port: int = DEFAULT_PORT, run=run_as_root):
        if not HOST_PATTERN.match(host):
            raise ValueError(f"bad host name: {host!r}")
        self.host, self.tcp_port, self._run = host, tcp_port, run

    def _usbip(self, *arguments: str) -> str:
        return self._run(["usbip", "--tcp-port", str(self.tcp_port), *arguments])

    def prepare(self) -> None:
        self._run(["modprobe", "vhci-hcd"])

    def shared(self) -> list[RemoteDevice]:
        return parse_remote(self._usbip("list", f"--remote={self.host}"))

    def attached(self) -> list[AttachedDevice]:
        everything = parse_attached(self._patiently(["usbip", "port"]))
        return [device for device in everything if device.host == self.host and device.tcp_port == self.tcp_port]

    def _patiently(self, arguments: list[str]) -> str:
        """The kernel's list of ports cannot be read for a moment while a new device settles."""
        for _ in range(PORT_TRIES - 1):
            try:
                return self._run(arguments)
            except UsbipError as error:
                if not any(text in str(error) for text in SETTLING):
                    raise
                time.sleep(PORT_WAIT_SECONDS)
        return self._run(arguments)

    def attach(self, device: RemoteDevice) -> None:
        if not BUS_PATTERN.match(device.bus):
            raise ValueError(f"bad bus id: {device.bus!r}")
        kind = "device" if device.bus.startswith(VIRTUAL_PREFIX) else "busid"
        self._patiently(["usbip", "--tcp-port", str(self.tcp_port), "attach", f"--remote={self.host}", f"--{kind}={device.bus}"])

    def detach(self, device: AttachedDevice) -> None:
        self._run(["usbip", "detach", f"--port={device.port}"])
