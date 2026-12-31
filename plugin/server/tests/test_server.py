"""The rules of the server, tested through its MCP interface. Run: uv run --locked python -m unittest discover -s tests   (in plugin/server)"""
import asyncio
import fcntl
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]
import fakes  # noqa: E402
from mcp import Client  # noqa: E402

from nxdl_devices import jobs, phone, server  # noqa: E402

CONFIGURATION = """
repository = "{base}/repository"
[devices.tv]
kind = "console"
agent = "127.0.0.1:{port}"
ftp = "192.0.2.10:5000"
[devices.pocket]
kind = "phone"
serial = "SERIAL123"
adb_port = 5038
[sessions.red]
folders = ["{base}/red"]
projects = ["red"]
[sessions.blue]
folders = ["{base}/blue"]
projects = ["blue"]
[projects.red]
console_folder = "/switch/red"
package = "org.example.red"
sources = ["{base}/red/build"]
console_files = ["red.nro", "data/*.bin"]
phone_files = ["files/data.bin", "obb/*.obb"]
[projects.blue]
console_folder = "/switch/blue"
"""


class ServerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        for folder in ("red/build", "blue", "card/switch/red/data", "phone/disk", "bin", "repository"):
            (self.base / folder).mkdir(parents=True)
        for name in ("scripts", "spikes"):
            (self.base / "repository" / name).symlink_to(fakes.REPOSITORY / name)
        token = self.base / "repository/build/phase0-kit/switch/nx-devlink-spike/token.txt"
        token.parent.mkdir(parents=True)
        token.write_text("secret-token")
        self.card, self.phone = self.base / "card", self.base / "phone"
        (self.card / "switch/red/red.nro").write_bytes(b"old")
        (self.base / "red/build/red.nro").write_bytes(b"new program")
        (self.base / "red/build/data.bin").write_bytes(b"new data")
        for name, text in (("adb", fakes.FAKE_ADB), ("curl", fakes.FAKE_CURL)):
            (self.base / "bin" / name).write_text(text)
            (self.base / "bin" / name).chmod(0o755)
        self.agent = fakes.Agent(self.card)
        self.addCleanup(self.agent.server_close)
        self.addCleanup(self.agent.shutdown)
        file = self.base / "devices.toml"
        file.write_text(CONFIGURATION.format(base=self.base, port=self.agent.server_address[1]))
        file.chmod(0o600)
        environment = {"NXDL_DEVICES": str(file), "PATH": f"{self.base}/bin:{os.environ['PATH']}", "FAKE_PHONE": str(self.phone),
                       "FAKE_CARD": str(self.card), "CLAUDE_PROJECT_DIR": str(self.base / "red")}
        patch = mock.patch.dict(os.environ, environment)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.base / "red")

    def call(self, tool, /, **arguments):
        """Returns (worked, text of the answer)."""
        async def ask():
            async with Client(server.server) as client:
                return await client.call_tool(tool, arguments)
        answer = asyncio.run(ask())
        return not answer.is_error, "\n".join(getattr(item, "text", "<picture>") for item in answer.content)

    def works(self, tool, /, **arguments):
        worked, text = self.call(tool, **arguments)
        self.assertTrue(worked, text)
        return text

    def refused(self, reason, tool, /, **arguments):
        worked, text = self.call(tool, **arguments)
        self.assertFalse(worked, text)
        self.assertIn(reason, text)

    def finish(self, text):
        number = text.split()[1]
        return self.works("job", number=number, wait_seconds=30)

    def calls(self):
        file = self.phone / "calls.txt"
        return file.read_text() if file.exists() else ""

    # A2: the turn
    def test_nothing_reaches_a_device_without_the_turn(self):
        self.refused("does not hold the turn", "picture", device="tv")
        self.refused("does not hold the turn", "press", device="tv", steps=["A"])
        self.refused("does not hold the turn", "touch", device="pocket", kind="tap", values=[1, 2])
        self.refused("does not hold the turn", "send_file", device="pocket", source="build/data.bin", name="files/data.bin")
        self.refused("does not hold the turn", "app", device="pocket", action="start")
        self.assertEqual((self.agent.inputs, self.calls()), ([], ""))

    def test_turn_goes_from_session_to_session(self):
        self.works("turn", device="tv", action="start")
        self.assertIn("<picture>", self.works("press", device="tv", steps=["A", "LS(0.5,-1)+B:50:50"], wait_seconds=0))
        self.assertEqual(len(self.agent.inputs), 2)
        with mock.patch.dict(os.environ, CLAUDE_PROJECT_DIR=str(self.base / "blue")):
            self.refused("not the turn", "turn", device="tv", action="start")
            self.works("turn", device="tv", action="join")
            self.refused("does not hold", "picture", device="tv")
        self.refused("short result", "turn", device="tv", action="done")
        self.works("turn", device="tv", action="done", result="ok")
        self.refused("does not hold", "picture", device="tv")
        self.assertIn("tv (console): blue", self.works("devices"))

    def test_unknown_folder_is_no_session(self):
        with mock.patch.dict(os.environ, CLAUDE_PROJECT_DIR=str(self.base)):
            self.refused("no session is configured", "devices")

    def test_turn_stays_while_an_action_runs(self):
        self.works("turn", device="tv", action="start")
        with (self.base / "repository/outputs/device_turn/tv/operation.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.refused("still runs", "turn", device="tv", action="done", result="ok")

    # A3: names and sources
    def test_names_and_sources_outside_the_rules_are_refused(self):
        self.works("turn", device="tv", action="start")
        for name in ("../blue/blue.nro", "/switch/red/red.nro", "save.dat", "data/deep/x.bin", "data/../red.nro", "data/.bin", "red.nro\n", ""):
            self.refused("", "send_file", device="tv", source="build/red.nro", name=name)
        (self.base / "secret").write_text("x")
        (self.base / "red/build/link.bin").symlink_to(self.base / "secret")
        self.refused("outside the build folders", "send_file", device="tv", source="build/link.bin", name="data/a.bin")
        self.refused("outside the build folders", "send_file", device="tv", source=str(self.base / "secret"), name="data/a.bin")
        self.refused("may use the projects", "send_file", device="tv", source="build/red.nro", name="red.nro", project="blue")
        self.refused("bad name", "fetch_file", device="tv", name="../blue/save.txt")
        self.assertEqual((self.card / "switch/red/red.nro").read_bytes(), b"old")

    def test_phone_text_cannot_become_a_command(self):
        self.works("turn", device="pocket", action="start")
        for text in ("a; rm -rf /", "$(id)", "a'b", ""):
            self.refused("", "touch", device="pocket", kind="text", text=text)
        self.refused("keys:", "touch", device="pocket", kind="key", text="POWER")
        self.assertEqual(self.calls(), "")

    def test_no_command_deletes(self):
        text = "".join(file.read_text() for file in (Path(server.__file__).parent).glob("*.py"))
        for word in ('"uninstall"', '"rm"', "pm clear", '"clear"', "DELE", "RNFR", '"reboot"', '"-d", str(apk)'):
            self.assertNotIn(word, text)

    # A4: copies
    def test_program_and_data_reach_the_console(self):
        self.works("turn", device="tv", action="start")
        self.assertIn("state: done", self.finish(self.works("send_file", device="tv", source="build/red.nro", name="red.nro")))
        self.assertIn("state: done", self.finish(self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin")))
        self.assertEqual((self.card / "switch/red/red.nro").read_bytes(), b"new program")
        self.assertEqual((self.card / "switch/red/data/a.bin").read_bytes(), b"new data")

    def test_broken_console_data_is_marked_until_it_is_whole(self):
        self.works("turn", device="tv", action="start")
        (self.card / "break").touch()
        self.assertIn("state: failed", self.finish(self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin")))
        self.assertIn("INCOMPLETE FILES, send again: /switch/red/data/a.bin", self.works("devices"))
        (self.card / "break").unlink()
        self.finish(self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin"))
        self.assertNotIn("INCOMPLETE", self.works("devices"))

    def test_killed_copy_is_reported_and_marked(self):
        self.works("turn", device="tv", action="start")
        (self.card / "slow").touch()
        number = self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin").split()[1]
        file = self.base / f"repository/outputs/device_jobs/{number}.json"
        while not (self.card / "switch/red/data/a.bin").exists():
            time.sleep(0.05)
        self.refused("still runs", "turn", device="tv", action="done", result="ok")
        os.killpg(json.loads(file.read_text())["pid"], signal.SIGKILL)
        file.write_text(json.dumps(json.loads(file.read_text()) | {"started": "2026-01-01T00:00:00"}))
        self.assertIn("state: failed", self.works("job", number=number, wait_seconds=0))
        self.assertIn("INCOMPLETE", self.works("devices"))

    def test_other_console_behind_the_address_gets_nothing(self):
        self.works("turn", device="tv", action="start")
        other = self.base / "other"
        (other / "switch/red/data").mkdir(parents=True)
        with mock.patch.dict(os.environ, FAKE_CARD=str(other)):
            answer = self.finish(self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin"))
        self.assertIn("do not show the same console", answer)
        self.assertEqual(list((other / "switch/red/data").iterdir()), [])

    def test_job_of_an_earlier_turn_sends_nothing(self):
        self.works("turn", device="tv", action="start")
        with (self.base / "repository/outputs/device_turn/tv/history.log").open("a") as history:
            with mock.patch.object(jobs, "turn_number", return_value=0):
                number = self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin").split()[1]
            history.write("")
        self.assertIn("turn in which this job was given is over", self.works("job", number=number, wait_seconds=30))

    def test_phone_file_is_swapped_only_when_whole(self):
        self.works("turn", device="pocket", action="start")
        target = self.phone / "disk/sdcard/Android/data/org.example.red/files/data.bin"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"old")
        (self.phone / "damage").touch()
        self.assertIn("differs from the source", self.finish(self.works("send_file", device="pocket", source="build/data.bin", name="files/data.bin")))
        self.assertEqual(target.read_bytes(), b"old")
        (self.phone / "damage").unlink()
        self.assertIn("state: done", self.finish(self.works("send_file", device="pocket", source="build/data.bin", name="files/data.bin")))
        self.assertEqual(target.read_bytes(), b"new data")

    def test_log_and_end_of_a_closed_app(self):
        self.works("turn", device="pocket", action="start")
        self.assertIn("our app: line 1", self.works("app", device="pocket", action="log", lines=200))
        self.assertNotIn("our app: line 1", self.works("app", device="pocket", action="log", lines=1))
        self.assertIn("LOW_MEMORY) org.example.red", self.works("app", device="pocket", action="ends"))

    def test_only_the_projects_own_package_is_installed(self):
        apk = self.base / "red/build/data.bin"
        with mock.patch.object(phone, "apk_package", return_value="org.example.other"):
            with self.assertRaisesRegex(Exception, "this project is"):
                phone.Phone(mock.Mock(serial="SERIAL123", adb_port=5038)).install(apk, "org.example.red")
        self.assertNotIn("install", self.calls())

    # Input is repeated only when nothing was pressed.
    def test_input_is_repeated_only_after_a_stale_controller(self):
        self.works("turn", device="tv", action="start")
        self.agent.errors = [0x1C24CA]
        self.works("press", device="tv", steps=["A"], wait_seconds=0)
        self.assertEqual(len(self.agent.inputs), 1)
        self.agent.errors = [0x999]
        self.refused("console refused", "press", device="tv", steps=["A"])
        self.assertEqual(len(self.agent.inputs), 1)

    # A5: secrets
    def test_no_secret_in_answers_or_journal(self):
        self.works("turn", device="pocket", action="start")
        self.works("turn", device="tv", action="start")
        answers = [self.works("app", device="pocket", action="log"), self.works("devices")]
        (self.card / "break").touch()
        answers.append(self.finish(self.works("send_file", device="tv", source="build/data.bin", name="data/a.bin")))
        self.works("turn", device="pocket", action="done", result="seen at 192.0.2.10 on SERIAL123")
        written = [file.read_text() for file in (self.base / "repository/outputs").rglob("*") if file.suffix in (".jsonl", ".log", ".json")]
        for text in (*answers, *written):
            for secret in ("192.0.2.", "SERIAL123", "secret-token"):
                self.assertNotIn(secret, text)

    # A1: the real process, started from another folder
    def test_server_starts_as_a_process(self):
        request = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}
        result = subprocess.run([sys.executable, "-m", "nxdl_devices.server"], input=json.dumps(request) + "\n", capture_output=True, text=True,
                                timeout=60, cwd=self.base / "red", env={**os.environ, "PYTHONPATH": str(Path(server.__file__).parents[1])}, check=False)
        self.assertIn('"nxdl-devices"', result.stdout)


if __name__ == "__main__":
    unittest.main()
