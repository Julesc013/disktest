#!/usr/bin/env python3
"""DiskTwin 0.1.0 — capture Linux drive metadata for offline fixtures.

    sudo python3 disktwin.py /dev/sdb
    sudo python3 disktwin.py                  # numbered lsblk list or manual path
    sudo python3 disktwin.py /dev/sg3 -o /var/tmp
    python3 disktwin.py --station             # separate host topology snapshot

Use an independent output filesystem. Archives contain hardware identifiers.
No user sectors are requested. Information queries can wake a drive or affect
controller counters. No self-tests, repairs, settings changes or health grading.
"""

import argparse
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.1.0"
SYS = Path("/sys")
DEV = Path("/dev")


def notice(*args):
    print(*args, file=sys.stderr, flush=True)


def read(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def children(path):
    try:
        return sorted(path.iterdir())
    except OSError:
        return []


def identify(path):
    """Use the device number, so persistent links and mapper names also work."""
    node = path.resolve(strict=True)
    st = node.stat()
    if stat.S_ISBLK(st.st_mode):
        kind = "block"
    elif stat.S_ISCHR(st.st_mode) and re.fullmatch(
            r"/dev/(sg\d+|bsg/\d+:\d+:\d+:\d+|nvme\d+)", str(node)):
        kind = "char"
    else:
        raise ValueError(f"{path} is not a block device, SCSI generic or NVMe controller")
    number = f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
    link = SYS / "dev" / kind / number
    base = link.resolve()
    disk = base.parent if (base / "partition").exists() else base
    return node, base, (number, st.st_ino, read(disk / "diskseq"))


def list_devices():
    # No filesystem columns. Use raw mode to escape spaces inside device names.
    for columns, options in [
        ("PATH,TYPE,SIZE,TRAN,MODEL,SERIAL", ["--properties-by", "udev,none"]),
        ("NAME,TYPE,SIZE", []),
    ]:
        try:
            result = subprocess.run(["lsblk", "-anrpo", columns, *options],
                                    capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            break
        rows = []
        for line in result.stdout.splitlines():
            fields = line.split(maxsplit=1)
            if not fields:
                continue
            name = re.sub(rb"\\x([0-9a-fA-F]{2})",
                          lambda m: bytes([int(m[1], 16)]), fields[0])
            path = Path(os.fsdecode(name))
            if not path.is_absolute():
                path = DEV / path
            rows.append((path, fields[1].decode(errors="replace") if len(fields) > 1 else ""))
        if rows:
            return rows
    notice("lsblk unavailable or empty. Showing sysfs names if available.")
    return [(DEV / entry.name.replace("!", "/"), "") for entry in children(SYS / "class/block")]


def select_device():
    rows = list_devices()
    shown = []
    for i, (path, detail) in enumerate(rows, 1):
        try:
            shown.append(identify(path))
        except (OSError, ValueError, RuntimeError):
            shown.append(None)
        notice(f"{i:3}. {path}  {detail}")
    while True:
        try:
            answer = input("Device number or path (q to quit): ").strip()
        except EOFError:
            return None
        if answer.lower() in ("q", "quit"):
            return None
        try:
            if answer.isdecimal():
                i = int(answer) - 1
                if not 0 <= i < len(rows):
                    raise ValueError("No such number. Enter a listed number or a device path.")
                path = rows[i][0]
                if identify(path) != shown[i]:
                    raise ValueError("Device changed since listing. Enter its current path.")
            elif answer:
                path = Path(answer) if "/" in answer else DEV / answer
                identify(path)
            else:
                continue
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            notice(exc)
