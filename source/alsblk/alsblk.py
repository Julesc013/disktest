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
from typing import Any, NoReturn

VERSION = "2.3.0-rc.2"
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
    plain: bool = False
    color: bool = False
    arrival: str = "pulse"
    layout: str = "stable"


@dataclass
class Snapshot:
    data: dict[str, Any]
    columns: list[Column]
    warnings: list[str]
    queries: list[list[str]]
    capabilities: list[list[str]]


def err(message: str) -> None:
    print(f"alsblk: {safe_text(message)}", file=sys.stderr, flush=True)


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


def exec_native(real: str, argv: list[str]) -> NoReturn:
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
    on_wait: Any = None

    def request(self, signum: int, frame: Any) -> None:
        # Recording rather than raising also covers the Popen creation window.
        self.signum = signum

    def check(self) -> None:
        if self.signum:
            raise SystemExit(128 + self.signum)

    def poll(self) -> None:
        self.check()
        if self.on_wait:
            self.on_wait()

    def sleep(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while True:
            self.poll()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.05))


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
                cancellation.poll()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(cmd, timeout)
            try:
                stdout, stderr = process.communicate(
                    timeout=min(remaining, 0.05) if cancellation else remaining)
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
    errors = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
    # Older util-linux adds a help hint. Never hide a second, unrelated error.
    if (not errors or not unknown_option(errors[0]) or "--list-columns" not in errors[0]
            or any(not re.fullmatch(r"Try .+--help. for more information\.", s) for s in errors[1:])):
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
            if isinstance(value, dict) or (isinstance(value, list) and
                                           any(isinstance(v, (dict, list)) for v in value)):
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
    configured = {c.field for c in columns}
    observe = [key for key in (cache or {}).get("observe", ())
               if key not in configured and (fields is None or key in fields)]

    def query() -> subprocess.CompletedProcess:
        # NAME is mandatory and already enables JSON children, including 2.27.
        cmd = [real, "--json"]
        if settings.merge:
            cmd.append("--merge")
        cmd.extend(["--output", ",".join([c.field for c in active] + observe)])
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
        supported_observe = [key for key in observe if key in available]
        if not missing and observe == supported_observe:
            raise RuntimeError("native lsblk query failed: " + detail)
        required = [c.field for c in missing if c.required]
        if required:
            raise RuntimeError("native lsblk does not support required columns: " + ", ".join(required))
        observe = supported_observe
        active = [c for c in active if c.field in available]
        fields = {c.field for c in active}.union(observe)
        proc = query()
        if proc.returncode != 0:
            raise RuntimeError("native lsblk query failed after optional-column fallback: " +
                               (proc.stderr.strip() or f"exit status {proc.returncode}"))
    if fields is not None and len(active) != len(columns):
        omitted = ", ".join(c.field for c in columns if c.field not in fields)
        warnings.append("unsupported optional columns omitted: " + omitted)
    if proc.stderr.strip():
        warnings.append("native lsblk: " + proc.stderr.strip())
    if cache is not None and cache.get("raw") == proc.stdout:
        data = cache["data"]
    else:
        data = validate_snapshot(proc.stdout)
        if cache is not None:
            cache.update(raw=proc.stdout, data=data)
    if cache is not None and fields is not None:
        cache["fields"] = fields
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
    if limit <= 0 or mode == "none" or display_width(text) <= limit:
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


def output_encoding() -> str:
    return (getattr(sys.stdout, "encoding", None) or "utf-8").lower()


def printable(text: str, encoding: str | None = None) -> str:
    encoding = encoding or output_encoding()
    if text.isascii() and encoding in {
            "utf-8", "utf8", "ascii", "us-ascii", "ansi_x3.4-1968",
            "latin-1", "iso8859-1", "iso-8859-1"}:
        return text
    return text.encode(encoding, "backslashreplace").decode(encoding)


def flatten_tree(nodes: list[dict[str, Any]], settings: Settings,
                 columns: list[Column], identities=None) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    unicode_tree = settings.tree == "unicode"
    encoding = output_encoding()
    fields = [(col, col.field.lower()) for col in columns]
    stack = [(node, "", True, i == len(nodes) - 1) for i, node in reversed(list(enumerate(nodes)))]
    while stack:
        node, ancestor_prefix, root, last = stack.pop()
        branch = "" if root else ancestor_prefix + (
            ("└─" if last else "├─") if unicode_tree else ("`-" if last else "|-"))
        row: dict[str, str] = {}
        for col, key in fields:
            rendered = safe_text(node.get(key), settings.mount_separator,
                                 settings.escape_format_controls)
            if col.maximum:
                allowance = (max(1, col.maximum - display_width(branch)) if col.field == "NAME"
                             else max(col.maximum, display_width(col.field)))
                rendered = truncate(rendered, allowance, col.truncation, settings.ellipsis)
            row[col.field] = printable(branch + rendered if col.field == "NAME" else rendered, encoding)
        rows.append(row)
        if identities is not None:
            identities.append(disk_identity(node))
        children = node.get("children")
        if not children:
            continue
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


@dataclass
class Style:
    bold: str = ""
    reverse: str = ""
    reset: str = ""
    mount: str = ""
    readonly: str = ""


def terminal_codes():
    if not sys.stdout.isatty() or os.environ.get("TERM", "") in {"", "dumb", "unknown"}:
        return None
    try:
        import curses
    except ImportError:
        return None
    try:
        curses.setupterm(fd=sys.stdout.fileno())
        return curses
    except (curses.error, OSError):
        return None


def code(term, name: str, *values: int) -> str:
    if term is None:
        return ""
    value = term.tigetstr(name)
    if not value or b"$<" in value:
        return ""
    if values:
        value = term.tparm(value, *values)
    return value.decode("ascii") if value and value.isascii() else ""


def terminal_style(settings: Settings, term) -> Style:
    if settings.plain or term is None:
        return Style()
    reset = code(term, "sgr0")
    if not reset:
        return Style()
    style = Style(code(term, "bold"), code(term, "rev"), reset)
    # Accents never overlap bold or reverse, including on restricted palettes.
    if settings.color and not os.environ.get("NO_COLOR") and term.tigetnum("colors") >= 8:
        style.mount = code(term, "setaf", 6)
        style.readonly = code(term, "setaf", 3)
    return style


def table_line(columns: list[Column], row: dict[str, str] | None, padding: int,
               style: Style | None = None, inverse: bool = False) -> str:
    """Measure plain cells. Only internally generated attributes can enter the result."""
    values = []
    reverse = style.reverse if style and inverse else ""
    for i, col in enumerate(columns):
        raw = col.field if row is None else row.get(col.field, "")
        pad = max(0, col.width - display_width(raw))
        if style and row is not None and raw:
            attr = ""
            if col.field == "NAME":
                attr = style.bold
            elif not reverse and col.field == "MOUNTPOINTS":
                attr = style.mount
            elif not reverse and col.field == "RO" and raw == "1":
                attr = style.readonly
            if attr:
                raw = attr + raw + style.reset + reverse
        if col.alignment == "right" and row is not None:
            raw = " " * pad + raw
        elif i + 1 < len(columns):
            raw += " " * pad
        values.append(raw)
    line = (" " * padding).join(values)
    return reverse + line + style.reset if reverse else line


def table_lines(columns: list[Column], rows: list[dict[str, str]], padding: int,
                header: bool = True, style: Style | None = None) -> list[str]:
    lines = [table_line(columns, None, padding)] if header else []
    lines.extend(table_line(columns, row, padding, style) for row in rows)
    return lines


def prepare_table(snapshot: Snapshot, settings: Settings, identities=None) -> list[dict[str, str]]:
    rows = flatten_tree(snapshot.data["blockdevices"], settings, snapshot.columns, identities)
    measure_columns(snapshot.columns, rows)
    return rows


def fit_table(columns: list[Column], rows: list[dict[str, str]], settings: Settings,
              width: int, style: Style | None = None) -> tuple[list[Column], int, list[str]]:
    chosen, used, _ = select_columns(columns, max(1, width - settings.margin), settings.padding)
    return chosen, used, table_lines(chosen, rows, settings.padding, settings.header, style)


ARRIVAL_SECONDS = 3.0
PULSE_STEP = 0.5
FINAL_QUERY_SECONDS = 0.4


def disk_identity(node):
    if node.get("type") != "disk":
        return None
    slot = node.get("maj:min")
    seq = str(node.get("disk-seq") or "")
    return (slot if isinstance(slot, str) and slot else node["name"],
            seq if seq.isdecimal() and seq.strip("0") else "")


class Arrivals:
    """One successful sample of whole disks, keyed independently of display text."""
    def __init__(self):
        self.previous = None
        self.timers = {}

    def observe(self, identities, now):
        current = {}
        self.timers = {}
        previous = self.previous or {}
        by_seq = {item[0]: item for item in previous.values() if item[0]}
        for i, key in enumerate(identities):
            if key is None:
                continue
            slot, seq = key
            before = by_seq.get(seq) or previous.get(slot)
            started = None
            if self.previous is not None:
                if not before or (seq and before[0] and before[0] != seq):
                    started = now
                else:
                    started = before[1]
            if started is not None and now - started < ARRIVAL_SECONDS:
                self.timers[i] = started
            else:
                started = None
            current[slot] = (seq, started)
        self.previous = current

    def active(self, now, mode):
        active = set()
        for i, started in list(self.timers.items()):
            elapsed = now - started
            if elapsed >= ARRIVAL_SECONDS:
                del self.timers[i]
            elif mode == "steady" or int(elapsed / PULSE_STEP) % 2 == 0:
                active.add(i)
        return active


class LiveRegion:
    """Own only the alternate buffer. Never emit newlines or erase primary history."""
    def __init__(self, settings):
        if not sys.stdout.isatty():
            raise RuntimeError("--live requires terminal stdout")
        self.term = terminal_codes()
        self.enter = code(self.term, "smcup")
        self.leave = code(self.term, "rmcup")
        self.erase = code(self.term, "el")
        if not all((self.enter, self.leave, self.erase, code(self.term, "cup", 0, 0))):
            raise RuntimeError("--live needs an alternate screen and cursor addressing. Use alsblk for a snapshot.")
        self.style = terminal_style(settings, self.term)
        self.hide = code(self.term, "civis")
        self.show = code(self.term, "cnorm")
        self.previous = []
        self.size = None
        self.saved = None

    def __enter__(self):
        import termios
        fd = sys.stdout.fileno()
        try:
            # Keep canonical input and ISIG. A typed ^C must not echo into the last row.
            attrs = termios.tcgetattr(fd)
            quiet = attrs.copy()
            quiet[3] &= ~(termios.ECHO | termios.ECHONL)
            termios.tcsetattr(fd, termios.TCSANOW, quiet)
            self.saved = (fd, attrs)
            sys.stdout.write(self.enter + (self.hide if self.show else ""))
            sys.stdout.flush()
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise
        return self

    def __exit__(self, *exc):
        import termios
        try:
            if self.saved:
                sys.stdout.write(self.style.reset + (self.show if self.hide else "") + self.leave)
                sys.stdout.flush()
        finally:
            if self.saved:
                fd, attrs = self.saved
                self.saved = None
                try:
                    termios.tcsetattr(fd, termios.TCSANOW, attrs)
                except termios.error:
                    if not exc[0]:
                        raise RuntimeError("could not restore terminal settings") from None

    def paint(self, lines, size):
        resized = size != self.size
        # Reflow can leave stale cells anywhere on a resized alternate screen.
        count = size.lines if resized else max(len(self.previous), len(lines))
        pieces = []
        for i in range(count):
            after = lines[i] if i < len(lines) else ""
            if not resized and i < len(self.previous) and after == self.previous[i]:
                continue
            pieces.extend((code(self.term, "cup", i, 0), after, self.erase))
        if pieces:
            sys.stdout.write("".join(pieces))
            sys.stdout.flush()
        self.size, self.previous = size, lines.copy()


class LiveTable:
    def __init__(self, region, settings, width):
        self.region, self.settings, self.width_limit = region, settings, width
        self.snapshot = None
        self.arrivals = Arrivals()
        self.active = set()
        self.measured = ()
        self.held = ()
        self.notice = ""

    def update(self, snapshot, notice):
        prior = self.snapshot
        fields = tuple(c.field for c in snapshot.columns)
        same_fields = prior is not None and fields == tuple(c.field for c in prior.columns)
        changed = not same_fields or snapshot.data != prior.data
        prior_widths = self.measured
        if changed:
            identities = [] if self.settings.arrival != "off" and self.region.style.reverse else None
            self.rows = prepare_table(snapshot, self.settings, identities)
            self.measured = tuple(c.width for c in snapshot.columns)
            if identities is not None:
                self.arrivals.observe(identities, time.monotonic())
        widths = self.measured
        if same_fields and self.settings.layout == "stable":
            widths = tuple(map(max, prior_widths, widths))
        dirty = changed or self.held != widths or self.notice != notice
        self.held, self.snapshot, self.notice = widths, snapshot, notice
        self.tick(dirty)

    def tick(self, dirty=False):
        if self.snapshot is None:
            return
        size = os.get_terminal_size(sys.stdout.fileno())
        if size != self.region.size:
            self.held = self.measured
            dirty = True
        if not dirty and not self.arrivals.timers and not self.active:
            return
        active = self.arrivals.active(time.monotonic(), self.settings.arrival)
        padding = self.settings.padding
        header = int(self.settings.header)
        if dirty:
            self.width = min(self.width_limit or size.columns, size.columns)
            available_cells = min(size.columns - 1, self.width - self.settings.margin)
            self.budget = max(1, available_cells)
            for col, value in zip(self.snapshot.columns, self.held):
                col.width = value
            self.chosen, self.used, _ = select_columns(self.snapshot.columns, self.budget, padding)
            self.lines = []
            self.visible = 0
            if size.lines and size.columns > 1:
                if self.used > available_cells:
                    msg = "Too narrow: need %d cells" % (self.used + max(1, self.settings.margin))
                    self.lines.append(msg[:size.columns - 1])
                else:
                    available = size.lines - bool(self.notice)
                    if header and available:
                        self.lines.append(table_line(self.chosen, None, padding))
                    self.visible = min(len(self.rows), max(0, available - header))
                    self.lines.extend([""] * self.visible)
                    if self.notice:
                        self.lines.append(take_cells(printable(self.notice), size.columns - 1))
            changed = range(self.visible)
        else:
            if self.active == active:
                return
            changed = (i for i in self.active ^ active if i < self.visible)
        for i in changed:
            self.lines[header + i] = table_line(self.chosen, self.rows[i], padding,
                                                self.region.style, i in active)
        self.active = active
        self.region.paint(self.lines, size)


def live_view(real: str, settings: Settings, columns: list[Column], devices: list[str],
              source: str, interval: float, timeout: float, width_override: int | None,
              want_explain: bool, cancellation: Cancellation) -> int:
    region = LiveRegion(settings)
    table = LiveTable(region, settings, width_override)
    cache: dict[str, Any] = {}
    if settings.arrival != "off" and region.style.reverse:
        cache["observe"] = ("TYPE", "MAJ:MIN", "DISK-SEQ")
    warnings = ()
    stale = ""
    with region:
        cancellation.on_wait = table.tick
        try:
            while True:
                cancellation.check()
                started = time.monotonic()
                snapshot = read_snapshot(real, settings, columns, devices, cache,
                                         lambda cmd: run_native(cmd, timeout, cancellation))
                current = tuple(snapshot.warnings)
                notice = ""
                if sys.stderr.isatty():
                    if current:
                        notice = "alsblk: " + safe_text(" | ".join(current))
                elif current != warnings:
                    for warning in current:
                        err(warning)
                warnings = current
                table.update(snapshot, notice)
                if want_explain and not sys.stderr.isatty():
                    explain(snapshot, source, table.chosen, table.rows, table.width, settings.margin,
                            table.budget, table.used, sys.stderr)
                    want_explain = False
                delay = interval - (time.monotonic() - started)
                cancellation.sleep(delay if delay > 0 else interval)
        except SystemExit as stop:
            if stop.code != 128 + signal.SIGINT:
                raise
            cancellation.signum = 0
        finally:
            cancellation.on_wait = None

        # One last ordinary collection, even between long polls. Share its short
        # deadline across optional-column discovery and retries. Never loop on error.
        deadline = time.monotonic() + min(FINAL_QUERY_SECONDS, timeout)

        def final_query(cmd):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(cmd, FINAL_QUERY_SECONDS)
            return run_native(cmd, remaining, cancellation)

        try:
            final = read_snapshot(real, settings, columns, devices, runner=final_query)
        except (subprocess.TimeoutExpired, RuntimeError, OSError, ValueError) as exc:
            final = table.snapshot
            reason = "timed out" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
            stale = "final refresh failed (%s)" % reason

    if final is None:
        err(stale + ". No successful inventory was available.")
    else:
        if stale:
            err(stale + ". Showing the last successful inventory.")
        final_width = detect_width(settings)
        print_snapshot(final, settings, source, min(width_override or final_width, final_width),
                       want_explain, "--auto", cancellation)
    return 128 + signal.SIGINT



def diagnostic_text(value, stream=None):
    return printable(safe_text(value), getattr(stream, "encoding", None))


def explain(snapshot: Snapshot, source: str, chosen: list[Column], rows: list[dict[str, str]],
            width: int, margin: int, budget: int, used: int, stream: Any) -> None:
    print(f"Config         : {diagnostic_text(source, stream)}", file=stream)
    print(f"Terminal width : {width}", file=stream)
    print(f"Margin/budget  : {margin}/{budget}", file=stream)
    print(f"Measured rows  : {len(rows)}", file=stream)
    print(f"Selected width : {used}", file=stream)
    print(f"Overflow       : {max(0, used - budget)}", file=stream)
    print(f"Displayed      : {','.join(c.field for c in chosen)}", file=stream)
    for i, cmd in enumerate(snapshot.queries, 1):
        print(f"Data query {i}   : {diagnostic_text(shlex.join(cmd), stream)}", file=stream)
    for cmd in snapshot.capabilities:
        print(f"Capability     : {diagnostic_text(shlex.join(cmd), stream)}", file=stream)
    print("Query lines are diagnostics; no shell was used to execute them.", file=stream, flush=True)


# One routing decision, on the first token only. Do not ask the backend for
# capabilities here. Its version and availability cannot change command meaning.
COMPATIBILITY = {
    "--auto-setup": "--setup", "--auto-live": "--live", "--auto-help": "--usage",
    "--auto-version": "--about", "--auto-test": "--self-test", "--auto-check": "--check",
    "--auto-plan": "--plan", "--auto-probe": "--probe",
}
SNAPSHOT_OPTIONS = {"--plain", "--color", "--config", "--timeout", "--explain"}


def usage() -> None:
    print(f"""Adaptive LSBLK {VERSION} (alsblk) - Adaptive List Block Devices

  alsblk                            Adaptive table, also when redirected
  alsblk --auto [OPTIONS] [--] [DEVICE ...]
  alsblk --live [OPTIONS] [--] [DEVICE ...]
  alsblk --setup [ACTION]           Manage an installation offline
  alsblk --usage                    This help
  alsblk --about                    Version and resolved program path
  alsblk --check                    Check backend and columns without inventory
  alsblk --plan [WIDTH]             Explain the actual query and column selection
  alsblk --probe [WIDTH]            Add measured widths and priorities to the plan
  alsblk --self-test                Run the checkout test suite
  alsblk --native [ARGS ...]        Pass all following arguments to native lsblk

Snapshot and live options
  --plain                           No bold, colour or arrival cue
  --color auto|never                Optional mount/read-only accents (default never)
  --config FILE                     Use this config, or fail
  --timeout SECONDS                 Per native query timeout (default 30)
  --explain                         Actual query and selection on stderr
  --tree ascii|unicode              Adaptive tree connectors after a mode
  --width N                         Terminal width 1..10000 after a mode

Live options
  --arrival pulse|steady|off        Default three pulses in three seconds
  --layout stable|instant           Default two-sample width stability
  --interval SECONDS                Refresh interval (default 0.5)

Start directly with --plain, --color, --config, --timeout or --explain for a snapshot.
Leading --help, --version, --width, --tree and other native arguments go to lsblk.
Use --auto --width N or --auto --tree ascii for adaptive output. Older --auto-* names still work.
Config: --config > ALSBLK_CONFIG > LSBLK_AUTO_CONFIG > XDG alsblk/alsblk.conf
        > XDG lsblk-auto/lsblk-auto.conf > defaults.
Backend override: ALSBLK_REAL=/absolute/path/to/native/lsblk
Live clips bottom rows. Ctrl+C restores the terminal and prints a full snapshot.
Installation is optional. Live needs an alternate screen.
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
            raise UsageError(message + ". See --usage")

    parser = Parser(prog=f"alsblk {mode}", allow_abbrev=False)
    parser.add_argument("--plain", action="store_true")
    parser.add_argument("--color", choices=("auto", "never"), default="never")
    parser.add_argument("--tree", choices=("ascii", "unicode"))
    parser.add_argument("--width")
    parser.add_argument("--config")
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--timeout", default="30")
    if mode != "--auto":
        parser.add_argument("--interval", default="0.5")
        parser.add_argument("--arrival", choices=("pulse", "steady", "off"), default="pulse")
        parser.add_argument("--layout", choices=("stable", "instant"), default="stable")
    parser.add_argument("devices", nargs="*")
    args = parser.parse_args(argv)
    args.width = width_value(args.width) if args.width is not None else None
    args.timeout = seconds_value(args.timeout)
    if mode != "--auto":
        args.interval = seconds_value(args.interval)
    return args


def check_backend(real, configured, source, cancellation):
    version = run_native([real, "--version"], cancellation=cancellation)
    if version.returncode != 0 or not re.search(r"\butil-linux\b", version.stdout):
        raise RuntimeError("backend does not identify itself as util-linux lsblk")
    commands: list[list[str]] = []
    supported = supported_columns(real, commands, lambda cmd: run_native(cmd, cancellation=cancellation))
    missing = [c.field for c in configured if c.field not in supported]
    required = [c.field for c in configured if c.required and c.field not in supported]
    print(f"System lsblk: {diagnostic_text(real)}")
    print(f"Version: {diagnostic_text(version.stdout.strip())}")
    print(f"Config: {diagnostic_text(source)}")
    print(f"Fields: {len(configured)} configured, {len(configured) - len(missing)} supported")
    if missing:
        print("Unsupported: " + ", ".join(missing))
    if required:
        print("Unsupported required: " + ", ".join(required))
    return 1 if missing else 0


def adaptive_main(argv: list[str], cancellation: Cancellation) -> int:
    mode = argv[0] if argv else "--auto"
    args = None
    width_override = None
    if mode in {"--auto", "--live"}:
        if argv:
            args = parse_options(mode, argv[1:])
            width_override = args.width
    elif mode in {"--plan", "--probe"}:
        if len(argv) > 2:
            raise UsageError(f"usage: alsblk {mode} [WIDTH]")
        if len(argv) == 2:
            width_override = width_value(argv[1])
    elif len(argv) != 1:
        raise UsageError(f"{mode} accepts no further arguments")
    elif mode == "--usage":
        usage()
        return 0
    elif mode == "--about":
        path = program_identity()
        print(f"alsblk {VERSION}")
        print(diagnostic_text(str(path)))
        return 0
    elif mode == "--self-test":
        folder = Path(__file__).resolve().parent
        tests = folder.parent.parent / "tests" / "alsblk"
        if folder.parts[-2:] != ("source", "alsblk") or not (tests / "test_alsblk.py").is_file():
            raise RuntimeError("--self-test needs the checkout test suite. Try --check for the backend.")
        cancellation.check()
        os.execv(sys.executable, [sys.executable, "-IB", "-m", "unittest", "discover", "-s", str(tests)])
    elif mode != "--check":
        raise UsageError(f"unknown adaptive option {mode!r}. See --usage")

    settings, configured, source = load_config(args.config if args else None)
    real = resolve_lsblk()
    if mode == "--check":
        return check_backend(real, configured, source, cancellation)
    devices, want_explain, timeout = (args.devices, args.explain, args.timeout) if args else ([], False, 30.0)
    if args:
        settings.tree = args.tree or settings.tree
        settings.plain = args.plain
        settings.color = args.color == "auto"
    if mode == "--live":
        settings.layout = args.layout
        settings.arrival = "off" if args.plain else args.arrival
        return live_view(real, settings, configured, devices, source, args.interval, timeout,
                         width_override, want_explain, cancellation)
    snapshot = read_snapshot(real, settings, configured, devices,
                             runner=lambda cmd: run_native(cmd, timeout, cancellation))
    return print_snapshot(snapshot, settings, source, width_override, want_explain, mode, cancellation)


def print_snapshot(snapshot, settings, source, width_override, want_explain, mode, cancellation):
    rows = prepare_table(snapshot, settings)
    width = width_override if width_override is not None else detect_width(settings)
    diagnostic = mode in {"--plan", "--probe"}
    budget = max(1, width - settings.margin)
    if diagnostic:
        chosen, used, _ = select_columns(snapshot.columns, budget, settings.padding)
    else:
        style = None if settings.plain else terminal_style(settings, terminal_codes())
        chosen, used, lines = fit_table(snapshot.columns, rows, settings, width, style)
    cancellation.check()
    for warning in snapshot.warnings:
        err(warning)
    if used > budget:
        err(f"required columns need {used} cells but the budget is {budget}; "
            f"output may wrap (overflow {used - budget} cells)")
    if mode == "--probe":
        selected = {c.field for c in chosen}
        print("FIELD POSITION PRIORITY WIDTH MIN MAX REQUIRED SELECTED")
        for c in snapshot.columns:
            print(c.field, c.position + 1, c.priority, c.width, c.minimum, c.maximum,
                  "yes" if c.required else "no", "yes" if c.field in selected else "no")
    if diagnostic or want_explain:
        explain(snapshot, source, chosen, rows, width, settings.margin, budget, used,
                sys.stdout if diagnostic else sys.stderr)
    if diagnostic:
        return 0
    for line in lines:
        cancellation.check()
        print(line)
    return 0


def program_identity():
    """A managed symlink can move between Python loading this file and this check."""
    path = Path(__file__).resolve(strict=True)
    if (path.name == "alsblk.py" and path.parent.parent.name == "versions"
            and re.fullmatch("[0-9a-f]{64}", path.parent.name)):
        if not path.is_file() or path.stat().st_size > 2**20:
            raise RuntimeError("Unexpected managed program")
        data = path.read_bytes()
        if fingerprint(data) != path.parent.name or not declares_version(data):
            raise RuntimeError("Managed program changed during startup. Retry --about or verify from trusted media.")
    return path


def declares_version(data):
    # Match the single release declaration checked by the standalone builder.
    return re.findall(rb'^VERSION = "([^"\r\n]+)"$', data, re.M) == [VERSION.encode("ascii")]


# Offline maintenance. Nothing below inspects the installation during inventory.
SETUP_ACTIONS = {
    "status": "Show commands, versions, integrity and pending work",
    "verify": "Check the active and previous copies without running them",
    "install": "Install new media or update a managed copy",
    "upgrade": "Upgrade an existing installation from this local file or ZIP",
    "repair": "Restore missing files, execute bits or the command link without changing versions",
    "rollback": "Swap the active and previous releases",
    "recover": "Finish or undo an interrupted change",
    "uninstall": "Remove verified software and retain settings",
}
INSTALL_ACTIONS = ("install", "upgrade")
PAIRED_ACTIONS = (*INSTALL_ACTIONS, "uninstall")


def setup_help(action=None):
    if not action:
        print("Usage: alsblk --setup ACTION [OPTIONS]")
        for name, description in SETUP_ACTIONS.items():
            print(f"  {name:11} {description}")
        print("Use alsblk --setup ACTION --help for details. The ZIP takes ACTION directly.")
    else:
        scopes = "--user | --system" + (" | --both" if action in PAIRED_ACTIONS else "")
        print(f"Usage: alsblk --setup {action} [{scopes}] [--json]")
        print(SETUP_ACTIONS[action])
    if action is None or action not in ("status", "verify"):
        print("Preview with --dry-run. Use --apply to confirm. Redirected and JSON changes need --apply.")
    if action is None or action in INSTALL_ACTIONS:
        print("Run the new file or ZIP. No online lookup. Optional --sha256 HEX pins the program.")
        print("Only upgrade a 2.1.0 copy you own. Choose the scope explicitly.")
    if action == "repair":
        print("For a missing payload use matching media or --source FILE for each missing alsblk.py.")
        print("Edited files are preserved. For pending work use recover first.")
    if action is None or action in PAIRED_ACTIONS:
        print("For --both use the extracted, protected setup. The scopes commit separately.")


class SetupError(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code


def require_setup(condition, message, code=3):
    if not condition:
        raise SetupError(message, code)


def fingerprint(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def release_order(version):
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?", version, re.ASCII)
    require_setup(match and len(version) <= 64, "Unsupported alsblk version")
    major, minor, patch, rc = match.groups()
    return int(major), int(minor), int(patch), rc is None, int(rc or 0)


def unique_fields(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate receipt field")
    return value


def selection(active, previous=None):
    return dict(product="alsblk", schema=1, active=active, previous=previous)


def records(state):
    return [item for item in (state["active"], state["previous"]) if item] if state else []


def validate_selection(state):
    if state is None:
        return
    require_setup(isinstance(state, dict) and type(state.get("schema")) is int and
                  state == selection(state.get("active"), state.get("previous")) and
                  isinstance(state["active"], dict) and state["active"] and
                  (state["previous"] is None or isinstance(state["previous"], dict) and state["previous"]),
                  "Unrecognised installation receipt")
    for item in records(state):
        require_setup(isinstance(item, dict) and set(item) == {"version", "sha256", "size", "mode", "origin"}
                      and isinstance(item["version"], str) and isinstance(item["sha256"], str)
                      and re.fullmatch("[0-9a-f]{64}", item["sha256"])
                      and type(item["mode"]) is int and item["mode"] == 0o755
                      and type(item["size"]) is int and 0 < item["size"] <= 2**20
                      and item["origin"] in ("file", "zip"), "Invalid program record")
        release_order(item["version"])
    require_setup(state["previous"] is None or
                  (state["previous"]["sha256"] != state["active"]["sha256"] and
                   state["previous"]["version"] != state["active"]["version"]),
                  "Invalid rollback selection")


def check_admin_media(path):
    for node in (path, *path.parents):
        st = node.lstat()
        require_setup(st.st_uid == 0 and not st.st_mode & 0o022 and
                      (stat.S_ISREG(st.st_mode) if node == path else stat.S_ISDIR(st.st_mode)),
                      f"Use root-owned media under protected directories. Check {node}")


def sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def create_directory(path):
    if not path.exists():
        path.mkdir(mode=0o755, exist_ok=True)
        sync_directory(path.parent)


def atomic_write(path, data, mode, staging=None):
    import tempfile
    directory = staging or path.parent
    fd, name = tempfile.mkstemp(dir=directory, prefix=".alsblk-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
        os.replace(name, path)
        sync_directory(path.parent)
        if directory != path.parent:
            sync_directory(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def smoke_test(path, item):
    # The same interpreter in isolated mode ignores site customisations and PYTHONPATH.
    check = subprocess.run([sys.executable, "-IBS", str(path), "--auto-version"],
                           capture_output=True, timeout=10, env={"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"})
    expected = f"alsblk {item['version']}\n{safe_text(str(path.resolve()))}\n"
    require_setup(check.returncode == 0 and check.stdout == expected.encode(),
                  f"Identity check failed for {path}", 1)


# The 2.1 installer wrote no receipt. Only its exact release and relative link
# qualify for an explicit upgrade. Never derive a path from an untrusted link.
V21 = dict(version="2.1.0", size=56284, mode=0o755, origin="file",
           sha256="08607b984752c6ffbd88b1b1c6656409cfa11a94c641440af6686377cb6d8d93")


class InstallStore:
    """Only receipt digests select paths. The command link is the sole activation point."""

    def __init__(self, scope, prefix):
        self.scope = scope
        self.owner = 0 if scope == "system" else os.geteuid()
        self.prefix = prefix
        self.command = prefix / "bin/alsblk"
        self.root = prefix / "share/alsblk"
        self.versions = self.root / "versions"
        self.legacy = self.root / (V21["sha256"] + ".py")
        self.legacy_link = "../share/alsblk/" + self.legacy.name
        self.receipt = self.root / "state.json"
        self.journal = self.root / "pending.json"
        self.directories = (prefix, self.command.parent, self.root.parent, self.root, self.versions)

    def payload(self, item):
        return self.versions / item["sha256"] / "alsblk.py"

    def target(self, state):
        return os.path.relpath(self.payload(state["active"]), self.command.parent) if state else None

    def before_link(self, job):
        if "legacy" in job["faults"]:
            return self.legacy_link
        if "command" in job["faults"]:
            return None
        return self.target(job["before"])

    def check_dir(self, path):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return
        require_setup(stat.S_ISDIR(info.st_mode) and info.st_uid == self.owner
                      and not info.st_mode & 0o022, f"Unsafe directory or owner: {path}")

    def read(self, path, maximum, executable=False):
        info = path.lstat()
        permissions = stat.S_IMODE(info.st_mode)
        if executable:
            permissions &= ~0o111
        require_setup(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                      and info.st_uid == self.owner and permissions == 0o644
                      and info.st_size <= maximum, f"Unexpected file, size, owner or permissions: {path}")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            require_setup(os.path.samestat(info, os.fstat(stream.fileno())), f"File changed: {path}")
            data = stream.read(maximum + 1)
        require_setup(len(data) == info.st_size, f"File changed: {path}")
        return data

    def metadata(self, path):
        try:
            data = self.read(path, 16384)
        except FileNotFoundError:
            return None
        try:
            value = json.loads(data, object_pairs_hook=unique_fields)
            require_setup(isinstance(value, dict), f"Invalid receipt: {path}")
            return value
        except (ValueError, RecursionError) as exc:
            raise SetupError(f"Invalid receipt: {path}") from exc

    def write(self, path, value):
        if value is None:
            path.unlink(missing_ok=True)
            sync_directory(path.parent)
        else:
            atomic_write(path, (json.dumps(value, sort_keys=True) + "\n").encode(), 0o644)

    def link(self):
        try:
            info = self.command.lstat()
        except FileNotFoundError:
            return None
        require_setup(stat.S_ISLNK(info.st_mode) and info.st_uid == self.owner and info.st_nlink == 1,
                      f"Unmanaged command: {self.command}")
        return os.readlink(self.command)

    def legacy_bytes(self):
        try:
            data = self.read(self.legacy, V21["size"], executable=True)
        except FileNotFoundError as exc:
            raise SetupError("Missing 2.1 program") from exc
        require_setup(stat.S_IMODE(self.legacy.lstat().st_mode) == V21["mode"]
                      and fingerprint(data) == V21["sha256"], "Changed 2.1 program")
        return data

    def condition(self, item):
        path = self.payload(item)
        self.check_dir(path.parent)
        try:
            # Only missing execute bits can be restored. Never accept extra write access.
            data = self.read(path, item["size"], executable=True)
        except FileNotFoundError:
            return "missing"
        require_setup(len(data) == item["size"] and fingerprint(data) == item["sha256"],
                      f"Content changed: {path}")
        return "ok" if stat.S_IMODE(path.stat().st_mode) == 0o755 else "mode"

    def inspect(self):
        for path in self.directories:
            self.check_dir(path)
        state = self.metadata(self.receipt)
        validate_selection(state)
        pending = self.metadata(self.journal)
        actual = self.link()
        if pending is not None:
            self.validate_pending(pending, state, actual)
            return state, pending, []
        if actual and re.fullmatch(r"\.\./share/alsblk/[0-9a-f]{64}\.py", actual):
            require_setup(not state and actual == self.legacy_link, f"Unrecognised 2.1 link: {self.command}")
            self.legacy_bytes()
            return None, None, ["legacy"]
        require_setup(actual in (None, self.target(state)), f"Unexpected link: {self.command}")
        faults = []
        if state and not actual:
            faults.append("command")
        for item in records(state):
            issue = self.condition(item)
            if issue != "ok":
                faults.append(issue if item == state["active"] else "previous-" + issue)
        return state, None, faults

    def validate_pending(self, job, state, actual):
        require_setup(set(job) == {"id", "action", "before", "after", "phase", "pair", "faults"}
                      and isinstance(job["id"], str) and re.fullmatch("[a-f0-9]{32}", job["id"])
                      and job["phase"] in ("prepared", "waiting", "committed")
                      and job["action"] in ("install", "uninstall", "rollback")
                      and isinstance(job["faults"], list) and (job["faults"] == ["legacy"] or
                      set(job["faults"]) <= {"command", "mode", "missing"}),
                      f"Unknown transaction: {self.journal}", 5)
        before, after = job["before"], job["after"]
        for choice in (before, after, job["pair"]):
            validate_selection(choice)
        if "legacy" in job["faults"]:
            require_setup(job["action"] == "install" and before is None and after and
                          after["previous"] == V21, "Invalid 2.1 transition", 5)
            if job["phase"] != "committed" or os.path.lexists(self.legacy):
                self.legacy_bytes()
        require_setup(state in (before, after) and (before or after) and
                      actual in (self.before_link(job), self.target(after)), "Unexpected change during setup", 5)
        for item in records(before) + records(after):
            self.condition(item)

    def plan(self, action, item, observed):
        state, pending, faults = observed
        if action == "recover":
            if pending:
                return pending["after"] if self.recovery_committed(pending) else pending["before"]
            require_setup(not faults or faults == ["legacy"], "No pending operation. Use --setup repair with exact media.")
            return state
        require_setup(not pending, f"Inspect {self.journal} and run recover --{self.scope}", 5)
        if action == "repair":
            require_setup(state, "Repair needs a managed installation. Inspect status first.")
            return state
        current = state and state["active"]
        if faults == ["legacy"]:
            require_setup(action == "upgrade", f"Confirm this 2.1 installation with upgrade --{self.scope}")
            require_setup(not os.path.lexists(self.payload(V21).parent), "Unowned 2.1 rollback destination")
            current = V21
        elif faults:
            require_setup(action == "install" and item["sha256"] == current["sha256"]
                          and not any(f.startswith("previous-") for f in faults),
                          "Missing command, payload or execute permission. Use --setup repair with exact media.")
        if action in INSTALL_ACTIONS:
            require_setup(action != "upgrade" or current, f"No existing copy at {self.command}. Use install first.")
            if current and current["sha256"] == item["sha256"]:
                require_setup(current["version"] == item["version"], "Version mismatch")
                return state
            for old in records(state):
                require_setup(old["version"] != item["version"] or old["sha256"] == item["sha256"],
                              "Different bytes for the same version")
            require_setup(not current or release_order(item["version"]) > release_order(current["version"]),
                          "Downgrade refused. Use rollback for the previous release.")
            if state and item["sha256"] in [r["sha256"] for r in records(state)]:
                return selection(state["previous"], current)
            dest = self.payload(item)
            require_setup(not os.path.lexists(dest.parent), f"Unowned destination: {dest.parent}")
            return selection(item, current)
        if action == "uninstall":
            return None
        require_setup(state, f"No managed installation at {self.command}")
        if action == "rollback":
            require_setup(state["previous"], "No previous installation")
            return selection(state["previous"], current)
        return state

    def recovery_committed(self, job):
        if job["phase"] == "waiting":
            require_setup(self.scope == "user", "Invalid paired transaction", 5)
            other, pending, faults = InstallStore("system", Path("/usr/local")).inspect()
            require_setup(not pending and faults in ([], ["legacy"]), "Verify and recover --system first, then recover --user", 5)
            return other == job["pair"]
        return job["phase"] == "committed"

    def switch(self, job, target):
        old = self.link()
        allowed = (self.before_link(job), self.target(job["after"]))
        require_setup(old in allowed, f"Changed command: {self.command}", 5)
        temp = self.command.with_name(".alsblk-" + job["id"])
        if os.path.lexists(temp):
            require_setup(temp.is_symlink() and os.readlink(temp) in allowed and temp.lstat().st_uid == self.owner,
                          f"Unexpected temporary file: {temp}", 5)
            temp.unlink()
        if old == target:
            return
        if target is None:
            self.command.unlink()
        else:
            temp.symlink_to(target)
            require_setup(self.link() == old, f"Command changed: {self.command}", 5)
            os.replace(temp, self.command)
        sync_directory(self.command.parent)

    def settle(self, job, *, committed):
        # No recovered or suspect program is executed. A repair can be retried.
        self.validate_pending(job, self.metadata(self.receipt), self.link())
        chosen = job["after"] if committed else job["before"]
        for item in records(chosen):
            issue = self.condition(item)
            require_setup(issue == "ok" or (not committed and issue in job["faults"]
                          and item == chosen["active"]), f"Cannot restore {self.payload(item)}", 5)
        if job["phase"] == "waiting":
            # Persist the peer decision before any cleanup. Another interruption
            # must resume the same choice even if the system copy changes again.
            job["phase"] = "committed" if committed else "prepared"
            self.write(self.journal, job)
        self.switch(job, self.target(chosen) if committed else self.before_link(job))
        self.write(self.receipt, chosen)
        for item in records(job["before"]) + records(job["after"]):
            if item in records(chosen):
                continue
            path = self.payload(item)
            issue = self.condition(item)
            require_setup(issue != "mode", f"Changed permissions: {path}", 5)
            if issue == "ok":
                path.unlink()
                sync_directory(path.parent)
            if path.parent.is_dir() and not any(path.parent.iterdir()):
                path.parent.rmdir()
                sync_directory(self.versions)
        if "legacy" in job["faults"] and committed and os.path.lexists(self.legacy):
            self.legacy_bytes()
            self.legacy.unlink()
            sync_directory(self.root)
        self.write(self.journal, None)

    def stage(self, item, data, *, smoke=True):
        path = self.payload(item)
        if self.condition(item) != "ok":
            require_setup(data is not None and fingerprint(data) == item["sha256"], "Wrong repair media")
            create_directory(path.parent)
            self.check_dir(path.parent)
            # A kill before rename must not strand a file in a digest directory
            # that recovery needs to remove before the next upgrade.
            atomic_write(path, data, item["mode"], staging=self.versions)
        require_setup(self.condition(item) == "ok", "Staging failed", 1)
        if smoke:
            smoke_test(path, item)

    def repair_plan(self, observed, sources, media, data, changes):
        state, _, faults = observed
        missing = {}
        tasks = []
        for item in records(state):
            prefix = "" if item == state["active"] else "previous-"
            path = self.payload(item)
            if prefix + "missing" in faults:
                missing[item["sha256"]] = item
                changes.append(f"Restore {item['version']} at {path}")
            elif prefix + "mode" in faults:
                tasks.append((item, self.read(path, item["size"], executable=True)))
                changes.append(f"Restore execute permissions at {path}")
        # An interrupted retry may supply an already restored file as well.
        selected = {item["sha256"]: item for item in records(state)}
        for path in sources:
            if self.scope == "system":
                check_admin_media(path.absolute())
            raw = program_bytes(path)
            digest = fingerprint(raw)
            item = selected.get(digest)
            require_setup(item and len(raw) == item["size"], f"No recorded program matches {path}")
            if missing.pop(digest, None):
                tasks.append((item, raw))
        if missing:
            raw = data if data is not None else program_bytes(media)
            item = missing.pop(fingerprint(raw), None)
            if item:
                require_setup(len(raw) == item["size"], "Program size differs from the receipt")
                tasks.append((item, raw))
        if missing:
            versions = ", ".join(item["version"] for item in missing.values())
            raise SetupError(f"Need exact alsblk.py for {versions}. Use --source FILE for each missing version.")
        if "command" in faults:
            changes.append(f"Restore the command link at {self.command}")
        return tasks

    def activate(self, job, data):
        if "legacy" in job["faults"]:
            self.stage(V21, self.legacy_bytes())
        state = job["after"]
        if state:
            item = state["active"]
            self.stage(item, data)
        self.switch(job, self.target(state))
        if state:
            require_setup(self.link() == self.target(state) and self.condition(item) == "ok",
                          "Command activation failed", 1)
            smoke_test(self.command, item)

    def apply(self, action, item, data, observed, proposed, peer=None):
        import fcntl
        for path in self.directories:
            create_directory(path)
            self.check_dir(path)
        fd = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise SetupError(f"Another setup is active at {self.root}", 4) from exc
            fresh = self.inspect()
            changed = "Installation changed. Preview again."
            require_setup(fresh == observed, changed, 4)
            before, pending, faults = fresh
            if action == "recover":
                committed = self.recovery_committed(pending)
                require_setup(pending["after" if committed else "before"] == proposed, changed, 4)
                self.settle(pending, committed=committed)
                return
            require_setup(self.plan(action, item, fresh) == proposed, changed, 4)
            if action == "repair":
                # No selection change. Each write restores a recorded file.
                # A retry can safely finish the remaining work.
                for record, raw in data:
                    self.stage(record, raw, smoke=False)
                if "command" in faults:
                    self.command.symlink_to(self.target(before))
                    sync_directory(self.command.parent)
                require_setup(self.inspect() == (before, None, []), "Repair incomplete. Inspect status.", 1)
                return
            # Keep ordinary upgrade journals readable by the 2.2 recovery code.
            job = dict(id=os.urandom(16).hex(), action="install" if action in INSTALL_ACTIONS else action,
                       before=before, after=proposed,
                       phase="prepared", faults=faults, pair=peer[1] if peer else None)
            self.write(self.journal, job)
            try:
                self.activate(job, data)
            except (Exception, KeyboardInterrupt):
                self.settle(job, committed=False)
                raise
            if peer:
                job["phase"] = "waiting"
                self.write(self.journal, job)
                try:
                    peer[0]()
                except SetupError as exc:
                    if exc.code != 5:
                        self.settle(job, committed=False)
                    raise
            job["phase"] = "committed"
            self.write(self.journal, job)
            self.settle(job, committed=True)
        finally:
            os.close(fd)


def setup_options(args):
    action = args[0]
    require_setup(action in SETUP_ACTIONS, "Unknown action. Run --setup for help.", 2)
    flags, sources, pin = set(), [], None
    tokens = iter(args[1:])
    for option in tokens:
        if option == "--sha256" and action in INSTALL_ACTIONS and pin is None:
            pin = next(tokens, "")
            require_setup(re.fullmatch("[0-9a-f]{64}", pin), "Expected program SHA-256", 2)
        elif option == "--source" and action == "repair":
            path = next(tokens, "")
            require_setup(path and not path.startswith("-") and len(sources) < 2,
                          "Use --source FILE for each missing program (at most two)", 2)
            sources.append(Path(path))
        else:
            require_setup(option not in flags, f"Duplicate setup option {option}", 2)
            flags.add(option)
    scopes = flags & {"--user", "--system", "--both"}
    require_setup(len(scopes) <= 1 and flags - scopes <= {"--dry-run", "--apply", "--json"}
                  and not {"--dry-run", "--apply"} <= flags and
                  ("--both" not in flags or action in PAIRED_ACTIONS),
                  f"Invalid options. See --setup {action} --help.", 2)
    return action, next(iter(scopes), "")[2:], pin, sources


def setup_stores():
    stores = {"system": InstallStore("system", Path("/usr/local"))}
    if os.geteuid():
        home = Path(os.environ.get("HOME", ""))
        require_setup(home.is_absolute() and home.resolve() != Path("/"), "HOME must be absolute")
        stores["user"] = InstallStore("user", home.resolve() / ".local")
    return stores


def describe_copy(store, observed=None):
    details = dict(command=str(store.command), owner=store.owner)
    try:
        state, pending, faults = observed if observed is not None else store.inspect()
        details.update(active=V21 if faults == ["legacy"] else state and state["active"],
                       previous=state and state["previous"],
                       pending=pending and pending["action"], faults=faults,
                       integrity="pending" if pending else "legacy" if faults == ["legacy"] else
                       "damaged" if faults else "ok" if state else "absent")
    except (SetupError, OSError, TypeError, ValueError) as exc:
        details.update(integrity="conflict", error=str(exc))
    return details


def describe_change(store, observed, after):
    before, pending, faults = observed
    if not pending and before == after and (not faults or faults == ["legacy"]):
        return []
    changes = []
    if not pending:
        for item in records(after):
            if item not in records(before) or (faults and item == after["active"]):
                changes.append(f"Check or install {store.payload(item)}")

    legacy = "legacy" in (pending["faults"] if pending else faults)
    target = store.legacy_link if legacy and not after else store.target(after)
    changes.append(f"Select {target} at {store.command}" if target else f"Remove {store.command}")
    changes.append(f"Settle {store.receipt} and {store.journal}")
    if legacy and after:
        changes.append(f"Move verified 2.1.0 from {store.legacy} into rollback storage after confirmation")

    candidates = (pending["before"], pending["after"]) if pending else (before,)
    for choice in candidates:
        for item in records(choice):
            if item not in records(after):
                removal = f"Remove {store.payload(item)}"
                if removal not in changes:
                    changes.append(removal)
    return changes


def show_setup(result, stream):
    def line(message):
        print(diagnostic_text(message, stream), file=stream)

    line(f"alsblk {result['action']} ({result['scope']}) - {result['outcome']}")
    if result["action"] == "status" and "invocation" in result:
        line(f"Invoked {result['invocation']} -> {result['program']}")
        line(f"PATH: {result['path'] or 'alsblk not found'}. Check aliases with type -a alsblk.")
    for name, copy in result.get("copies", {}).items():
        active, previous = copy.get("active"), copy.get("previous")
        if result["scope"] in ("user", "system") and name != result["scope"]:
            continue
        line(f"{name}: {copy['command']} (uid {copy['owner']}) {copy['integrity']} "
             f"{active['version'] if active else '-'}  previous {previous['version'] if previous else '-'}")
        if copy.get("integrity") == "damaged":
            line("Needs repair: " + ", ".join(copy["faults"]) + ". Use --setup repair --" + name)
        if copy.get("error") or copy.get("pending"):
            line(copy.get("error") or f"Pending {copy['pending']}")
    fields = ("before", "active", "rollback") if result["outcome"] == "applied" else ("active", "proposed", "rollback")
    for field in fields:
        item = result.get(field)
        if item and not (field == "proposed" and item == result["active"]):
            line(f"{field}: {item['version']}  {item['sha256']} ({item['origin']}, local integrity only)")
    for name in ("changes", "retained", "blockers"):
        for detail in result[name]:
            line(("Keep " if name == "retained" else "") + detail)
    if result["next"]:
        line(result["next"])


def run_system(media, action, other, original, desired, result):
    require_setup(other.inspect() == original, "System copy changed. Preview again.", 4)
    check_admin_media(media)
    print(f"Requesting administrator access for {action} --system", file=sys.stderr)
    command = ["/usr/bin/sudo", "--", "/usr/bin/python3", "-IBS", str(media),
               "--auto-setup", action, "--system", "--apply", "--json"]
    run = subprocess.run(command, stdout=subprocess.PIPE)
    try:
        result["system"] = json.loads(run.stdout)
    except ValueError:
        result["system"] = {"outcome": "unknown"}
    state, pending, faults = other.inspect()
    require_setup(not pending and faults in ([], ["legacy"]), "System outcome uncertain. Inspect both scopes.", 5)
    require_setup(state == desired and run.returncode == 0,
                  "System step failed. Inspect both scopes.", 5 if state == desired else 1)


def invocation_scope(stores, media):
    if media.name == "alsblk.py" and re.fullmatch("[0-9a-f]{64}", media.parent.name):
        return next((key for key, s in stores.items() if s.versions == media.parent.parent), None)
    return None


def setup_status(stores, scope, result):
    scope = scope or invocation_scope(stores, Path(result["program"]))
    result["copies"] = {key: describe_copy(s) for key, s in stores.items()}
    require_setup(scope in stores or not scope, "Run as the intended user")
    result.update(outcome="inspected", scope=scope or "available")
    if scope:
        copy = result["copies"][scope]
        result.update(active=copy.get("active"), integrity=copy["integrity"], rollback=copy.get("previous"),
                      origin=copy["active"]["origin"] if copy.get("active") else None)


def select_scope(action, scope, stores, media):
    writing = action != "verify"
    if writing and not os.geteuid():
        require_setup(scope == "system", "As root, specify --system. Use an ordinary account for --user.")
    if not scope:
        scope = invocation_scope(stores, media)
        if not scope:
            system = stores["system"]
            if "user" in stores and any(os.path.lexists(p) for p in (system.command, system.receipt, system.journal)):
                raise SetupError("System command or state present. Select --user or --system explicitly.", 4)
            scope = "user" if "user" in stores else "system"
    require_setup(scope != "user" or "user" in stores, "Run as the intended user")
    require_setup(not writing or scope != "system" or not os.geteuid(),
                  "Run trusted media as administrator with --system")
    return scope


def program_bytes(path):
    require_setup(path.is_file() and path.stat().st_size <= 2**20, f"Invalid program file: {path}")
    with path.open("rb") as stream:
        data = stream.read(2**20 + 1)
    require_setup(len(data) <= 2**20, f"Program too large: {path}")
    return data


def read_media(media, data, pin):
    origin = "file" if data is None else "zip"
    if data is None:
        data = program_bytes(media)
    require_setup(declares_version(data), "Program changed during startup. Preview again.")
    item = dict(version=VERSION, sha256=fingerprint(data), size=len(data), mode=0o755, origin=origin)
    validate_selection(selection(item))
    require_setup(not pin or pin == item["sha256"], "Program SHA-256 mismatch")
    return item, data


def confirmed(args, result):
    result["outcome"] = "preview"
    if "--dry-run" in args:
        return False
    if "--apply" not in args:
        if "--json" in args or not (sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()):
            return False
        show_setup(result, sys.stderr)
        print("Apply these changes? [y/N] ", file=sys.stderr, end="", flush=True)
        if sys.stdin.readline().strip().lower() not in ("y", "yes"):
            result["outcome"] = "declined"
            return False
    return True


def execute_setup(args, result, data, media):
    import shutil
    action, scope, pin, sources = setup_options(args)
    explicit_scope = bool(scope)
    stores = setup_stores()
    result.update(action=action, scope=scope, invocation=sys.argv[0], program=str(media),
                  path=shutil.which("alsblk"))
    if action == "status":
        return setup_status(stores, scope, result)
    scope = select_scope(action, scope, stores, media)
    both = scope == "both"
    result.update(scope=scope)
    store = stores["user" if both else scope]
    if action != "verify" and scope in ("both", "system"):
        if both:
            result["next"] = (f"Alternatively run {action} --user, then {action} --system as administrator "
                              "from protected media.")
            require_setup(data is None and Path("/usr/bin/sudo").is_file(), "Use the trusted extracted setup for --both")
        check_admin_media(media)
    observed = store.inspect()
    system = stores["system"].inspect() if both else None
    result["copies"] = {key: describe_copy(s, observed if s is store else system) for key, s in stores.items()}
    state, pending, faults = observed
    item = None
    if action in INSTALL_ACTIONS:
        item, data = read_media(media, data, pin)
        result["origin"] = item["origin"]
    if action == "upgrade" and faults == ["legacy"]:
        require_setup(explicit_scope, "To upgrade 2.1, confirm ownership with --user or --system")
    copy = result["copies"][store.scope]
    result.update(active=copy["active"], integrity=copy["integrity"])
    proposed = store.plan(action, item, observed)
    restoring_legacy = pending and "legacy" in pending["faults"] and proposed is None
    result.update(proposed=V21 if restoring_legacy else proposed and proposed["active"],
                  rollback=proposed and proposed["previous"])
    if not item and state:
        result["origin"] = state["active"]["origin"]
    if action == "verify":
        result["outcome"] = "verified"
        return
    changes = result["changes"]
    if action == "repair":
        data = store.repair_plan(observed, sources, media, data, changes)
    else:
        changes.extend(describe_change(store, observed, proposed))
    modify = bool(changes)
    peer = None
    if both:
        other = stores["system"]
        desired = other.plan(action, item, system)
        secondary = describe_change(other, system, desired)
        if secondary:
            changes.append("Request administrator access with sudo for the system step")
            changes.extend(secondary)
            peer = (lambda: run_system(media, action, other, system, desired, result), desired)
    result["retained"] = ["settings, shell profiles and other commands"]
    if proposed and proposed["previous"]:
        result["retained"].append(str(store.payload(proposed["previous"])))
    result["next"] = ""
    if result["path"] != str(store.command) and proposed:
        result["next"] = f"Check PATH and run {store.command} --about"
    if not changes:
        result["outcome"] = "unchanged"
        if action == "upgrade":
            result["next"] = "This local release is already selected. For a newer one, run its file or ZIP."
        return
    if action in INSTALL_ACTIONS:
        ancestor = next(p for p in (store.root, *store.root.parents) if p.is_dir())
        staging = len(data) + (V21["size"] if faults == ["legacy"] else 0)
        require_setup(shutil.disk_usage(ancestor).free >= staging + 65536, "Insufficient free space", 1)
    if not confirmed(args, result):
        return
    if item and item["origin"] == "file":
        require_setup(media.read_bytes() == data, "Installation file changed. Preview again.", 4)
    if peer:
        require_setup(other.inspect() == system, "System copy changed. Preview again.", 4)
    try:
        if modify:
            store.apply(action, item, data, observed, proposed, peer)
        elif peer:
            peer[0]()
    except (SetupError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        if os.path.lexists(store.journal) and not (isinstance(exc, SetupError) and exc.code == 4):
            raise SetupError(f"{exc}. Unsettled operation at {store.journal}", 5) from exc
        raise
    result["copies"] = {key: describe_copy(s) for key, s in stores.items()}
    current = result["copies"][store.scope]
    result.update(outcome="applied", before=result["active"], active=current.get("active"),
                  integrity=current["integrity"])


def maintenance(args, data=None, media=None):
    if not args or args in (["-h"], ["--help"]):
        setup_help()
        return 0
    if len(args) == 2 and args[0] in SETUP_ACTIONS and args[1] in ("-h", "--help"):
        setup_help(args[0])
        return 0
    result = dict(schema=1, action=args[0], outcome="blocked", scope="", active=None, proposed=None,
                  integrity="unknown", origin=None, changes=[], retained=[], blockers=[], next="")
    code = 0
    try:
        execute_setup(args, result, data, media or Path(__file__).resolve())
    except KeyboardInterrupt:
        result.update(outcome="interrupted", next="Check status before retrying.")
        code = 130
    except (SetupError, OSError, ValueError, TypeError, subprocess.TimeoutExpired) as exc:
        code = exc.code if isinstance(exc, SetupError) else 1
        result.update(outcome="blocked" if code in (2, 3, 4, 5) else "failed")
        result["blockers"].append(str(exc))
        if code == 5:
            result["next"] = "Inspect status, then recover the affected scope from trusted media."
    if "--json" in args:
        print(json.dumps(result, ensure_ascii=True))
    else:
        show_setup(result, sys.stderr if code else sys.stdout)
    return code


def main(argv: list[str]) -> int:
    if os.environ.get("LSBLK_AUTO_ACTIVE") == GUARD:
        raise RuntimeError("recursive backend invocation; ALSBLK_REAL must identify native lsblk")
    if argv:
        first = argv[0]
        mode = COMPATIBILITY.get(first, first)
        if mode == "--setup":
            return maintenance(argv[1:])
        if mode == "--native":
            return exec_native(resolve_lsblk(), argv[1:])
        elif mode.partition("=")[0] in SNAPSHOT_OPTIONS:
            argv = ["--auto", *argv]
        elif first in COMPATIBILITY:
            argv = [mode, *argv[1:]]
        elif mode not in COMPATIBILITY.values() and mode != "--auto" and not mode.startswith("--auto-"):
            return exec_native(resolve_lsblk(), argv)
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
