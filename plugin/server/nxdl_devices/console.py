"""A console with the nx-devlink agent: USB for pictures, input and programs; sphaira's FTP for game data and reading."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

from .configuration import Configuration, Device, Refused
from .guard import digest

STALE_CONTROLLER = 0x1C24CA  # the virtual controller is gone; nothing was pressed
STALLED_SECONDS = "120"


class Console:
    def __init__(self, device: Device, configuration: Configuration, connect: Callable | None = None) -> None:
        self._device = device
        host = str(configuration.repository / "spikes/phase0/host")
        if host not in sys.path:
            sys.path.insert(0, host)
        try:
            import spike
            import spike_link
        except ImportError as error:
            raise Refused(f"the console protocol code is missing in the configured repository ({error})") from None
        self._spike, self._link = spike, spike_link
        self._token = configuration.repository / "build/phase0-kit/switch/nx-devlink-spike/token.txt"
        self._connect = connect or (self._over_usb if device.agent == "usb" else self._over_network)

    def _over_usb(self):
        import usb.core
        found = list(usb.core.find(find_all=True, idVendor=self._link.USB_VENDOR, idProduct=self._link.USB_PRODUCT))
        if len(found) != 1:
            raise Refused(f"{len(found)} consoles with a running agent on USB, need exactly 1. When it is 0: the console sleeps, "
                          "the laptop is away, or a person must open the nx-devlink launcher and press X.")
        client = self._link.Client(self._link.UsbStream())
        client.hello()
        return client

    def _over_network(self):
        host, _, port = self._device.agent.partition(":")
        try:
            client = self._link.Client(self._link.TcpStream(host, int(port or self._link.TCP_PORT)))
            client.hello(self._token.read_text(encoding="ascii").strip())
        except (OSError, self._link.LinkError) as error:
            raise Refused(f"the agent on {self._device.name} does not answer ({type(error).__name__}). The console sleeps, the laptop is away, "
                          "or a person must open the nx-devlink launcher and press A.") from None
        return client

    def _use(self, work: Callable):
        client = self._connect()
        try:
            return work(client)
        except self._link.CommandError as error:
            raise Refused(f"the console refused: {error}") from None
        except self._link.FileError as error:
            raise Refused(f"the agent refused the file: {error}") from None
        except (OSError, self._link.LinkError) as error:
            raise Refused(f"the connection to {self._device.name} broke ({type(error).__name__}); it is not known if the last step arrived: take a picture") from None
        finally:
            client.close()

    def picture(self) -> bytes:
        return self._use(lambda client: client.call(self._link.SCREENSHOT))

    def facts(self) -> str:
        return self._use(lambda client: client.call(self._link.STATUS)).decode()

    def press(self, steps: list[str]) -> None:
        try:
            packed = [self._spike.parse_step(step) for step in steps]
        except Exception as error:  # argparse's own type; its text explains the step
            raise Refused(str(error)) from None
        self._use(lambda client: [self._step(client, step) for step in packed])

    def _step(self, client, step: bytes) -> None:
        try:
            client.call(self._link.INPUT, step)
        except self._link.CommandError as error:
            if error.result != STALE_CONTROLLER:
                raise
            client.call(self._link.INPUT_OFF)
            time.sleep(1)
            client.call(self._link.INPUT, step)

    def names(self, folder: str) -> str:
        return self._use(lambda client: client.call(self._link.FILE_LIST, folder.encode("ascii"))).decode()

    def send_program(self, source: Path, target: str) -> None:
        """The agent writes beside the old file, checks SHA-256 on the card, then swaps and keeps the old one."""
        self._use(lambda client: self._spike.push(client, source, target))

    def _curl(self, *words: str, path: str) -> str:
        if not self._device.ftp:
            raise Refused(f"no FTP is configured for {self._device.name}")
        proxy = ["--proxy", self._device.proxy] if self._device.proxy else ["--noproxy", "*"]
        command = ["curl", "-sS", "--globoff", "--connect-timeout", "20", "--speed-limit", "1", "--speed-time", STALLED_SECONDS,
                   *proxy, *words, f"ftp://{self._device.ftp}{quote(path)}"]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode:
            raise Refused(f"FTP failed: {result.stderr.strip()}. sphaira must be on the screen, with FTP on.")
        return result.stdout

    def require_same_console(self, folder: str) -> None:
        """An address can move to another console: one folder must look the same through the agent and over FTP."""
        over_usb = {line.split()[-1] for line in self.names(folder).splitlines() if line.strip()}
        over_ftp = {line.split()[-1] for line in self._curl(path=folder + "/").splitlines() if line.strip()}
        if not over_usb or not {name.rstrip("/") for name in over_usb} <= {name.rstrip("/") for name in over_ftp}:
            raise Refused("agent and FTP do not show the same console; the owner must check the address in devices.toml")

    def send_data(self, source: Path, target: str) -> None:
        self._curl("-T", str(source), path=target)
        with tempfile.TemporaryDirectory(dir=source.parent) as folder:
            back = Path(folder) / "back"
            self._curl("-o", str(back), path=target)
            if digest(back) != digest(source):
                raise Refused("the file on the card differs from the source")

    def fetch(self, path: str, target: Path) -> None:
        target.write_bytes(self._use(lambda client: self._spike.pull(client, path)))
