"""What keeps the devices safe: the turn, one action at a time, allowed names, and a journal without secrets."""
from __future__ import annotations

import fcntl
import fnmatch
import hashlib
import json
import re
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .configuration import Configuration, Device, Project, Refused

ADDRESS = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
PART = re.compile(r"[A-Za-z0-9_()\[\]+,' -][A-Za-z0-9_.()\[\]+,' -]*")
LOCK_SECONDS = 20.0


def clean(text: str, configuration: Configuration) -> str:
    """Takes configured addresses and serial numbers, and any IPv4 address, out of a text."""
    for secret in configuration.hidden:
        text = text.replace(secret, "<hidden>")
    return ADDRESS.sub("<address>", text)


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def queue(device: Device) -> list[str]:
    file = device.queue / "queue.txt"
    return file.read_text(encoding="utf-8").split() if file.is_file() else []


def turn_number(device: Device) -> int:
    file = device.queue / "history.log"
    lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    return sum(line.split()[2:3] == ["START"] for line in lines)


def require_turn(device: Device, session: str) -> None:
    names = queue(device)
    if names[:1] != [f"*{session}"]:
        raise Refused(f"'{session}' does not hold the turn on {device.name} (queue: {' '.join(names) or 'empty'}). "
                      "Nothing was sent to the device. Use the tool `turn` with action start or join.")


@contextmanager
def action(device: Device, session: str, wait: float = LOCK_SECONDS) -> Iterator[None]:
    """One action at a time on a device, and only with the turn. The turn cannot be given back inside."""
    device.queue.mkdir(parents=True, exist_ok=True)
    with (device.queue / "operation.lock").open("a") as lock:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Refused(f"another action or copy is running on {device.name}; see the tool `job`") from None
                time.sleep(0.2)
        require_turn(device, session)
        yield


def change_turn(configuration: Configuration, device: Device, *words: str) -> str:
    """start, done or join through the same script that people use."""
    script = configuration.repository / "scripts/console_turn.sh"
    result = subprocess.run([str(script), *words], capture_output=True, text=True, timeout=30, check=False,
                            env={"PATH": "/usr/bin:/bin", "CONSOLE_TURN_DIR": str(device.queue)})
    if result.returncode:
        raise Refused(result.stderr.strip() or "the queue refused")
    return " ".join(queue(device)) or "empty"


def safe_name(name: str, patterns: tuple[str, ...]) -> str:
    """A relative name that is on the project's list. `*` does not cross folders."""
    parts = name.split("/")
    if not all(PART.fullmatch(part) and not part.endswith((".", " ")) for part in parts):
        raise Refused(f"bad name '{name}': relative, plain characters, no '..'")
    for pattern in patterns:
        wanted = pattern.split("/")
        if len(wanted) == len(parts) and all(map(fnmatch.fnmatchcase, parts, wanted)):
            return name
    raise Refused(f"'{name}' is not on the list of files that may be written: {', '.join(patterns) or 'none'}")


def source_file(path: str, project: Project, folder: Path) -> Path:
    """A real file below one of the project's build folders, links resolved."""
    found = (folder / Path(path).expanduser()).resolve()
    if not found.is_file():
        raise Refused(f"no such file: {path}")
    if not any(found.is_relative_to(root) for root in project.sources):
        raise Refused(f"{path} is outside the build folders of '{project.name}'")
    return found


def output_folder(configuration: Configuration, device: Device, session: str) -> Path:
    folder = configuration.repository / "outputs/device_tools" / session / device.name / datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")
    folder.mkdir(parents=True, mode=0o700)
    return folder


def journal(configuration: Configuration, session: str, device: str, name: str, result: str) -> None:
    line = {"time": datetime.now().isoformat(timespec="seconds"), "session": session, "device": device, "action": clean(name, configuration),
            "result": clean(result, configuration)[:300]}
    file = configuration.repository / "outputs/device_tools/journal.jsonl"
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(line, ensure_ascii=False) + "\n")
