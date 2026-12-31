"""A console agent on a local port, and `adb` and `curl` as small programs that work on a folder."""
import hashlib
import socketserver
import struct
import sys
import threading
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY / "spikes/phase0/host"))
import spike_link as link  # noqa: E402

FAKE_ADB = '''#!/usr/bin/env python3
import hashlib, os, pathlib, shlex, shutil, sys
base = pathlib.Path(os.environ["FAKE_PHONE"]); words = sys.argv[1:]
with open(base / "calls.txt", "a") as log: log.write(" ".join(words) + "\\n")
assert words[:4] == ["-P", "5038", "-s", "SERIAL123"], words
words = words[4:]; disk = lambda name: base / "disk" / name.lstrip("/")
if words[0] == "push":
    disk(words[2]).parent.mkdir(parents=True, exist_ok=True); shutil.copy(words[1], disk(words[2]))
    if (base / "damage").exists(): disk(words[2]).write_bytes(b"broken")
elif words[0] == "exec-out": sys.stdout.buffer.write(b"\\x89PNG fake")
elif words[0] == "install" and (base / "refuse").exists(): sys.exit("INSTALL_FAILED_UPDATE_INCOMPATIBLE on SERIAL123")
elif words[0] == "shell":
    line = shlex.split(words[1])
    if line[0] == "sha256sum": print(hashlib.sha256(disk(line[1]).read_bytes()).hexdigest(), line[1])
    if line[0] == "mv": disk(line[2]).replace(disk(line[3]))
    if line[0] == "logcat":
        rows = ["our app: line 1", "connected to 192.0.2.77 from SERIAL123"] + ["another app"] * 500
        if "-t" in line: rows = rows[-int(line[line.index("-t") + 1]):]
        print("\\n".join(row for row in rows if row != "another app"))
    if line[:3] == ["dumpsys", "activity", "exit-info"]: print("reason=3 (LOW_MEMORY) " + line[3])
    if line[:2] == ["dumpsys", "package"]: print("    userId=10123")
'''
FAKE_CURL = '''#!/usr/bin/env python3
import os, pathlib, shutil, sys, time, urllib.parse
base = pathlib.Path(os.environ["FAKE_CARD"]); words = sys.argv[1:]
path = base / urllib.parse.unquote(words[-1].split("/", 3)[3])
if "-T" in words:
    if (base / "slow").exists(): path.write_bytes(b"half"); time.sleep(60)
    if (base / "break").exists(): path.write_bytes(b"half"); sys.exit("curl: (55) broken at 192.0.2.10")
    shutil.copy(words[words.index("-T") + 1], path)
elif "-o" in words: shutil.copy(path, words[words.index("-o") + 1])
else: print("\\n".join("-rw-rw-rw- 1 u u 1 Jan 1 1970 " + item.name for item in path.iterdir()))
'''


class Agent(socketserver.ThreadingTCPServer):
    """Speaks the real wire format; files live in `card`."""
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, card: Path) -> None:
        super().__init__(("127.0.0.1", 0), Talk)
        self.card, self.inputs, self.errors = card, [], []
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Talk(socketserver.BaseRequestHandler):
    def read(self, size):
        data = b""
        while len(data) < size:
            part = self.request.recv(size - len(data))
            if not part:
                raise ConnectionError
            data += part
        return data

    def handle(self):
        self.upload = None
        try:
            while True:
                raw = self.read(link.HEADER_BYTES)
                _, _, _, kind, sequence, length = link.HEADER.unpack_from(raw)
                kind, answer = self.answer(kind, self.read(length) if length else b"")
                frame = link.Frame(kind, sequence, answer)
                self.request.sendall(frame.header() + answer)
        except (ConnectionError, OSError):
            pass

    def answer(self, kind, payload):
        server = self.server
        if kind == link.SCREENSHOT:
            return kind, b"\xff\xd8fake"
        if kind == link.INPUT:
            if server.errors:
                return link.ERROR, struct.pack("<I", server.errors.pop(0))
            server.inputs.append(payload)
        if kind == link.FILE_LIST:
            return kind, "".join(f"f 1 {item.name}\n" for item in (server.card / payload.decode().lstrip("/")).iterdir()).encode()
        if kind == link.FILE_OPEN:
            self.upload = (server.card / payload.decode().lstrip("/"), bytearray())
        if kind == link.FILE_BLOCK:
            self.upload[1].extend(payload[8:])
        if kind == link.FILE_COMMIT:
            target, data = self.upload
            if hashlib.sha256(data).digest() != payload[8:]:
                return link.FILE_ERROR, struct.pack("<I", 3)
            target.write_bytes(data)
        return kind, b""
