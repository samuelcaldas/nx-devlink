#!/usr/bin/env python3
"""Write the agent's npdm description (JSON for npdmtool).

Purpose: keep the list of allowed kernel calls short and readable instead of a 200-line JSON file.
Usage:   python3 spikes/phase0/build_npdm.py OUTPUT.json
Env:     none. Output: the JSON file given as argument.
"""
import json
import sys
from pathlib import Path

PROGRAM_ID = "0x00FF00004E58444C"  # "NXDL", the same as AGENT_PROGRAM_ID in common/spike.h
SYSCALLS = {
    **{f"svcBasic{number:02x}": number for number in range(0x01, 0x2A)},
    "svcWaitForAddress": 0x34,
    "svcSignalToAddress": 0x35,
    "svcCreateSession": 0x40,
    "svcAcceptSession": 0x41,
    "svcReplyAndReceive": 0x43,
    "svcCreateEvent": 0x45,
    "svcCreateSharedMemory": 0x50,
    "svcGetSystemInfo": 0x6F,
}


def capability(kind: str, value: object) -> dict:
    return {"type": kind, "value": value}


def description() -> dict:
    return {
        "name": "nxdl-spike",
        "title_id": PROGRAM_ID,
        "title_id_range_min": PROGRAM_ID,
        "title_id_range_max": PROGRAM_ID,
        "main_thread_stack_size": "0x00004000",
        "main_thread_priority": 44,
        "default_cpu_id": 3,
        "process_category": 0,
        "is_retail": True,
        "pool_partition": 2,
        "is_64_bit": True,
        "address_space_type": 1,
        "filesystem_access": {"permissions": "0xffffffffffffffff"},
        "service_access": ["*"],
        "service_host": ["nxdl"],
        "kernel_capabilities": [
            capability("kernel_flags", {"highest_thread_priority": 63, "lowest_thread_priority": 24,
                                        "lowest_cpu_id": 3, "highest_cpu_id": 3}),
            capability("syscalls", {name: hex(number) for name, number in SYSCALLS.items()}),
            capability("min_kernel_version", "0x0030"),
            capability("handle_table_size", 256),
        ],
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    Path(sys.argv[1]).write_text(json.dumps(description(), indent=2) + "\n", encoding="utf-8")
