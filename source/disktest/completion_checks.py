"""Independent operation and range completion validation."""
import json
import math
import re
from pathlib import Path

from . import command_builders
from . import command_contracts
from . import command_output
from . import disk_health
from . import health_observation
from . import models
from . import observation_store
from . import runtime_errors
from . import surface_recovery
from . import value_parsing


STAGE_PREDICATES = {"baseline": "diagnostics-retained",
    "post": "health-delta-assessed", "short": "fresh-firmware-result", "long": "fresh-firmware-result",
    "prepare": "scratch-topology-verified", "filesystem": "filesystem-checked",
    "teardown": "cleanup-observed", "front": "sample-integrity", "tail": "sample-integrity",
    "zero": "full-write-persisted", "compare": "full-expected-data-comparison", "read": "full-host-read",
    "discard": "deallocation-completed", "remove": "local-detach-observed"}


def verify_subdivision(start, length, logical, attempts):
    if _failed_leaf(start, length, logical, attempts):
        raise runtime_errors.CheckError("An unresolved logical block remains")


def _failed_leaf(start, length, logical, attempts):
    """Rebuild a complete binary partition from actual dispatches, in blocks.

    Failed interior nodes identify smaller questions. Successful leaves must
    tile their exact parent, in order. At most one descent may contain faults.
    """
    if (any(type(n) is not int for n in (start, length, logical)) or logical <= 0
            or start < 0 or length < logical * 2 or start % logical or length % logical):
        raise runtime_errors.CheckError("Invalid subdivision window")
    root = (start // logical, (start + length) // logical)
    stack, previous = [root], root
    failed = False
    for offset, count, success in [(start, length, False), *attempts]:
        if not stack:
            raise runtime_errors.CheckError("Unexpected extra diagnostic subdivision")
        lo, hi = stack.pop()
        if (type(success) is not bool or type(offset) is not int or type(count) is not int
                or (offset, count) != (lo * logical, (hi - lo) * logical)):
            raise runtime_errors.CheckError("Diagnostic subdivision differs from its exact parent")
        if success:
            continue
        if not previous[0] <= lo < hi <= previous[1]:
            raise runtime_errors.CheckError("A separate failure remains")
        previous = (lo, hi)
        if hi - lo == 1:
            failed = True
            continue
        mid = (lo + hi) // 2
        stack.extend([(mid, hi), (lo, mid)])
    if stack:
        raise runtime_errors.CheckError("Missing diagnostic subdivision")
    return failed


def read_dispute_reason(start, size, logical, attempts):
    """Recognise only a completed negative experiment. Never return credit.

    Reconstruct the exact order from admitted receipts. Outside controls
    are separately checked against the whole original command by the ledger.
    """
    end = start + size
    events, pieces = [], []
    for offset, length, exact in attempts:
        if offset + length <= start or offset >= end:
            if not exact:
                return ""
            events.append("C")
        elif (offset, length) == (start, size):
            events.append("S" if exact else "F")
        elif start <= offset < offset + length <= end:
            pieces.append((offset, length, exact))
            if not events or events[-1] != "P":
                events.append("P")
        else:
            return ""
    # S and F refer only to whole-window successes and failures.
    # C is a disjoint exact control. P is one contiguous subdivision tree.
    trace = "".join(events)
    if size == logical:
        # A terminal one-sector request cannot be widened to obtain
        # separation. A failure on a single block cannot be halved.
        if trace in ("SSS", "FSSS"):
            return "no-control"
        if re.fullmatch(r"(?:FF|F?S{1,2}F)C?|F?SSSCF", trace):
            return "logical-block"
        return ""
    # A first or second failed confirmation with no successful observation
    # is not a relapse. A later failure needs a different, complete test.
    relapse = re.fullmatch(r"F?S{1,2}FC{1,2}P|F?SSSC{1,2}FP", trace)
    deferred = re.fullmatch(r"FFCP(?:S{0,2}FC|SSSCF|C)", trace)
    if not (relapse or deferred):
        return ""
    try:
        failed_block = _failed_leaf(start, size, logical, pieces)
    except runtime_errors.CheckError:
        return ""
    if failed_block:
        return "logical-block" if trace == "FFCPC" or relapse else ""
    if relapse:
        return "relapse"
    return "failed-validation" if trace != "FFCPC" else ""


def verify_selection(decision, step, reviewed, settled, completed, restricted, current_post, *, cleanup_only=False):
    """Reject an impossible proposal without choosing a replacement action."""
    pending = set(reviewed) - settled
    if (step.key not in pending or set(step.after) - settled
            or step.key != "baseline" and "baseline" in pending
            or step.key == "teardown" and pending.intersection(("front", "filesystem"))
            or step.key == "post" and pending - {"post", "remove"}
            or step.key == "remove" and pending - {"remove"}):
        raise runtime_errors.SupervisionError("A required earlier operation is still pending")
    restricted_step = (restricted is not None and (step.key not in restricted or step.mutation)
                       or cleanup_only and step.key not in ("teardown", "post"))
    missing = tuple(key for key in step.depends_on if key not in completed)
    if step.key == "remove" and ("post" not in completed or not current_post):
        missing += ("post",)
    if decision.action == "blocked":
        if not restricted_step and (not missing or missing != decision.reasons or pending.intersection(missing)):
            raise runtime_errors.SupervisionError("Unsubstantiated omission of approved work")
    elif restricted_step or missing:
        raise runtime_errors.SupervisionError("Action lacks independent prerequisite proof")


def final_observation_order(observations, source_id, *, detached=False):
    """Return one-based receipt positions. Passive queries do not reopen post."""
    last = position = 0
    commands = (observations.command_order() if isinstance(observations, observation_store.ObservationSnapshots)
                else ((row.get("command_id"), row.get("argv")) for row in observations))
    for index, (identifier, argv) in enumerate(commands, 1):
        if identifier == source_id:
            if position:
                raise runtime_errors.CheckError("Duplicate final health command identity")
            position = index
        if not argv:
            continue
        name = Path(argv[0]).name
        if (name in ("dd", "fio", "e2fsck", "parted", "sfdisk", "mke2fs", "mkfs.ext4",
                     "sg_sync", "sg_unmap", "blkdiscard", "partprobe")
                or name == "sg_start" and not detached
                or name == "wipefs" and "--all" in argv
                or name in ("smartctl", "nvme") and command_contracts.firmware_test_kind(argv)
                or name == "nvme" and len(argv) > 1 and argv[1] in ("flush", "dsm")
                or name == "blockdev" and ("--flushbufs" in argv or "--rereadpt" in argv)
                or name == "hdparm" and "-F" in argv):
            last = index
    if not position:
        raise runtime_errors.CheckError("Final health command absent from retained observations")
    return position, last


def validate_barrier_commands(commands, scope, target):
    """Check both endpoint bindings independently of the command builder."""
    if len(commands) != 2 or commands[0] != ["blockdev", "--flushbufs", scope["endpoint"]]:
        raise runtime_errors.CheckError("Persistence needs the exact endpoint buffer barrier")
    expected = (["nvme", "flush", target.controller, "-n", str(target.nsid)] if target.protocol == "nvme" else
                ["sg_sync", target.sg or target.path] if target.protocol == "scsi" or target.sg else
                ["hdparm", "-F", scope["parent_endpoint"]])
    if commands[1] != expected:
        raise runtime_errors.CheckError("Persistence needs the current device's hardware barrier")


def is_parent_refresh(argv, parent):
    return argv in (["partprobe", parent], ["blockdev", "--rereadpt", parent])


def is_partition_refresh(argv):
    return argv[:1] == ["partprobe"] or argv[:2] == ["blockdev", "--rereadpt"]


def clean_refresh_timeout(result, parent):
    return bool(result and is_parent_refresh(result.argv, parent) and result.timed_out
                and result.actor_state == "terminated" and result.stop_kind == "timeout"
                and not (result.truncated or result.skipped or result.stalled or result.cleanup_causes
                         or result.stdout or result.stderr)
                and set(command_contracts.command_failure_causes(result)) == {"timeout"})


def paired_cleanup(details):
    expected = {"children": [], "signatures": [], "topology": "paired-parent-view"}
    if "refresh_timeout" in details:
        identifier = details["refresh_timeout"]
        if not isinstance(identifier, str) or not identifier:
            raise runtime_errors.CheckError("Cleanup notification deadline has no retained command ID")
        streams = details.get("refresh_observations")
        if (not isinstance(streams, list) or len(streams) != 3
                or any(not isinstance(pair, list) or len(pair) != 2
                       or any(not isinstance(value, str) or len(value.encode("utf-8")) > 4096 for value in pair)
                       for pair in streams)):
            raise runtime_errors.CheckError("Cleanup deadline lacks bounded native observation bodies")
        expected["refresh_timeout"] = identifier
        expected["refresh_observations"] = streams
    return details == expected


def validate_cleanup_commands(commands, target, child_endpoint=None, parent_endpoint=None, paired=False):
    """Require the ordered effects and all barriers before any final observation."""
    if len(commands) not in ((11, 12) if paired else (11,)) or any(not argv for argv in commands):
        raise runtime_errors.CheckError("Cleanup needs both ordered wipes, all barriers and final observations")
    child, parent = commands[2][-1], commands[5][-1]
    if (child == parent or child == target.path or
            child_endpoint is not None and child != child_endpoint or
            parent_endpoint is not None and parent != parent_endpoint or
            parent != target.path and not parent.startswith("/proc/self/fd/") or
            commands[2] != ["wipefs", "--all", child] or
            commands[5] != ["wipefs", "--all", parent]):
        raise runtime_errors.CheckError("Cleanup wipe endpoints differ from the reviewed child and parent")
    for pair, endpoint in ((commands[:2], child), (commands[3:5], child), (commands[6:8], parent)):
        validate_barrier_commands(pair, {"endpoint": endpoint, "parent_endpoint": parent}, target)
    if not paired or len(commands) == 12:
        if (not is_parent_refresh(commands[8], parent) or
                not paired and commands[9] != ["udevadm", "settle", "--timeout=20"]):
            raise runtime_errors.CheckError("Cleanup notification differs from the reviewed parent refresh")
    inspection = ["wipefs", "--json", parent]
    if paired:
        # Independent grammar, not a call to the runtime command builder.
        view = ["lsblk", "--bytes", "--json", "--paths", "--output", "NAME,MAJ:MIN,TYPE,SIZE,LOG-SEC,PHY-SEC", target.path]
        if commands[-3:] != [view, inspection, view]:
            raise runtime_errors.CheckError("Cleanup requires two current target views around signature inspection")
    elif commands[-1] != inspection:
        raise runtime_errors.CheckError("Cleanup needs the final parent signature inspection")


def _parent_view(result, target):
    rows = command_output.parse_json(result).get("blockdevices")
    if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)):
        raise runtime_errors.CheckError("Parent view is missing or ambiguous")
    row = rows[0]
    if (row.get("name") != target.path or row.get("maj:min") != target.major_minor or
            row.get("type") != "disk" or
            any(value_parsing.exact_int(row.get(key)) != expected for key, expected in
                (("size", target.size), ("log-sec", target.logical), ("phy-sec", target.physical)))):
        raise runtime_errors.CheckError("Parent view differs from the exact target identity or geometry")
    return row


def require_empty_parent_view(result, target):
    """Reject ambiguous inventory, extra children and geometry or endpoint changes."""
    if _parent_view(result, target).get("children", []) != []:
        raise runtime_errors.CheckError("Cleanup parent view does not establish exact empty target topology")


def require_scratch_view(result, target, child):
    argv = ["lsblk", "--bytes", "--json", "--paths", "--output",
            "NAME,MAJ:MIN,TYPE,SIZE,LOG-SEC,PHY-SEC,START", target.path]
    if result.argv != argv or result.returncode or result.stderr.strip() or command_output.native_warning_lines(result):
        raise runtime_errors.CheckError("Scratch view differs from the approved target query")
    rows = _parent_view(result, target).get("children")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise runtime_errors.CheckError("Scratch view must contain exactly one partition")
    row = rows[0]
    if (row.get("name") != child.get("path") or row.get("maj:min") != child.get("major_minor") or
            row.get("type") != "part" or row.get("children", []) != [] or
            value_parsing.exact_int(row.get("size")) != child.get("size") or
            value_parsing.exact_int(row.get("start")) != child["start"] // 512 or child["start"] % 512):
        raise runtime_errors.CheckError("Scratch view does not establish the exact child identity and geometry")


def scratch_view_bodies(details):
    streams = details.get("kernel_views")
    if (not isinstance(streams, list) or len(streams) != 2 or
            any(not isinstance(pair, list) or len(pair) != 2
                or any(not isinstance(value, str) or len(value.encode("utf-8")) > 4096 for value in pair)
                for pair in streams)):
        raise runtime_errors.CheckError("Scratch proof lacks two bounded native observations")
    return streams


def is_scratch_guard(argv, target):
    return argv[:2] == ["smartctl", "--json=o"] and argv[-1] == target.path


def scratch_guard_body(details):
    body = details.get("health_observation")
    if (not isinstance(body, list) or len(body) != 2 or any(not isinstance(value, str) for value in body)
            or len(json.dumps(body, ensure_ascii=False).encode("utf-8")) > 128 * 1024):
        raise runtime_errors.CheckError("Scratch guard lacks its bounded native health evidence")
    return body


def scratch_guard_report(result, target):
    if not isinstance(target.identity, (list, tuple)) or len(target.identity) < 3:
        raise runtime_errors.CheckError("Scratch guard has no recorded target identity")
    serial, model, wwn = target.identity[:3]
    bound = models.Device(target.path, model=model, serial=serial, wwn=wwn, protocol=target.protocol,
                          size=target.size, logical=target.logical, physical=target.physical,
                          controller=target.controller, nsid=target.nsid, kernel_identity={"model": model})
    try:
        report = disk_health.smart_response(result)
        disk_health.validate_smart_binding(bound, report)
    except runtime_errors.CheckError as error:
        raise runtime_errors.CheckError("Scratch guard health evidence could not be bound: " + str(error)) from error
    return report, bound


def require_scratch_guard(result, target, temperature_policy, observed_limit):
    if result.returncode < 0 or result.returncode & 0x03:
        raise runtime_errors.CheckError("Scratch guard could not obtain health from the approved drive")
    report, bound = scratch_guard_report(result, target)
    health = health_observation.decode_health(report)
    thermal_only = target.protocol == "nvme" and disk_health.thermal_only_health(health)
    if temperature_policy is None:
        raise runtime_errors.CheckError("Scratch guard lacks a consistent recorded temperature policy")
    setting, limit = temperature_policy
    if thermal_only and setting != "off":
        raise runtime_errors.CheckError("Scratch guard reported a temperature warning with safeguards enabled")
    if ((result.returncode & 0x08 and not thermal_only) or
            disk_health.absolute_health(health)[0]):
        raise runtime_errors.CheckError("Scratch guard health evidence reports an attributable drive failure")
    if disk_health.selftest_state(report, target.protocol)[0] is True:
        raise runtime_errors.CheckError("Scratch guard reports active firmware testing")
    if observed_limit is not None:
        if (type(observed_limit) not in (int, float) or not math.isfinite(observed_limit) or observed_limit <= 0
                or limit is None or observed_limit > limit):
            raise runtime_errors.CheckError("Scratch guard recorded a contradictory temperature limit")
        limit = observed_limit
    if limit is not None:
        trip = health.get("temperature_trip")
        if setting == "auto" and type(trip) in (int, float) and 0 < trip < limit:
            limit = trip
        try:
            disk_health.temperature_guard(bound, models.Config(max_temperature=limit), health)
        except runtime_errors.CheckError as error:
            raise runtime_errors.CheckError("Scratch guard temperature evidence contradicts the active limit: " + str(error)) from error


def validate_scratch_transition(commands, details, target, parent_endpoint=None):
    """Match writers and notifications to the child observed after settlement."""
    child = details.get("child")
    if (not isinstance(child, dict) or not child.get("path") or not child.get("major_minor") or
            type(child.get("start")) is not int or type(child.get("size")) is not int or
            not 0 <= child["start"] < child["start"] + child["size"] <= target.size):
        raise runtime_errors.CheckError("Scratch transition has no complete child extent")
    if len(commands) < 5 or not is_scratch_guard(commands[-2], target):
        raise runtime_errors.CheckError("Scratch transition lacks its intervening target health observation")
    notification = commands[-4]
    parent = parent_endpoint or notification[-1]
    if ((parent != target.path and not re.fullmatch(r"/proc/self/fd/[0-9]+", parent)) or
            not is_parent_refresh(notification, parent)):
        raise runtime_errors.CheckError("Scratch notification does not match the reviewed parent")
    extent = [child["start"], child["size"]]
    proofs = details.get("reconciled_gpt", [])
    if (not isinstance(proofs, list) or any(not isinstance(row, dict) for row in proofs) or
            [row.get("scratch") for row in proofs] not in ([], [[]], [extent], [[], extent])):
        raise runtime_errors.CheckError("Scratch transition has inconsistent recovered GPT evidence")
    recovered = [row["scratch"] for row in proofs]
    label = ["parted", "--script", parent, "mklabel", "gpt"]
    create = ["parted", "--script", parent, "unit", "B", "mkpart", "primary", "ext4",
              str(extent[0]) + "B", str(sum(extent) - 1) + "B"]
    expected_writers = [argv for argv, geometry in ((label, []), (create, extent)) if geometry not in recovered]
    recorded_writers = [argv for argv in commands if argv[0] == "parted"]
    notifications = [argv for argv in commands if is_partition_refresh(argv)]
    if recorded_writers != expected_writers or notifications != [notification] * (1 + len(proofs)):
        raise runtime_errors.CheckError("Scratch transition lacks the exact GPT writers and reviewed notifications")


def validate_range_completion(kind, start, length, sources, scope, target, step=""):
    """Check native meaning separately from status, range arithmetic and ownership."""
    if any(not isinstance(item, models.CommandResult) for item in sources):
        raise runtime_errors.CheckError("Range evidence needs retained native command results")
    for result in sources:
        command_contracts.validate_command_contract(result.argv)
    if kind in ("persist", "deallocate"):
        validate_barrier_commands([row.argv for row in sources[-2:]], scope, target)
        if kind == "persist":
            if len(sources) != 2:
                raise runtime_errors.CheckError("Persistence barrier evidence has an unexpected command")
            return "accepted-write-and-device-barriers"
        if len(sources) != 3:
            raise runtime_errors.CheckError("Deallocation needs its exact command and both barriers")
        argv = sources[0].argv
        if argv != ["blkdiscard", "--verbose", "--offset", str(start), "--length", str(length), scope["endpoint"]]:
            raise runtime_errors.CheckError("Deallocation completion has a different target or byte range")
        return "explicit-deallocation-and-device-barriers"
    if len(sources) != 1:
        raise runtime_errors.CheckError("A host data range needs one exact workload result")
    result = sources[0]
    predicate = data_predicate(result.argv, kind, start, length, scope, target, step)
    if predicate.startswith("fio-"):
        mode = surface_recovery.extent(result.argv, target.logical).mode
        command_builders.fio_coverage(command_output.parse_fio_result(result), length, mode)
    elif command_output.dd_transfer_count(result, length) != length:
        raise runtime_errors.CheckError("dd terminal output does not establish the claimed exact range")
    return predicate


def data_predicate(argv, kind, start, length, scope, target, step):
    """Bind the exact command geometry for both live and historical checks.

    Only live completion may additionally validate the terminal output and
    award runtime credit. Replaying an argument vector cannot do either.
    """
    endpoint, name = scope["endpoint"], Path(argv[0]).name
    options = {item.split("=", 1)[0].lstrip("-"): item.split("=", 1)[1] for item in argv[1:] if "=" in item}
    if name == "fio":
        extent = surface_recovery.checked_extent(argv, target.logical)
        mode = extent.mode if extent is not None else ""
        expected_sample = step in ("front", "tail")
        if (options.get("filename") != endpoint or options.get("size") != str(length) or
                options.get("offset") != str(start - scope["base_offset"]) or
                mode not in ("sample", "compare", "read") or
                mode == "sample" and not expected_sample and step not in ("", "direct-operation") or
                step == "read" and kind == "read" and mode != "read" or
                kind == "compare" and mode != ("sample" if expected_sample else "compare") and not (
                    step == "direct-operation" and mode == "sample") or
                kind == "write" and mode != "sample" or
                step == "compare" and mode != "compare" or step == "zero" and mode != "compare" or
                expected_sample and mode != "sample"):
            raise runtime_errors.CheckError("fio result does not describe the claimed range or evidence kind/pattern")
        return {"sample": "fio-crc32c-write-and-readback", "compare": "fio-zero-pattern-readback", "read": "fio-exact-read"}[mode]
    if name != "dd" or kind not in ("read", "write"):
        raise runtime_errors.CheckError("No data completion predicate for this command or range")
    extent = surface_recovery.checked_extent(argv, target.logical)
    if (extent is None or extent.mode != ("read" if kind == "read" else "zero") or
            extent.endpoint != endpoint or extent.offset != start - scope["base_offset"] or
            extent.length != length or step in ("front", "tail", "compare")):
        raise runtime_errors.CheckError("dd result does not describe the claimed target, effect or exact byte count")
    return "dd-exact-read" if kind == "read" else "dd-exact-zero-write"


def require_empty_signatures(result):
    signatures = command_output.parse_json(result).get("signatures")
    if not isinstance(signatures, list):
        raise runtime_errors.CheckError("Cleanup signature response missing/malformed; absence of signatures not established")
    if signatures:
        raise runtime_errors.CheckError("Recognized parent signatures remain after cleanup")


def validate_stage_completion(key, sources, details, target, cleanup_scope=None, *, temperature_policy=None):
    """Require each stage's specific evidence, never a generic status-zero claim."""
    if any(not isinstance(item, models.CommandResult) for item in sources):
        raise runtime_errors.CheckError("Stage evidence needs retained command results")
    commands = [item.argv for item in sources]
    if key not in ("baseline", "post", "short", "long", "prepare") and any(item.returncode != 0 for item in sources):
        raise runtime_errors.CheckError("An unsuccessful native command cannot complete this stage")
    if key in ("baseline", "post"):
        available, identifier = details.get("health_available"), details.get("health_source_id", "")
        if type(available) is not bool or not isinstance(identifier, str) or available != bool(identifier):
            raise runtime_errors.CheckError("Health assessment has no captured SMART observation")
        if available:
            selected = [item for item in sources if getattr(item.provenance, "command_id", "") == identifier]
            if (len(selected) != 1 or Path(selected[0].argv[0]).name != "smartctl" or
                    "--json=o" not in selected[0].argv or selected[0].argv[-1] != target.path):
                raise runtime_errors.CheckError("Health assessment has no matching decoded SMART observation")
            serial, model, wwn = target.identity[:3]
            scoped_device = models.Device(target.path, model=model, serial=serial, wwn=wwn,
                protocol=target.protocol, size=target.size, logical=target.logical, physical=target.physical,
                controller=target.controller, nsid=target.nsid)
            disk_health.validate_smart_binding(scoped_device, disk_health.smart_response(selected[0]))
    elif key in ("short", "long"):
        wanted = 1 if key == "short" else 2
        queries = [item for item in sources if Path(item.argv[0]).name == "smartctl" and "--json=o" in item.argv]
        starts = [item for item in sources if command_contracts.firmware_test_kind(item.argv)]
        if len(queries) < 2 or len(starts) != 1 or details.get("requested_kind") != key:
            raise runtime_errors.CheckError("Firmware completion needs its baseline, requested start and fresh matching result")
        original_object = disk_health.smart_response(queries[0])
        latest_object = disk_health.smart_response(queries[-1])
        if target.protocol == "scsi":
            sense = [item for item in sources if Path(item.argv[0]).name == "sg_requests" and
                     item.provenance.started_monotonic >= queries[-1].provenance.finished_monotonic]
            if sense:
                running, summary = disk_health.scsi_sense_state(sense[-1])
                pages = [item for item in sources if item.argv == disk_health.scsi_results_command(target.path)]
                if len(sense) == 2 and len(pages) == 1:
                    combined = disk_health.scsi_correlated_activity(latest_object, *sense, pages[0], target.path)
                    running, summary = combined.running, combined.summary
                latest_object["_disktest_scsi_sense"] = {"running": running, "summary": summary}
        latest = disk_health.selftest_state(latest_object, target.protocol)
        start = starts[0]
        ordered = [queries[0], start] + queries[1:]
        if any(previous.provenance.finished_monotonic > current.provenance.started_monotonic
               for previous, current in zip(ordered, ordered[1:])):
            raise runtime_errors.CheckError("Firmware baseline, initiation and completion observations are out of sequence")
        requested = command_contracts.firmware_test_kind(start.argv)
        accepted = command_contracts.accepted_test_start(start.returncode, target.protocol)
        if requested != key or not accepted or command_output.native_warning_lines(start):
            raise runtime_errors.CheckError("Firmware initiation does not match the recorded completed test")
        record = latest[1]
        witness = any(disk_health.matching_selftest_execution(disk_health.smart_response(item), target.protocol, wanted)
                      for item in queries[1:-1])
        freshness = disk_health.selftest_freshness(original_object, latest_object, target.protocol, witness)
        if (latest[0] is not False or not record or not record[0] or record[1] != wanted or
                not freshness):
            raise runtime_errors.CheckError("An old, active, wrong-kind or failed firmware entry cannot complete a new test")
        if details.get("record") != list(record) or details.get("freshness") != freshness:
            raise runtime_errors.CheckError("Firmware completion summary differs from its native result")
    elif key == "prepare":
        validate_scratch_transition(commands, details, target)
        first_view, guard, final_view = sources[-3:]
        views = (first_view, final_view)
        if (any(item.returncode for item in sources[:-2] + sources[-1:]) or
                scratch_view_bodies(details) != [[item.stdout, item.stderr] for item in views]
                or scratch_guard_body(details) != [guard.stdout, guard.stderr]
                or any(not item.provenance for item in sources) or any(
                    earlier.provenance.finished_monotonic > later.provenance.started_monotonic
                    for earlier, later in zip(sources, sources[1:]))):
            raise runtime_errors.CheckError("Scratch settlement evidence is incomplete or out of order")
        require_scratch_guard(guard, target, temperature_policy, details.get("temperature_limit"))
        for item in views:
            require_scratch_view(item, target, details["child"])
    elif key == "filesystem":
        endpoint = details.get("endpoint")
        if (details.get("filesystem") != "ext4" or not isinstance(endpoint, str) or
                len(sources) != 4 or
                not any(Path(argv[0]).name in ("mkfs.ext4", "mke2fs") and argv[-1] == endpoint for argv in commands) or
                commands[-1] != ["e2fsck", "-f", "-n", endpoint]):
            raise runtime_errors.CheckError("Filesystem completion needs creation, persistence and the unchanged read-only check")
        validate_range_completion("persist", 0, target.logical, sources[1:3],
            {"endpoint": endpoint, "parent_endpoint": details.get("parent_endpoint")}, target)
    elif key == "teardown":
        paired = paired_cleanup(details)
        if not paired and details != {"children": [], "signatures": []}:
            raise runtime_errors.CheckError("Cleanup needs empty observed topology and explicit empty signature evidence")
        scope = cleanup_scope or {}
        validate_cleanup_commands(commands, target, scope.get("endpoint"), scope.get("parent_endpoint"), paired)
        if any(not item.provenance for item in sources) or any(
                earlier.provenance.finished_monotonic > later.provenance.started_monotonic
                for earlier, later in zip(sources, sources[1:])):
            raise runtime_errors.CheckError("Cleanup receipts are not in settled chronological order")
        if paired:
            if "refresh_timeout" in details and details["refresh_observations"] != [
                    [item.stdout, item.stderr] for item in sources[-3:]]:
                raise runtime_errors.CheckError("Cleanup deadline observation bodies differ from their native receipts")
            require_empty_parent_view(sources[-3], target)
            require_empty_signatures(sources[-2])
            require_empty_parent_view(sources[-1], target)
        else:
            require_empty_signatures(sources[-1])
    elif key == "remove":
        if (details.get("instance_absent") is not True or details.get("diskseq") != target.diskseq or
                not isinstance(details.get("slot"), str) or not details["slot"]):
            raise runtime_errors.CheckError("Detach completion needs the verified instance's absence and recorded slot")
