#!/usr/bin/env python3
"""Measure fresh synthetic CLI processes against an immutable published source.

Linux only. Every measured DiskTest invocation contains --simulate. This tool
does not accept a target, run --doctor or measure storage throughput. Optional
explicit gates enforce declared software wall/RSS budgets. Temporary copies are removed.
"""
import argparse
import ast
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_cli08 import emitted_synthetic_commands
from validation_lanes import RC10_LAYOUT
from validation_lanes import text_transcripts, workshop_followup, RC9_COMMIT, RC9_RUNTIME_SHA256, RC10_COMMIT, RC10_RUNTIME_SHA256, RC11_COMMIT, RC11_RUNTIME_SHA256, RC12_COMMIT, RC12_RUNTIME_SHA256, RC13_COMMIT, RC13_RUNTIME_SHA256
from source_metadata import (metadata_sources, runtime_files, runtime_binding,
                             runtime_binding_from_hashes, verify_runtime_binding)


ROOT = Path(__file__).resolve().parents[1]
BASELINE_COMMIT = "bb5dda89f516231fb27edff3dd56f7c3e63a52c2"
BASELINE_SHA256 = "61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109"
# Each approved reference binds its commit, launcher and complete authored tree.
# Historical monolithic sources have a one-member runtime manifest.
REFERENCE_BASELINES = {
    "0.8.5": (BASELINE_COMMIT, BASELINE_SHA256,
        "e386551babc2f6918ab0ae2784ebd54d7642c2d0ceaba887fe72c9f944d61bd3"),
    "0.9.0-rc.2": ("78ca6ece36e40464babc7e9bd76958fb7a380866",
        "13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb",
        "f5467501aa187e39017e0bbc9d66ea4ede67acd92a5e7be2ded1efdac7cd6355"),
    "0.9.0-rc.3": ("d1015f08dddd9c60c0c54335c12881382d926b56",
        "1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20",
        "839047b8e02327ea827943f752923ccd56972efaacd4f7aab40c9eaf20402e16"),
    "0.9.0-rc.4": ("ab611498f3c0c3a3e660eca3ac373bc44a391170",
        "1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20",
        "55805ae0144ba327f763780d05696f64362bd1220b104cde9d6fe73d9822b3d6"),
}
REFERENCE_BASELINES["0.9.0-rc.7"] = ("002ef53ffe07167a6334713125ac702bafb2b03f",
    "1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20",
    "ffdc774a43df04be4bac6402dd6074a8f5f9edf084d4a78ad93e90ef4fac7a5a")
REFERENCE_BASELINES["0.9.0-rc.8"] = ("840b189a5555903ac989dfbb03f5909ce1127898",
    "1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20",
    "43fd7cfe7cb863fc0cdb91f12faa448148f4d943c6c41c9f29b9ad7db3fe6b55")
REFERENCE_BASELINES["0.9.0-rc.13"] = (RC13_COMMIT,
    "357d58ef72a3c4d1a55707657c793009d851ee5ffe5063468833081de87f9dba", RC13_RUNTIME_SHA256)
REFERENCE_BASELINES["0.9.0-rc.12"] = (RC12_COMMIT,
    "357d58ef72a3c4d1a55707657c793009d851ee5ffe5063468833081de87f9dba", RC12_RUNTIME_SHA256)
REFERENCE_BASELINES["0.9.0-rc.11"] = (RC11_COMMIT,
    "357d58ef72a3c4d1a55707657c793009d851ee5ffe5063468833081de87f9dba", RC11_RUNTIME_SHA256)
REFERENCE_BASELINES["0.9.0-rc.10"] = (RC10_COMMIT,
    "357d58ef72a3c4d1a55707657c793009d851ee5ffe5063468833081de87f9dba", RC10_RUNTIME_SHA256)
REFERENCE_BASELINES["0.9.0-rc.9"] = (RC9_COMMIT,
    "1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20", RC9_RUNTIME_SHA256)
DEFAULT_BASELINE = "v0.9.0-rc.4"
GATE_RULES = {
    "wall_seconds": {"relative_increase": 0.15, "absolute_increase": 0.025},
    "peak_rss_kib": {"relative_increase": 0.10, "absolute_increase": 8192},
}
# Whole simulated procedures include all durable checkpoints and private
# logging. This budget does not apply to startup, control deadlines or RSS.
BATCH_CASES = ("hdd-default", "ssd-default", "encrypted-read")
BATCH_WALL_SECONDS = 0.250
MIN_GATE_REPEATS = 10
CAPTURE_LIMIT = 2 * 1024 * 1024
CASES = (
    {"id": "hdd-default", "scenario": "sata-hdd", "exit": 0,
     "required": ("Required tests completed", "Why:", "Next:", "Coverage:", "Changes:", "Full zero write: COMPLETE"),
     "baseline_required": ("Required tests completed", "Why:", "Next:", "Full zero write: COMPLETE"), "plan_only": False},
    {"id": "ssd-default", "scenario": "sata-ssd", "exit": 0,
     "required": ("Required tests completed", "Why:", "Next:", "Coverage:", "Changes:", "Full readback: full logical read complete"),
     "baseline_required": ("Required tests completed", "Why:", "Next:", "Full readback: full logical read complete"), "plan_only": False},
    {"id": "restricted-oem", "scenario": "emc-520", "exit": 4,
     "required": ("Testing needs a compatible system", "Why:", "Next:", "Coverage:", "Changes:"),
     "baseline_required": ("Testing needs a compatible system", "Why:", "Next:"), "plan_only": False},
    {"id": "encrypted-read", "scenario": "encrypted-layout", "exit": 3,
     "required": ("Not qualified for release", "Why:", "Next:", "Coverage:", "Changes:", "Full readback: full logical read complete"),
     "baseline_required": ("Not qualified for release", "Why:", "Next:", "Full readback: full logical read complete"), "plan_only": False},
    {"id": "plan-only-startup", "scenario": "sata-hdd", "exit": 0,
     "required": ("Procedure for this drive", "PLAN ONLY: no test"), "plan_only": True},
)


class ProfileError(ValueError):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def literal_version(source):
    try:
        declarations = [node.value for node in ast.parse(source.decode("utf-8")).body
                        if isinstance(node, ast.Assign) and
                        any(isinstance(item, ast.Name) and item.id == "VERSION" for item in node.targets)]
    except (UnicodeError, SyntaxError) as exc:
        raise ProfileError("Cannot parse runtime VERSION: " + str(exc)) from exc
    if (len(declarations) != 1 or not isinstance(declarations[0], ast.Constant) or
            not isinstance(declarations[0].value, str)):
        raise ProfileError("Runtime must have one literal VERSION string")
    version = declarations[0].value
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
                         r"(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?", version)
    if (not match or any(identifiers is not None and any(not item for item in identifiers.split("."))
                         for identifiers in match.group(4, 5))):
        raise ProfileError("Runtime VERSION must use semantic versioning")
    if match.group(4) and any(item.isdigit() and len(item) > 1 and item.startswith("0")
                             for item in match.group(4).split(".")):
        raise ProfileError("Numeric prerelease identifiers cannot have leading zeroes")
    return version


def read_baseline_files(root, commit):
    """Read the exact authored runtime from Git without a mutable checkout."""
    # Import the existing checked batch reader only in the profiler. The
    # lightweight per-process resource collector never needs the build stack.
    from build_release import git, read_git_blobs, PackageError
    objects = {}
    launcher, package = (("run.py", "source/disktest") if commit in (RC10_COMMIT, RC11_COMMIT, RC12_COMMIT, RC13_COMMIT)
                         else ("disktest.py", "disktest_core"))
    try:
        for entry in git(root, "ls-tree", "-rz", commit, "--", launcher, package).split(b"\0"):
            if not entry:
                continue
            metadata, raw_name = entry.split(b"\t", 1)
            mode, kind, object_id = metadata.decode("ascii").split()
            name = raw_name.decode("utf-8")
            if kind != "blob" or mode not in ("100644", "100755"):
                raise ProfileError("Baseline contains an unsupported runtime member")
            # The approved commit selects exactly one layout.
            # Authorizing it here must never add it to a current distribution.
            if (name != launcher and not re.fullmatch(re.escape(package) + r"/[A-Za-z_][A-Za-z0-9_]*\.py", name)
                    or name in objects):
                raise ProfileError("Unexpected or duplicate historical runtime path")
            objects[name] = object_id
        blobs = read_git_blobs(root, objects.values())
    except (PackageError, UnicodeError) as exc:
        raise ProfileError("Cannot read the exact baseline runtime tree: " + str(exc)) from exc
    if launcher not in objects:
        raise ProfileError("Baseline lacks its entry point")
    return {name: blobs[object_id] for name, object_id in objects.items()}


def baseline_source(root, reference):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", reference):
        raise ProfileError("Baseline must be a tag, branch or commit reference, without revision expressions")
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--verify", reference + "^{commit}"],
            cwd=str(root), stderr=subprocess.PIPE, timeout=10).decode("ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
            raise ProfileError("Git did not resolve an immutable baseline commit")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        raise ProfileError("Cannot read baseline from local Git. Fetch the selected published tag first: " + reference) from exc
    files = read_baseline_files(root, commit)
    entry = "run.py" if "run.py" in files else "disktest.py"
    version = literal_version(files["source/disktest/version.py"] if entry == "run.py" else files.get("disktest_core/version.py", files["disktest.py"]))
    if version not in REFERENCE_BASELINES:
        raise ProfileError("The comparison baseline must declare an approved published version: " +
                           ", ".join(REFERENCE_BASELINES))
    binding = runtime_binding_from_hashes({name: digest(data) for name, data in files.items()})
    if (commit, digest(files[entry]), binding["runtime_tree_sha256"]) != REFERENCE_BASELINES[version]:
        raise ProfileError("The comparison baseline must match its reviewed immutable commit and complete runtime tree")
    return {"commit": commit, "version": version, "files": files, "binding": binding}


def baseline_receipt(baseline, reference):
    return {"version": baseline["version"], "requested_ref": reference, "commit": baseline["commit"],
            "source_sha256": digest(baseline["files"]["run.py" if "run.py" in baseline["files"] else "disktest.py"]), **baseline["binding"]}


def command_for(script, case):
    argv = [sys.executable, "-I", "-B", "-S", str(script), "--simulate", case["scenario"],
            "--yes", "--job-checked", "--allow-destructive", "--no-log",
            "--accept-optional-smart-gap", "--output", "normal", "--color", "never", "--progress", "plain"]
    if case["plan_only"]:
        argv.append("--plan-only")
    return argv


def recording_arguments(script, case, role, comparable, baseline_log="BASELINE_DEBUG.jsonl", baseline_internal=False):
    argv = command_for(script, case)
    if comparable and role == "baseline" and not baseline_internal:
        at = argv.index("--no-log")
        argv[at:at+1] = ["--log-level", "debug", "--log", str(baseline_log)]
    return argv


def measure_case(script, case, role, comparable, timeout, cwd):
    """RC7 retains raw evidence with --no-log. Measure the previous raw
    journal path, not the previous entirely file-free path. No budget changes."""
    if not comparable:
        return measure(command_for(script, case), timeout, cwd)
    internal = text_transcripts(literal_version(metadata_sources(script)[0].read_bytes()))
    with tempfile.TemporaryDirectory(prefix="disktest-profile-journal-") as temporary:
        directory = Path(temporary)
        previous = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(directory / "state")
        baseline_log = directory / "baseline.jsonl"
        try:
            row, stdout, stderr = measure(recording_arguments(script, case, role, True, baseline_log, baseline_internal=internal), timeout, cwd)
            paths = ([baseline_log] if role == "baseline" and not internal else
                     list((directory / "state" / "disktest" / "logs").glob("session-*.jsonl")))
            if len(paths) != 1 or not paths[0].is_file():
                raise ProfileError("Measurement did not retain exactly one raw journal: " + role)
            raw = paths[0].read_bytes()
            events = [json.loads(line) for line in raw.splitlines()]
            if (not events or events[-1]["kind"] != "journal.close" or
                    [event["sequence"] for event in events] != list(range(1, len(events)+1))):
                raise ProfileError("Measured raw journal is incomplete: " + role)
            if internal and events[-1]["payload"].get("role") != "internal-debug":
                raise ProfileError("Current measurement did not retain the required internal journal")
            row["recording"] = {"bytes": len(raw), "sha256": digest(raw), "events": len(events),
                                "closed": True}
            return row, stdout, stderr
        finally:
            if previous is None:
                os.environ.pop("XDG_STATE_HOME", None)
            else:
                os.environ["XDG_STATE_HOME"] = previous


def wait_exit_status(status):
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    if os.WIFSIGNALED(status):
        return -os.WTERMSIG(status)
    raise ProfileError("Unexpected nonterminal child wait status")


def _resident_kib():
    """Current resident memory, not the process's inherited historical peak."""
    pages = int(Path("/proc/self/statm").read_text().split()[1])
    return pages * os.sysconf("SC_PAGE_SIZE") // 1024


def _measure_child(argv, timeout, cwd):
    """Collect one child's usage from an already-execed lightweight supervisor."""
    if sys.platform != "linux" or not hasattr(os, "wait4"):
        raise ProfileError("This profiler requires Linux wait4 resource accounting")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ProfileError("Timeout must be finite positive seconds")
    environment = dict(os.environ, TERM="dumb", NO_COLOR="1", COLUMNS="80", LINES="50", LC_ALL="C", TZ="UTC")
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        collector_rss = _resident_kib()
        tick = time.perf_counter()
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
            cwd=str(cwd), env=environment, start_new_session=True)
        timed_out = False
        usage = None
        try:
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    proc.returncode = wait_exit_status(status)
                    break
                if time.perf_counter() - tick >= timeout:
                    timed_out = True
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    _pid, status, usage = os.wait4(proc.pid, 0)
                    proc.returncode = wait_exit_status(status)
                    break
                time.sleep(0.002)
        finally:
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _pid, status, _usage = os.wait4(proc.pid, 0)
                proc.returncode = wait_exit_status(status)
        elapsed = time.perf_counter() - tick
        sizes = {"stdout": output.tell(), "stderr": errors.tell()}
        output.seek(0)
        errors.seek(0)
        stdout = output.read(CAPTURE_LIMIT + 1)
        stderr = errors.read(CAPTURE_LIMIT + 1)
    captured = sizes["stdout"] <= CAPTURE_LIMIT and sizes["stderr"] <= CAPTURE_LIMIT
    row = {"actual_exit": proc.returncode, "timed_out": timed_out,
           "wall_seconds": elapsed, "user_cpu_seconds": usage.ru_utime,
           "system_cpu_seconds": usage.ru_stime, "cpu_seconds": usage.ru_utime + usage.ru_stime,
           "peak_rss_kib": usage.ru_maxrss,
           "collector_rss_kib_before_launch": collector_rss,
           "stdout_bytes": sizes["stdout"], "stderr_bytes": sizes["stderr"],
           "stdout_sha256": digest(stdout) if captured else None,
           "stderr_sha256": digest(stderr) if captured else None,
           "output_complete": captured}
    return row, stdout.decode("utf-8", "backslashreplace"), stderr.decode("utf-8", "backslashreplace")


def _stop_collector(proc):
    """Allow its finally block to kill/reap the measured process group first."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate(timeout=3)


def measure(argv, timeout, cwd):
    """Exclude the main profiler's AST allocation from the child's RSS floor."""
    if sys.platform != "linux" or not hasattr(os, "wait4"):
        raise ProfileError("This profiler requires Linux wait4 resource accounting")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ProfileError("Timeout must be finite positive seconds")
    request = json.dumps({"argv": argv, "timeout": timeout, "cwd": str(cwd)})
    proc = subprocess.Popen([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--_collect"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, start_new_session=True)
    try:
        stdout, stderr = proc.communicate(request, timeout=timeout + 15)
    except subprocess.TimeoutExpired as exc:
        _stop_collector(proc)
        raise ProfileError("Resource collector exceeded its bounded deadline") from exc
    except BaseException:
        _stop_collector(proc)
        raise
    if proc.returncode:
        raise ProfileError("Resource collector failed: " + stderr.strip()[:512])
    try:
        row, stdout, stderr = json.loads(stdout)
    except (TypeError, ValueError) as exc:
        raise ProfileError("Resource collector returned an invalid receipt") from exc
    return row, stdout, stderr


def _collector_main():
    """Private transport; source inspection and report assembly stay outside."""
    def stop(_signum, _frame):
        raise InterruptedError("Resource collector interrupted")
    signal.signal(signal.SIGTERM, stop)
    try:
        request = json.load(sys.stdin)
        result = _measure_child(request["argv"], request["timeout"], request["cwd"])
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


def validate_output(case, row, stdout, stderr, variant="current"):
    compact = re.sub(r"\s+", " ", stdout + "\n" + stderr)
    required = case.get("baseline_required", case["required"]) if variant == "baseline" else case["required"]
    checks = {"expected_exit": row["actual_exit"] == case["exit"],
              "completed_without_timeout": not row["timed_out"],
              "bounded_complete_output": row["output_complete"],
              "synthetic_marker": "SYNTHETIC" in compact,
              "no_traceback": "Traceback" not in compact,
              "expected_disposition_and_coverage": all(text in compact for text in required)}
    if case["plan_only"]:
        # RC8 Normal exposes actual read-only discovery on plan-only runs.
        # Verify absence of operation/firmware attempts, not absence of every
        # read-only query. This does not change any wall or RSS budget.
        emitted = emitted_synthetic_commands(stdout)
        allowed_query = lambda command: command.startswith('smartctl ') and not re.search(r'(?:^|\s)(?:-t|--test)(?:=|\s|$)', command)
        checks["plan_did_not_execute"] = (all(allowed_query(command) for command in emitted) and
                                          "FINAL CONCLUSION" not in stdout and "\nResult\n" not in stdout and
                                          not re.search(r'(?m)^Step \d+ of ', stdout))
    if case["id"] in ("restricted-oem", "encrypted-read"):
        emitted = emitted_synthetic_commands(stdout)
        checks["no_displayed_writer"] = not any(token in line for line in emitted
            for token in ("parted ", "wipefs --all", "--rw=write", "dd if=/dev/zero", "blkdiscard "))
    return checks


def summarize(samples):
    result = {}
    for metric in ("wall_seconds", "cpu_seconds", "user_cpu_seconds", "system_cpu_seconds", "peak_rss_kib"):
        values = [sample[metric] for sample in samples]
        result[metric] = {"median": statistics.median(values), "minimum": min(values), "maximum": max(values)}
    return result


def evaluate_performance_gates(rows, repeats, applied, *, version=None):
    """Recompute gates from measurements; no retry/discard or mutable thresholds."""
    if type(applied) is not bool:
        raise ProfileError("Gate application must be an explicit Boolean")
    result = {"schema": 1, "contract": "rc3-p04-v1", "applied": applied,
              "status": "not-configured", "minimum_repeats": MIN_GATE_REPEATS,
              "rules": {metric: dict(limits) for metric, limits in GATE_RULES.items()}, "failures": [],
              "noise_policy": "One retained alternating paired run; no automatic rerun or discarded sample"}
    if version in RC10_LAYOUT:
        result.update(contract="rc10-workflow-v1", observations=[],
                      batch_wall={"cases": list(BATCH_CASES), "absolute_increase": BATCH_WALL_SECONDS})
    if not applied:
        return result
    if type(repeats) is not int or repeats < MIN_GATE_REPEATS:
        result["status"] = "unavailable"
        result["reason"] = "At least ten measured samples per source and case are required"
        return result
    for row in rows:
        for metric, limits in GATE_RULES.items():
            old = row["summary"]["baseline"][metric]["median"]
            new = row["summary"]["current"][metric]["median"]
            if (new - old > limits["absolute_increase"] and
                    new > old * (1 + limits["relative_increase"])):
                # Retain every previous budget crossing in the signed-off
                # evidence, even when it is informational for a full run.
                batch = result.get("batch_wall")
                observed = (metric == "wall_seconds" and batch and row["id"] in batch["cases"]
                            and new <= old + batch["absolute_increase"])
                result["observations" if observed else "failures"].append({"case": row["id"], "metric": metric,
                    "baseline_median": old, "current_median": new,
                    "difference": new - old, "ratio": new / old if old else None})
    result["status"] = "failed" if result["failures"] else "passed"
    return result


def accepted_rc7_performance_exception(report, gates):
    """One owner-approved software timing exception; never a measurement pass.

    The authorization applies only to the unchanged reviewed RC7 runtime and
    RC4 comparison, and only to the restricted-OEM wall-time budget. The
    absolute/relative ceilings bound the allowance for shared-host noise.
    Every sample and all other limits still require ordinary verification.
    """
    failures = gates.get("failures", [])
    return (report.get("version") == "0.9.0-rc.7" and
            report.get("runtime_tree_sha256") == "ffdc774a43df04be4bac6402dd6074a8f5f9edf084d4a78ad93e90ef4fac7a5a" and
            report.get("baseline", {}).get("commit") == REFERENCE_BASELINES["0.9.0-rc.4"][0] and
            report.get("status") == "failed" and gates.get("applied") is True and
            gates.get("status") == "failed" and len(failures) == 1 and
            failures[0].get("case") == "restricted-oem" and
            failures[0].get("metric") == "wall_seconds" and
            0 < failures[0].get("difference", math.inf) <= 0.5 and
            1 < failures[0].get("ratio", math.inf) <= 1.5)


def verify_recording(item, witnessed, require):
    value = item.get("recording")
    require(isinstance(value, dict) and value.get("closed") is True
            and type(value.get("bytes")) is int and value["bytes"] > 0
            and type(value.get("events")) is int and value["events"] > 0
            and isinstance(value.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]),
            "Missing raw journal witness")
    require(value["sha256"] not in witnessed, "Duplicate raw journal witness")
    witnessed.add(value["sha256"])


def verify_report(root, report, require_applied=False):
    """Reject stale or contradictory measurements before release aggregation."""
    root = Path(root).resolve()
    def require(condition, message):
        if not condition:
            raise ProfileError(message)
    require(isinstance(report, dict) and report.get("schema_version") == 3 and
            report.get("report_type") == "synthetic_process_performance" and report.get("status") in ("passed", "failed"),
            "Expected a schema-3 performance receipt")
    current = (root / "run.py").read_bytes()
    require(report.get("version") == literal_version(metadata_sources(root / "run.py")[0].read_bytes()),
            "Performance receipt version differs from the runtime")
    verify_runtime_binding(report, root, require)
    require(report.get("source_sha256") == digest(current), "Runtime changed since profiling")
    require(report.get("harness_sha256") == digest(Path(__file__).read_bytes()), "Profiler changed since execution")
    require(all(report.get(key) is True for key in ("source_unchanged", "harness_unchanged", "temporary_source_copies_unchanged")),
            "Profile inputs were not unchanged")
    require(all(report.get(key) is False for key in ("physical_qualification_performed",
                "native_disk_commands_run", "hardware_throughput_measured")), "Profile claims unsupported physical scope")
    require(type(report.get("performance_gate_applied")) is bool, "Performance gate application is not explicit")
    require(not require_applied or report["performance_gate_applied"], "Release requires applied performance gates")
    base = report.get("baseline", {})
    require(isinstance(base, dict) and isinstance(base.get("requested_ref"), str), "Baseline reference is missing")
    baseline = baseline_source(root, base["requested_ref"])
    require(base == baseline_receipt(baseline, base["requested_ref"]),
            "Baseline source/commit or complete runtime tree does not match Git")
    measurement = report.get("measurement", {})
    count = measurement.get("repeats_per_source_and_case")
    require(type(count) is int and 1 <= count <= 15 and measurement.get("warmups_per_source_and_case") == 1 and
            measurement.get("concurrent_measured_processes") == 1, "Invalid repeat/warm-up/concurrency declaration")
    require(measurement.get("fresh_resource_collector_per_process") is True and
            measurement.get("collector_resources_included") is False,
            "Measurements did not isolate the resource collector from the measured process")
    comparable = text_transcripts(report["version"])
    if comparable:
        require(measurement.get("recording_scope") == "one-raw-debug-journal-per-process", "RC7 must compare equivalent recorded work")
    rows = report.get("cases")
    require(isinstance(rows, list) and len(rows) == len(CASES), "Performance case set is incomplete")
    witnessed = set()
    for row, expected in zip(rows, CASES):
        require(isinstance(row, dict) and row.get("id") == expected["id"] and
                row.get("synthetic_scenario") == expected["scenario"] and
                row.get("arguments") == command_for(Path("run.py"), expected)[5:] and
                row.get("expected_exit") == expected["exit"] and row.get("expected_text") == list(expected["required"]),
                "Performance case arguments/expectation changed")
        if comparable:
            require(row.get("arguments_by_source") == {
                role: recording_arguments(Path("run.py"), expected, role, True, baseline_internal=text_transcripts(baseline["version"]))[5:]
                for role in ("baseline", "current")}, "Different raw recording arguments")
        expected_checks = set(validate_output(expected, {"actual_exit": expected["exit"],
            "timed_out": False, "output_complete": True}, "", ""))
        for label in ("baseline", "current"):
            warmup = row.get("warmups", {}).get(label, {})
            require(warmup.get("status") == "passed" and set(warmup.get("checks", {})) == expected_checks and
                    all(value is True for value in warmup["checks"].values()), "Warm-up was not validated")
            if comparable:
                verify_recording(warmup, witnessed, require)
            samples = row.get("samples", {}).get(label)
            require(isinstance(samples, list) and len(samples) == count, "Measured process count does not match repeats")
            for index, sample in enumerate(samples, 1):
                require(isinstance(sample, dict) and sample.get("iteration") == index and sample.get("status") == "passed" and
                    sample.get("actual_exit") == expected["exit"] and sample.get("timed_out") is False and
                    sample.get("output_complete") is True, "Measured process did not meet its expectation")
                if comparable:
                    verify_recording(sample, witnessed, require)
                require(set(sample.get("checks", {})) == expected_checks and
                    all(value is True for value in sample["checks"].values()), "Missing/failed process validation")
                for key in ("wall_seconds", "cpu_seconds", "user_cpu_seconds", "system_cpu_seconds", "peak_rss_kib"):
                    value = sample.get(key)
                    require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
                            "Invalid measured quantity: " + key)
                require(sample["wall_seconds"] > 0 and type(sample["peak_rss_kib"]) is int and sample["peak_rss_kib"] > 0,
                        "Wall time and peak resident memory must be positive")
                require(type(sample.get("collector_rss_kib_before_launch")) is int and
                        sample["collector_rss_kib_before_launch"] > 0, "Collector resident-memory observation is missing")
                require(sample["cpu_seconds"] == sample["user_cpu_seconds"] + sample["system_cpu_seconds"],
                        "CPU total differs from per-child accounting")
                for stream in ("stdout", "stderr"):
                    require(type(sample.get(stream + "_bytes")) is int and 0 <= sample[stream + "_bytes"] <= CAPTURE_LIMIT and
                            isinstance(sample.get(stream + "_sha256"), str) and
                            re.fullmatch(r"[0-9a-f]{64}", sample[stream + "_sha256"]), "Invalid output receipt")
            require(row.get("summary", {}).get(label) == summarize(samples), "Median/range summary does not match measured samples")
        for metric in ("wall_seconds", "cpu_seconds", "peak_rss_kib"):
            old, new = (row["summary"][label][metric]["median"] for label in ("baseline", "current"))
            require(row.get("comparison", {}).get(metric) == {"median_difference": new - old,
                "current_to_baseline_median_ratio": new / old if old else None}, "Comparison does not match measured samples")
    gates = evaluate_performance_gates(rows, count, report["performance_gate_applied"], version=report["version"])
    require(report.get("performance_gates") == gates, "Performance gate result differs from measured samples and fixed rules")
    expected_status = "passed" if report["performance_gate_applied"] else "not-configured"
    exception = accepted_rc7_performance_exception(report, gates)
    # Earlier workshop releases retained their original advisory contract.
    # RC10's redesigned effect/evidence path requires measured passing gates.
    advisory = (workshop_followup(report["version"]) and report["version"] not in RC10_LAYOUT and report["performance_gate_applied"] and
                gates["status"] == "failed" and bool(gates["failures"]) and report["status"] == "failed")
    require((gates["status"] == expected_status and report["status"] == "passed") or exception or advisory,
            "Performance budget is failed or unavailable")
    result = {"status": "accepted_exception" if exception else "budget_exceeded" if advisory else "passed",
              "case_count": len(rows), "measured_processes": len(rows) * count * 2,
              "source_sha256": report["source_sha256"], "baseline_commit": baseline["commit"]}
    if advisory:
        result["measurement_status"] = "failed"
        result["budget_findings"] = gates["failures"]
    if exception:
        result["exception"] = {"scope": "RC7-only restricted-OEM synthetic wall time",
                               "measurement_status": "failed",
                               "failure": gates["failures"][0],
                               "maximum_increase_seconds": 0.5, "maximum_ratio": 1.5}
    return result


def profile(root, reference=DEFAULT_BASELINE, repeats=10, timeout=30, apply_gates=False):
    root = Path(root).resolve()
    if type(repeats) is not int or not 1 <= repeats <= 15:
        raise ProfileError("Repeat count must be an integer from 1 through 15")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 1 <= timeout <= 120:
        raise ProfileError("Per-process timeout must be from 1 through 120 seconds")
    if apply_gates and repeats < MIN_GATE_REPEATS:
        raise ProfileError("Applied performance gates require at least ten repetitions")
    current = (root / "run.py").read_bytes()
    version = literal_version(metadata_sources(root / "run.py")[0].read_bytes())
    runtime_before = runtime_binding(root)
    baseline = baseline_source(root, reference)
    harness_path = Path(__file__).resolve()
    harness_hash = digest(harness_path.read_bytes())
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    load_before = list(os.getloadavg())
    comparable = text_transcripts(version)
    rows = []
    with tempfile.TemporaryDirectory(prefix="disktest-profile-") as temporary:
        paths = {}
        current_files = {path.relative_to(root).as_posix(): path.read_bytes() for path in runtime_files(root)}
        for label, files in (("baseline", baseline["files"]), ("current", current_files)):
            directory = Path(temporary) / label
            directory.mkdir()
            paths[label] = directory / ("run.py" if "run.py" in files else "disktest.py")
            for name, data in files.items():
                destination = directory / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
        for case in CASES:
            samples = {"baseline": [], "current": []}
            warmups = {}
            for label in ("baseline", "current"):
                row, stdout, stderr = measure_case(paths[label], case, label, comparable, timeout, root)
                checks = validate_output(case, row, stdout, stderr, variant=label)
                warmups[label] = {"status": "passed" if all(checks.values()) else "failed", "checks": checks}
                if comparable:
                    warmups[label]["recording"] = row["recording"]
                if not all(checks.values()):
                    raise ProfileError("Warm-up failed for %s %s: %s" % (label, case["id"], checks))
            for iteration in range(repeats):
                order = ("baseline", "current") if iteration % 2 == 0 else ("current", "baseline")
                for label in order:
                    row, stdout, stderr = measure_case(paths[label], case, label, comparable, timeout, root)
                    checks = validate_output(case, row, stdout, stderr, variant=label)
                    row.update(iteration=iteration + 1, checks=checks,
                               status="passed" if all(checks.values()) else "failed")
                    samples[label].append(row)
            summary = {label: summarize(values) for label, values in samples.items()}
            comparison = {}
            for metric in ("wall_seconds", "cpu_seconds", "peak_rss_kib"):
                old = summary["baseline"][metric]["median"]
                new = summary["current"][metric]["median"]
                comparison[metric] = {"median_difference": new - old,
                                      "current_to_baseline_median_ratio": new / old if old else None}
            # Actual commands refer to removed temporary paths. Preserve portable
            # source roles plus their exact hashes instead of stale path names.
            rows.append({"id": case["id"], "synthetic_scenario": case["scenario"],
                "arguments": command_for(Path("run.py"), case)[5:],
                "expected_exit": case["exit"], "expected_text": list(case["required"]),
                "warmups": warmups, "samples": samples, "summary": summary, "comparison": comparison})
            if comparable:
                rows[-1]["arguments_by_source"] = {role: recording_arguments(Path("run.py"), case, role, True, baseline_internal=text_transcripts(baseline["version"]))[5:] for role in ("baseline", "current")}
        copies_unchanged = (runtime_binding(paths["baseline"].parent) == baseline["binding"]
                            and runtime_binding(paths["current"].parent) == runtime_before)
    source_unchanged = (digest((root / "run.py").read_bytes()) == digest(current)
                        and runtime_binding(root) == runtime_before)
    harness_unchanged = digest(harness_path.read_bytes()) == harness_hash
    success = source_unchanged and harness_unchanged and copies_unchanged and all(
        sample["status"] == "passed" for row in rows for values in row["samples"].values() for sample in values)
    gates = evaluate_performance_gates(rows, repeats, apply_gates, version=version)
    success = success and gates["status"] in ("passed", "not-configured")
    return {"schema_version": 3, **runtime_before,
        "report_type": "synthetic_process_performance", "version": version,
        "status": "passed" if success else "failed", "started_utc": started,
        "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "source_sha256": digest(current), "source_unchanged": source_unchanged,
        "harness_sha256": harness_hash, "harness_unchanged": harness_unchanged,
        "temporary_source_copies_unchanged": copies_unchanged,
        "baseline": baseline_receipt(baseline, reference),
        "interpreter": {"path": sys.executable, "version": platform.python_version(),
                        "implementation": platform.python_implementation(), "flags": ["-I", "-B", "-S"]},
        "host": {"platform": platform.platform(), "machine": platform.machine(),
                 "logical_cpu_count": os.cpu_count(), "load_average_before": load_before,
                 "load_average_after": list(os.getloadavg())},
        "measurement": {"recording_scope": "one-raw-debug-journal-per-process" if comparable else "no-recording",
            "repeats_per_source_and_case": repeats, "warmups_per_source_and_case": 1,
            "per_process_timeout_seconds": timeout, "concurrent_measured_processes": 1,
            "fresh_resource_collector_per_process": True, "collector_resources_included": False,
            "ordering": "Alternating baseline/current order in paired iterations after one verified warm-up each",
            "wall_clock": "perf_counter around process launch through wait4 completion; includes up to 2ms polling delay",
            "cpu_and_memory": "Per-child Linux wait4 rusage from a fresh lightweight collector; CPU in seconds, peak resident set in KiB",
            "output": "Regular temporary files; digests retained, buffers removed",
            "environment": {"TERM": "dumb", "NO_COLOR": "1", "COLUMNS": "80", "LINES": "50", "LC_ALL": "C", "TZ": "UTC"}},
        "scope": "Actual fresh Python CLI processes using built-in synthetic backends; software startup/planning/presentation/execution overhead only",
        "performance_gate_applied": apply_gates, "performance_gates": gates, "physical_qualification_performed": False,
        "native_disk_commands_run": False, "hardware_throughput_measured": False,
        "limitations": ["Not a physical drive, controller, native utility or I/O throughput benchmark",
            "Child RSS includes its lightweight collector's pre-exec footprint; that footprint is recorded separately and never subtracted",
            "Small samples on a shared host; no CPU affinity, cache isolation or statistical significance claim",
            "Version changes include added validation/provenance; a longer software run is not a storage throughput regression",
            "RC7+ retains one raw Debug journal even with --no-log. Earlier baselines explicitly record Debug; RC7 and later baselines record the same internal journal. Budget findings remain recorded.",
            "A passed applied gate meets the declared software wall/RSS limits; it makes no storage throughput claim"],
        "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify", type=Path, help="Verify a retained receipt against current source/tool and local Git baseline")
    parser.add_argument("--baseline-ref", default=DEFAULT_BASELINE)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--apply-gates", action="store_true", help="Apply version-bound performance rules with >=10 samples; required by release aggregation")
    parser.add_argument("--timeout", type=float, default=30)
    options = parser.parse_args()
    try:
        if options.verify:
            result = verify_report(ROOT, json.loads(options.verify.read_text(encoding="utf-8")))
            print(json.dumps(result, sort_keys=True))
            return 0
        report = profile(ROOT, options.baseline_ref, options.repeats, options.timeout, options.apply_gates)
        options.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = options.output.with_name(options.output.name + ".tmp")
        try:
            temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(str(temporary), str(options.output))
        finally:
            if temporary.exists():
                temporary.unlink()
    except (ProfileError, OSError, ValueError) as exc:
        print("Performance profile failed: " + str(exc), file=sys.stderr)
        return 2
    print("%s synthetic performance cases, %s measured fresh processes; %s" %
          (len(report["cases"]), len(report["cases"]) * options.repeats * 2, report["status"]))
    for row in report["cases"]:
        old, new = (row["summary"][label]["wall_seconds"]["median"] for label in ("baseline", "current"))
        print("%s: median wall %.6fs -> %.6fs" % (row["id"], old, new))
    for row in report["performance_gates"].get("observations", []):
        print("%s: previous wall budget exceeded by workflow timing (delta %+.3f s, %.2fx baseline)"
              % (row["case"], row["difference"], row["ratio"]))
    if report["status"] == "passed":
        return 0
    try:
        disposition = verify_report(ROOT, report, require_applied=True)
    except (ProfileError, OSError, ValueError) as exc:
        print("Performance qualification failed: " + str(exc), file=sys.stderr)
        return 1
    if disposition["status"] == "budget_exceeded":
        print("Software profile complete; historical timing/RSS budget findings retained as advisory.")
        return 0
    if disposition["status"] == "accepted_exception":
        print("RC7 performance target FAILED; explicitly accepted restricted-OEM timing exception.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(_collector_main() if sys.argv[1:] == ["--_collect"] else main())
