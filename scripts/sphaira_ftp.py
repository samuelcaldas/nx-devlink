#!/usr/bin/env python3
"""Copy files to and from the console through the FTP server of sphaira.

Purpose: send a project's NRO and read its logs without touching the console. sphaira must be on the screen: its FTP
server stops as soon as a game opens. Take the console turn first (scripts/console_turn.sh).

Usage:
  scripts/sphaira_ftp.py --host ADDRESS ls  /switch/PROJECT
  scripts/sphaira_ftp.py --host ADDRESS get /switch/PROJECT/FILE
  scripts/sphaira_ftp.py --host ADDRESS put LOCAL.nro /switch/PROJECT/NAME.nro

put writes only .nro files inside the folders that NXDL_PROJECTS names below /switch. It first copies the current file to the PC, then sends,
reads the file back and compares SHA-256. If the check fails it sends the old file again. It never deletes or renames.
Without a backup it refuses, so the first copy of a new file goes another way (MTP).

Env: NXDL_PROJECTS (folder names, with commas: mygame,other; needed for put), NXDL_FTP_HOST (instead of --host), NXDL_FTP_PORT (default 5000), NXDL_FTP_USER and NXDL_FTP_PASSWORD (only when
sphaira has a login set; the default is anonymous).
Output: outputs/sphaira_ftp/<YYYY-MM-DD_HHMMSS>/ holds what was read, the previous NRO and result.txt.
"""
import argparse
import ftplib
import hashlib
import io
import os
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = tuple(name.strip() for name in os.environ.get("NXDL_PROJECTS", "").split(",") if name.strip())
DEFAULT_PORT = 5000
TIMEOUT_SECONDS = 30
BLOCK = 256 * 1024


class CopyError(Exception):
    """The file on the console is not the one that was asked for."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_target(remote):
    """Refuse every write that is not PROJECT/NAME.nro."""
    if not PROJECTS:
        raise CopyError("refused: set NXDL_PROJECTS to the folder names of your projects below /switch")
    parts = PurePosixPath(remote).parts
    allowed = len(parts) == 4 and parts[:2] == ("/", "switch") and parts[2] in PROJECTS
    if not allowed or not parts[3].endswith(".nro") or parts[3] == ".nro":
        raise CopyError("refused: put writes only /switch/{%s}/NAME.nro, not %s" % (",".join(PROJECTS), remote))


def read_remote(ftp, remote):
    buffer = io.BytesIO()
    ftp.retrbinary("RETR " + remote, buffer.write, blocksize=BLOCK)
    return buffer.getvalue()


def names_in(ftp, folder):
    lines = []
    ftp.retrlines("LIST " + folder, lines.append)
    return lines


def previous_file(ftp, remote):
    """The current file, always. FTP answers 550 for a missing file and for a denied read alike, so a failed read
    never proves that the file is absent, and nothing is written."""
    try:
        return read_remote(ftp, remote)
    except ftplib.Error as error:
        raise CopyError("refused: no backup, %s could not be read (%s)" % (remote, error)) from error


def send_checked(ftp, remote, data):
    ftp.storbinary("STOR " + remote, io.BytesIO(data), blocksize=BLOCK)
    return digest(read_remote(ftp, remote)) == digest(data)


def put(ftp, local, remote, folder):
    check_target(remote)
    data = Path(local).read_bytes()
    if data[16:20] != b"NRO0":
        raise CopyError("refused: %s is not an NRO" % local)
    old = previous_file(ftp, remote)
    (folder / (PurePosixPath(remote).name + ".previous")).write_bytes(old)
    if send_checked(ftp, remote, data):
        return "OK %s sha256 %s (previous: %s)" % (remote, digest(data), digest(old))
    restored = send_checked(ftp, remote, old)
    raise CopyError("the copy of %s does not match; previous file restored: %s" % (remote, restored))


def get(ftp, remote, folder):
    data = read_remote(ftp, remote)
    target = folder / PurePosixPath(remote).name
    target.write_bytes(data)
    return "OK %s -> %s (%d bytes, sha256 %s)" % (remote, target, len(data), digest(data))


def connect(host, port):
    ftp = ftplib.FTP()
    ftp.connect(host, port, timeout=TIMEOUT_SECONDS)
    ftp.login(os.environ.get("NXDL_FTP_USER", ""), os.environ.get("NXDL_FTP_PASSWORD", ""))
    ftp.voidcmd("TYPE I")
    return ftp


def run(ftp, arguments, folder):
    if arguments.command == "ls":
        return "\n".join(names_in(ftp, arguments.remote))
    if arguments.command == "get":
        return get(ftp, arguments.remote, folder)
    return put(ftp, arguments.local, arguments.remote, folder)


def parse(argv):
    parser = argparse.ArgumentParser(description="Copy files through the FTP server of sphaira")
    parser.add_argument("--host", default=os.environ.get("NXDL_FTP_HOST"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("NXDL_FTP_PORT", DEFAULT_PORT)))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ls").add_argument("remote")
    commands.add_parser("get").add_argument("remote")
    sending = commands.add_parser("put")
    sending.add_argument("local")
    sending.add_argument("remote")
    arguments = parser.parse_args(argv)
    if not arguments.host:
        parser.error("give --host or NXDL_FTP_HOST (the address is in the network settings of the console)")
    return arguments


def new_folder(parent):
    """Creates a folder of its own for this run, also when several runs start in the same second."""
    parent.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    for number in range(1, 1000):
        folder = parent / (name if number == 1 else "%s-%d" % (name, number))
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            continue
    raise SystemExit("cannot create an output folder in %s" % parent)


def main(argv=None):
    arguments = parse(argv)
    if arguments.command == "put":
        check_target(arguments.remote)
    folder = new_folder(ROOT / "outputs/sphaira_ftp")
    try:
        ftp = connect(arguments.host, arguments.port)
        try:
            result = run(ftp, arguments, folder)
        finally:
            ftp.close()
    except ConnectionRefusedError:
        result = "FAILED: connection refused; is sphaira on the screen, with FTP on?"
    except (CopyError, OSError, *ftplib.all_errors) as error:
        result = "FAILED: %s" % error
    (folder / "result.txt").write_text(result + "\n", encoding="utf-8")
    print(result)
    print("output: %s" % folder)
    return 1 if result.startswith("FAILED") else 0


if __name__ == "__main__":
    sys.exit(main())
