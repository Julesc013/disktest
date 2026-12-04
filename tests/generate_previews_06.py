#!/usr/bin/env python3
"""Capture actual synthetic CLI sessions and render their terminal viewports.

Development helper only: Pillow and a monospace font render PNG artifacts.
The delivered disktest.py has no Pillow dependency. Every child is --simulate;
the existing PTY harness supplies the actual prompts, command output and colors.
No drive commands, identity values, conclusions or progress frames are drawn
independently of those captured bytes. Resize history reflow is not emulated.
"""
import argparse
import codecs
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import textwrap
import unicodedata

import generate_mock_buffers as gallery

ROOT = gallery.ROOT
SCRIPT = gallery.SCRIPT
DEST = ROOT / "previews_06"
ANSI = re.compile(r"\x1b\[([?0-9;]*)([A-Za-z])")
FONT_ROOT = Path("/usr/share/fonts/truetype/dejavu")
COLORS = ("#282c34", "#e06c75", "#98c379", "#e5c07b", "#61afef", "#c678dd", "#56b6c2", "#d8dee9")
BRIGHT = ("#5c6370", "#ff858f", "#b5e890", "#ffdf96", "#8ecbff", "#e5a3fa", "#8ae1e8", "#ffffff")
BACKGROUND = "#111820"
FOREGROUND = "#e5e9f0"


class TerminalCells:
    """Replay DiskTest's SGR, CR, EL, cursor-up and paste-mode controls.

    Fixed-width autowrap, tabs, combining and wide characters are represented.
    A resize changes subsequent output width; historical rows are not reflowed.
    Unsupported controls are rejected instead of silently making up a display.
    """
    def __init__(self, columns, rows):
        self.columns, self.rows = columns, rows
        self.lines = [[]]
        self.row = 0
        self.column = 0
        self.foreground, self.background = FOREGROUND, BACKGROUND
        self.bold = self.dim = False

    def resize(self, columns, rows):
        self.columns, self.rows = columns, rows
        self.column = min(self.column, columns)

    def newline(self):
        self.row += 1
        if self.row == len(self.lines):
            self.lines.append([])
        self.column = 0
        if len(self.lines) > 10000:
            raise RuntimeError("Unexpectedly large preview terminal history")

    def put(self, char):
        if unicodedata.combining(char):
            row = self.lines[self.row]
            index = min(self.column, len(row)) - 1
            while index >= 0 and not row[index][0]:
                index -= 1
            if index >= 0:
                prior = row[index]
                row[index] = (prior[0] + char,) + prior[1:]
            return
        width = 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        if self.column + width > self.columns:
            self.newline()
        row = self.lines[self.row]
        blank = (" ", FOREGROUND, BACKGROUND, False, False)
        while len(row) < self.column + width:
            row.append(blank)
        cell = (char, self.foreground, self.background, self.bold, self.dim)
        row[self.column] = cell
        if width == 2:
            row[self.column + 1] = ("",) + cell[1:]
        self.column += width

    def style(self, parameters):
        codes = [int(value or 0) for value in parameters.split(";")] if parameters else [0]
        for code in codes:
            if code == 0:
                self.foreground, self.background = FOREGROUND, BACKGROUND
                self.bold = self.dim = False
            elif code == 1:
                self.bold = True
            elif code == 2:
                self.dim = True
            elif code == 22:
                self.bold = self.dim = False
            elif 30 <= code <= 37:
                self.foreground = COLORS[code - 30]
            elif 90 <= code <= 97:
                self.foreground = BRIGHT[code - 90]
            elif 40 <= code <= 47:
                self.background = COLORS[code - 40]
            elif code == 39:
                self.foreground = FOREGROUND
            elif code == 49:
                self.background = BACKGROUND
            else:
                raise RuntimeError("Unsupported SGR in captured preview: " + str(code))

    def feed(self, text):
        index = 0
        while index < len(text):
            char = text[index]
            if char == "\x1b":
                match = ANSI.match(text, index)
                if not match:
                    raise RuntimeError("Unrecognized terminal control in preview")
                parameters, command = match.groups()
                if command == "m":
                    self.style(parameters)
                elif command == "K" and parameters in ("", "0"):
                    del self.lines[self.row][self.column:]
                elif command == "K" and parameters == "2":
                    self.lines[self.row] = []
                elif command == "A" and (not parameters or parameters.isdecimal()):
                    # CUU is bounded by the visible screen, never scrollback.
                    self.row = max(max(0, len(self.lines) - self.rows),
                                   self.row - max(1, int(parameters or 1)))
                elif command in ("h", "l") and parameters == "?2004":
                    # Bracketed-paste negotiation changes input, not cells.
                    pass
                else:
                    raise RuntimeError("Unsupported terminal command: " + match.group())
                index = match.end()
                continue
            if char == "\r":
                self.column = 0
            elif char == "\n":
                self.newline()
            elif char == "\t":
                for _ in range(8 - self.column % 8):
                    self.put(" ")
            elif char.isprintable() or unicodedata.combining(char):
                self.put(char)
            else:
                raise RuntimeError("Unexpected native control byte in preview: " + repr(char))
            index += 1

    def text_lines(self):
        return ["".join(cell[0] for cell in row) for row in self.lines]


def replay(raw, columns, rows, events=(), end=None):
    end = len(raw) if end is None else end
    screen = TerminalCells(columns, rows)
    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    cursor = 0
    for event in events:
        offset = event["byte_offset"]
        if offset >= end:
            break
        screen.feed(decoder.decode(raw[cursor:offset], final=False))
        screen.resize(event["columns"], event["rows"])
        cursor = offset
    screen.feed(decoder.decode(raw[cursor:end], final=True))
    return screen


def png_view(screen, title, start=None):
    from PIL import Image, ImageColor, ImageDraw, ImageFont

    font = ImageFont.truetype(str(FONT_ROOT / "DejaVuSansMono.ttf"), 16)
    bold = ImageFont.truetype(str(FONT_ROOT / "DejaVuSansMono-Bold.ttf"), 16)
    cell_width = int(math.ceil(font.getlength("M")))
    cell_height, margin = 22, 16
    caption = "ACTUAL PTY CAPTURE / SYNTHETIC DEVICE"
    headings = textwrap.wrap(caption, max(20, screen.columns)) + textwrap.wrap(title, max(20, screen.columns))
    header_height = len(headings) * cell_height + margin
    width = screen.columns * cell_width + margin * 2
    height = screen.rows * cell_height + header_height + margin * 2
    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    for index, line in enumerate(headings):
        draw.text((margin, margin + index * cell_height), line, font=font,
                  fill="#8ae1e8" if index == 0 else "#a7b3c2")
    separator = header_height + margin - 5
    draw.line((margin, separator, width - margin, separator), fill="#354353")
    if start is None:
        start = max(0, len(screen.lines) - screen.rows)
    window = screen.lines[start:start + screen.rows]
    for row_index, row in enumerate(window):
        y = margin + header_height + row_index * cell_height
        for column, (char, foreground, background, heavy, dim) in enumerate(row[:screen.columns]):
            x = margin + column * cell_width
            if background != BACKGROUND:
                draw.rectangle((x, y, x + cell_width, y + cell_height), fill=background)
            if dim:
                fg, bg = ImageColor.getrgb(foreground), ImageColor.getrgb(background)
                foreground = tuple(round(a * .72 + b * .28) for a, b in zip(fg, bg))
            if char:
                draw.text((x, y), char, font=bold if heavy else font, fill=foreground)
    data = io.BytesIO()
    canvas.save(data, "PNG", optimize=True)
    return data.getvalue(), {"pixel_width": width, "pixel_height": height,
                            "first_physical_row": start + 1, "visible_rows": screen.rows,
                            "columns": screen.columns, "font": font.path}


def answer(prompt, prompts, buffer):
    if prompt.startswith("Does this model"):
        return "yes"
    if prompt.startswith(("Device (", "Brand/OEM")):
        return ""
    if prompt.startswith("Save a log file"):
        return "no"
    if prompt.startswith(("Are all these work-order checks complete", "Start this procedure")):
        return "yes"
    if prompt.startswith("After "):
        return ""
    raise RuntimeError("Unexpected preview prompt: " + prompt)


def verify(prompts, output):
    gallery.require_evidence("0.6 preview", output,
                             ("FINAL CONCLUSION", "PASS", "SYNTHETIC", "File logging off"))
    if not any(p.startswith("Start this procedure") for p in prompts):
        raise RuntimeError("Preview did not explicitly approve its synthetic procedure")


def capture_case(name, scenario, columns, rows, term="xterm-256color", resizes=()):
    events = []
    extra = ("--step",) if resizes else ()
    title = "%s | %s | %sx%s | TERM=%s" % (name, scenario, columns, rows, term)
    count = len(gallery.COMPANIONS)
    plain = gallery.capture_interactive(title, scenario, extra, 0, answer, verify,
                                        columns=columns, rows=rows, term=term, live=True, color=True,
                                        raw_name=name + ".ansi.txt", resizes=resizes, event_log=events)
    if len(gallery.COMPANIONS) != count + 1:
        raise RuntimeError("PTY capture did not retain exactly one raw stream")
    raw = gallery.COMPANIONS[-1][1]
    frames = []
    card_end = raw.find(b"Procedure for this drive")
    if card_end < 0:
        raise RuntimeError("Captured procedure heading is missing")
    frames.append(("identity", card_end, None, "Identity and default procedure review"))
    progress = list(re.finditer(rb"\r\x1b\[K[^\r\n]*", raw))
    if term != "dumb":
        if not progress:
            raise RuntimeError("No native live-progress control was captured")
        transfers = [match for match in progress if b"Transfer" in match.group()]
        frames.append(("progress", (transfers or progress)[-1].end(), None,
                       "Native simulated progress row; values are fixtures"))
    if events:
        frames.append(("narrow_fallback", events[-1]["byte_offset"], None,
                       "20-column append-only fallback before recovery to 120 columns"))
    screen = replay(raw, columns, rows, events)
    lines = screen.text_lines()
    final_start = next((i for i in range(len(lines) - 1, -1, -1)
                        if "Test result" in lines[i]), None)
    if final_start is None:
        raise RuntimeError("No final summary viewport found")
    frames.append(("result", len(raw), max(0, final_start - 1),
                   "Completed run: first result viewport; full conclusion in TXT"))
    artifacts = [(name + ".ansi.txt", raw, "raw-pty", {}),
                 (name + ".txt", plain.encode(), "complete-selected-display", {})]
    for suffix, end, start, caption in frames:
        screen = replay(raw, columns, rows, events, end)
        data, meta = png_view(screen, caption, start)
        meta.update(byte_prefix_end=end, caption=caption)
        artifacts.append((name + "_" + suffix + ".png", data, "rendered-pty-viewport", meta))
    return {"name": name, "scenario": scenario, "columns": columns, "rows": rows,
            "term": term, "process_exit_status": 0, "resize_events": events,
            "raw_pty_sha256": hashlib.sha256(raw).hexdigest()}, artifacts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="capture and render in memory; write no artifacts")
    parser.add_argument("--output-dir", type=Path, default=DEST)
    args = parser.parse_args(argv)
    source_hash = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    if source_hash != gallery.SOURCE_SHA256:
        raise RuntimeError("Program changed after loading the capture helper")
    os.environ["TZ"] = "Australia/Melbourne"
    cases = (("normal_80", "nvme-ssd", 80, 40, "xterm-256color", ()),
             ("normal_120", "sata-hdd", 120, 45, "xterm-256color", ()),
             ("resize_40_20_120", "sata-ssd", 40, 40, "xterm-256color",
              (("After baseline:", 20), ("After filesystem:", 120))),
             ("dumb_80", "sas-hdd", 80, 40, "dumb", ()))
    captures, artifacts = [], []
    for case in cases:
        record, generated = capture_case(*case)
        captures.append(record)
        for name, data, kind, metadata in generated:
            artifacts.append((name, data, dict(metadata, kind=kind, scenario=case[1], session=case[0])))
    index = ("# Disktest %s — actual terminal captures\n\n" % gallery.PROGRAM_VERSION
             + "These PNGs render cells from **actual captured CLI/PTY output**. Every drive and device response is synthetic. "
               "No storage command or real block-device I/O was executed. Native timings, rates and progress values are fixtures. "
               "The simulator emits its own completion progress; intermediate progress is not invented for these pictures.\n\n"
             + "Program SHA256: `%s`.\n\n" % source_hash
             + "The images use DejaVu Sans Mono and replay captured colors, carriage returns, erase-line controls and fixed-cell wrapping. "
               "They are terminal viewport reconstructions, not operating-system screenshots. Terminal-specific resize history reflow is not emulated. "
               "The full raw bytes and resize-event offsets are retained in the manifest; the TXT files contain each complete selected display.\n\n"
             + "| Session | Initial terminal | Complete display | Raw PTY bytes |\n|---|---|---|---|\n"
             + "".join("| %s | %s × %s, `%s` | [%s.txt](%s.txt) | [ANSI trace](%s.ansi.txt) |\n" %
                       (row["scenario"], row["columns"], row["rows"], row["term"], row["name"], row["name"], row["name"])
                       for row in captures)
             + "\nThe resize session starts at 40 columns, narrows to 20 for append-only fallback, then expands to 120 to recover live progress. "
               "All four sessions reach a complete synthetic result with exit status 0.\n\n"
             + "## PNG viewports\n\n| View | Dimensions in cells | Captured evidence |\n|---|---|---|\n"
             + "".join("| [%s](%s) | %s × %s | %s |\n" %
                       (name, name, meta["columns"], meta["visible_rows"], meta["caption"])
                       for name, _, meta in artifacts if name.endswith(".png"))
             + "\n## Reproduce\n\nRun `python3 tests/generate_previews_06.py` from the package directory. "
               "The development renderer needs Pillow and the DejaVu Sans Mono fonts; `disktest.py` itself needs neither. "
               "`--check` runs captures and rendering in memory without writing artifacts. "
               "Generation rejects a source change during capture.\n")
    artifacts.append(("INDEX.md", index.encode(), {"kind": "preview-index"}))
    if hashlib.sha256(SCRIPT.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError("Source changed during capture; no previews were written")
    manifest = {
        "program": "disktest.py", "version": gallery.PROGRAM_VERSION, "program_sha256": source_hash,
        "actual_pty_invocations": len(captures), "real_storage_commands": 0,
        "scope": "Actual CLI and PTY; synthetic disk backend, responses, native timings and rates. No physical qualification.",
        "rendering": "PNG cell replay of captured UTF-8/SGR/CR/EL, fixed-width wrap. Not an OS screenshot or a full VT emulator. Resize history reflow is not modeled; complete raw bytes and resize offsets are retained.",
        "captures": captures,
        "artifacts": [dict(metadata, file=name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                      for name, data, metadata in artifacts],
    }
    if not args.check:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, data, metadata in artifacts:
            (args.output_dir / name).write_bytes(data)
        (args.output_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"check_only": args.check, "source_sha256": source_hash,
                      "actual_pty_invocations": len(captures), "artifacts": len(artifacts),
                      "png_previews": sum(name.endswith(".png") for name, _, _ in artifacts),
                      "total_bytes": sum(len(data) for _, data, _ in artifacts)}, indent=2))


if __name__ == "__main__":
    main()
