"""Copies that outlive the call: one process per job, its state in one file.

Run by the server: python -m nxdl_devices.jobs STATE_FILE
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import uuid
from datetime import datetime
from pathlib import Path

from . import configuration as conf
from .configuration import Configuration, Device, Project, Refused
from .console import Console
from .guard import action, clean, digest, journal, turn_number
from .phone import Phone

FINAL = ("done", "failed")
QUEUE_WAIT_SECONDS = 1800.0


def folder(configuration: Configuration) -> Path:
    path = configuration.repository / "outputs/device_jobs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def write(file: Path, state: dict) -> None:
    new = file.with_suffix(".new")
    new.write_text(json.dumps(state, indent=1), encoding="utf-8")
    new.replace(file)


def submit(configuration: Configuration, session: str, device: Device, project: Project, kind: str, source: Path, name: str) -> str:
    """Starts a job for the present turn. kind: program, data, file or install."""
    number = datetime.now().strftime("%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    file = folder(configuration) / f"{number}.json"
    write(file, {"job": number, "state": "waiting", "session": session, "device": device.name, "project": project.name, "kind": kind,
                 "source": str(source), "sha256": digest(source), "bytes": source.stat().st_size, "name": name,
                 "turn": turn_number(device), "started": datetime.now().isoformat(timespec="seconds")})
    worker = subprocess.Popen([sys.executable, "-m", "nxdl_devices.jobs", str(file)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True,
                     env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[1])})
    threading.Thread(target=worker.wait, daemon=True).start()  # takes the ended process off the system's list
    return number


def alive(state: dict) -> bool:
    try:
        return "nxdl_devices.jobs" in Path(f"/proc/{state['pid']}/cmdline").read_text(encoding="utf-8")
    except (KeyError, OSError):
        return False


def status(configuration: Configuration, session: str, number: str) -> dict:
    file = folder(configuration) / f"{Path(number).name}.json"
    if not file.is_file():
        raise Refused(f"no job {number}")
    state = json.loads(file.read_text(encoding="utf-8"))
    if state["session"] != session:
        raise Refused(f"job {number} belongs to '{state['session']}'")
    age = (datetime.now() - datetime.fromisoformat(state["started"])).total_seconds()
    if state["state"] not in FINAL and not alive(state) and age > 10:
        state |= {"state": "failed", "result": "the copy process ended without a result; send the file again"}
    return {key: state[key] for key in ("job", "state", "device", "kind", "name", "bytes", "sha256", "started", "ended", "result") if key in state}


def damage_mark(device: Device) -> Path:
    return device.queue / "incomplete.txt"


def incomplete(device: Device) -> list[str]:
    file = damage_mark(device)
    return file.read_text(encoding="utf-8").splitlines() if file.is_file() else []


def mark(device: Device, target: str, broken: bool) -> None:
    names = [name for name in incomplete(device) if name != target] + ([target] if broken else [])
    damage_mark(device).write_text("".join(name + "\n" for name in names), encoding="utf-8")


def copy(configuration: Configuration, device: Device, project: Project, state: dict) -> str:
    source, name = Path(state["source"]), state["name"]
    if digest(source) != state["sha256"]:
        raise Refused("the source changed after the job was given; nothing was sent")
    if device.kind == "phone":
        phone = Phone(device)
        if state["kind"] == "install":
            phone.install(source, project.package)
            return "installed; the app's data was kept"
        phone.send(source, project.package, name)
        return "sent, same checksum on the phone"
    console, target = Console(device, configuration), f"{project.console_folder}/{name}"
    if state["kind"] == "program":
        console.send_program(source, target)
        return "sent, checksum compared by the agent, earlier program kept as .nxdl-previous"
    console.require_same_console(project.console_folder)
    mark(device, target, broken=True)
    console.send_data(source, target)
    mark(device, target, broken=False)
    return "sent, read back, same checksum"


def work(file: Path) -> None:
    configuration = conf.load()
    state = json.loads(file.read_text(encoding="utf-8")) | {"pid": os.getpid()}
    write(file, state)
    device = configuration.device(state["device"])
    try:
        with action(device, state["session"], wait=QUEUE_WAIT_SECONDS):
            if turn_number(device) != state["turn"]:
                raise Refused("the turn in which this job was given is over; nothing was sent")
            write(file, state := state | {"state": "running"})
            result = copy(configuration, device, configuration.project(state["session"], state["project"]), state)
        state |= {"state": "done", "result": result}
    except Exception as error:  # the job's only way to report is its state file
        state |= {"state": "failed", "result": clean(f"{type(error).__name__}: {error}", configuration)}
    write(file, state | {"ended": datetime.now().isoformat(timespec="seconds")})
    journal(configuration, state["session"], device.name, f"job {state['kind']} {state['name']}", f"{state['state']}: {state['result']}")


if __name__ == "__main__":
    work(Path(sys.argv[1]))
