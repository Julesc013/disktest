#!/usr/bin/env python3
"""Run offline regressions and bind the result to code and fixture bytes.

This suite uses synthetic protocol/topology fixtures, process/PTY workers and
disposable regular files. It does not qualify physical storage devices.
"""
import argparse
import datetime
import hashlib
import json
import platform
import sys
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def revision():
    paths = {ROOT / "run.py"}
    paths.update((ROOT / "tests").rglob("*.py"))
    paths.update(path for path in (ROOT / "tests" / "fixtures").rglob("*")
                 if path.is_file() and "__pycache__" not in path.parts)
    paths.update(path for path in (ROOT / "examples/disktest/policy.example.json", ROOT / "examples/disktest/preferences.example.json")
                 if path.is_file())
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(paths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-json", required=True, type=Path)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    before = revision()
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    tick = time.monotonic()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=2 if args.verbose else 1).run(suite)
    after = revision()
    unchanged = before == after
    report = {
        "scope": "Offline fixtures, subprocess/PTY supervision and disposable regular files; no physical disk qualification",
        "started_utc": started,
        "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "interpreter": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "duration_seconds": round(time.monotonic() - tick, 3),
        "test_methods_run": result.testsRun,
        "failure_entries": len(result.failures),
        "error_entries": len(result.errors),
        "failure_tests": [case.id() for case, _ in result.failures],
        "error_tests": [case.id() for case, _ in result.errors],
        "skips": [{"test": case.id(), "reason": reason} for case, reason in result.skipped],
        "expected_failures": [case.id() for case, _ in result.expectedFailures],
        "unexpected_successes": [case.id() for case in result.unexpectedSuccesses],
        "suite_successful": result.wasSuccessful(),
        "source_tests_and_fixtures_unchanged": unchanged,
        "source_sha256": before["run.py"],
        "test_source_hashes": {name: digest for name, digest in before.items()
                               if name.startswith("tests/") and name.endswith(".py")},
        "fixture_and_config_hashes": {name: digest for name, digest in before.items()
                                      if name != "run.py" and not name.endswith(".py")},
        "changed_files": sorted(name for name in set(before) | set(after)
                                if before.get(name) != after.get(name)),
        "status": "passed" if result.wasSuccessful() and unchanged else "failed",
    }
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Validation revision: " + report["source_sha256"])
    print("Runtime, test and fixture bytes unchanged during run: " + str(unchanged))
    print("Report: " + str(args.report_json))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
