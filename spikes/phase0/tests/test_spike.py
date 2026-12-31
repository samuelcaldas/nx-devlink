"""PC-side tests of the spike: shared C/Python vector, stream errors and the command line steps.

Usage: python3 -m unittest discover -s spikes/phase0/tests   (needs gcc; no console)
"""
import argparse
import hashlib
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE / "host"))

import spike  # noqa: E402
import spike_link as link  # noqa: E402


class CommonCode(unittest.TestCase):
    def test_native_tests_and_shared_vector(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "common_test"
            subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                            f"-I{SPIKE / 'common'}", str(SPIKE / "tests/common_test.c"),
                            str(SPIKE / "common/frame.c"), str(SPIKE / "common/ring.c"), "-o", str(program)], check=True)
            subprocess.run([str(program)], check=True, capture_output=True)
            vector = subprocess.run([str(program), "vector"], check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(link.Frame(0x1234, 0xA1B2C3D4, b"hello", channel=3).header().hex(), vector)


class AgentSession(unittest.TestCase):
    def test_stalled_client_does_not_block_the_other_transport(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "session_test"
            subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-pthread",
                            f"-I{SPIKE / 'tests/stub'}", f"-I{SPIKE / 'common'}", f"-I{SPIKE / 'agent'}",
                            "-include", "stdarg.h", str(SPIKE / "tests/session_test.c"),
                            str(SPIKE / "agent/session.c"), str(SPIKE / "common/frame.c"), "-o", str(program)], check=True)
            self.assertEqual(subprocess.run([str(program)], capture_output=True).returncode, 0)


class FileTransfer(unittest.TestCase):
    def test_policy_and_transfer(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "files_test"
            (Path(folder) / "card/switch/mygame").mkdir(parents=True)
            subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                            "-DSTUB_SHA256", f'-DFILE_ROOT="{folder}/card"', f"-I{SPIKE / 'tests/stub'}",
                            f"-I{SPIKE / 'common'}", f"-I{SPIKE / 'agent'}", str(SPIKE / "tests/files_test.c"),
                            str(SPIKE / "agent/files.c"), str(SPIKE / "common/file_policy.c"), "-lcrypto",
                            "-o", str(program)], check=True)
            done = subprocess.run([str(program)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class FakeCard:
    """Keeps one uploaded file and serves it back in small blocks."""

    def __init__(self):
        self.content, self.path, self.commit = bytearray(), None, None

    def answer(self, frame):
        reply = struct.pack("<I", 0)
        if frame.type == link.FILE_OPEN:
            self.path = frame.payload.decode()
        if frame.type == link.FILE_BLOCK:
            assert struct.unpack_from("<Q", frame.payload)[0] == len(self.content)
            self.content += frame.payload[8:]
        if frame.type == link.FILE_COMMIT:
            self.commit = frame.payload
        if frame.type == link.FILE_READ:
            offset = struct.unpack_from("<Q", frame.payload)[0]
            reply = bytes(self.content[offset:offset + 50000])
        return packed(link.Frame(frame.type, frame.sequence, reply))


class FakeAgent(threading.Thread):
    """Answers one connection with `answer(frame) -> bytes`."""

    def __init__(self, answer):
        super().__init__(daemon=True)
        self._answer = answer
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        self.start()

    def run(self):
        connection, _ = self._listener.accept()
        stream = link.TcpStream.__new__(link.TcpStream)
        stream._socket = connection
        try:
            while True:
                connection.sendall(self._answer(link.read_frame(stream)))
        except (link.LinkError, OSError):
            pass
        finally:
            connection.close()
            self._listener.close()


def packed(frame: link.Frame) -> bytes:
    return frame.header() + frame.payload


class ClientBehaviour(unittest.TestCase):
    def client(self, answer) -> link.Client:
        client = link.Client(link.TcpStream("127.0.0.1", FakeAgent(answer).port, timeout=5))
        self.addCleanup(client.close)
        return client

    def test_echo(self):
        client = self.client(lambda frame: packed(frame))
        self.assertEqual(spike.echo(client, 1)["megabytes_each_way"], 1)
        self.assertEqual(client.call(link.ECHO), b"")

    def test_push_and_pull(self):
        card = FakeCard()
        client = self.client(card.answer)
        data = bytes(range(256)) * 600
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "game.nro"
            source.write_bytes(data)
            report = spike.push(client, source, "/switch/mygame/game.nro")
        self.assertEqual((bytes(card.content), card.path), (data, "/switch/mygame/game.nro"))
        self.assertEqual(card.commit, struct.pack("<Q", len(data)) + hashlib.sha256(data).digest())
        self.assertEqual(report["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(spike.pull(client, "/switch/mygame/a.log"), data)

    def test_refused_file_is_explained(self):
        client = self.client(lambda f: packed(link.Frame(link.FILE_ERROR, f.sequence, struct.pack("<I", 1))))
        with self.assertRaisesRegex(link.FileError, "not allowed"):
            client.call(link.FILE_OPEN, b"/x")

    def test_console_result_becomes_command_error(self):
        client = self.client(lambda f: packed(link.Frame(link.ERROR, f.sequence, struct.pack("<I", 0x20F))))
        with self.assertRaises(link.CommandError) as caught:
            client.call(link.TERMINATE)
        self.assertEqual(caught.exception.result, 0x20F)

    def test_corrupt_payload_is_rejected(self):
        client = self.client(lambda f: link.Frame(f.type, f.sequence, b"good").header() + b"evil")
        with self.assertRaises(link.LinkError):
            client.call(link.STATUS)

    def test_wrong_sequence_is_rejected(self):
        client = self.client(lambda f: packed(link.Frame(f.type, f.sequence + 1, b"")))
        with self.assertRaises(link.LinkError):
            client.call(link.STATUS)

    def test_closed_connection(self):
        client = self.client(lambda f: b"NXDL")
        client.close()
        with self.assertRaises(OSError):
            client.call(link.STATUS)


class StaleController(unittest.TestCase):
    class Client:
        def __init__(self, *results):
            self.results, self.calls = list(results), []

        def call(self, message, payload=b""):
            self.calls.append(message)
            result = self.results.pop(0) if message == link.INPUT else 0
            if result:
                raise link.CommandError(result)

    def test_attaches_again_once(self):
        client = self.Client(0x1C24CA, 0)
        spike.press(client, b"step", pause=0)
        self.assertEqual(client.calls, [link.INPUT, link.INPUT_OFF, link.INPUT])
        with self.assertRaises(link.CommandError):
            spike.press(self.Client(0x1C24CA, 0x1C24CA), b"step", pause=0)

    def test_refused_step_is_not_repeated(self):
        client = self.Client(0x1759)
        with self.assertRaises(link.CommandError):
            spike.press(client, b"step", pause=0)
        self.assertEqual(client.calls, [link.INPUT])


class InputSteps(unittest.TestCase):
    def test_steps(self):
        self.assertEqual(struct.unpack("<QII", spike.parse_step("home")), (1 << 18, 100, 500))
        self.assertEqual(struct.unpack("<QII", spike.parse_step("L+R:50:2000")), (0xC0, 50, 2000))

    def test_times_the_agent_refuses(self):
        self.assertEqual(struct.unpack("<QII", spike.parse_step("A:10000:10000")), (1, 10000, 10000))
        for step in ("A:10001", "A:100:25000", "A:-1"):
            with self.assertRaisesRegex(argparse.ArgumentTypeError, "10000 ms"):
                spike.parse_step(step)

    def test_sticks(self):
        self.assertEqual(struct.unpack("<QII4i", spike.parse_step("ls(0.5,-1):400:200")), (0, 400, 200, 16384, -32767, 0, 0))
        self.assertEqual(struct.unpack("<QII4i", spike.parse_step("A+RS(0,.25)+LS(1,0)")), (1, 100, 500, 32767, 0, 0, 8192))
        for step in ("LS(1.1,0)", "LS(0,0)+LS(1,0)", "LS(1)", "LS(a,b)", "LS", "A:x"):
            with self.assertRaises(argparse.ArgumentTypeError):
                spike.parse_step(step)

    def test_agent_reads_what_the_pc_sends(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "input_test"
            subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                            f"-I{SPIKE / 'common'}", str(SPIKE / "tests/input_test.c"),
                            str(SPIKE / "common/input_step.c"), "-o", str(program)], check=True)

            def decode(payload):
                return subprocess.run([str(program), payload.hex()], check=True, capture_output=True, text=True).stdout.strip()

            self.assertEqual(decode(spike.parse_step("L+R:50:2000")), "c0 50 2000 0 0 0 0")
            self.assertEqual(decode(spike.parse_step("A+LS(-1,0.5):50:0")), "1 50 0 -32767 16384 0 0")
            for bad in (b"", bytes(15), bytes(31), bytes(33), struct.pack("<QII", 1, 10001, 0),
                        struct.pack("<QII4i", 1, 1, 1, 0x8000, 0, 0, 0), struct.pack("<QII4i", 1, 1, 1, 0, 0, 0, -0x8000)):
                self.assertEqual(decode(bad), "refused", bad)

    def test_unknown_button(self):
        with self.assertRaises(argparse.ArgumentTypeError):
            spike.parse_step("TURBO")


if __name__ == "__main__":
    unittest.main()
