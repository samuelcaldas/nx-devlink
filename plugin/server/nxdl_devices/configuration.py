"""The private configuration: which devices exist, and which session may use which project."""
from __future__ import annotations

import os
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class Refused(Exception):
    """The rules do not allow the action, or something is missing. The text tells the agent what to do."""


@dataclass(frozen=True)
class Device:
    name: str
    kind: str
    queue: Path
    agent: str = "usb"
    ftp: str = ""
    proxy: str = ""
    serial: str = ""
    adb_port: int = 5037


@dataclass(frozen=True)
class Project:
    name: str
    console_folder: str = ""
    package: str = ""
    sources: tuple[Path, ...] = ()
    console_files: tuple[str, ...] = ()
    phone_files: tuple[str, ...] = ()


@dataclass(frozen=True)
class Configuration:
    repository: Path
    devices: dict[str, Device]
    projects: dict[str, Project]
    sessions: dict[str, tuple[tuple[Path, ...], tuple[str, ...]]]
    hidden: tuple[str, ...] = field(default=(), repr=False)

    def session_of(self, folder: Path) -> str:
        """The session whose project folder holds `folder`; the deepest one wins."""
        found = [(len(root.parts), name) for name, (roots, _) in self.sessions.items() for root in roots
                 if folder.resolve().is_relative_to(root)]
        if not found:
            raise Refused(f"no session is configured for this project folder ({folder.name}); the owner adds it to devices.toml")
        return max(found)[1]

    def device(self, name: str) -> Device:
        if name not in self.devices:
            raise Refused(f"unknown device '{name}'; known: {', '.join(self.devices)}")
        return self.devices[name]

    def project(self, session: str, name: str = "") -> Project:
        """The project the session works on; the name is needed only when it has several."""
        allowed = self.sessions[session][1]
        chosen = name or (allowed[0] if len(allowed) == 1 else "")
        if chosen not in allowed:
            raise Refused(f"session '{session}' may use the projects: {', '.join(allowed) or 'none'}; name one of them")
        return self.projects[chosen]


def default_path() -> Path:
    return Path(os.environ.get("NXDL_DEVICES", Path.home() / ".config/nx-devlink/devices.toml"))


def load(path: Path | None = None) -> Configuration:
    path = path or default_path()
    if not path.is_file():
        raise Refused(f"no configuration at {path}; copy plugin/server/devices.example.toml there")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise Refused(f"{path} can be read by others; run chmod 600 on it")
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    repository = Path(raw["repository"]).resolve()
    devices = {name: _device(name, item, repository) for name, item in raw["devices"].items()}
    projects = {name: Project(name, item.get("console_folder", "").rstrip("/"), item.get("package", ""),
                        tuple(Path(folder).expanduser().resolve() for folder in item.get("sources", ())),
                        tuple(item.get("console_files", ())), tuple(item.get("phone_files", ())))
             for name, item in raw.get("projects", {}).items()}
    sessions = {name: (tuple(Path(folder).expanduser().resolve() for folder in item["folders"]), tuple(item.get("projects", ())))
                for name, item in raw["sessions"].items()}
    hidden = {text for device in devices.values() for text in (device.serial, *_address(device.ftp), *_address(device.agent)) if text}
    return Configuration(repository, devices, projects, sessions, tuple(sorted(hidden, key=len, reverse=True)))


def _address(value: str) -> tuple[str, ...]:
    """What must not be shown of an address; "usb" and this PC itself are no secrets."""
    host = value.split(":")[0]
    return () if host in ("usb", "127.0.0.1", "localhost") else (value, host)


def _device(name: str, item: dict, repository: Path) -> Device:
    if item["kind"] not in ("console", "phone"):
        raise Refused(f"device '{name}': kind is console or phone")
    return Device(name, item["kind"], repository / item.get("queue", f"outputs/device_turn/{name}"), item.get("agent", "usb"),
                  item.get("ftp", ""), item.get("proxy", ""), item.get("serial", ""), item.get("adb_port", 5037))
