"""Observed host/backend capability owner, separate from procedure policy.

A utility name, version, or advertised engine is not proof of runtime success.
Only existing command/effect/coverage validators can establish completed work.
"""
import dataclasses
import re

from . import command_builders
from . import settings as settings_module


@dataclasses.dataclass(frozen=True)
class ToolObservation:
    """A bounded observation, not a claim that an operation will succeed."""
    name: str
    state: str  # missing, present, reported, unverified
    reason: str
    version: str = ""
    executable: str = ""
    identity: tuple = ()


def tool_observations(config, present, runner):
    """Preserve absent vs found-but-unverified, including actual probe binding."""
    records = []
    bindings = getattr(runner, "tool_bindings", {})
    if not isinstance(bindings, dict):
        bindings = {}  # A pure observation adapter may not supply executable identity.
    for name, found in sorted(present.items()):
        version = config.tool_features.get(name + "_version", "")
        binding = bindings.get(name, ("", ()))
        if not found:
            state, reason = "missing", "No executable observed at the allowed utility location"
        elif not config.tool_snapshot.get(name, False):
            state, reason = "unverified", "Executable present; required version or worker contract not established"
        elif version and version != "unverified":
            state, reason = "reported", "Required version/feature observations succeeded; actual use still needs evidence"
        else:
            state, reason = "present", "Executable presence only; no successful operation inferred"
        records.append(ToolObservation(name, state, reason, version if version != "unverified" else "",
                        binding[0], tuple(binding[1])))
    return tuple(records)


def read_backend_observation(device, config):
    """Report only plan selection; the runtime owns actual usability/failure."""
    effective = settings_module.step_config(config, "read")
    choice = command_builders.read_choice(device, effective)
    engines = set(effective.tool_features.get("fio_engines", ()))
    query = effective.tool_features.get("fio_engine_query", "unknown")
    return {"requested_engine": effective.read_engine, "policy": effective.read_engine_policy,
            "requested_depth": effective.read_depth, "tool": choice.tool, "engine": choice.engine,
            "depth": choice.depth, "state": "unverified" if effective.tool_snapshot is None else
                    "unavailable" if choice.unavailable else "selected",
            "reason": choice.unavailable or choice.reason,
            "engine_candidates": {name: "advertised" if name in engines else
                "not-advertised" if query in ("reported", "synthetic") else "unknown"
                for name in settings_module.PARAMETERS["read_engine"][2] if name != "auto"},
            "runtime_usable": None, "operation_authorization": False}


def snapshot_tool_availability(config, device, runner):
    names = {"smartctl", "blockdev", "fuser", "lsblk", "wipefs", "parted", "udevadm",
             "e2fsck", "sg_requests", "sg_start", "sg_sync", "hdparm", "blkdiscard"}
    names |= {argv[0] for argv in command_builders.diagnostic_commands(device)}
    names |= {"nvme", "journalctl", "dmesg", "mke2fs", "partprobe", "mkfs.ext4", "dd", "fio"}
    config.tool_snapshot = {name: bool(runner.available(name)) for name in sorted(names)}
    present = dict(config.tool_snapshot)
    choices = (("read", "dd", "fio"), ("mkfs", "mkfs.ext4", "mke2fs"),
               ("refresh", "partprobe", "blockdev"), ("kernel", "journalctl", "dmesg"))
    config.command_backends = {purpose: preferred if config.tool_snapshot.get(preferred) else
                               alternative if config.tool_snapshot.get(alternative) else preferred
                               for purpose, preferred, alternative in choices}
    if config.tool_snapshot.get("dd") and "dd_version" not in config.tool_features:
        if runner.simulated:
            config.tool_features["dd_version"] = "GNU coreutils (synthetic)"
        else:
            with runner.ui.inspection():
                version = runner.run(["dd", "--version"], timeout=15, display=False)
            config.tool_features["dd_version"] = (version.stdout.splitlines()[0] if
                version.returncode == 0 and not (version.interrupted or version.timed_out or version.truncated)
                and re.search(r"^dd \((?:GNU )?coreutils\) [0-9]", version.stdout) else "unverified")
    if config.tool_features.get("dd_version") == "unverified":
        config.tool_snapshot["dd"] = False
        config.command_backends["read"] = "fio"
    # Capability probes are read-only and cached for this invocation. Merely
    # finding an executable called fio does not identify Flexible I/O Tester.
    if config.tool_snapshot.get("fio") and "fio_version" not in config.tool_features:
        with runner.ui.inspection():
            version = runner.run(["fio", "--version"], timeout=15, display=False)
        if version.returncode == 0 and not (version.interrupted or version.timed_out or version.truncated) and re.fullmatch(r"fio-\d[^\n]*\n?", version.stdout):
            config.tool_features["fio_version"] = version.stdout.strip()
            if runner.simulated:
                config.tool_features["fio_engines"] = ["psync", "libaio"]
                config.tool_features["fio_engine_query"] = "synthetic"
                config.tool_features["fio_status_interval"] = True
            else:
                with runner.ui.inspection():
                    engines = runner.run(["fio", "--enghelp"], timeout=15, display=False)
                    help_result = runner.run(["fio", "--help"], timeout=15, display=False)
                observed_engines = engines.returncode == 0 and not (engines.interrupted or engines.timed_out or engines.truncated or engines.skipped)
                config.tool_features["fio_engine_query"] = "reported" if observed_engines else "unverified"
                config.tool_features["fio_engines"] = [engine for engine in ("psync", "libaio", "io_uring")
                    if observed_engines
                    and re.search(r"(?m)^\s*" + engine + r"\s*$", engines.stdout)]
                config.tool_features["fio_status_interval"] = bool(
                    help_result.returncode == 0 and not (help_result.interrupted or help_result.timed_out or help_result.truncated)
                    and "--status-interval" in help_result.stdout)
        else:
            config.tool_features["fio_version"] = "unverified"
            config.tool_features["fio_engines"] = []
            config.tool_features["fio_engine_query"] = "unverified"
    if config.tool_features.get("fio_version") == "unverified":
        config.tool_snapshot["fio"] = False
    if config.tool_snapshot.get("fio") and "fio_thread" not in config.tool_features:
        if runner.simulated:
            config.tool_features["fio_thread"] = True
        else:
            with runner.ui.inspection():
                thread_help = runner.run(["fio", "--cmdhelp=thread"], timeout=15, display=False)
            config.tool_features["fio_thread"] = bool(
                thread_help.returncode == 0 and not (thread_help.interrupted or thread_help.timed_out or thread_help.truncated)
                and re.search(r"(?m)^\s*thread:\s*Use threads instead of processes\s*$", thread_help.stdout)
                and re.search(r"(?m)^\s*type:.*boolean", thread_help.stdout))
    if config.tool_features.get("fio_thread") is False:
        config.tool_snapshot["fio"] = False
    if device.media == "ssd" and config.tool_snapshot.get("fio") and config.tool_features.get("fio_engines"):
        config.command_backends["read"] = "fio"
    if config.command_backends.get("read") == "fio" and not config.tool_snapshot.get("fio"):
        config.command_backends["read"] = "dd"
    observations = tool_observations(config, present, runner)
    runner.ui.event("capability.snapshot", {"tools": [dataclasses.asdict(item) for item in observations],
        "read": read_backend_observation(device, config), "probe_scope": "host presence and version/feature queries",
        "simulated": bool(runner.simulated), "physical_qualification": False}, "debug")


def backend_notes(config, device=None):
    """Choices are fixed before approval; failed writes never select another writer."""
    alternatives = {"read": ("dd", "fio", "Direct reads use fio with exact byte validation"),
                    "mkfs": ("mkfs.ext4", "mke2fs", "ext4 creation uses mke2fs -t ext4 with the same no-discard options"),
                    "refresh": ("partprobe", "blockdev", "Partition refresh uses blockdev --rereadpt followed by udev settle"),
                    "kernel": ("journalctl", "dmesg", "Kernel evidence uses dmesg for the requested run interval")}
    notes = [description + "; " + preferred + " is unavailable."
            for purpose, (preferred, alternative, description) in alternatives.items()
            if config.command_backends.get(purpose) == alternative and
            not (purpose == "read" and (config.tool_snapshot or {}).get("dd"))]
    choice = command_builders.read_choice(device, settings_module.step_config(config, "read")) if device is not None else None
    if (choice.tool if choice is not None and not choice.unavailable else config.command_backends.get("read")) == "fio" and not (choice and choice.unavailable):
        notes.append("Full reads use the verified Flexible I/O Tester; engine/depth are printed in the exact command. A compiled async engine can still be unavailable on this kernel.")
    if config.tool_features.get("fio_version") == "unverified":
        notes.append("The executable named fio did not establish the Flexible I/O Tester version contract. Dependent tests remain unavailable; this is not a drive failure.")
    elif config.tool_features.get("fio_thread") is False:
        notes.append("fio did not establish explicit thread-job support. Dependent work remains unavailable because its process-control contract is unverified; this is not a drive failure.")
    if config.tool_features.get("dd_version") == "unverified":
        notes.append("The dd executable did not establish the GNU coreutils contract for exact byte counts, direct I/O and progress. Only verified alternative read operations remain available.")
    if device is not None:
        if choice.reason:
            notes.append(choice.reason + ". Exact commands show the selected backend; no coverage is inferred.")
    return notes
