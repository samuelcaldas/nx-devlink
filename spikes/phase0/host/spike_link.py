"""Wire format and streams of the phase 0 spike (PC side). The C twin is spikes/phase0/common/frame.c."""
from __future__ import annotations

import fcntl
import os
import socket
import struct
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

MAGIC = b"NXDL"
VERSION = 0
HEADER = struct.Struct("<4sBBHII")
CRC = struct.Struct("<I")
HEADER_BYTES = HEADER.size + CRC.size
MAX_REPLY_BYTES = 1 << 20
TCP_PORT = 28280
USB_VENDOR, USB_PRODUCT = 0x057E, 0x3000
USB_PACKET_BYTES = 512

HELLO, ECHO, STATUS, RING, RUN, TERMINATE, LAUNCH_PM, INPUT, INPUT_OFF, SCREENSHOT = range(1, 11)
FILE_OPEN, FILE_BLOCK, FILE_COMMIT, FILE_READ, FILE_LIST = range(11, 16)
FILE_ERROR = 0xFFFE
ERROR = 0xFFFF
FILE_PROBLEMS = {1: "path not allowed by the agent", 2: "SD card error (missing file or folder, or the file is open)",
                 3: "size or SHA-256 differs; the old file is untouched", 4: "no open upload or block out of order"}


class LinkError(Exception):
    """The connection broke or the other side sent something invalid."""


class UsbBusy(LinkError):
    """Another program on this PC is using the agent's USB."""


class CommandError(Exception):
    """The console answered with a Horizon result code."""

    def __init__(self, result: int) -> None:
        super().__init__(f"console result 0x{result:08x} "
                         f"(module {result & 0x1FF}, description {result >> 9 & 0x1FFF})")
        self.result = result


class FileError(Exception):
    """The agent refused or could not finish a file command."""

    def __init__(self, status: int) -> None:
        super().__init__(FILE_PROBLEMS.get(status, f"unknown file status {status}"))


@dataclass(frozen=True)
class Frame:
    type: int
    sequence: int
    payload: bytes
    channel: int = 0

    def header(self) -> bytes:
        head = HEADER.pack(MAGIC, VERSION, self.channel, self.type, self.sequence, len(self.payload))
        return head + CRC.pack(zlib.crc32(self.payload, zlib.crc32(head)))


class Stream(Protocol):
    def read(self, size: int) -> bytes: ...
    def write(self, data: bytes) -> None: ...
    def close(self) -> None: ...


class TcpStream:
    def __init__(self, host: str, port: int = TCP_PORT, timeout: float = 30.0) -> None:
        self._socket = socket.create_connection((host, port), timeout=timeout)

    def read(self, size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            part = self._socket.recv(size - len(data))
            if not part:
                raise LinkError("the console closed the connection")
            data += part
        return bytes(data)

    def write(self, data: bytes) -> None:
        self._socket.sendall(data)

    def close(self) -> None:
        self._socket.close()


class UsbLock:
    """One USB user at a time on this PC. The system frees the lock when its process ends."""

    def __init__(self, timeout: float) -> None:
        path = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())) / "nxdl-usb.lock"
        self._file = path.open("a")
        deadline = time.monotonic() + timeout
        while not self._take():
            if time.monotonic() >= deadline:
                self._file.close()
                raise UsbBusy(f"another program is using the console's USB ({path})")
            time.sleep(0.1)

    def _take(self) -> bool:
        try:
            fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False

    def release(self) -> None:
        self._file.close()


class UsbStream:
    """libnx usbComms device. Needs pyusb and permission on the device (host/70-nx-devlink.rules)."""

    def __init__(self, timeout: float = 30.0, lock_timeout: float = 60.0) -> None:
        self._lock = UsbLock(lock_timeout)
        try:
            self._open(timeout)
        except BaseException:
            self._lock.release()
            raise

    def _open(self, timeout: float) -> None:
        import usb.core
        import usb.util
        self._util = usb.util
        self._timeout = int(timeout * 1000)
        self._device = usb.core.find(idVendor=USB_VENDOR, idProduct=USB_PRODUCT)
        if self._device is None:
            raise LinkError(f"no USB device {USB_VENDOR:04x}:{USB_PRODUCT:04x}")
        interface = self._device.get_active_configuration()[(0, 0)]
        self._out, self._in = (self._endpoint(interface, direction)
                               for direction in (usb.util.ENDPOINT_OUT, usb.util.ENDPOINT_IN))

    def _endpoint(self, interface, direction: int):
        return self._util.find_descriptor(
            interface, custom_match=lambda item: self._util.endpoint_direction(item.bEndpointAddress) == direction)

    def read(self, size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            missing = size - len(data)
            data += self._in.read(-(-missing // USB_PACKET_BYTES) * USB_PACKET_BYTES, self._timeout)
        if len(data) != size:
            raise LinkError(f"USB transfer of {len(data)} bytes, expected {size}")
        return bytes(data)

    def write(self, data: bytes) -> None:
        self._out.write(data, self._timeout)

    def close(self) -> None:
        try:
            self._util.dispose_resources(self._device)
        finally:
            self._lock.release()


class Client:
    """Request and reply over any stream."""

    def __init__(self, stream: Stream) -> None:
        self._stream = stream
        self._sequence = 0

    def hello(self, token: str = "") -> str:
        return self.call(HELLO, token.encode()).decode()

    def call(self, message: int, payload: bytes = b"") -> bytes:
        self._sequence += 1
        request = Frame(message, self._sequence, payload)
        self._stream.write(request.header())
        if payload:
            self._stream.write(payload)
        reply = read_frame(self._stream)
        if reply.sequence != self._sequence:
            raise LinkError(f"reply {reply.sequence} to request {self._sequence}")
        if reply.type == FILE_ERROR:
            raise FileError(struct.unpack("<I", reply.payload)[0])
        if reply.type == ERROR:
            raise CommandError(struct.unpack("<I", reply.payload)[0])
        return reply.payload

    def close(self) -> None:
        self._stream.close()


def read_frame(stream: Stream) -> Frame:
    raw = stream.read(HEADER_BYTES)
    magic, version, channel, message, sequence, length = HEADER.unpack_from(raw)
    if magic != MAGIC or version != VERSION or length > MAX_REPLY_BYTES:
        raise LinkError("invalid frame header")
    frame = Frame(message, sequence, stream.read(length) if length else b"", channel)
    if frame.header() != raw:
        raise LinkError("CRC mismatch")
    return frame
