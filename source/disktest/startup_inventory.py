"""Bounded advisory inventory and conservative internal-selector observations.

No row authorizes a target. Optional external providers run through shared,
bounded descendant custody without the engine's elevated storage authority.
Stock and kernel observations keep their existing independent contracts.
"""
import base64
import os
import time
from pathlib import Path
import re
import shutil
import stat

from . import command_output
from . import constants
from . import control_state
from . import models
from . import runtime_errors
from . import text_formatting
from . import value_parsing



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
                         "eligible": False, "use": "kernel whole node; type/current use unknown; fresh independent discovery required"})
    rows.sort(key=lambda row: row["path"])
    # Duplicated node identities are not reliable choices.
    if len({row["major_minor"] for row in rows}) != len(rows) or len({row["path"] for row in rows}) != len(rows):
        raise runtime_errors.CheckError("Kernel inventory contains duplicated node identities")
    return {"rows": rows, "complete": complete, "observed_nodes": min(observed, MAX_NODES)}


def check_session(runner, ui):
    control_state._raise_if_session_stopped(runner)
    if (getattr(runner, "active", None) is not None or getattr(runner, "internal_actor", None) is not None or
            getattr(runner, "advisory_actor", None) is not None or getattr(runner, "blocked_reason", "") or ui.audit_failed):
        raise runtime_errors.SupervisionError("Advisory inventory cannot proceed with unresolved activity or evidence delivery")



def continue_after_settled_pause(config, runner, ui, human_terminal):
    """A deferred Ctrl+C cannot silently launch another provider or selector.

    Local-I/O supervision may keep a pause pending until its bounded owner
    returns. Only this settled, evidence-complete boundary can offer a fresh
    continuation. A lost receipt, termination request or unknown actor remains
    a stop; it cannot be reset here. Yes skips further advisory routes, not
    authoritative discovery, work-order review or Start.
    """
    check_session(runner, ui)
    mailbox = getattr(runner, "control", control_state.CONTROL_MAILBOX)
    if not mailbox.consume_pause():
        return False
    if not config.interactive or not human_terminal:
        raise runtime_errors.SessionStopped("Inventory interrupted; no interactive continuation is available")
    ui.text("Advisory activity has settled. No target was selected and no workload was approved.", role="warning")
    choice = ui.question("Continue to independent target selection", "no", ("yes", "no"),
                         escape_value="no", help_text="Yes skips remaining advisory routes and opens fresh independent target selection. No ends this run without selecting a target.")
    check_session(runner, ui)
    ui.event("inventory.continuation", {"actor_state": "terminated", "choice": choice,
             "next": "independent-selection" if choice == "yes" else "stop",
             "authorization": False}, "debug")
    if choice != "yes":
        raise runtime_errors.SessionStopped("Operator declined continuation after advisory inventory interruption")
    return True


def settled_result(result, runner, ui, *, stock_continuation=False):
    """A failed status/deadline alone does not establish worker settlement."""
    check_session(runner, ui)
    if result.actor_state != "terminated" or result.cleanup_causes:
        raise runtime_errors.SupervisionError("Inventory actor custody is unresolved; no replacement or target work is permitted")
    deferred_stock_interrupt = (stock_continuation and not result.skipped and not result.truncated and
        not result.timed_out and result.interrupted and
        result.stop_kind == "operator-interruption" and
        result.stop_details.get("stock_advisory_continuation_signal") == "SIGINT" and
        runner.control.pause_pending)
    if deferred_stock_interrupt:
        return False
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


def ordinary_provider_context():
    """Resolve an ordinary account in the bounded helper, never as authority.

    A sudo hint only narrows the account chosen for an advisory subprocess.
    Direct root has no implied ordinary account. External code cannot acquire
    root via this route or inherit the engine's privileged descriptors.
    """
    import pwd
    from . import inventory_custody
    identity = None
    if os.geteuid() == 0:
        uid = os.environ.get("SUDO_UID", "")
        if not re.fullmatch(r"[1-9][0-9]{0,9}", uid):
            raise inventory_custody.InventoryUnavailable("No ordinary account; elevated external advisory launch refused")
        try:
            account = pwd.getpwuid(int(uid))
        except (KeyError, OverflowError) as exc:
            raise inventory_custody.InventoryUnavailable("Unknown ordinary account") from exc
        if account.pw_uid <= 0 or account.pw_gid <= 0 or os.environ.get("SUDO_USER", account.pw_name) != account.pw_name:
            raise inventory_custody.InventoryUnavailable("Invalid ordinary account")
        identity = (account.pw_uid, account.pw_gid)
    else:
        try:
            account = pwd.getpwuid(os.geteuid())
        except KeyError as exc:
            raise inventory_custody.InventoryUnavailable("Unknown ordinary account") from exc
    home = account.pw_dir
    if not os.path.isabs(home):
        raise inventory_custody.InventoryUnavailable("Ordinary account has no absolute home")
    environment = {"HOME": home, "USER": account.pw_name, "LOGNAME": account.pw_name,
                   "PATH": os.path.join(home, ".local/bin") + ":" + constants.SAFE_PATH,
                   "LC_ALL": "C", "TERM": "dumb", "DISKTEST_LAUNCH_DEPTH": "1",
                   "DISKTEST_ADVISORY_NESTED": "1"}
    return identity, environment


def external_command(config, effective):
    if effective == "adaptive":
        return config.inventory_argv if config.inventory_origin == "launcher managed Adaptive" else ("lsblk-auto",)
    return config.inventory_argv


def external_receipt(argv, seconds):
    """Called only by Runner's isolated local-I/O worker."""
    from . import inventory_custody
    if (not argv or ("/" in argv[0] and not os.path.isabs(argv[0])) or
            os.path.basename(argv[0]) in ("disktest", "run.py", "disktest.py", "disktest.pyz", "disktest-inventory", "launcher.py")):
        return {"status": "not-launched", "returncode": 127, "launched": False, "settled": True,
                "truncated": False, "reason": "No usable, nonrecursive literal provider executable",
                "streams": {"stdout": "", "stderr": ""}}
    try:
        identity, environment = ordinary_provider_context()
        with inventory_custody.InventorySupervisor(seconds) as supervisor:
            return supervisor.run_capture(argv, seconds, environment, identity)
    except inventory_custody.InventoryUnavailable as exc:
        return {"status": "not-launched", "returncode": 127, "launched": False, "settled": True,
                "truncated": False, "reason": str(exc), "streams": {"stdout": "", "stderr": ""}}
    except inventory_custody.InventoryCancelled as exc:
        raise runtime_errors.SessionStopped("Inventory cancelled before provider launch") from exc
    except inventory_custody.UnknownActivity as exc:
        raise runtime_errors.SupervisionError(str(exc)) from exc


def show_external(config, runner, ui, effective):
    argv = list(external_command(config, effective))
    if not argv:
        ui.event("inventory.terminal", {"provider": effective, "status": "not-launched",
                 "reason": "No configured literal command", "authorization": False}, "debug")
        return False
    began = time.monotonic()
    provenance = runner.command_started(argv)
    command_id = provenance.command_id
    runner.advisory_actor = {"kind": "Advisory provider", "activity_id": command_id, "label": effective,
        "state": "awaiting settled descendant receipt", "summary": "ordinary account only; no target authority",
        "began_monotonic": began, "observed_monotonic": began, "pid": None}
    try:
        ui.event("inventory.attempt", {"provider": effective, "argv": argv, "command_id": command_id,
                 "deadline_seconds": config.inventory_timeout, "stdin": "closed",
                 "authority": "ordinary account only", "authorization": False}, "debug")
    except BaseException as exc:
        runner.advisory_actor = None
        runner.record_unlaunched(provenance, exc, "advisory-subtree")
        raise
    try:
        receipt = runner.local_io("Supervise " + effective + " advisory provider",
            lambda: external_receipt(argv, config.inventory_timeout), timeout=config.inventory_timeout + 4.0)
        if (not isinstance(receipt, dict) or receipt.get("settled") is not True or
                receipt.get("status") not in ("completed", "failed", "not-launched", "timeout", "cancelled", "output-limit") or
                type(receipt.get("returncode")) is not int or type(receipt.get("launched")) is not bool or
                type(receipt.get("truncated")) is not bool or not isinstance(receipt.get("streams"), dict) or
                set(receipt["streams"]) != {"stdout", "stderr"}):
            raise runtime_errors.SupervisionError("Advisory provider receipt is incomplete or inconsistent")
        status = receipt["status"]
        if ((status == "not-launched") != (not receipt["launched"]) or
                (status == "completed") != (receipt["returncode"] == 0) or
                (status == "completed" and receipt["truncated"])):
            raise runtime_errors.SupervisionError("Advisory provider receipt has contradictory outcomes")
        raw = {name: base64.b64decode(value, validate=True) for name, value in receipt["streams"].items()}
        if sum(map(len, raw.values())) > 256 * 1024:
            raise runtime_errors.SupervisionError("Provider capture exceeds its declared bound")
    except (runtime_errors.CheckError, OSError, ValueError, TypeError, KeyError) as exc:
        runner.blocked_reason = "External inventory custody or terminal receipt unresolved: " + str(exc)
        runner.advisory_actor.update(state="unresolved", summary=str(exc), observed_monotonic=time.monotonic())
        try:
            runner.command_finished(models.CommandResult(argv, 125,
                elapsed=time.monotonic() - began, interrupted=isinstance(exc, runtime_errors.Cancelled),
                stop_kind="supervisor-error", actor_state="unobserved",
                cleanup_causes=[{"kind": "provider-custody-unconfirmed", "message": str(exc)}]), provenance)
        except BaseException:
            pass  # The original unresolved custody reason remains controlling.
        try:
            ui.event("inventory.terminal", {"provider": effective, "status": "unresolved",
                     "command_id": command_id, "authorization": False, "reason": str(exc)}, "debug")
        except BaseException:
            pass
        if isinstance(exc, runtime_errors.Cancelled):
            raise
        raise runtime_errors.SupervisionError(runner.blocked_reason) from exc
    runner.advisory_actor = None
    result = models.CommandResult(argv, receipt["returncode"],
        stdout=raw["stdout"].decode("utf-8", "replace"), stderr=raw["stderr"].decode("utf-8", "replace"),
        elapsed=time.monotonic() - began, actor_state="terminated",
        truncated=receipt["truncated"], skipped=not receipt["launched"],
        interrupted=status in ("cancelled", "timeout"), timed_out=status == "timeout",
        stop_kind={"timeout": "timeout", "cancelled": "operator-interruption"}.get(status, ""),
        process_model="advisory-subtree")
    try:
        for name in ("stdout", "stderr"):
            ui.events.native_bytes(command_id, name, raw[name])
            ui.events.close_stream(command_id, name, complete=not receipt["truncated"])
        runner.command_seconds += result.elapsed
        runner.history.append(list(argv))
        runner.command_finished(result, provenance)
        ui.event("inventory.terminal", {"provider": effective, "status": status,
                 "command_id": command_id, "returncode": result.returncode,
                 "launched": receipt["launched"], "actor_state": result.actor_state,
                 "capture_truncated": result.truncated, "reason": receipt.get("reason", ""),
                 "listing_usable": status == "completed" and bool(result.stdout.strip()),
                 "authorization": False}, "debug")
        check_session(runner, ui)
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        runner.blocked_reason = "External inventory evidence delivery failed: " + str(exc)
        if ui.events.has_open_command(command_id):
            result.truncated = True
            result.cleanup_causes.append({"kind": "evidence-delivery-failure", "message": str(exc)})
            try:
                runner.command_finished(result, provenance)
            except BaseException:
                pass  # Never replace the original output/evidence failure.
        raise
    if status == "cancelled":
        raise runtime_errors.SessionStopped("Advisory provider cancelled; no target work was approved")
    if status != "completed" or not result.stdout.strip():
        reason = text_formatting.safe_text(str(receipt.get("reason", "")))[:300]
        ui.text("Advisory provider %s: %s%s. Owned activity has settled; no target was selected." %
                (effective, status if status != "completed" else "empty listing",
                 " (" + reason + ")" if reason else ""), role="warning")
        return False
    for value in (result.stdout, result.stderr):
        if value:
            show_listing(ui, value)
    return True


def native_listing_candidates(width):
    """Only supported-column profiles, widest first; no new target authority."""
    return [columns for threshold, columns in constants.STOCK_INVENTORY_PROFILES if width >= threshold]


def show_listing(ui, text):
    # The native byte stream is already present in Verbose/Debug. Concise and
    # Normal receive the same once-only human table from the captured result.
    if text:
        ui.record(text + ('' if text.endswith('\n') else '\n'), 'display', role='normal',
                  layout='raw', minimum='concise', event_fields={'maximum': 'normal'})


def stock_listing(executable, config, runner, ui, human_terminal):
    ui._refresh_terminal()
    width = ui.width if human_terminal else 100
    deadline = time.monotonic() + config.inventory_timeout
    supports_width = True
    previous = runner.interactive, runner.cancel_grace, runner.kill_grace, runner._settled_stock_interrupt
    runner.interactive, runner.cancel_grace, runner.kill_grace = False, 0.5, 1.5
    runner._settled_stock_interrupt = bool(config.interactive and human_terminal)
    try:
        for columns in native_listing_candidates(width):
            # A native version may lack --width. Retry its syntax once, not
            # a quota of unrelated questions. Unknown columns try a smaller
            # profile. No timeout, access or custody failure is a syntax hint.
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                argv = [executable, '--output', columns] + (['--width', str(width)] if supports_width else [])
                ui.event('inventory.attempt', {'provider':'stock', 'argv':argv,
                         'deadline_seconds':remaining, 'stdin':'closed', 'authorization':False}, 'debug')
                result = runner.run(argv, timeout=remaining, display=False, announce=False)
                # Every actually attempted native listing must retain a terminal
                # provider disposition, including a stopped or unresolved actor.
                # Recording the result cannot authorize a replacement.
                terminal = {'provider': 'stock',
                            'command_id': result.provenance.command_id if result.provenance else '',
                            'returncode': result.returncode, 'timed_out': result.timed_out,
                            'actor_state': result.actor_state, 'capture_truncated': result.truncated,
                            'authorization': False}
                try:
                    success = settled_result(result, runner, ui, stock_continuation=runner._settled_stock_interrupt)
                except runtime_errors.Cancelled:
                    ui.event('inventory.terminal', {**terminal, 'status': 'stopped'}, 'debug')
                    raise
                except runtime_errors.SupervisionError:
                    ui.event('inventory.terminal', {**terminal, 'status': 'unresolved'}, 'debug')
                    raise
                interrupted = result.stop_details.get('stock_advisory_continuation_signal') == 'SIGINT'
                status = 'completed' if success and result.stdout.strip() else 'interrupted' if interrupted else 'unavailable'
                ui.event('inventory.terminal', {**terminal, 'status': status}, 'debug')
                if continue_after_settled_pause(config, runner, ui, human_terminal):
                    return True
                if success and result.stdout.strip():
                    if any(text_formatting.display_cells(line) > width for line in text_formatting.safe_output(result.stdout).splitlines()):
                        break
                    show_listing(ui, result.stdout)
                    return True
                if result.timed_out or result.interrupted or result.truncated:
                    return False
                diagnostic = result.stderr + '\n' + result.stdout
                if supports_width and re.search(r'(unrecognized|unknown|invalid) option[^\n]*width', diagnostic, re.I):
                    supports_width = False
                    continue
                if re.search(r'unknown column', diagnostic, re.I):
                    break
                return False
        return False
    finally:
        runner.interactive, runner.cancel_grace, runner.kill_grace, runner._settled_stock_interrupt = previous


def run_advisory(config, runner, ui, *, effective, human_terminal):
    """Run the resolved nonempty advisory mode through its existing custody."""
    check_session(runner, ui)
    ui.section("Advisory drive inventory — does not select a target")
    ui.field("Provider", "%s (%s); %.3g s per route" %
             (effective, config.inventory_origin, config.inventory_timeout), role="secondary")
    if runner.simulated:
        device = runner.device
        ui.text("SYNTHETIC only: %s | %s | %s" %
                (device.path, text_formatting.readable_bytes(device.size), device.model))
        ui.event("inventory.terminal", {"provider": "synthetic", "status": "completed",
                 "actual_native_commands": False, "authorization": False})
        return
    if effective in ("adaptive", "custom"):
        ui.text(("Adaptive LSBLK" if effective == "adaptive" else "Custom advisory listing") +
                "; independently supervised, without elevated disk authority.", role="secondary")
        usable = show_external(config, runner, ui, effective)
        if continue_after_settled_pause(config, runner, ui, human_terminal) or usable:
            return
        ui.text("Optional inventory unavailable; trying stock lsblk.", role="warning")
        effective = "stock"
    if effective == 'stock':
        executable = stock_executable()
        if executable is not None and runner.available(executable):
            ui.text('Native lsblk — select a drive to verify its full identity.', role='secondary')
            if stock_listing(executable, config, runner, ui, human_terminal):
                return
        else:
            ui.event('inventory.terminal', {'provider':'stock', 'status':'not-launched',
                     'reason':'system lsblk unavailable or not trusted', 'authorization':False}, 'debug')
        ui.text('Native inventory unavailable; trying bounded kernel metadata.', role='warning')
    snapshot = basic_observation(runner, ui, config.inventory_timeout, "advisory")
    if continue_after_settled_pause(config, runner, ui, human_terminal):
        return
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
    "NAME,MAJ:MIN,TYPE,SIZE,RO,MOUNTPOINT",
)


def selector_rows(document):
    """Parse one bounded native selector snapshot in a single postorder walk."""
    if not isinstance(document, dict) or not isinstance(document.get("blockdevices"), list):
        raise runtime_errors.CheckError("Internal inventory has a malformed device list")
    rows, seen, seen_paths = [], set(), set()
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
            mounted = mounted or child_mounted or child.get("type") not in ("part", "disk")
        if node.get("type") != "disk":
            return mount_known, mounted
        path, number = node.get("name"), node.get("maj:min")
        if (not isinstance(path, str) or not path.startswith("/dev/") or
                NAME.fullmatch(path[5:]) is None or
                any(part in ("", ".", "..") for part in path[5:].split("/")) or
                not isinstance(number, str) or NUMBER.fullmatch(number) is None):
            raise runtime_errors.CheckError("Internal inventory lacks an exact block path/device number")
        if number in seen or path in seen_paths:
            raise runtime_errors.CheckError("Internal inventory repeats a whole-node device identity; use independent metadata")
        seen.add(number)
        seen_paths.add(path)
        if len(rows) >= MAX_ROWS:
            raise runtime_errors.CheckError("Internal inventory exceeds the bounded selector; use an exact path")
        size = value_parsing.exact_int(node.get("size"))
        if size is None and isinstance(node.get("size"), str) and re.fullmatch(r"[0-9]{1,20}", node["size"]):
            size = int(node["size"])
        if size is None or not 0 <= size <= (1 << 64) - 1:
            size = 0
        use = ("mounts or mapped use reported; requires resolution" if mounted else
               "no mounts reported; other use not yet audited" if mount_known else
               "mount observations unknown; requires resolution")
        read_only = node.get("ro")
        writable_known = type(read_only) in (bool, int) and read_only == 0
        if read_only in (True, 1):
            use += "; read-only"
        elif not writable_known:
            use += "; read-only state unknown"
        def field(key):
            value = node.get(key)
            return value.strip() if isinstance(value, str) and len(value) <= 2000 else ""
        rows.append({"path": path, "major_minor": number, "size": size,
                     "model": field("model"), "serial": field("serial"), "wwn": field("wwn"),
                     "transport": field("tran") or "unknown", "diskseq": "",
                     "eligible": bool(mount_known and not mounted and size > 0 and writable_known), "use": use})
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
