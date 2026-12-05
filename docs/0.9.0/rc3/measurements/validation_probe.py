#!/usr/bin/env python3
"""Focused RC3 audit controls: import cost, parser supervision, existing tests.

Supervision uses an explicit same-session Python fixture and forces the normal
capture object to parse its synthetic stdout as fio JSON. It is not native fio
qualification and never accepts a device. Instrumentation is in-memory only.
"""
import argparse
import cProfile
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import pstats
import resource
import signal
import statistics
import subprocess
import sys
import time
import types
import unittest

ROOT = Path(__file__).resolve().parents[4]
SOURCE_HASH = "13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def import_child(root):
    source = (root / "disktest.py").read_bytes()
    tick = time.perf_counter()
    code = compile(source, str(root / "disktest.py"), "exec")
    compile_seconds = time.perf_counter() - tick
    module = types.ModuleType("rc3_import_profile_runtime")
    module.__file__ = str(root / "disktest.py")
    sys.modules[module.__name__] = module
    profile = cProfile.Profile()
    tick = time.perf_counter()
    profile.enable()
    exec(code, module.__dict__)
    profile.disable()
    execution_seconds = time.perf_counter() - tick
    stats = pstats.Stats(profile)
    entries = []
    for (filename, line, symbol), (primitive, calls, exclusive, cumulative, _callers) in sorted(
            stats.stats.items(), key=lambda pair: pair[1][3], reverse=True)[:20]:
        entries.append({"file": filename, "line": line, "symbol": symbol,
                        "primitive_calls": primitive, "calls": calls,
                        "exclusive_seconds": exclusive, "cumulative_seconds": cumulative})
    return {"compile_seconds": compile_seconds, "profiled_module_execution_seconds": execution_seconds,
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "top_cumulative_calls": entries}


def imports(root):
    rows = []
    for _ in range(3):
        result = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                                 "--root", str(root), "--_import-child"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=True)
        rows.append(json.loads(result.stdout))
    return {"samples": rows, "scope": "Three fresh processes; compile unprofiled; exec uses cProfile and therefore is not a normal-CLI latency estimate."}


def supervision(root):
    runtime = load("rc3_supervision_runtime", root / "disktest.py")
    fixtures = load("rc3_runner_fixtures", root / "tests/runner_fixtures.py")
    capture_type = runtime.CommandOutputCapture
    document_bytes = 2 * 1024 * 1024
    worker = ("import json,sys; "
              "empty=json.dumps({'jobs':[{'error':0,'padding':''}]},separators=(',',':')); "
              "data=empty.replace('\"padding\":\"\"','\"padding\":\"'+'x'*(%d-len(empty))+'\"'); "
              "sys.stdout.write(data);sys.stdout.flush();sys.stderr.write('fixture terminal marker\\n')") % document_bytes
    results = []
    for case in ("raw-complete", "fio-complete", "fio-interrupt"):
        feeds, ticks, state = [], [], {"signal_requested_at": None}

        class MeasuredCapture(capture_type):
            def __init__(self, limit, fio_json=False):
                super().__init__(limit, fio_json=case != "raw-complete")

            def feed(self, stream, data):
                # Signal this supervised fixture's parent at a known parser
                # boundary. The Runner's installed handler records cancellation;
                # it cannot resume the control loop until feed returns.
                if (case == "fio-interrupt" and stream == "stdout" and self.fio and
                        len(self.fio.buffer) >= 1024 * 1024 and state["signal_requested_at"] is None):
                    state["signal_requested_at"] = time.perf_counter()
                    os.kill(os.getpid(), signal.SIGINT)
                start = time.perf_counter()
                result = super().feed(stream, data)
                feeds.append({"stream": stream, "bytes": len(data),
                              "seconds": time.perf_counter() - start})
                return result

        runtime.CommandOutputCapture = MeasuredCapture
        ui = runtime.UI("never", io.StringIO(), output="normal")
        runner = fixtures.fixture_runner(runtime, ui)
        runner.tick_check = lambda: ticks.append(time.perf_counter())
        runner.tick_interval = .001
        runner.cancel_grace, runner.kill_grace = .2, .5
        tick = time.perf_counter()
        try:
            result = runner.run([sys.executable, "-I", "-B", "-c", worker,
                                 "--output-format=json"], timeout=20, display=False, announce=False)
        finally:
            runtime.CommandOutputCapture = capture_type
        finished = time.perf_counter()
        row = {"case": case, "elapsed_seconds": finished - tick,
               "stdout_bytes_retained": len(result.stdout.encode()), "returncode": result.returncode,
               "interrupted": result.interrupted, "timed_out": result.timed_out,
               "runner_active_cleared": runner.active is None,
               "tick_calls": len(ticks),
               "max_tick_gap_seconds": max((b - a for a, b in zip(ticks, ticks[1:])), default=0),
               "max_feed_seconds": max((item["seconds"] for item in feeds), default=0),
               "feed_calls": len(feeds), "stdout_bytes_read": sum(item["bytes"] for item in feeds if item["stream"] == "stdout"),
               "feed_chunk_sizes": sorted(set(item["bytes"] for item in feeds if item["stream"] == "stdout")),
               "signal_to_return_seconds": None if state["signal_requested_at"] is None else finished - state["signal_requested_at"]}
        assert runner.active is None and not result.timed_out
        if case == "fio-interrupt":
            assert result.interrupted and state["signal_requested_at"] is not None
            try:
                runtime.parse_fio_result(result)
            except runtime.CheckError:
                row["interrupted_output_rejected_as_completion"] = True
            else:
                raise AssertionError("Interrupted output became completion")
        else:
            assert result.returncode == 0 and not result.interrupted
            assert len(result.stdout.strip().encode()) == document_bytes
        results.append(row)
    return {"cases": results, "document_bytes": document_bytes,
            "fixture_override": "Existing test-only same-session admission for Python; capture parser selected in-memory; all production Runner loop/cleanup logic retained.",
            "scope": "Single sample per condition; real controlled Python pipes/process/signal, no native fio/storage throughput or physical qualification."}


def tests(root):
    sys.path.insert(0, str(root / "tests"))
    recorder = load("rc3_suite_recorder", root / "tests/run_suite_08.py")
    identifiers = ["test_runner_07.FioFramesTests", "test_core_hardening.StrictEvidenceTests",
                   "test_performance_tooling_083.ProfileBoundaryTests",
                   "test_release_packaging_082.ReleasePackagingTests"]
    before = recorder.revision()
    suite = unittest.defaultTestLoader.loadTestsFromNames(identifiers)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2,
                                   resultclass=recorder.EvidenceTestResult).run(suite)
    after = recorder.revision()
    unchanged = before == after
    assert result.wasSuccessful() and unchanged
    return {"selected_classes": identifiers, "test_methods_run": result.testsRun,
            "outcomes": result.test_outcomes, "source_tests_and_fixtures_unchanged": unchanged,
            "failures": len(result.failures), "errors": len(result.errors),
            "skips": [{"id": case.id(), "reason": reason} for case, reason in result.skipped],
            "transcript_sha256": hashlib.sha256(stream.getvalue().encode()).hexdigest(),
            "input_sha256": before,
            "scope": "Existing targeted regression tests; no full-suite result or new performance gate claimed."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--section", choices=("imports", "supervision", "tests"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--_import-child", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    assert sha(root / "disktest.py") == SOURCE_HASH
    if args._import_child:
        print(json.dumps(import_child(root)))
        return
    assert args.section is not None and args.output is not None
    report = {"schema_version": 1, "report_type": "rc3_targeted_validation_probe",
              "audited_base_commit": "510379f6a7bea72c06e3ef858600e8952b6e4f15",
              "runtime_sha256": SOURCE_HASH, "probe_sha256": sha(Path(__file__)),
              "section": args.section, "python": sys.version, "platform": platform.platform(),
              "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "native_disk_commands_run": False, "physical_qualification_performed": False}
    report["observations"] = globals()[args.section](root)
    report["runtime_unchanged"] = sha(root / "disktest.py") == SOURCE_HASH
    assert report["runtime_unchanged"]
    report["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"section": args.section, "output": str(args.output), "runtime_unchanged": True}))


if __name__ == "__main__":
    main()
