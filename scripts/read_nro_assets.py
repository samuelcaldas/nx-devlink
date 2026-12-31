#!/usr/bin/env python3
"""Show the icon and the title data inside NRO files, to find why a home menu shortcut does not load.

Usage:  python3 scripts/read_nro_assets.py FILE.nro [FILE.nro ...]
A missing or cut off part is named in the block of its file; the other files are still shown. Test: scripts/check_read_nro_assets.py
Output: one block per file on stdout and in outputs/read_nro_assets/<YYYY-MM-DD_HHMMSS>.txt; the icons lie beside it as <n>-<name>.jpg.
"""
import struct
import sys
from datetime import datetime
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "outputs/read_nro_assets"
TITLES, TITLE_BYTES = 16, 0x300
NACP_BYTES, ASSET_HEADER_BYTES = 0x4000, 0x38
FRAMES = {0xC0: "baseline", 0xC1: "extended", 0xC2: "progressive"}


def jpeg_facts(data):
    """Frame kind, size, components with sampling, and the segments before the picture data."""
    if data[:2] != b"\xff\xd8":
        return "NOT A JPEG: " + data[:8].hex()
    facts, position = [], 2
    while position + 4 <= len(data) and data[position] == 0xFF and data[position + 1] != 0xDA:
        marker, length = data[position + 1], struct.unpack(">H", data[position + 2:position + 4])[0]
        body = data[position + 4:position + 2 + length]
        facts.append(f"{marker:02X}({length})")
        if marker in FRAMES and len(body) < 6 + 3 * (body[5] if len(body) > 5 else 1):
            return " ".join([*facts, "CUT OFF"])
        if marker in FRAMES:
            height, width, parts = struct.unpack(">HHB", body[1:6])
            sampling = [f"{body[7 + 3 * i] >> 4}x{body[7 + 3 * i] & 15}" for i in range(parts)]
            facts.append(f"<{FRAMES[marker]} {width}x{height} {parts} parts {sampling}>")
        position += 2 + max(length, 2)
    return " ".join(facts) + f" end={data[-2:].hex()}"


def cut_note(present, wanted):
    return f"CUT OFF, only {min(present, wanted)} bytes present; " if present < wanted else ""


def describe(path, icon_file):
    try:
        data = path.read_bytes()
    except OSError as error:
        return f"== {path}\ncannot be read: {error.strerror}"
    if len(data) < 0x20 or data[0x10:0x14] != b"NRO0":
        return f"== {path} ({len(data)} bytes)\nno NRO"
    size = struct.unpack_from("<I", data, 0x18)[0]
    lines = [f"== {path} ({len(data)} bytes, code part {size})"]
    if data[size:size + 4] != b"ASET":
        return "\n".join([*lines, "no asset part: no icon, no title"])
    if len(data) < size + ASSET_HEADER_BYTES:
        return "\n".join([*lines, "asset part CUT OFF"])
    icon_at, icon_size, nacp_at, nacp_size, romfs_at, romfs_size = struct.unpack_from("<6Q", data, size + 8)
    icon, nacp = data[size + icon_at:][:icon_size], data[size + nacp_at:][:nacp_size]
    icon_file.write_bytes(icon)
    lines += [f"icon {icon_size} bytes: {cut_note(len(icon), icon_size)}{jpeg_facts(icon)}", f"nacp {nacp_size} bytes, romfs {romfs_size} bytes: {cut_note(max(len(data) - size - romfs_at, 0), romfs_size)}should end at {size + romfs_at + romfs_size}"]
    if len(nacp) < NACP_BYTES:
        return "\n".join([*lines, f"title data MISSING OR CUT OFF: {len(nacp)} of {NACP_BYTES} bytes"])
    return "\n".join([*lines, *title_lines(nacp)])


def title_lines(nacp):
    lines = []
    for index in range(TITLES):
        entry = nacp[index * TITLE_BYTES:][:TITLE_BYTES]
        name, author = (part.split(b"\0")[0].decode("utf-8", "replace") for part in (entry[:0x200], entry[0x200:]))
        if index == 0 or name:
            lines.append(f"title {index}: {name!r} by {author!r}")
    fields = {"startup_user": nacp[0x3025], "languages": nacp[0x302C:0x3030].hex(), "presence_id": nacp[0x3038:0x3040].hex(),
              "version": nacp[0x3060:0x3070].split(b"\0")[0], "save_owner": nacp[0x3078:0x3080].hex()}
    return [*lines, " ".join(f"{key}={value}" for key, value in fields.items())]


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = OUTPUT / datetime.now().strftime("%Y-%m-%d_%H%M%S.txt")
    names = [Path(name) for name in sys.argv[1:]] or sys.exit(__doc__)
    text = "\n".join(describe(path, report.with_name(f"{index}-{path.stem}.jpg")) for index, path in enumerate(names))
    report.write_text(text + "\n", encoding="utf-8")
    print(text + f"\n{report}")


if __name__ == "__main__":
    main()
