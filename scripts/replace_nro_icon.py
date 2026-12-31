#!/usr/bin/env python3
"""Write a copy of an NRO with another icon; the code, the title data and the romfs stay the same, byte for byte.

Usage:  python3 scripts/replace_nro_icon.py SOURCE.nro ICON.jpg TARGET.nro     (TARGET must not exist)
Input:  ICON.jpg = 256x256 baseline JPEG with 4:2:0 colour, see docs/home-menu-icon.md. Output: TARGET.nro; its SHA-256 on stdout.
Test:   scripts/check_read_nro_assets.py
"""
import hashlib
import struct
import sys
from pathlib import Path

from read_nro_assets import ASSET_HEADER_BYTES, jpeg_facts

GOOD_ICON = "<baseline 256x256 3 parts ['2x2', '1x1', '1x1']>"


def replaced(data, icon):
    if GOOD_ICON not in jpeg_facts(icon):
        raise ValueError("the icon is not a 256x256 baseline JPEG with 4:2:0 colour: " + jpeg_facts(icon))
    if data[0x10:0x14] != b"NRO0":
        raise ValueError("no NRO")
    size = struct.unpack_from("<I", data, 0x18)[0]
    if data[size:size + 4] != b"ASET" or len(data) < size + ASSET_HEADER_BYTES:
        raise ValueError("this NRO has no asset part")
    _, _, *places = struct.unpack_from("<6Q", data, size + 8)
    parts = [icon, *(data[size + at:][:length] for at, length in zip(places[::2], places[1::2]))]
    if [len(part) for part in parts[1:]] != places[1::2]:
        raise ValueError("the title data or the romfs is cut off")
    numbers, position = [], ASSET_HEADER_BYTES
    for part in parts:
        numbers += [position, len(part)]
        position += len(part)
    return data[:size + 8] + struct.pack("<6Q", *numbers) + b"".join(parts)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    source, icon, target = map(Path, sys.argv[1:])
    data = replaced(source.read_bytes(), icon.read_bytes())
    with target.open("xb") as file:
        file.write(data)
    print(hashlib.sha256(data).hexdigest(), target)


if __name__ == "__main__":
    main()
