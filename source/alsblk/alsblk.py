#!/usr/bin/env python3
"""Adaptive List Block Devices (Adaptive LSBLK) for Linux util-linux lsblk.

One renderer for snapshots and a small, scrollback-preserving live view.
"""
from __future__ import annotations

import json
import math
import os
import re
import shlex
import signal
import stat
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VERSION = "2.1.0"
# Share the recursion guard with 2.0 so mixed installations cannot loop.
GUARD = "lsblk-auto-v2"
VALID_FIELD = re.compile(r"^[A-Z][A-Z0-9:%_-]*$")
VALID_INT = re.compile(r"^-?[0-9]{1,9}$")
BIDI_CONTROLS = {0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x2070)}


class UsageError(ValueError):
    pass



DEFAULT_CONFIG_TEXT = """# Adaptive LSBLK 2.1: original 38-column presentation retained
# Settings: KEY VALUE
MARGIN 1
PADDING 1
FALLBACK_WIDTH 120
TREE unicode
HEADER 1
ELLIPSIS "…"
MOUNT_SEPARATOR " | "
ESCAPE_FORMAT_CONTROLS 0
MERGE 0
# SUDO 0 is accepted for migration compatibility only; SUDO 1 is an error.
SUDO 0

# Column format:
# FIELD PRIORITY MIN_WIDTH MAX_WIDTH TRUNCATION ALIGNMENT REQUIRED
#
# Position in this file controls left-to-right display order.
# Higher priority survives narrow terminals.
# Equal priority: narrower measured columns are preferred first.
# MIN_WIDTH is a lower bound; 0 means measure actual content.
# MAX_WIDTH requests truncation when TRUNCATION is not none; 0 is unlimited.
# Headers, preserved tree prefixes, or output encoding may exceed this request.
# TRUNCATION: middle, end, start, none.
# ALIGNMENT: left or right.
# REQUIRED: yes or no. NAME is always required. Unsupported required fields fail.
# Required columns remain visible even if their width overflows; a warning is emitted.
#
# Long identifiers are shortened for display only. Always use full IDs
# from native `lsblk -o WWN,SERIAL,UUID` when the complete identifier is needed.

NAME          1000 8 0  none   left  yes
SIZE           970 0 0  none   right no
TYPE           840 0 0  none   left  no
PTTYPE         560 0 0  none   left  no
FSTYPE         880 0 0  none   left  no
FSVER          640 0 0  none   left  no
MOUNTPOINTS    730 0 0  none   left  no
FSUSE%         540 0 0  none   right no
FSAVAIL        530 0 0  none   right no
FSSIZE         520 0 0  none   right no
FSUSED         510 0 0  none   right no
LABEL          620 0 0  none   left  no
PARTTYPENAME   550 0 0  none   left  no
UUID           190 0 0  none   left  no
WWN 630 0 22 middle left no
MODEL          900 0 0  none   left  no
SERIAL         890 0 0  none   left  no
TRAN           850 0 0  none   left  no
HCTL           710 0 0  none   left  no
MAJ:MIN        430 0 0  none   right no
ROTA           800 0 0  none   right no
RM             830 0 0  none   right no
RO             820 0 0  none   right no
PHY-SEC        590 0 0  none   right no
LOG-SEC        580 0 0  none   right no
MIN-IO         490 0 0  none   right no
OPT-IO         480 0 0  none   right no
ALIGNMENT      470 0 0  none   right no
DISC-GRAN      460 0 0  none   right no
DISC-MAX       450 0 0  none   right no
DISC-ZERO      440 0 0  none   right no
ZONED          420 0 0  none   left  no
STATE          410 0 0  none   left  no
HOTPLUG        500 0 0  none   right no
PARTLABEL      180 0 0  none   left  no
PARTTYPE       170 0 0  none   left  no
PARTUUID       160 0 0  none   left  no
PTUUID         150 0 0  none   left  no
"""

@dataclass
class Column:
    field: str
    priority: int
    minimum: int
    maximum: int
    truncation: str
    alignment: str
    required: bool
    position: int
    width: int = 0


@dataclass
class Settings:
    margin: int = 1
    padding: int = 1
    fallback_width: int = 120
    tree: str = "unicode"
    merge: bool = False
    header: bool = True
    ellipsis: str = "…"
    mount_separator: str = " | "
    escape_format_controls: bool = False


@dataclass
class Snapshot:
    data: dict[str, Any]
    columns: list[Column]
    warnings: list[str]
    queries: list[list[str]]
    capabilities: list[list[str]]


def err(message: str) -> None:
    print(f"alsblk: {safe_text(message)}", file=sys.stderr)


def parse_config(text: str, source: str = "<embedded>") -> tuple[Settings, list[Column]]:
    """Parse once, with errors for malformed configuration instead of silent loss."""
    settings = Settings()
    columns: list[Column] = []
    seen: set[str] = set()
    setting_names = {"MARGIN", "PADDING", "FALLBACK_WIDTH", "TREE", "MERGE", "HEADER",
                     "ESCAPE_FORMAT_CONTROLS", "SUDO"}
    for lineno, raw in enumerate(text.splitlines(), 1):
        # Only the two text controls need quoted values; ordinary rows keep
        # the existing small whitespace-delimited parser.
        text_setting = re.match(r"^\s*(ELLIPSIS|MOUNT_SEPARATOR)\s+(.+)$", raw)
        if text_setting:
            key, tail = text_setting.groups()
            try:
                value, end = json.JSONDecoder().raw_decode(tail)
                rest = tail[end:].strip()
                if not isinstance(value, str) or (rest and not rest.startswith("#")):
                    raise ValueError("expected a JSON-quoted string")
                if len(value) > 64 or safe_text(value) != value:
                    raise ValueError("use at most 64 printable characters")
            except ValueError as exc:
                raise ValueError(f"{source}:{lineno}: {key}: {exc}") from exc
            setattr(settings, key.lower(), value)
            continue
        parts = raw.split("#", 1)[0].split()
        if not parts:
            continue
        key = parts[0].upper()

        def bad(message: str) -> None:
            raise ValueError(f"{source}:{lineno}: {message}")

        if key in setting_names:
            if len(parts) != 2:
                bad(f"{key} needs exactly one value")
            value = parts[1]
            if key in {"MARGIN", "PADDING", "FALLBACK_WIDTH"}:
                if not re.fullmatch(r"[0-9]{1,5}", value):
                    bad(f"{key} must be a non-negative integer")
                number = int(value)
                if number > 10000 or (key == "FALLBACK_WIDTH" and number < 1):
                    bad(f"{key} outside its allowed range")
                setattr(settings, key.lower(), number)
            elif key == "TREE":
                if value not in {"unicode", "ascii"}:
                    bad("TREE must be unicode or ascii")
                settings.tree = value
            elif key in {"MERGE", "HEADER", "ESCAPE_FORMAT_CONTROLS"}:
                if value not in {"0", "1"}:
                    bad(f"{key} must be 0 or 1")
                setattr(settings, key.lower(), value == "1")
            elif value != "0":
                bad("SUDO must be 0; automatic privilege escalation is not supported")
            continue
        if len(parts) != 7:
            bad("expected FIELD PRIORITY MIN MAX TRUNC ALIGN REQUIRED")
        field, priority_s, minimum_s, maximum_s, trunc, alignment, required_s = parts
        field = field.upper()
        if not VALID_FIELD.fullmatch(field):
            bad(f"invalid field name {field!r}")
        if field in seen:
            bad(f"duplicate column {field}")
        if (not VALID_INT.fullmatch(priority_s)
                or not re.fullmatch(r"[0-9]{1,5}", minimum_s)
                or not re.fullmatch(r"[0-9]{1,5}", maximum_s)):
            bad("priority/min/max must be integers")
        priority, minimum, maximum = int(priority_s), int(minimum_s), int(maximum_s)
        if abs(priority) > 1_000_000 or minimum > 10000 or maximum > 10000:
            bad("numeric setting outside allowed range")
        if maximum and minimum > maximum:
            bad("MIN_WIDTH exceeds MAX_WIDTH")
        if trunc not in {"middle", "end", "start", "none"}:
            bad("truncation must be middle/end/start/none")
        if alignment not in {"left", "right"}:
            bad("alignment must be left/right")
        if required_s not in {"yes", "no"}:
            bad("required must be yes/no")
        seen.add(field)
        columns.append(Column(field, priority, minimum, maximum, trunc,
                              alignment, required_s == "yes", len(columns)))
    if "NAME" not in seen:
        raise ValueError(f"{source}: configuration must include NAME to preserve the tree")
    next(c for c in columns if c.field == "NAME").required = True
    return settings, columns


def load_config(explicit: str | None = None) -> tuple[Settings, list[Column], str]:
    """Explicit paths must exist; only a missing implicit XDG file uses defaults."""
    raw = explicit if explicit is not None else os.environ.get(
        "ALSBLK_CONFIG", os.environ.get("LSBLK_AUTO_CONFIG"))
    is_explicit = raw is not None
    if is_explicit:
        if not raw:
            raise ValueError("an explicit configuration path must not be empty")
        path = Path(raw).expanduser()
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", "")
        root = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".config"
        path = root / "alsblk" / "alsblk.conf"
        if not path.exists():
            path = root / "lsblk-auto" / "lsblk-auto.conf"
    if not is_explicit and not path.exists():
        text, source = DEFAULT_CONFIG_TEXT, "<embedded defaults>"
    else:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"cannot read configuration {path}: {exc.strerror}") from exc
        source = str(path)
    settings, columns = parse_config(text, source)
    return settings, columns, source


def resolve_lsblk() -> str:
    """Select native binary without a normal-path subprocess or shell search."""
    if not sys.platform.startswith("linux"):
        raise RuntimeError("this program requires Linux and native util-linux lsblk; "
                           "no macOS, BSD or Windows inventory backend is implemented")
    own_stat = Path(__file__).stat()
    own_identity = (own_stat.st_dev, own_stat.st_ino)

    def valid(candidate: str) -> str:
        path = Path(candidate)
        if not path.is_absolute():
            raise ValueError("backend path must be absolute")
        st = path.stat()
        if not stat.S_ISREG(st.st_mode) or not os.access(path, os.X_OK):
            raise ValueError("backend must be an executable regular file")
        if (st.st_dev, st.st_ino) == own_identity:
            raise ValueError("backend resolves to this wrapper (including a symlink or hardlink)")
        return str(path.resolve())

    key = "ALSBLK_REAL" if "ALSBLK_REAL" in os.environ else "LSBLK_AUTO_REAL"
    if key in os.environ:
        raw = os.environ[key]
        if not raw:
            raise ValueError(f"{key} must be an absolute executable path, not empty")
        try:
            return valid(raw)
        except (OSError, ValueError) as exc:
            raise ValueError(f"invalid {key} {raw!r}: {exc}") from exc
    candidates = ["/usr/bin/lsblk", "/bin/lsblk", "/usr/sbin/lsblk", "/sbin/lsblk"]
    # Ignore empty/relative PATH entries, including '.', to avoid cwd surprises.
    candidates.extend(str(Path(folder) / "lsblk")
                      for folder in os.environ.get("PATH", "").split(os.pathsep)
                      if folder and Path(folder).is_absolute())
    for candidate in dict.fromkeys(candidates):
        try:
            return valid(candidate)
        except (OSError, ValueError):
            continue
    raise RuntimeError("native util-linux lsblk not found; set ALSBLK_REAL "
                       "to its absolute executable path")


def native_env(machine: bool) -> dict[str, str]:
    env = dict(os.environ)
    env["LSBLK_AUTO_ACTIVE"] = GUARD
    if machine:
        env["LC_ALL"] = "C"
    return env


def exec_native(real: str, argv: list[str]) -> None:
    # Python ignores these signals at startup. Restore native defaults before
    # exec, matching subprocess.Popen(restore_signals=True) for child programs.
    for name in ("SIGPIPE", "SIGXFZ", "SIGXFSZ"):
        native_signal = getattr(signal, name, None)
        if native_signal is not None:
            signal.signal(native_signal, signal.SIG_DFL)
    os.execve(real, [real, *argv], native_env(machine=False))


@dataclass
class Cancellation:
    signum: int = 0

    def request(self, signum: int, frame: Any) -> None:
        # Recording rather than raising also covers the Popen creation window.
        self.signum = signum

    def check(self) -> None:
        if self.signum:
            raise SystemExit(128 + self.signum)

    def sleep(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while True:
            self.check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.1))


def run_native(cmd: list[str], timeout: float = 30.0,
               cancellation: Cancellation | None = None) -> subprocess.CompletedProcess:
    """One query, with bounded cancellation and process-group cleanup."""
    if cancellation:
        cancellation.check()
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="replace",
                               env=native_env(machine=True), start_new_session=True)
    deadline = time.monotonic() + timeout
    try:
        while True:
            if cancellation:
                cancellation.check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(cmd, timeout)
            try:
                stdout, stderr = process.communicate(
                    timeout=min(remaining, 0.1) if cancellation else remaining)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(cmd, timeout)
    except BaseException:
        for stop_signal, grace in ((signal.SIGTERM, 0.25), (signal.SIGKILL, 0.75)):
            try:
                os.killpg(process.pid, stop_signal)
            except ProcessLookupError:
                pass
            try:
                process.communicate(timeout=grace)
                break
            except subprocess.TimeoutExpired:
                continue
        else:
            err("native process did not exit after SIGKILL; the kernel may be blocking its exit")
            for stream in (process.stdout, process.stderr):
                if stream:
                    stream.close()
        raise
    return subprocess.CompletedProcess(cmd, process.returncode, stdout, stderr)


def unknown_option(detail: str) -> bool:
    return bool(re.search(r"(?i)(unrecognized|unknown|invalid) option", detail))


def unsupported_column_error(detail: str, real: str) -> bool:
    lines = [line.strip() for line in detail.splitlines() if line.strip()]
    # A mixed failure containing a permission/device error must not be retried.
    prefix = "(?:lsblk|" + re.escape(Path(real).name) + ")"
    return bool(lines) and all(re.match("^" + prefix + r": unknown column:\s*", line)
                               for line in lines)


def supported_columns(real: str, commands: list[list[str]], runner: Any = None) -> set[str]:
    runner = runner or run_native
    cmd = [real, "--list-columns", "--json"]
    commands.append(cmd)
    proc = runner(cmd)
    if proc.returncode == 0:
        try:
            obj = json.loads(proc.stdout)
            entries = obj["lsblk-columns"]
            if not isinstance(entries, list):
                raise ValueError("lsblk-columns must be an array")
            if any(not isinstance(entry, dict) or not isinstance(entry.get("holder"), str)
                   for entry in entries):
                raise ValueError("each column entry must contain a string holder")
            names = {entry["holder"] for entry in entries}
            if "NAME" not in names or any(not VALID_FIELD.fullmatch(n) for n in names):
                raise ValueError("column list omitted NAME or contained invalid names")
            return names
        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(f"invalid native column-list JSON: {exc}") from exc
    if not unknown_option(proc.stderr):
        raise RuntimeError("cannot inspect native columns: " +
                           (proc.stderr.strip() or f"exit status {proc.returncode}"))
    # util-linux versions before --list-columns put names in the C-locale help.
    cmd = [real, "--help"]
    commands.append(cmd)
    proc = runner(cmd)
    if proc.returncode != 0:
        raise RuntimeError("native help failed while discovering columns: " + proc.stderr.strip())
    section = re.search(r"(?m)^Available (?:output columns|columns(?: \(for --output\))?):\s*$", proc.stdout)
    if not section:
        raise RuntimeError("native backend exposes neither --list-columns nor the "
                           "util-linux 'Available output columns:' help section")
    names: set[str] = set()
    for line in proc.stdout[section.end():].splitlines():
        if not line.strip():
            if names:
                break
            continue
        match = re.match(r"^\s+([A-Z][A-Z0-9:%_-]*)\s+\S", line)
        if match:
            names.add(match.group(1))
        elif names and not line.startswith(" "):
            break
    if "NAME" not in names:
        raise RuntimeError("cannot recognize NAME in the native help column list")
    return names


def validate_snapshot(stdout: str) -> dict[str, Any]:
    try:
        obj = json.loads(stdout)
    except (ValueError, RecursionError) as exc:
        raise RuntimeError(f"native lsblk returned invalid JSON: {exc}") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("blockdevices"), list):
        raise RuntimeError("native lsblk JSON must be an object with a blockdevices array")
    pending = [(node, f"blockdevices[{i}]") for i, node in enumerate(obj["blockdevices"])]
    while pending:
        node, location = pending.pop()
        if not isinstance(node, dict):
            raise RuntimeError(f"native lsblk JSON {location} must be an object")
        if not isinstance(node.get("name"), str) or not node["name"]:
            raise RuntimeError(f"native lsblk JSON {location}.name must be a nonempty string")
        children = node.get("children")
        if children is not None:
            if not isinstance(children, list):
                raise RuntimeError(f"native lsblk JSON {location}.children must be an array or null")
            pending.extend((child, f"{location}.children[{i}]") for i, child in enumerate(children))
        for key, value in node.items():
            if key == "children":
                continue
            values = value if isinstance(value, list) else [value]
            if any(isinstance(v, (dict, list)) for v in values):
                raise RuntimeError(f"native lsblk JSON {location}.{key} must be a scalar or scalar array")
    return obj


def read_snapshot(real: str, settings: Settings, columns: list[Column],
                  devices: list[str], cache: dict[str, Any] | None = None,
                  runner: Any = None) -> Snapshot:
    """Collect once normally; cache only within an explicit live session."""
    runner = runner or run_native
    queries: list[list[str]] = []
    capabilities: list[list[str]] = []
    fields = cache.get("fields") if cache is not None else None
    active = [c for c in columns if fields is None or c.field in fields]
    warnings: list[str] = []

    def query() -> subprocess.CompletedProcess:
        # NAME is mandatory and already enables JSON children, including 2.27.
        cmd = [real, "--json"]
        if settings.merge:
            cmd.append("--merge")
        cmd.extend(["--output", ",".join(c.field for c in active)])
        if devices:
            cmd.extend(["--", *devices])
        queries.append(cmd)
        return runner(cmd)

    proc = query()
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit status {proc.returncode}"
        if not unsupported_column_error(proc.stderr, real):
            if unknown_option(proc.stderr) and "json" in proc.stderr:
                raise RuntimeError("adaptive output requires lsblk JSON support (util-linux 2.27+); "
                                   "ordinary native arguments remain available: " + detail)
            raise RuntimeError("native lsblk query failed: " + detail)
        available = supported_columns(real, capabilities, runner)
        missing = [c for c in active if c.field not in available]
        if not missing:
            raise RuntimeError("native lsblk query failed: " + detail)
        required = [c.field for c in missing if c.required]
        if required:
            raise RuntimeError("native lsblk does not support required columns: " + ", ".join(required))
        warnings.append("unsupported optional columns omitted: " + ", ".join(c.field for c in missing))
        active = [c for c in active if c.field in available]
        if cache is not None:
            cache["fields"] = {c.field for c in active}
        proc = query()
        if proc.returncode != 0:
            raise RuntimeError("native lsblk query failed after optional-column fallback: " +
                               (proc.stderr.strip() or f"exit status {proc.returncode}"))
    if proc.stderr.strip():
        warnings.append("native lsblk: " + proc.stderr.strip())
    if cache is not None and cache.get("raw") == proc.stdout:
        data = cache["data"]
    else:
        data = validate_snapshot(proc.stdout)
        if cache is not None:
            cache.update(raw=proc.stdout, data=data)
    return Snapshot(data, active, warnings, queries, capabilities)


def display_width(text: str) -> int:
    """Approximate terminal cell width using Unicode combining/East Asian data."""
    if text.isascii() and text.isprintable():
        return len(text)
    width = 0
    for ch in text:
        category = unicodedata.category(ch)
        if unicodedata.combining(ch) or category in {"Mn", "Me", "Cf", "Cc"}:
            continue
        width += 2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1
    return width


def safe_text(value: Any, separator: str = " | ", escape_format_controls: bool = True) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, list):
        value = separator.join(safe_text(v, separator, escape_format_controls)
                               for v in value if v is not None and str(v) != "")
    elif isinstance(value, dict):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        value = str(value)
    if value.isascii() and value.isprintable():
        return value
    out: list[str] = []
    for ch in value:
        code = ord(ch)
        if ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif escape_format_controls and (code in BIDI_CONTROLS or code in {0x2028, 0x2029}):
            out.append(f"\\u{code:04x}")
        elif code < 32 or 0x7F <= code < 0xA0:
            out.append(f"\\x{code:02x}")
        else:
            out.append(ch)
    return "".join(out)


def truncate(text: str, limit: int, mode: str, ellipsis: str) -> str:
    if limit <= 0 or display_width(text) <= limit or mode == "none":
        return text
    ewidth = display_width(ellipsis)
    if ewidth >= limit:
        return take_cells(ellipsis, limit)
    room = max(0, limit - ewidth)
    if mode == "start":
        return ellipsis + take_cells(text, room, True)
    if mode == "end":
        return take_cells(text, room) + ellipsis
    left = (room + 1) // 2
    right = room - left
    return take_cells(text, left) + ellipsis + take_cells(text, right, True)


def text_units(text: str):
    """Keep common combining, flag, modifier and joined sequences intact at a cut."""
    def regional(ch):
        return 0x1F1E6 <= ord(ch) <= 0x1F1FF

    start = 0
    for i, ch in enumerate(text):
        if not i:
            continue
        if (unicodedata.category(ch).startswith("M") or ch == "\u200d" or text[i-1] == "\u200d"
                or 0x1F3FB <= ord(ch) <= 0x1F3FF or 0xE0020 <= ord(ch) <= 0xE007F
                or (i == start + 1 and regional(ch) and regional(text[start]))):
            continue
        yield text[start:i]
        start = i
    if text:
        yield text[start:]


def take_cells(text: str, cells: int, right: bool = False) -> str:
    if text.isascii() and text.isprintable():
        return text[-cells:] if right and cells else text[:cells]
    units = text_units(text)
    result = []
    for unit in reversed(list(units)) if right else units:
        cells -= display_width(unit)
        if cells < 0:
            break
        result.append(unit)
    return "".join(reversed(result) if right else result)


def printable(text: str) -> str:
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    if text.isascii() and encoding.lower() in {
            "utf-8", "utf8", "ascii", "us-ascii", "ansi_x3.4-1968",
            "latin-1", "iso8859-1", "iso-8859-1"}:
        return text
    return text.encode(encoding, "backslashreplace").decode(encoding)


def flatten_tree(nodes: list[dict[str, Any]], settings: Settings,
                 columns: list[Column]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    unicode_tree = settings.tree == "unicode"
    stack = [(node, "", True, i == len(nodes) - 1) for i, node in reversed(list(enumerate(nodes)))]
    while stack:
        node, ancestor_prefix, root, last = stack.pop()
        branch = "" if root else ancestor_prefix + (
            ("└─" if last else "├─") if unicode_tree else ("`-" if last else "|-"))
        row: dict[str, str] = {}
        for col in columns:
            rendered = safe_text(node.get(col.field.lower()), settings.mount_separator,
                                 settings.escape_format_controls)
            if col.maximum:
                allowance = (max(1, col.maximum - display_width(branch)) if col.field == "NAME"
                             else max(col.maximum, display_width(col.field)))
                rendered = truncate(rendered, allowance, col.truncation, settings.ellipsis)
            row[col.field] = printable((branch if col.field == "NAME" else "") + rendered)
        rows.append(row)
        children = node.get("children") or []
        child_prefix = "" if root else ancestor_prefix + (
            ("  " if last else "│ ") if unicode_tree else ("  " if last else "| "))
        stack.extend((child, child_prefix, False, i == len(children) - 1)
                     for i, child in reversed(list(enumerate(children))))
    return rows


def measure_columns(columns: list[Column], rows: list[dict[str, str]]) -> None:
    for col in columns:
        header_width = display_width(col.field)
        content_width = max((display_width(row.get(col.field, "")) for row in rows), default=0)
        col.width = max(header_width, content_width, col.minimum)


def select_columns(columns: list[Column], budget: int, padding: int) -> tuple[list[Column], int, int]:
    required = [c for c in columns if c.required]
    optional = [c for c in columns if not c.required]
    selected: list[Column] = []
    used = 0
    for col in required:
        cost = col.width + (padding if selected else 0)
        selected.append(col)
        used += cost
    # Priority first; equal-priority ties prefer narrower columns, then earlier
    # configured position. Continue after a non-fitting column to backfill.
    ranked = sorted(optional, key=lambda c: (-c.priority, c.width, c.position))
    for col in ranked:
        extra = col.width + (padding if selected else 0)
        if used + extra <= budget:
            selected.append(col)
            used += extra
    chosen = {c.field for c in selected}
    ordered = [c for c in columns if c.field in chosen]
    return ordered, used, max(0, budget - used)


def detect_width(settings: Settings) -> int:
    # Preserve the original one-shot precedence, including redirected aliases.
    try:
        if sys.stdout.isatty():
            width = os.get_terminal_size(sys.stdout.fileno()).columns
            if 1 <= width <= 10000:
                return width
    except (OSError, ValueError):
        pass
    try:
        fd = os.open("/dev/tty", os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        try:
            width = os.get_terminal_size(fd).columns
            if 1 <= width <= 10000:
                return width
        finally:
            os.close(fd)
    except OSError:
        pass
    value = os.environ.get("COLUMNS", "")
    if re.fullmatch(r"[0-9]{1,5}", value) and 1 <= int(value) <= 10000:
        return int(value)
    return settings.fallback_width


def table_lines(columns: list[Column], rows: list[dict[str, str]], padding: int,
                header: bool = True) -> list[str]:
    lines: list[str] = []
    sep = " " * padding
    for row in ([None] if header else []) + rows:
        values: list[str] = []
        for index, col in enumerate(columns):
            raw = col.field if row is None else row.get(col.field, "")
            pad = max(0, col.width - display_width(raw))
            if index == len(columns) - 1:
                # No right-side padding on the final column; preserve meaningful
                # trailing spaces in identifiers or mountpoint names.
                raw = (" " * pad + raw) if col.alignment == "right" and row is not None else raw
            elif col.alignment == "right" and row is not None:
                raw = " " * pad + raw
            else:
                raw = raw + " " * pad
            values.append(raw)
        lines.append(sep.join(values))
    return lines


def output_table(columns: list[Column], rows: list[dict[str, str]], padding: int) -> None:
    for line in table_lines(columns, rows, padding):
        print(line)


def prepare_table(snapshot: Snapshot, settings: Settings) -> list[dict[str, str]]:
    rows = flatten_tree(snapshot.data["blockdevices"], settings, snapshot.columns)
    measure_columns(snapshot.columns, rows)
    return rows


def fit_table(columns: list[Column], rows: list[dict[str, str]], settings: Settings,
              width: int) -> tuple[list[Column], int, list[str]]:
    # Keep the original minimum budget, selection and output spacing.
    chosen, used, _ = select_columns(columns, max(1, width - settings.margin), settings.padding)
    return chosen, used, table_lines(chosen, rows, settings.padding, settings.header)


class LiveRegion:
    """Own only the visible table above a blank-line cursor anchor."""
    def __init__(self) -> None:
        if not sys.stdout.isatty():
            raise RuntimeError("--live requires terminal stdout; use ordinary output when redirected")
        if os.environ.get("TERM", "dumb") in {"", "dumb", "unknown"}:
            raise RuntimeError("--live needs cursor movement; use ordinary output with this terminal")
        try:
            import curses
            curses.setupterm(fd=sys.stdout.fileno())
            codes = [curses.tigetstr(name) for name in ("cuu1", "cud1", "cr", "el")]
            if any(not code or b"$<" in code for code in codes):
                raise ValueError("required unpadded cursor/line capabilities are unavailable")
            self.up, self.down, self.cr, self.erase = [code.decode("ascii") for code in codes]
        except (ImportError, ValueError, OSError) as exc:
            raise RuntimeError(f"--live terminal capabilities unavailable: {exc}") from exc
        except Exception as exc:
            # curses.error is unavailable when the optional module cannot import.
            raise RuntimeError(f"--live terminal capabilities unavailable: {exc}") from exc
        self.previous: list[str] | None = None
        self.dimensions: tuple[int, int] | None = None
        self.paused = False

    def invalidate(self) -> None:
        self.previous = None

    def show(self, lines: list[str], dimensions: tuple[int, int]) -> None:
        width, height = dimensions
        resized = self.dimensions is not None and self.dimensions != dimensions
        if resized:
            # Terminal reflow can move earlier text unpredictably. Start a new
            # region below it; never try to repair or erase old scrollback.
            self.invalidate()
        self.dimensions = dimensions
        fits = height > 1 and len(lines) < height and all(display_width(line) < width for line in lines)
        if not fits:
            if not self.paused or resized:
                if lines:
                    sys.stdout.write("\r" + "\n".join(lines) + "\n")
                    sys.stdout.flush()
                err("live repaint paused: the complete table does not fit without wrapping; "
                    "resize the terminal or use a narrower configuration")
            self.invalidate()
            self.paused = True
            return
        self.paused = False
        old = self.previous
        if old is None:
            payload = "\r" + "\n".join(lines) + "\n" if lines else ""
        else:
            # Allocate growth with normal scrolling, then rewrite only changed
            # owned lines. A shrinking region leaves erased blank lines below it.
            anchor = max(len(old), len(lines))
            pieces = ["\n" * max(0, len(lines) - len(old))]
            cursor = anchor
            for i in range(anchor):
                before = old[i] if i < len(old) else ""
                after = lines[i] if i < len(lines) else ""
                if before == after:
                    continue
                delta = i - cursor
                pieces.append((self.down if delta > 0 else self.up) * abs(delta))
                pieces.extend([self.cr, after, self.erase])
                cursor = i
            delta = len(lines) - cursor
            if delta:
                pieces.append((self.down if delta > 0 else self.up) * abs(delta))
            if any(pieces):
                pieces.append(self.cr)
            payload = "".join(pieces)
        if payload:
            sys.stdout.write(payload)
            sys.stdout.flush()
        self.previous = list(lines)


def live_view(real: str, settings: Settings, columns: list[Column], devices: list[str],
              source: str, interval: float, timeout: float, width_override: int | None,
              want_explain: bool, cancellation: Cancellation) -> int:
    region = LiveRegion()
    cache: dict[str, Any] = {}
    previous_data: Any = None
    previous_fields: tuple[str, ...] = ()
    previous_width: int | None = None
    previous_warnings: tuple[str, ...] = ()
    rows: list[dict[str, str]] = []
    lines: list[str] = []
    first = True
    while True:
        started = time.monotonic()
        snapshot = read_snapshot(real, settings, columns, devices, cache,
                                 lambda cmd: run_native(cmd, timeout, cancellation))
        size = os.get_terminal_size(sys.stdout.fileno())
        width = width_override if width_override is not None else size.columns
        fields = tuple(c.field for c in snapshot.columns)
        changed = snapshot.data != previous_data or fields != previous_fields
        if changed:
            rows = prepare_table(snapshot, settings)
        if changed or width != previous_width:
            chosen, used, lines = fit_table(snapshot.columns, rows, settings, width)
        warnings = tuple(snapshot.warnings)
        new_warnings = warnings if warnings != previous_warnings else ()
        if new_warnings or (first and want_explain):
            region.invalidate()
            sys.stdout.flush()
            for warning in new_warnings:
                err(warning)
            if first and want_explain:
                explain(snapshot, source, chosen, rows, width, settings, used, sys.stderr)
        cancellation.check()
        region.show(lines, (size.columns, size.lines))
        previous_warnings = warnings
        previous_data, previous_fields, previous_width = snapshot.data, fields, width
        first = False
        # Start-to-start timing when collection fits the interval. If it runs
        # late, wait a full interval; never overlap queries or catch up in a burst.
        delay = interval - (time.monotonic() - started)
        cancellation.sleep(delay if delay > 0 else interval)


def explain(snapshot: Snapshot, source: str, chosen: list[Column], rows: list[dict[str, str]],
            width: int, settings: Settings, used: int, stream: Any) -> None:
    budget = max(1, width - settings.margin)
    print(f"Config         : {safe_text(source)}", file=stream)
    print(f"Terminal width : {width}", file=stream)
    print(f"Margin/budget  : {settings.margin}/{budget}", file=stream)
    print(f"Measured rows  : {len(rows)}", file=stream)
    print(f"Selected width : {used}", file=stream)
    print(f"Overflow       : {max(0, used - budget)}", file=stream)
    print(f"Displayed      : {','.join(c.field for c in chosen)}", file=stream)
    for i, cmd in enumerate(snapshot.queries, 1):
        print(f"Data query {i}   : {safe_text(shlex.join(cmd))}", file=stream)
    for cmd in snapshot.capabilities:
        print(f"Capability     : {safe_text(shlex.join(cmd))}", file=stream)
    print("Query lines are diagnostics; no shell was used to execute them.", file=stream)


def usage() -> None:
    print(f"""Adaptive LSBLK {VERSION} (alsblk) — Adaptive List Block Devices

  alsblk                        Original adaptive table (also when redirected)
  alsblk    NATIVE_ARGS...      Native lsblk, unchanged arguments
  alsblk    --auto [OPTIONS] [--] [DEVICE ...]
  alsblk    --live [OPTIONS] [--] [DEVICE ...]
      --interval SECONDS           Live refresh interval; default 0.5
      --timeout SECONDS            Per native query timeout; default 30
      --width N                    Explicit terminal width (1..10000)
      --config FILE                Use this config, or fail
      --explain                    Actual query and selection on stderr
  --auto-live                      Alias for --live
  --auto-version                   Print alsblk version and resolved path
  --auto-help                      This help; ordinary --help remains native
  --auto-check                     Check config/backend columns, without inventory
  --auto-plan [WIDTH]               Explain actual query and selected columns
  --auto-probe                      Show measured field widths and priorities
  --auto-test                       Run tests from the source checkout

Config: --config > ALSBLK_CONFIG > LSBLK_AUTO_CONFIG > XDG alsblk/alsblk.conf\n        > XDG lsblk-auto/lsblk-auto.conf > defaults.
Backend override: ALSBLK_REAL=/absolute/path/to/native/lsblk
No installation required. No automatic sudo. Live needs an alternate screen.
""")


def width_value(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 10000:
        raise UsageError("width must be an integer from 1 to 10000")
    return int(value)


def seconds_value(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise UsageError("seconds must be a positive finite number") from exc
    if not math.isfinite(number) or number <= 0:
        raise UsageError("seconds must be a positive finite number")
    return number


def parse_options(mode: str, argv: list[str]) -> Any:
    # Only explicit wrapper options need argparse; bare/native calls do not.
    import argparse

    class Parser(argparse.ArgumentParser):
        def error(self, message: str) -> None:
            raise UsageError(message + "; see --auto-help")

    parser = Parser(prog=f"alsblk.py {mode}", allow_abbrev=False)
    parser.add_argument("--width")
    parser.add_argument("--config")
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--timeout", default="30")
    if mode != "--auto":
        parser.add_argument("--interval", default="0.5")
    parser.add_argument("devices", nargs="*")
    args = parser.parse_args(argv)
    args.width = width_value(args.width) if args.width is not None else None
    args.timeout = seconds_value(args.timeout)
    if mode != "--auto":
        args.interval = seconds_value(args.interval)
    return args


def adaptive_main(argv: list[str], cancellation: Cancellation) -> int:
    mode = argv[0] if argv else "--auto"
    width_override: int | None = None
    explicit_config: str | None = None
    devices: list[str] = []
    want_explain = False
    interval, timeout = 0.5, 30.0
    if not argv:
        pass  # Bare invocation uses the defaults; no option parser is needed.
    elif mode in {"--auto", "--live", "--auto-live"}:
        args = parse_options(mode, argv[1:])
        width_override, explicit_config = args.width, args.config
        devices, want_explain, timeout = args.devices, args.explain, args.timeout
        interval = getattr(args, "interval", 0.5)
    elif mode == "--auto-plan":
        if len(argv) > 2:
            raise UsageError("usage: alsblk.py --auto-plan [WIDTH]")
        if len(argv) == 2:
            width_override = width_value(argv[1])
    elif mode in {"--auto-help", "--auto-version", "--auto-test", "--auto-check", "--auto-probe"}:
        if len(argv) != 1:
            raise UsageError(f"{mode} accepts no further arguments")
        if mode == "--auto-help":
            usage()
            return 0
        if mode == "--auto-version":
            print(f"alsblk {VERSION}")
            print(safe_text(str(Path(__file__).resolve())))
            return 0
        if mode == "--auto-test":
            folder = Path(__file__).resolve().parent
            tests = folder.parent.parent / "tests" / "alsblk"
            if folder.parts[-2:] != ("source", "alsblk") or not (tests / "test_alsblk.py").is_file():
                raise RuntimeError("--auto-test needs the repository test suite. Try --auto-check for the backend.")
            cancellation.check()
            os.execv(sys.executable, [sys.executable, "-IB", "-m", "unittest", "discover", "-s", str(tests)])
    else:
        raise UsageError(f"unknown adaptive option {mode!r}; see --auto-help")
    settings, configured, source = load_config(explicit_config)
    real = resolve_lsblk()
    if mode == "--auto-check":
        version = run_native([real, "--version"], cancellation=cancellation)
        if version.returncode != 0 or not re.search(r"\butil-linux\b", version.stdout):
            raise RuntimeError("backend does not identify itself as util-linux lsblk")
        commands: list[list[str]] = []
        supported = supported_columns(real, commands, lambda cmd: run_native(cmd, cancellation=cancellation))
        missing = [c.field for c in configured if c.field not in supported]
        required = [c.field for c in configured if c.required and c.field not in supported]
        print(f"System lsblk: {safe_text(real)}")
        print(f"Version: {safe_text(version.stdout.strip())}")
        print(f"Config: {safe_text(source)}")
        print(f"Fields: {len(configured)} configured, {len(configured) - len(missing)} supported")
        if missing:
            print("Unsupported: " + ", ".join(missing))
        if required:
            print("Unsupported required: " + ", ".join(required))
        return 1 if missing else 0
    if mode in {"--live", "--auto-live"}:
        return live_view(real, settings, configured, devices, source, interval, timeout,
                         width_override, want_explain, cancellation)
    snapshot = read_snapshot(real, settings, configured, devices,
                             runner=lambda cmd: run_native(cmd, timeout, cancellation))
    rows = prepare_table(snapshot, settings)
    width = width_override if width_override is not None else detect_width(settings)
    chosen, used, lines = fit_table(snapshot.columns, rows, settings, width)
    cancellation.check()
    for warning in snapshot.warnings:
        err(warning)
    budget = max(1, width - settings.margin)
    if used > budget:
        err(f"required columns need {used} cells but the budget is {budget}; "
            f"output may wrap (overflow {used - budget} cells)")
    if mode == "--auto-plan" or want_explain:
        explain(snapshot, source, chosen, rows, width, settings, used,
                sys.stdout if mode == "--auto-plan" else sys.stderr)
    if mode == "--auto-plan":
        return 0
    if mode == "--auto-probe":
        selected = {c.field for c in chosen}
        print("FIELD POSITION PRIORITY WIDTH MIN MAX REQUIRED SELECTED")
        for c in snapshot.columns:
            print(c.field, c.position + 1, c.priority, c.width, c.minimum, c.maximum,
                  "yes" if c.required else "no", "yes" if c.field in selected else "no")
        explain(snapshot, source, chosen, rows, width, settings, used, sys.stdout)
        return 0
    for line in lines:
        cancellation.check()
        print(line)
    return 0


def main(argv: list[str]) -> int:
    if os.environ.get("LSBLK_AUTO_ACTIVE") == GUARD:
        raise RuntimeError("recursive backend invocation; ALSBLK_REAL must identify native lsblk")
    custom = bool(argv and (argv[0] in {"--auto", "--live"} or argv[0].startswith("--auto-")))
    if argv and not custom:
        exec_native(resolve_lsblk(), argv)
    # Native passthrough retains native handlers. Adaptive calls record signals
    # so cancellation cannot race the creation of an owned subprocess.
    cancellation = Cancellation()
    previous = {}
    try:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[signum] = signal.signal(signum, cancellation.request)
        status = adaptive_main(argv, cancellation)
        cancellation.check()
        return status
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)



if __name__ == "__main__":
    try:
        status = main(sys.argv[1:])
        sys.stdout.flush()
        raise SystemExit(status)
    except subprocess.TimeoutExpired as exc:
        err(f"native query exceeded {exc.timeout:g} seconds; adjust --timeout in --auto or --live")
        raise SystemExit(1)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except UsageError as exc:
        err(str(exc))
        raise SystemExit(2)
    except BrokenPipeError:
        # Suppress Python shutdown's second flush error after a downstream close.
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        raise SystemExit(141)
    except (OSError, RuntimeError, ValueError) as exc:
        err(str(exc))
        raise SystemExit(1)
