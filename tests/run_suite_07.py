#!/usr/bin/env python3
"""Run the offline test suite and record the exact source/test revision.

The discovered test methods use synthetic fixtures and disposable regular
files. Native physical-device testing is deliberately outside this runner.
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
    paths = [ROOT / "disktest.py"] + sorted((ROOT / "tests").rglob("*.py"))
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths}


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
    elapsed = time.monotonic() - tick
    after = revision()
    unchanged = before == after
    report = {
        "scope": "Offline fixtures, subprocess supervision and disposable regular files; no physical drive qualification",
        "started_utc": started,
        "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "interpreter": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "duration_seconds": round(elapsed, 3),
        "test_methods_run": result.testsRun,
        "failure_entries": len(result.failures),
        "error_entries": len(result.errors),
        "skips": [{"test": case.id(), "reason": reason} for case, reason in result.skipped],
        "expected_failures": [case.id() for case, _ in result.expectedFailures],
        "unexpected_successes": [case.id() for case in result.unexpectedSuccesses],
        "suite_successful": result.wasSuccessful(),
        "source_and_tests_unchanged": unchanged,
        "source_sha256": before["disktest.py"],
        "test_source_hashes": {name: digest for name, digest in before.items() if name != "disktest.py"},
        "changed_files": sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name)),
        "status": "passed" if result.wasSuccessful() and unchanged else "failed",
    }
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Validation revision: " + report["source_sha256"])
    print("Source/test revision unchanged during run: " + str(unchanged))
    print("Report: " + str(args.report_json))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
