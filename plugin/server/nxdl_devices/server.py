"""The MCP tools. Every tool that reaches a device needs the turn of this session."""
from __future__ import annotations

import functools
import os
import time
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import configuration as conf
from . import guard, jobs
from .configuration import Refused
from .console import Console
from .phone import Phone

INSTRUCTIONS = """Shared test consoles and phones. Order of a test: devices -> turn(start) -> picture -> press or touch, send_file, app ... -> turn(done, result).
Look at a picture before every confirmation (A button, OK): the menus hold other people's games. Give the turn back as soon as you do not need the device."""
server = MCPServer("nxdl-devices", instructions=INSTRUCTIONS)
CONSOLE_PROGRAM = ".nro"
TEXT_LIMIT = 12000


class Here:
    """The configuration and the session of this process, read again at each call so that changes count at once."""

    def __init__(self) -> None:
        self.configuration = conf.load()
        self.session = self.configuration.session_of(Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()))

    def text(self, value: str) -> str:
        cleaned = guard.clean(value, self.configuration)
        return cleaned if len(cleaned) <= TEXT_LIMIT else "(start cut off)\n" + cleaned[-TEXT_LIMIT:]


def tool(function):
    """Registers a tool: known errors become clear texts, device actions go to the journal."""
    @functools.wraps(function)
    def run(*args, **kwargs):
        here = None
        words = [str(value)[:80] for value in (*args, *kwargs.values())]
        outcome = "ok"
        try:
            here = Here()
            return function(*args, **kwargs)
        except Refused as error:
            outcome = f"refused: {error}"
            raise ToolError(guard.clean(str(error), here.configuration) if here else str(error)) from None
        except Exception as error:
            outcome = f"error: {type(error).__name__}: {error}"
            raise ToolError(guard.clean(outcome, here.configuration) if here else outcome) from None
        finally:
            if here:
                guard.journal(here.configuration, here.session, words[0] if words else "-", " ".join([function.__name__, *words[1:]]), outcome)
    return server.tool()(run)


def _machine(here: Here, name: str, kind: str = ""):
    device = here.configuration.device(name)
    if kind and device.kind != kind:
        raise Refused(f"{name} is a {device.kind}; this tool is for a {kind}")
    return device, Console(device, here.configuration) if device.kind == "console" else Phone(device)


def _picture(here: Here, device, machine) -> list:
    data = machine.picture()
    kind = "jpeg" if data[:2] == b"\xff\xd8" else "png"
    file = guard.output_folder(here.configuration, device, here.session) / f"picture.{kind}"
    file.write_bytes(data)
    return [Image(data=data, format=kind), f"saved: {file}"]


@tool
def devices() -> str:
    """All test devices with their kind and waiting queue ('*' = testing now). Asks no device."""
    here = Here()
    lines = [f"you are the session '{here.session}'; your projects: {', '.join(here.configuration.sessions[here.session][1]) or 'none'}"]
    for device in here.configuration.devices.values():
        broken = jobs.incomplete(device)
        lines.append(f"{device.name} ({device.kind}): {' '.join(guard.queue(device)) or 'free'}"
                     + (f"  INCOMPLETE FILES, send again: {', '.join(broken)}" if broken else ""))
    return "\n".join(lines)


@tool
def turn(device: str, action: str, result: str = "") -> str:
    """action: join = wait at the end of the queue; start = take the turn (only when first; joins a free device by itself);
    done = give it back, with a short result (what was tested, what came out)."""
    here = Here()
    target = here.configuration.device(device)
    if action not in ("join", "start", "done"):
        raise Refused("action is join, start or done")
    if action == "done":
        if not result.strip():
            raise Refused("give a short result, others read it in the history")
        return "turn given back; queue: " + guard.change_turn(here.configuration, target, "done", here.session, here.text(result))
    if action == "join" or not guard.queue(target):
        queue = guard.change_turn(here.configuration, target, "add", here.session)
        if action == "join":
            return "queue: " + queue
    return "your turn; queue: " + guard.change_turn(here.configuration, target, "start", here.session)


@tool
def picture(device: str) -> list:
    """What the device shows now. Also saved as a file."""
    here = Here()
    target, machine = _machine(here, device)
    with guard.action(target, here.session):
        return _picture(here, target, machine)


@tool
def facts(device: str) -> str:
    """Console: firmware, memory, running application. Phone: model, Android version, battery, temperature, free space, app in front."""
    here = Here()
    target, machine = _machine(here, device)
    with guard.action(target, here.session):
        return here.text(machine.facts())


@tool
def press(device: str, steps: list[str], wait_seconds: float = 1.0) -> list:
    """Console buttons, then a picture. Step = BUTTONS[:HOLD_MS[:WAIT_MS]], at most 10000 each: "A", "HOME", "DOWN:100:300", "L+R",
    "LS(0.5,-0.3)+B:400:200" (sticks LS/RS, -1 to 1, y up). Take a picture before you press A on something."""
    here = Here()
    target, machine = _machine(here, device, "console")
    with guard.action(target, here.session):
        machine.press(steps)
        time.sleep(min(max(wait_seconds, 0), 30))
        return _picture(here, target, machine)


@tool
def touch(device: str, kind: str, values: list[int] | None = None, text: str = "", wait_seconds: float = 1.0) -> list:
    """Phone input, then a picture. kind: tap [x, y]; swipe [x1, y1, x2, y2, ms]; key with text BACK, HOME, ENTER, WAKEUP, BUTTON_A ...;
    text with plain characters. Coordinates are pixels of the picture."""
    here = Here()
    target, machine = _machine(here, device, "phone")
    with guard.action(target, here.session):
        machine.touch(kind, values or [], text)
        time.sleep(min(max(wait_seconds, 0), 30))
        return _picture(here, target, machine)


@tool
def list_files(device: str, project: str = "") -> str:
    """The files of your project on the device. On a console the names are below its folder; on a phone below files/ and obb/."""
    here = Here()
    target, machine = _machine(here, device)
    own = here.configuration.project(here.session, project)
    with guard.action(target, here.session):
        return here.text(machine.names(own.console_folder if target.kind == "console" else own.package))


@tool
def send_file(device: str, source: str, name: str, project: str = "") -> str:
    """Copies a file from your build folder to your project's folder, compares it, and returns a job number at once (see `job`).
    name: "mygame.nro" or "romfs/data.bin" on a console; "files/..." or "obb/..." on a phone. Only listed names are allowed.
    Console data needs sphaira on the screen with FTP on; programs (.nro) do not."""
    here = Here()
    target = here.configuration.device(device)
    own = here.configuration.project(here.session, project)
    guard.require_turn(target, here.session)
    guard.safe_name(name, own.console_files if target.kind == "console" else own.phone_files)
    file = guard.source_file(source, own, Path.cwd())
    kind = "file" if target.kind == "phone" else "program" if name.endswith(CONSOLE_PROGRAM) else "data"
    return _submitted(here, jobs.submit(here.configuration, here.session, target, own, kind, file, name))


@tool
def install_app(device: str, apk: str, project: str = "") -> str:
    """Installs or updates your project's APK on a phone and keeps the app's data. Returns a job number. When Android refuses (other signature,
    older version), stop: removing the app is the owner's decision."""
    here = Here()
    target, _ = _machine(here, device, "phone")
    own = here.configuration.project(here.session, project)
    guard.require_turn(target, here.session)
    file = guard.source_file(apk, own, Path.cwd())
    return _submitted(here, jobs.submit(here.configuration, here.session, target, own, "install", file, file.name))


def _submitted(here: Here, number: str) -> str:
    return f"job {number} started; ask with the tool `job`. You cannot give the turn back before it ends."


@tool
def job(number: str, wait_seconds: float = 20.0) -> str:
    """State of a copy or installation: waiting, running, done or failed. Waits up to wait_seconds (at most 50) for the end."""
    here = Here()
    deadline = time.monotonic() + min(max(wait_seconds, 0), 50)
    while (state := jobs.status(here.configuration, here.session, number))["state"] not in jobs.FINAL and time.monotonic() < deadline:
        time.sleep(1)
    return here.text("\n".join(f"{key}: {value}" for key, value in state.items()))


@tool
def fetch_file(device: str, name: str, project: str = "") -> str:
    """Copies a log or settings file of your project from the device to this PC and returns its path. Names as in list_files."""
    here = Here()
    target, machine = _machine(here, device)
    own = here.configuration.project(here.session, project)
    guard.safe_name(name, (name.replace("[", "[[]"),))
    file = guard.output_folder(here.configuration, target, here.session) / Path(name).name
    with guard.action(target, here.session):
        if target.kind == "console":
            machine.fetch(f"{own.console_folder}/{name}", file)
        else:
            machine.fetch(own.package, name, file)
    return f"saved: {file} ({file.stat().st_size} bytes)"


@tool
def app(device: str, action: str, project: str = "", lines: int = 200) -> str:
    """Your project's app on a phone. action: start, stop, log (last lines of its Android log), or ends (why it closed the last
    times: crash, low memory, not responding, with the memory at that moment; newest first)."""
    here = Here()
    target, machine = _machine(here, device, "phone")
    package = here.configuration.project(here.session, project).package
    with guard.action(target, here.session):
        if action == "log":
            return here.text(machine.log(package, min(max(lines, 1), 2000)))
        if action == "ends":
            return here.text("\n".join(machine.ends(package).splitlines()[:max(lines, 1)]))
        if action not in ("start", "stop"):
            raise Refused("action is start, stop, log or ends")
        (machine.start if action == "start" else machine.stop)(package)
    return f"{package}: {action} sent; check with a picture"


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
