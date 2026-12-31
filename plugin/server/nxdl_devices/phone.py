"""An Android phone through adb, always with its serial number and never with a command that deletes app data."""
from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

from .configuration import Device, Refused
from .guard import digest

KEYS = {"BACK": 4, "HOME": 3, "ENTER": 66, "TAB": 61, "UP": 19, "DOWN": 20, "LEFT": 21, "RIGHT": 22, "WAKEUP": 224, "BUTTON_A": 96,
        "BUTTON_B": 97, "BUTTON_X": 99, "BUTTON_Y": 100, "BUTTON_START": 108}
TEXT = re.compile(r"[A-Za-z0-9 _.,-]{1,80}")
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+")
SHORT = 60


class Phone:
    def __init__(self, device: Device, run=subprocess.run) -> None:
        if not device.serial:
            raise Refused(f"no serial number is configured for {device.name}")
        self._device, self._run = device, run

    def _adb(self, *words: str, timeout: float | None = SHORT, binary: bool = False):
        command = ["adb", "-P", str(self._device.adb_port), "-s", self._device.serial, *words]
        try:
            result = self._run(command, capture_output=True, timeout=timeout, check=False, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise Refused(f"{self._device.name} did not answer in {timeout} s") from None
        if result.returncode:
            text = (result.stderr + (b"" if binary else result.stdout)).decode(errors="replace").strip()
            raise Refused(f"adb failed: {text or 'no reason given'}. 'unauthorized': somebody must accept this computer on the phone. "
                          "'not found': phone or laptop away.")
        return result.stdout if binary else result.stdout.decode(errors="replace")

    def _shell(self, *words: str, timeout: float | None = SHORT) -> str:
        return self._adb("shell", shlex.join(words), timeout=timeout)

    def picture(self) -> bytes:
        return self._adb("exec-out", "screencap", "-p", binary=True)

    def facts(self) -> str:
        battery = dict(re.findall(r"^\s*(level|temperature): (\d+)", self._shell("dumpsys", "battery"), re.M))
        focus = re.search(r"mCurrentFocus=.* ([\w.]+)/", self._shell("dumpsys", "window"))
        return "\n".join((f"model={self._shell('getprop', 'ro.product.model').strip()}",
                          f"android={self._shell('getprop', 'ro.build.version.release').strip()}",
                          f"battery_percent={battery.get('level', 'unknown')}",
                          f"battery_celsius={int(battery['temperature']) / 10 if 'temperature' in battery else 'unknown'}",
                          f"free_space={self._shell('df', '-h', '/data').split()[-3]}",
                          *re.findall(r"^Mem(?:Total|Available): +\d+ kB", self._shell("cat", "/proc/meminfo"), re.M),
                          f"screen={self._shell('wm', 'size').split()[-1]}",
                          f"app_in_front={focus.group(1) if focus else 'unknown (locked or no window)'}"))

    def touch(self, kind: str, values: list[int], text: str) -> None:
        if kind in ("tap", "swipe"):
            if len(values) not in ((2,) if kind == "tap" else (4, 5)) or not all(0 <= value <= 10000 for value in values):
                raise Refused("tap needs [x, y]; swipe needs [x1, y1, x2, y2] and may have a time in ms")
            self._shell("input", kind, *map(str, values))
            return
        if kind == "key":
            if text not in KEYS:
                raise Refused(f"keys: {', '.join(KEYS)}")
            self._shell("input", "keyevent", str(KEYS[text]))
            return
        if kind != "text" or not TEXT.fullmatch(text):
            raise Refused("kind is tap, swipe, key or text; text may hold letters, digits, space and _ . , -")
        self._shell("input", "text", text.replace(" ", "%s"))

    def start(self, package: str) -> None:
        activity = self._shell("cmd", "package", "resolve-activity", "--brief", package).split()[-1:]
        if not activity or "/" not in activity[0]:
            raise Refused(f"{package} is not installed")
        self._shell("am", "start", "-n", activity[0])

    def stop(self, package: str) -> None:
        self._shell("am", "force-stop", package)

    def log(self, package: str, lines: int) -> str:
        uid = re.search(r"userId=(\d+)|appId=(\d+)", self._shell("dumpsys", "package", package))
        if not uid:
            raise Refused(f"{package} is not installed")
        # `-t N` counts the lines of all apps before the filter, so a closed app would seem to have no log: cut here instead.
        text = self._shell("logcat", "-d", "-b", "main,system,crash", f"--uid={uid.group(1) or uid.group(2)}")
        return "\n".join(text.splitlines()[-lines:])

    def ends(self, package: str) -> str:
        """Why Android ended the app the last times; it keeps this when the log is gone."""
        return self._shell("dumpsys", "activity", "exit-info", package)

    @staticmethod
    def _root(package: str, name: str) -> str:
        kind, _, rest = name.partition("/")
        if not PACKAGE.fullmatch(package) or kind not in ("files", "obb") or not rest:
            raise Refused("phone files start with files/ or obb/")
        return f"/sdcard/Android/data/{package}/files/{rest}" if kind == "files" else f"/sdcard/Android/obb/{package}/{rest}"

    def names(self, package: str) -> str:
        found = [self._shell("sh", "-c", f"ls -lR {shlex.quote(folder)} 2>/dev/null || true")
                 for folder in (f"/sdcard/Android/data/{package}/files", f"/sdcard/Android/obb/{package}")]
        return "\n".join(found)

    def send(self, source: Path, package: str, name: str) -> None:
        """Copies beside the target, compares, then swaps in one step; the earlier file stays until then."""
        target = self._root(package, name)
        part = target + ".nxdl-part"
        self._shell("mkdir", "-p", target.rsplit("/", 1)[0])
        self._adb("push", str(source), part, timeout=None)
        if self._shell("sha256sum", part, timeout=None).split()[:1] != [digest(source)]:
            raise Refused("the copy on the phone differs from the source; the earlier file was not touched")
        self._shell("mv", "-f", part, target)

    def fetch(self, package: str, name: str, target: Path) -> None:
        self._adb("pull", self._root(package, name), str(target), timeout=None)

    def install(self, apk: Path, package: str) -> None:
        """`install -r` only: Android itself refuses another signer or an older version, and the app's data stays."""
        if (found := apk_package(apk)) != package:
            raise Refused(f"the APK is '{found}', this project is '{package}'")
        self._adb("install", "-r", str(apk), timeout=None)


def apk_package(apk: Path) -> str:
    tools = sorted((Path.home() / "Android/Sdk/build-tools").glob("*/aapt2"))
    tool = shutil.which("aapt2") or (str(tools[-1]) if tools else "")
    if not tool:
        raise Refused("aapt2 is missing; the package name of the APK cannot be checked")
    result = subprocess.run([tool, "dump", "packagename", str(apk)], capture_output=True, text=True, check=False)
    if result.returncode:
        raise Refused("this file is no readable APK")
    return result.stdout.strip()
