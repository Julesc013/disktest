"""Bounded advisory inventory and conservative internal-selector observations.

No row authorizes a target. This common runtime currently owns only the
code-defined stock and kernel routes; the optional external-provider launcher
has a distinct process-tree custody contract.
"""
import os
from pathlib import Path
import re
import shutil
import stat

from . import command_output
from . import constants
from . import control_state
from . import runtime_errors
from . import text_formatting
from . import value_parsing


STOCK_ARGV = ("lsblk", "--output", "NAME,SIZE,TYPE")
MAX_ROWS = 256
MAX_NODES = 4096
NUMBER = re.compile(r"[0-9]{1,10}:[0-9]{1,10}")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+!/-]{0,255}")


def bounded_text(path, limit=8192):
    """Read a bounded kernel attribute, not the device node."""
    try:
        with path.open("r", encoding="ascii", errors="strict") as stream:
            value = stream.read(limit + 1)
        return value.strip() if len(value) <= limit else None
    except (OSError, UnicodeError):
        return None


def kernel_snapshot(root=Path("/sys/class/block")):
    """Metadata only, in a supervised local-I/O callback in production.

    Classifies whole kernel nodes, not physical drives. A missing/truncated
    field stays unknown; no block device is opened or inspected here.
    """
    rows = []
    complete = True
    observed = 0
    with os.scandir(str(root)) as entries:
        for entry in entries:
            observed += 1
            if observed > MAX_NODES:
                complete = False
                break
            item = root / entry.name
            raw = bounded_text(item / "uevent")
            if raw is None:
                complete = False
                continue
            fields = {}
            invalid = False
            for line in raw.splitlines():
                key, sep, value = line.partition("=")
                if not sep or key in fields:
                    invalid = True
                    break
                fields[key] = value
            if invalid or fields.get("DEVTYPE") not in ("disk", "partition"):
                complete = False
                continue
            if fields["DEVTYPE"] != "disk":
                continue
            number = fields.get("MAJOR", "") + ":" + fields.get("MINOR", "")
            name = fields.get("DEVNAME", "")
            if (NUMBER.fullmatch(number) is None or NAME.fullmatch(name) is None or
                    any(part in ("", ".", "..") for part in name.split("/"))):
                complete = False
                continue
            if len(rows) >= MAX_ROWS:
                complete = False
                break
            sectors = bounded_text(item / "size", 32) or ""
            size = int(sectors) * 512 if re.fullmatch(r"[0-9]{1,20}", sectors) else 0
            if size > (1 << 64) - 1:
                size = 0
            sequence = bounded_text(item / "diskseq", 32) or ""
            if not re.fullmatch(r"[0-9]{1,20}", sequence):
                sequence = ""
            rows.append({"path": "/dev/" + name, "major_minor": number, "size": size,
                         "serial": "", "model": "", "wwn": "",
                         "transport": "unknown", "diskseq": sequence,
                         "use": "kernel whole node; type/current use unknown; fresh independent discovery required"})
    rows.sort(key=lambda row: row["path"])
    # Duplicated node identities are not reliable choices.
    if len({row["major_minor"] for row in rows}) != len(rows) or len({row["path"] for row in rows}) != len(rows):
        raise runtime_errors.CheckError("Kernel inventory contains duplicated node identities")
    return {"rows": rows, "complete": complete, "observed_nodes": min(observed, MAX_NODES)}


def check_session(runner, ui):
    control_state._raise_if_session_stopped(runner)
    if getattr(runner, "active", None) is not None or getattr(runner, "blocked_reason", "") or ui.audit_failed:
        raise runtime_errors.SupervisionError("Advisory inventory cannot proceed with unresolved activity or evidence delivery")


def settled_result(result, runner, ui):
    """A failed status/deadline alone does not establish worker settlement."""
    check_session(runner, ui)
    if result.actor_state != "terminated" or result.cleanup_causes:
        raise runtime_errors.SupervisionError("Inventory actor custody is unresolved; no replacement or target work is permitted")
    if result.skipped or (result.interrupted and not result.timed_out) or result.stop_kind not in ("", "timeout"):
        raise runtime_errors.SessionStopped("Inventory was interrupted; no target work was approved")
    if bool(result.timed_out) != (result.stop_kind == "timeout"):
        raise runtime_errors.SupervisionError("Inventory timeout has inconsistent terminal evidence")
    return not (result.returncode or result.interrupted or result.timed_out or result.truncated)


def basic_observation(runner, ui, timeout, purpose):
    """Even optional kernel reads must settle before any later command."""
    check_session(runner, ui)
    try:
        snapshot = runner.local_io("Read bounded kernel inventory", kernel_snapshot, timeout=timeout)
    except (runtime_errors.Cancelled, runtime_errors.SupervisionError, runtime_errors.AuthorityConflict, runtime_errors.TargetStateStop):
        raise
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        check_session(runner, ui)
        ui.event("inventory.kernel", {"purpose": purpose, "status": "unavailable",
                 "reason": text_formatting.safe_text(str(exc))[:1000]}, "debug")
        return None
    check_session(runner, ui)
    ui.event("inventory.kernel", {"purpose": purpose, "status": "completed", **snapshot}, "debug")
    return snapshot


def stock_executable():
    """Resolve only the code-owned system utility; root never trusts user paths."""
    found = shutil.which("lsblk", path=constants.SAFE_PATH)
    if not found:
        return None
    path = Path(found).absolute()
    if os.geteuid() != 0:
        return str(path)
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            return None
        for item in (path, resolved):
            for component in (item,) + tuple(item.parents):
                info = component.lstat()
                if info.st_uid != 0:
                    return None
                if not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022:
                    return None
        return str(resolved)
    except (OSError, RuntimeError):
        return None


def show_advisory(config, runner, ui, *, human_terminal):
    """Common invocation prelude after journal establishment, before selection."""
    requested = config.inventory_mode
    effective = requested
    if requested == "auto":
        effective = "stock" if config.interactive and not config.device and human_terminal else "none"
    ui.event("inventory.request", {"requested": requested, "effective": effective, "origin": config.inventory_origin,
             "timeout_seconds_per_route": config.inventory_timeout,
             "simulated": bool(runner.simulated), "authorization": False,
             "adaptive_custom_shared_custody": False}, "debug")
    if effective == "none":
        return
    check_session(runner, ui)
    ui.section("Advisory drive inventory — does not select a target")
    if runner.simulated:
        device = runner.device
        ui.text("SYNTHETIC only: %s | %s | %s" %
                (device.path, text_formatting.readable_bytes(device.size), device.model))
        ui.event("inventory.terminal", {"provider": "synthetic", "status": "completed",
                 "actual_native_commands": False, "authorization": False})
        return
    if effective == "stock":
        executable = stock_executable()
        if executable is not None and runner.available(executable):
            argv = [executable] + list(STOCK_ARGV[1:])
            ui.text("Stock lsblk listing; the internal selector checks devices independently.", role="secondary")
            ui.event("inventory.attempt", {"provider": "stock", "argv": argv,
                     "deadline_seconds": config.inventory_timeout, "stdin": "closed"}, "debug")
            # This is a short observation, not a workload pause/resume route.
            # Native custody still waits for actual settlement if a kernel task
            # cannot be stopped; reducing the signal grace is not proof of exit.
            previous = runner.interactive, runner.cancel_grace, runner.kill_grace
            runner.interactive, runner.cancel_grace, runner.kill_grace = False, 0.5, 1.5
            try:
                result = runner.run(argv, timeout=config.inventory_timeout,
                                    display=False, announce=False)
                success = settled_result(result, runner, ui)
            except (runtime_errors.CheckError, OSError, ValueError) as exc:
                if not ui.audit_failed:
                    ui.event("inventory.terminal", {"provider": "stock", "status": "stopped",
                             "reason": text_formatting.safe_text(str(exc))[:1000],
                             "authorization": False}, "debug")
                raise
            finally:
                runner.interactive, runner.cancel_grace, runner.kill_grace = previous
            ui.event("inventory.terminal", {"provider": "stock", "status": "completed" if success and result.stdout.strip() else "unavailable",
                     "command_id": result.provenance.command_id if result.provenance else "",
                     "returncode": result.returncode, "timed_out": result.timed_out,
                     "actor_state": result.actor_state, "capture_truncated": result.truncated,
                     "authorization": False}, "debug")
            if success and result.stdout.strip():
                # Detailed projections already received the exact native stream.
                if not ui.detailed:
                    ui.raw(result.stdout + ("" if result.stdout.endswith("\n") else "\n"), log=False)
                    if result.stderr:
                        ui.raw(result.stderr + ("" if result.stderr.endswith("\n") else "\n"), log=False)
                return
        else:
            ui.event("inventory.terminal", {"provider": "stock", "status": "not-launched",
                     "reason": "system lsblk unavailable or not trusted", "authorization": False}, "debug")
        ui.text("Stock inventory unavailable; trying bounded kernel metadata.", role="warning")
    snapshot = basic_observation(runner, ui, config.inventory_timeout, "advisory")
    if snapshot is None:
        ui.text("Advisory inventory unavailable. Exact target selection remains independently checked.", role="warning")
        return
    ui.text("Basic kernel inventory — whole block nodes, names and sizes only.", role="secondary")
    for row in snapshot["rows"]:
        ui.field(row["path"], text_formatting.readable_bytes(row["size"]) if row["size"] else "capacity unknown")
    if not snapshot["complete"]:
        ui.text("Kernel inventory is incomplete or reached its bounds; omitted devices are unknown.", role="warning")


SELECTOR_COLUMNS = (
    "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,MOUNTPOINTS,WWN",
    "NAME,MAJ:MIN,TYPE,SIZE,MOUNTPOINT",
)


def selector_rows(document):
    """Parse one bounded native selector snapshot in a single postorder walk."""
    if not isinstance(document, dict) or not isinstance(document.get("blockdevices"), list):
        raise runtime_errors.CheckError("Internal inventory has a malformed device list")
    rows, seen = [], set()
    nodes_seen = 0

    def visit(node, depth):
        nonlocal nodes_seen
        nodes_seen += 1
        if nodes_seen > MAX_NODES or depth > 64:
            raise runtime_errors.CheckError("Internal inventory exceeds the bounded selector")
        if not isinstance(node, dict):
            raise runtime_errors.CheckError("Internal inventory contains a non-object entry")
        children = node.get("children", [])
        if not isinstance(children, list):
            raise runtime_errors.CheckError("Internal inventory has malformed child topology")
        points = node.get("mountpoints")
        if "mountpoints" in node and isinstance(points, list) and all(
                point is None or isinstance(point, str) for point in points):
            mount_known, mounted = True, any(points)
        elif "mountpoints" not in node and "mountpoint" in node and (
                node["mountpoint"] is None or isinstance(node["mountpoint"], str)):
            mount_known, mounted = True, bool(node["mountpoint"])
        else:
            mount_known, mounted = False, False
        for child in children:
            child_known, child_mounted = visit(child, depth + 1)
            mount_known = mount_known and child_known
            mounted = mounted or child_mounted
        if node.get("type") != "disk":
            return mount_known, mounted
        path, number = node.get("name"), node.get("maj:min")
        if (not isinstance(path, str) or not path.startswith("/dev/") or
                NAME.fullmatch(path[5:]) is None or
                any(part in ("", ".", "..") for part in path[5:].split("/")) or
                not isinstance(number, str) or NUMBER.fullmatch(number) is None):
            raise runtime_errors.CheckError("Internal inventory lacks an exact block path/device number")
        if number in seen:
            raise runtime_errors.CheckError("Internal inventory repeats a whole-node device identity; use independent metadata")
        seen.add(number)
        if len(rows) >= MAX_ROWS:
            raise runtime_errors.CheckError("Internal inventory exceeds the bounded selector; use an exact path")
        size = value_parsing.exact_int(node.get("size"))
        if size is None and isinstance(node.get("size"), str) and re.fullmatch(r"[0-9]{1,20}", node["size"]):
            size = int(node["size"])
        if size is None or not 0 <= size <= (1 << 64) - 1:
            size = 0
        use = ("mounts reported; requires resolution" if mounted else
               "no mounts reported; other use not yet audited" if mount_known else
               "mount observations unknown; requires resolution")
        if node.get("ro") in (True, 1):
            use += "; read-only"
        def field(key):
            value = node.get(key)
            return value.strip() if isinstance(value, str) and len(value) <= 2000 else ""
        rows.append({"path": path, "major_minor": number, "size": size,
                     "model": field("model"), "serial": field("serial"), "wwn": field("wwn"),
                     "transport": field("tran") or "unknown", "diskseq": "", "use": use})
        return mount_known, mounted

    for node in document["blockdevices"]:
        visit(node, 0)
    return sorted(rows, key=lambda row: row["path"])


def selector_inventory(runner, ui):
    """Prefer native structured data; fallback exposes only kernel observations."""
    check_session(runner, ui)
    executable = stock_executable()
    if executable is not None and runner.available(executable):
        for index, columns in enumerate(SELECTOR_COLUMNS):
            with ui.inspection():
                result = runner.run([executable, "--bytes", "--json", "--paths", "--output", columns],
                                    timeout=15, display=False, announce=False)
            okay = settled_result(result, runner, ui)
            if not okay:
                if (index == 0 and result.returncode > 0 and not result.timed_out and
                        not result.interrupted and not result.truncated and
                        re.search(r"unknown column[^\n]*(?:MOUNTPOINTS|WWN|MODEL|SERIAL|TRAN|KNAME|RO)",
                                  result.stderr + result.stdout, re.I)):
                    ui.text("Older lsblk columns unavailable; trying reduced, independently checked selector fields.", role="secondary")
                    continue
                break
            try:
                rows = selector_rows(command_output.parse_json(result))
            except (runtime_errors.CheckError, ValueError) as exc:
                ui.text("Native selector observations unavailable: " + str(exc), role="warning")
                break
            epochs = runner.local_io("Read internal selector instance identities", lambda: {
                row["major_minor"]: bounded_text(Path("/sys/dev/block") / row["major_minor"] / "diskseq", 32)
                for row in rows})
            check_session(runner, ui)
            for row in rows:
                epoch = epochs.get(row["major_minor"]) or ""
                row["diskseq"] = epoch if re.fullmatch(r"[0-9]{1,20}", epoch) else ""
            ui.event("inventory.selector", {"source": "lsblk-json", "rows": len(rows),
                     "reduced_columns": bool(index), "authorization": False}, "debug")
            return rows
    snapshot = basic_observation(runner, ui, 5.0, "internal-selector")
    if snapshot is None:
        raise runtime_errors.CheckError("Internal target list is unavailable; use an exact path for fresh discovery")
    ui.text("Using kernel-only selector rows; device type, identity and current use require fresh independent discovery.", role="warning")
    if not snapshot["complete"]:
        ui.text("Kernel selector is incomplete; omitted devices are unknown. You may enter an exact path.", role="warning")
    return snapshot["rows"]
