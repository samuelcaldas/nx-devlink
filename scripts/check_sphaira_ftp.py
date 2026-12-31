#!/usr/bin/env python3
"""Test scripts/sphaira_ftp.py against an in-memory FTP client. No console needed.

Usage: python3 scripts/check_sphaira_ftp.py    Output: PASS on stdout, or an assertion error.
"""
import ftplib
import tempfile
from pathlib import Path

import sphaira_ftp as S

TARGET = "/switch/mygame/my game.nro"
OLD, NEW = b"\0" * 16 + b"NRO0old", b"\0" * 16 + b"NRO0new"


class FakeFtp:
    def __init__(self, files, corrupt=0, read_error=None):
        self.files, self.corrupt, self.read_error = dict(files), corrupt, read_error

    def retrbinary(self, command, sink, blocksize):
        if self.read_error or command[5:] not in self.files:
            reply = self.read_error or "550 not found"
            raise (ftplib.error_temp if reply[0] == "4" else ftplib.error_perm)(reply)
        sink(self.files[command[5:]])

    def retrlines(self, command, sink):
        for path in self.files:
            folder, name = path.rsplit("/", 1)
            if folder == command[5:]:
                sink("-rw-r--r-- 1 user group 7 Dec 30 13:00 " + name)

    def storbinary(self, command, source, blocksize):
        self.corrupt, broken = max(0, self.corrupt - 1), self.corrupt > 0
        self.files[command[5:]] = source.read()[: 5 if broken else None]


def refuses(action):
    try:
        action()
    except S.CopyError as error:
        return str(error)
    raise AssertionError("not refused")


def main():
    S.PROJECTS = ()
    assert "NXDL_PROJECTS" in refuses(lambda: S.check_target(TARGET))
    S.PROJECTS = ("mygame",)
    for bad in ("/switch/mygame/mygame.ini", "/switch/other/a.nro", "/switch/mygame/../a.nro", "/atmosphere/a.nro",
                "/switch/mygame/x/a.nro", "switch/mygame/a.nro", "/switch/mygame/.nro"):
        refuses(lambda: S.check_target(bad))
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        runs = {S.new_folder(folder / "runs") for _ in range(5)}
        assert len(runs) == 5 and all(run.is_dir() for run in runs), "runs in the same second share a folder"
        local = folder / "new.nro"
        local.write_bytes(NEW)
        ftp = FakeFtp({TARGET: OLD})
        assert S.put(ftp, local, TARGET, folder).startswith("OK")
        assert ftp.files[TARGET] == NEW and (folder / "my game.nro.previous").read_bytes() == OLD
        for reply in ("550 not found", "550 Permission denied", "450 busy", "530 log in first"):
            ftp = FakeFtp({TARGET: OLD}, read_error=reply)
            refuses(lambda: S.put(ftp, local, TARGET, folder))
            assert ftp.files == {TARGET: OLD}, "nothing may be written without a backup"
        ftp = FakeFtp({})
        refuses(lambda: S.put(ftp, local, TARGET, folder))
        assert ftp.files == {}
        ftp = FakeFtp({TARGET: OLD}, corrupt=1)
        assert "restored: True" in refuses(lambda: S.put(ftp, local, TARGET, folder)) and ftp.files[TARGET] == OLD
        local.write_bytes(b"not a game")
        ftp = FakeFtp({TARGET: OLD})
        refuses(lambda: S.put(ftp, local, TARGET, folder))
        assert ftp.files[TARGET] == OLD
        assert "7 bytes" not in S.get(ftp, TARGET, folder) and (folder / "my game.nro").read_bytes() == OLD
    print("PASS")


if __name__ == "__main__":
    main()
