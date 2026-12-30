#!/usr/bin/env python3
"""Test scripts/sphaira_ftp.py against an in-memory FTP client. No console needed.

Usage: python3 scripts/check_sphaira_ftp.py    Output: PASS on stdout, or an assertion error.
"""
import ftplib
import tempfile
from pathlib import Path

import sphaira_ftp as S

TARGET = "/switch/sims2/my game.nro"
OLD, NEW = b"\0" * 16 + b"NRO0old", b"\0" * 16 + b"NRO0new"


class FakeFtp:
    def __init__(self, files, corrupt=0):
        self.files, self.corrupt = dict(files), corrupt

    def retrbinary(self, command, sink, blocksize):
        if command[5:] not in self.files:
            raise ftplib.error_perm("550 not found")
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
    for bad in ("/switch/sims2/sims2.ini", "/switch/other/a.nro", "/switch/sims2/../a.nro", "/atmosphere/a.nro",
                "/switch/sims2/x/a.nro", "switch/sims2/a.nro", "/switch/sims2/.nro"):
        refuses(lambda: S.check_target(bad))
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        local = folder / "new.nro"
        local.write_bytes(NEW)
        ftp = FakeFtp({TARGET: OLD})
        assert S.put(ftp, local, TARGET, folder).startswith("OK")
        assert ftp.files[TARGET] == NEW and (folder / "my game.nro.previous").read_bytes() == OLD
        other = "/switch/sims2/sims2.ini"
        ftp = FakeFtp({other: b"x"})
        assert "previous: none" in S.put(ftp, local, TARGET, folder, True) and ftp.files[TARGET] == NEW
        for files, is_new in (({other: b"x"}, False), ({}, True), ({TARGET.replace("my game", "My Game"): OLD}, True)):
            ftp = FakeFtp(files)
            refuses(lambda: S.put(ftp, local, TARGET, folder, is_new))
            assert ftp.files == files, "nothing may be written without a backup"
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
