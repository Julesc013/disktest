"""Byte-exact terminal-cell verification; no image decoder or renderer needed."""
from pathlib import Path
import sys


def replay_viewport(root, raw, columns, rows, end, resize_events=()):
    sys.path.insert(0, str(Path(root) / "tests"))
    from generate_previews_06 import replay
    if not (type(columns) is int and type(rows) is int and 1 <= columns <= 400
            and 1 <= rows <= 200 and type(end) is int and 0 <= end <= len(raw)):
        raise ValueError("Invalid terminal-cell dimensions or byte range")
    previous = -1
    for event in resize_events:
        if not previous <= event["byte_offset"] <= len(raw):
            raise ValueError("Out-of-order terminal resize record")
        previous = event["byte_offset"]
    screen = replay(raw, columns, rows, resize_events, end=end)
    lines = ["".join(cell[0] for cell in row[:screen.columns]) for row in screen.lines[-screen.rows:]]
    return ("\n".join(lines + [""] * (rows - len(lines))) + "\n").encode("utf-8")
