"""Inline display experiment on tests/engine/fixtures/menu.json only.

No device reader, approval, command or input handler. Use Python to import
frame and patch, or run this file to print one unstyled synthetic snapshot.
"""
from dataclasses import dataclass
import json
import re
from pathlib import Path
from typing import Optional


LINKS = ("sas-hba", "scsi-hba", "ata-local", "pcie", "fc", "iscsi", "mmc", "usb")
LABELS = ("SAS HBA", "SCSI HBA", "ATA", "NVMe", "FC", "iSCSI", "MMC", "USB")
USE = {"root": "/", "home": "/home", "boot": "/boot", "boot-alias": "boot alias",
       "efi": "EFI", "active-swap": "swap"}


@dataclass(frozen=True)
class Row:
    key: str
    link: str
    media: str
    bay: Optional[int]
    use: str
    hidden: bool
    number: Optional[int]


def arrange(observations):
    """Sort the fictional controllers by group, controller, known bay and key."""
    def order(item):
        key, link, _, bay, use = item
        group, _, card = link.partition("-hba-")
        kind = group + "-hba" if card else link
        rank = LINKS.index(kind) if kind in LINKS else len(LINKS)
        inspect = use not in ("unused", "mounted-data", "former-os")
        return inspect, rank, int(card or 0), bay is None, bay, key

    result = []
    for item in sorted(observations, key=order):
        key, link, media, bay, use = item
        inspect, rank, card, *_ = order(item)
        extra = rank == len(LINKS)
        title = link.title() if extra else LABELS[rank]
        if card:
            title += f" {card}"
        result.append(Row(key, title, media or "-", bay, use, extra or inspect,
                          None if inspect else len(result) + 1))
    return result


def visible(rows, reveal):
    return [r for r in rows if reveal or not r.hidden]


def frame(rows, reveal, focus, cols, lines, colour=True):
    """ASCII fixture at fixed geometry. -1 denotes Refresh. Reserve the last cell."""
    if cols < 45 or lines < 8:
        raise ValueError("Use the plain Device prompt")
    shown = visible(rows, reveal)
    count = len(shown)
    if not -1 <= focus < count:
        raise ValueError("Stale selection")
    capacity = lines - 5
    start = min(max(0, count - capacity), max(0, focus - capacity + 1))
    if reveal and (focus == -1 or shown[focus].hidden):
        start = max(0, count - capacity)
        if focus != -1:
            start = min(start, focus)
    stop = min(start + capacity, count)
    wide = cols >= 80
    mid = cols >= 57

    def tint(text, style):
        return f"\x1b[{style}m{text}\x1b[0m" if colour and style else text

    def cells(mark, number, key, path, media, bay, state):
        left = f"{mark} {number:>2}  {key:<13}"
        if mid:
            left += f"{path:<11} "
        if wide:
            left += f"{media:<8} {bay:>3}    "
        return left + state

    bounds = f"{start+1}-{stop} of {count}" if count else "0"
    result = [tint(f"Select drive   {bounds}   " + ("All" if reveal else "Default"), "1;36"),
              tint(cells(" ", "#", "Device", "Path", "Reports", "Bay", "Use"), "1")]
    if not count:
        result.append("  No drives in this view")
    for i in range(start, stop):
        r = shown[i]
        label, style = "Unmounted", ""
        if not r.number:
            label, style = "Inspect  " + USE.get(r.use, "unknown"), "2"
        elif r.use == "mounted-data":
            label, style = "Mounted /media/qa" if mid else "Mounted", "33"
        line = cells(">" if i == focus else " ", r.number or "-", r.key,
                     r.link, r.media, r.bay or "-", label)
        result.append(tint(line, "1;36" if i == focus else style))
    more = len(rows) - count
    toggle = "H Hide extras" if reveal else f"H Show all (+{more})"
    keys = "   Up/Down   Enter Choose" if cols >= 65 else ""
    result.append(f"{toggle}   R Refresh   Q Quit{keys}")
    choice = "Refresh" if focus == -1 else shown[focus].number or shown[focus].key
    result.append(tint(f"Number or name  [{choice}] >", "1"))
    return result


def progress(status, count, size, cols=80, colour=True):
    """Compare a volatile estimate and an already settled count. No grading."""
    if not 0 <= count <= size or not size:
        raise ValueError("Invalid range")
    style = {"Live": "36", "Complete": "1;32", "Ended": "1;33",
             "Omitted": "1;33", "Read error": "1;31"}[status]
    if status == "Complete" and count != size:
        raise ValueError("Incomplete coverage")
    length = 20
    filled = length * count // size
    bar = "[" + "#" * filled + "-" * (length - filled) + "]"
    extent = f"{count:,} / {size:,} B"
    line = f"{status:<10} {bar}  {extent}"
    if len(line) >= cols:
        line = f"{status}  {extent}"
    if len(line) >= cols:
        raise ValueError("Use a wrapped receipt")
    return [f"\x1b[{style}m{line}\x1b[0m" if colour else line]


def patch(old, new):
    """Start on the last owned line and leave the cursor after the ASCII prompt."""
    if old == new:
        return ""
    pos = max(0, len(old) - 1)
    out = ["\r"]

    def move(to):
        nonlocal pos
        if pos != to:
            out.append(f"\x1b[{abs(pos-to)}" + ("A" if pos > to else "B"))
            pos = to

    for i in range(max(len(old), len(new))):
        if i < min(len(old), len(new)) and old[i] == new[i]:
            continue
        if i >= len(old) and i:
            move(i - 1)
            out.append("\r\n")
            pos = i
        else:
            move(i)
        out.append((new[i] if i < len(new) else "") + "\x1b[K\r")
    move(max(0, len(new) - 1))
    if new:
        width = len(re.sub(r"\x1b\[[0-9;]+m", "", new[-1]))
        if width:
            out.append(f"\x1b[{width}C")
    return "".join(out)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[2] / "tests/engine/fixtures/menu.json"
    rows = arrange(json.loads(path.read_text())["observed"])
    print("\n".join(frame(rows, True, -1, 80, 24, colour=False)))
