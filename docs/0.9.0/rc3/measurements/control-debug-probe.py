#!/usr/bin/env python3
"""Reproduce RC2 observability gaps with synthetic targets and private files only.

This is an audit measurement, not hardware qualification or a runtime test gate.
Run from any directory; the optional argument selects the checked-out runtime.
The JSON receipt is printed to stdout. All logs/reports are disposable private
regular files. No native command or physical target operation is permitted.
"""
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock


DEFAULT_SOURCE = Path(__file__).resolve().parents[4] / "disktest.py"
SOURCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_SOURCE
source_bytes = SOURCE.read_bytes()
spec = importlib.util.spec_from_file_location("disktest_control_debug_audit", str(SOURCE))
dc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = dc
spec.loader.exec_module(dc)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def json_projection(value):
    """Compare report serialization fairly: tuples become JSON arrays."""
    return json.loads(json.dumps(value, sort_keys=True, allow_nan=False))


def invoke(scenario, with_log=False, internal_fault=False):
    captures = []
    fault = {"injected": False}
    original_new = dc.new_target_runtime
    original_operation = dc.Execution.run_operation

    def capture_new(config, ui):
        runner, probe = original_new(config, ui)
        assert runner.simulated and isinstance(runner, dc.SimRunner)
        captures.append((runner, ui))
        return runner, probe

    def operation(execution, step):
        if internal_fault and not fault["injected"]:
            fault.update(injected=True, step=step.key,
                         observation_count_before=len(execution.runner.observations))
            try:
                raise KeyError("synthetic internal audit cause")
            except KeyError as cause:
                raise ValueError("synthetic internal audit failure") from cause
        return original_operation(execution, step)

    with tempfile.TemporaryDirectory(prefix="disktest-control-debug-audit-") as temporary:
        base = Path(temporary)
        report_path, log_path = base / "result.json", base / "evidence.txt"
        argv = ["--simulate", scenario, "--yes", "--job-checked", "--allow-destructive",
                "--output", "debug", "--color", "never", "--progress", "plain",
                "--report", str(report_path)]
        argv += ["--log", str(log_path), "--log-level", "debug"] if with_log else ["--no-log"]
        screen, errors = io.StringIO(), io.StringIO()
        # This backstop prevents accidental promotion of a synthetic scenario
        # into a native utility launch. Local regular-file log/report workers
        # retain the runtime's ordinary supervised implementation.
        with mock.patch.object(dc, "new_target_runtime", side_effect=capture_new), \
                mock.patch.object(dc.Execution, "run_operation", operation), \
                mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("native launch forbidden in this probe")), \
                contextlib.redirect_stdout(screen), contextlib.redirect_stderr(errors):
            code = dc.main(argv)
        assert len(captures) == 1, "Exactly one synthetic target expected"
        runner, ui = captures[0]
        execution = ui.completed_execution
        terminal = screen.getvalue()
        stderr = errors.getvalue()
        log_text = log_path.read_text() if log_path.exists() else ""
        report_text = report_path.read_text() if report_path.exists() else ""
        report = json.loads(report_text) if report_text else {}
        prefixes = ("Command provenance:", "Finding:", "Finding closure:",
                    "Target observation:", "Approved plan SHA256:", "Runtime: Python")
        recovery = list(runner.recovery.events) if hasattr(runner, "recovery") else list(execution.recovery.events)
        result = {
            "scenario": scenario, "with_debug_file_log": with_log,
            "argv": [arg.replace(temporary, "<private-temporary-directory>") for arg in argv],
            "exit_code": code, "terminal_bytes": len(terminal.encode()), "terminal_sha256": sha(terminal),
            "stderr": stderr.replace(temporary, "<private-temporary-directory>"),
            "file_log_bytes": len(log_text.encode()), "file_log_sha256": sha(log_text) if log_text else None,
            "report_created": bool(report), "report_sha256": sha(report_text) if report_text else None,
            "prefix_counts": {prefix: {"terminal": terminal.count(prefix), "file_log": log_text.count(prefix)} for prefix in prefixes},
            "retained_observations": len(runner.observations),
            "exported_observations": len(report.get("observations", [])),
            "export_matches_retained_observations": report.get("observations") == json_projection(runner.observations),
            "retained_recovery_events": len(recovery),
            "exported_recovery_events": len(report.get("recovery_events", [])),
            "export_matches_retained_recovery_events": report.get("recovery_events") == recovery,
            "retained_observation_events": len(runner.observation_events),
            "export_matches_retained_observation_events": report.get("observation_events") == runner.observation_events,
            "recovery_states": [item["state"] for item in recovery],
            "recovery_route_ids": sorted({item["route_id"] for item in recovery}),
            "recovery_route_ids_visible_in_terminal": sorted({item["route_id"] for item in recovery if item["route_id"] in terminal}),
            "recovery_route_ids_visible_in_file_log": sorted({item["route_id"] for item in recovery if item["route_id"] in log_text}),
            "full_native_json_visible": '"smart_status"' in terminal or '"jobs"' in terminal,
            "first_observation_id": runner.observations[0]["id"] if runner.observations else None,
        }
        if internal_fault:
            count = fault["observation_count_before"]
            result["injected_fault"] = dict(fault,
                later_synthetic_commands=[item["argv"] for item in runner.observations[count:]],
                terminal_contains_message="synthetic internal audit failure" in terminal,
                terminal_contains_exception_type="ValueError" in terminal,
                terminal_contains_original_cause="synthetic internal audit cause" in terminal,
                report_contains_original_cause="synthetic internal audit cause" in report_text,
                failures=list(execution.outcome.failures),
                verdict=execution.outcome.verdict,
                stopped_unsafe=execution.outcome.stopped_unsafe)
        return result


def diagnostic_eviction():
    """Retained observation records survive; queued excerpts silently evict."""
    screen = io.StringIO()
    runner = dc.SimRunner("sata-hdd", dc.UI("never", screen, output="debug"))
    for index in range(17):
        argv = ["smartctl", "--json=o", "-a", runner.device.path]
        result = dc.CommandResult(argv, 1, stderr="synthetic diagnostic %02d\n" % index)
        runner.command_finished(result, runner.command_started(argv))
        runner.remember_diagnostic(result, "synthetic queue audit")
    queued_before = len(runner.pending_diagnostics)
    observations_before = len(runner.observations)
    runner.show_diagnostics()
    terminal = screen.getvalue()
    return {
        "synthetic_failures": 17, "retained_observations": observations_before,
        "queued_excerpts_before_show": queued_before,
        "first_excerpt_present": "synthetic diagnostic 00" in terminal,
        "last_excerpt_present": "synthetic diagnostic 16" in terminal,
        "eviction_counter_attributes": sorted(name for name in vars(runner) if "drop" in name or "evict" in name),
        "notice_of_queue_eviction": any(term in terminal.lower() for term in ("evicted", "dropped diagnostic", "older diagnostic")),
        "terminal_sha256": sha(terminal),
    }


def observation_event_projection():
    """A nonempty observation-event positive control, without device queries."""
    class MemoryLog:
        path = ""
        level = "debug"
        active = False
        failed = False

        def __init__(self):
            self.records = []

        def write(self, text, category="display"):
            self.records.append((category, text))

    screen, log = io.StringIO(), MemoryLog()
    ui = dc.UI("never", screen, output="debug", log=log)
    runner = dc.SimRunner("sata-hdd", ui)
    probe = dc.SimProbe(runner, ui)
    execution = dc.Execution(runner.device, dc.Config(simulate="sata-hdd"), runner, probe, ui)
    original_argv = ["smartctl", "--json=o", "-x", runner.device.path]
    replacement_argv = ["smartctl", "--json=o", "-a", runner.device.path]
    original = runner.command_finished(dc.CommandResult(original_argv, 1, stderr="synthetic rejected query"),
                                       runner.command_started(original_argv))
    replacement = runner.command_finished(dc.CommandResult(replacement_argv, 0, stdout="synthetic observation"),
                                          runner.command_started(replacement_argv))
    runner.mark_diagnostic_recovered(original, replacement, "synthetic projection audit")
    document = dc.qualification_report(execution, {"sha256": hashlib.sha256(source_bytes).hexdigest()})
    marker = "recovered-optional"
    return {
        "retained_event_count": len(runner.observation_events),
        "event": runner.observation_events[0],
        "export_matches_retained_events": document["observation_events"] == runner.observation_events,
        "event_marker_visible_in_terminal": marker in screen.getvalue(),
        "event_marker_visible_in_debug_file_sink": any(marker in value for _, value in log.records),
        "provenance_records_in_debug_file_sink": sum(value.startswith("Command provenance:") for _, value in log.records),
    }


def finalization_fault():
    """Inject one close failure after a synthetic empty execution settles.

    This isolates Execution's finally block; it does not assert that the
    ordinary runtime naturally supplies an invalid descriptor.
    """
    screen = io.StringIO()
    ui = dc.UI("never", screen, output="debug")
    runner = dc.SimRunner("sata-hdd", ui)
    probe = dc.SimProbe(runner, ui)
    execution = dc.Execution(runner.device, dc.Config(simulate="sata-hdd"), runner, probe, ui)
    execution.plan = []
    real_close = os.close
    with tempfile.TemporaryDirectory(prefix="disktest-close-audit-") as temporary:
        first = os.open(str(Path(temporary) / "first"), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        second = os.open(str(Path(temporary) / "second"), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        identities = {fd: os.fstat(fd) for fd in (first, second)}
        execution.fds = [first, second]
        runner.pass_fds = [first, second]

        def still_owned(fd):
            try:
                observed = os.fstat(fd)
            except OSError:
                return False
            expected = identities[fd]
            return (observed.st_dev, observed.st_ino) == (expected.st_dev, expected.st_ino)

        def faulty_close(fd):
            if fd == first:
                raise OSError("synthetic descriptor close failure")
            return real_close(fd)

        caught = None
        try:
            with mock.patch.object(execution, "preflight"), \
                    mock.patch.object(execution, "checkpoint_session") as checkpoint, \
                    mock.patch.object(execution, "summary") as summary, \
                    mock.patch.object(dc.os, "close", side_effect=faulty_close):
                try:
                    execution.execute()
                except OSError as error:
                    caught = str(error)
                second_still_open = still_owned(second)
                result = {
                    "injected_exception": caught,
                    "second_regular_file_descriptor_still_open": second_still_open,
                    "second_descriptor_still_in_runner_pass_fds": second in runner.pass_fds,
                    "final_checkpoint_attempted": any(call.kwargs.get("status") for call in checkpoint.call_args_list),
                    "summary_called": bool(summary.call_count),
                    "native_worker_active": runner.active is not None,
                }
        finally:
            for fd in (first, second):
                if still_owned(fd):
                    real_close(fd)
        return result


receipt = {
    "measurement": "RC2 control/debug visibility; synthetic observations only",
    "measured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    "source_name": SOURCE.name,
    "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
    "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "runtime_version": dc.VERSION,
    "python_version": sys.version.split()[0],
    "no_native_subprocesses_permitted": True,
    "no_physical_targets_accessed": True,
    "cases": [invoke("sata-hdd"), invoke("async-fallback"), invoke("async-fallback", with_log=True),
              invoke("sata-hdd", internal_fault=True)],
    "diagnostic_eviction": diagnostic_eviction(),
    "observation_event_projection": observation_event_projection(),
    "finalization_fault": finalization_fault(),
}
receipt["source_unchanged"] = SOURCE.read_bytes() == source_bytes
assert receipt["source_unchanged"]
print(json.dumps(receipt, indent=2, sort_keys=True))
