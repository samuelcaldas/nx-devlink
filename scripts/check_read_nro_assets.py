#!/usr/bin/env python3
"""Test scripts/read_nro_assets.py with whole, incomplete and damaged files. Usage: python3 scripts/check_read_nro_assets.py    Output: PASS."""
import struct
import tempfile
from pathlib import Path

import read_nro_assets as R
import replace_nro_icon as I

ICON = b"\xff\xd8\xff\xc0\x00\x11\x08\x01\x00\x01\x00\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01\xff\xd9"


def nro(icon=ICON, nacp=None):
    nacp = b"My Game".ljust(R.NACP_BYTES, b"\0") if nacp is None else nacp
    code = b"\0" * 16 + b"NRO0" + b"\0" * 4 + struct.pack("<I", 0x20) + b"\0" * 4
    places = struct.pack("<6Q", R.ASSET_HEADER_BYTES, len(icon), R.ASSET_HEADER_BYTES + len(icon), len(nacp), R.ASSET_HEADER_BYTES + len(icon) + len(nacp), 0)
    return code + b"ASET" + b"\0" * 4 + places + icon + nacp


def main():
    with tempfile.TemporaryDirectory() as folder:
        def shown(data):
            path = Path(folder) / "a.nro"
            path.write_bytes(data)
            return R.describe(path, Path(folder) / "a.jpg")
        whole = nro()
        assert "baseline 256x256 3 parts ['2x2', '1x1', '1x1']" in shown(whole) and "title 0: 'My Game'" in shown(whole)
        assert "title data MISSING" in shown(nro(nacp=b"")) and "title data MISSING" in shown(nro(nacp=b"x" * 0x3025))
        assert "NOT A JPEG" in shown(nro(icon=b"")) and "no NRO" in shown(b"") and "no asset part" in shown(whole[:0x20])
        assert "cannot be read" in R.describe(Path(folder) / "none.nro", Path(folder) / "a.jpg")
        assert "CUT OFF" not in shown(whole)
        cut = shown(whole[:-R.NACP_BYTES - 2])
        assert f"icon {len(ICON)} bytes: CUT OFF, only {len(ICON) - 2} bytes present" in cut and "title data MISSING" in cut
        for end in range(len(whole) - R.NACP_BYTES + 1):
            shown(whole[:end])
        for end in range(len(ICON)):
            shown(nro(icon=ICON[:end]))
    old = nro(icon=b"\xff\xd8 longer than the new icon, and of the wrong kind \xff\xd9")
    assert I.replaced(old, ICON) == nro() and I.replaced(nro(), ICON) == nro()
    for data, icon in ((old, b"no jpeg"), (b"", ICON), (nro()[:-1], ICON), (nro()[:0x20], ICON)):
        try:
            I.replaced(data, icon)
        except ValueError:
            continue
        raise AssertionError("a bad file was accepted")
    print("PASS")


if __name__ == "__main__":
    main()
