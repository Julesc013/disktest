#!/usr/bin/env python3
"""Run offline regressions and bind the result to code and fixture bytes.

This suite uses synthetic protocol/topology fixtures, process/PTY workers and
disposable regular files. It does not qualify physical storage devices.
"""
import argparse
import datetime
import hashlib
import json
import os
import tempfile
import platform
import sys
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "source"))
sys.path.insert(0, str(ROOT / "tools"))
from build_release import adaptive_input, clean_snapshot
from source_metadata import OFFLINE_SCOPE, application_inputs, runtime_files, runtime_binding


class EvidenceTestResult(unittest.TextTestResult):
    """Retain the outcome of each executed method, including failed subtests.

    A successful process exit or a test count alone cannot establish that a
    particular qualification invariant was actually exercised successfully.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_outcomes = []
        self._records = {}
        self._started = {}

    def startTest(self, test):
        super().startTest(test)
        # Fault injection can deliberately leave an interrupted job. Keep it
        # visible to later invocations of this test only.
        self._previous_state = os.environ.get("XDG_STATE_HOME")
        self._state = tempfile.TemporaryDirectory(prefix="disktest-case-state-")
        os.environ["XDG_STATE_HOME"] = self._state.name
        record = {"test_id": test.id(), "status": "running"}
        self.test_outcomes.append(record)
        self._records[id(test)] = record
        self._started[id(test)] = time.monotonic()

    def _record(self, test, status, reason=None):
        record = self._records.get(id(test))
        if record is None:
            record = {"test_id": test.id(), "status": "running"}
            self.test_outcomes.append(record)
            self._records[id(test)] = record
        # unittest may report a parent success after subtest callbacks. Never
        # let a later callback erase an earlier failure or skipped subtest.
        priority = {"running": 0, "passed": 1, "skipped": 2,
                    "expected_failure": 3, "unexpected_success": 4,
                    "failed": 5, "error": 6}
        if priority[status] >= priority.get(record["status"], 0):
            record["status"] = status
        if reason is not None:
            record.setdefault("reasons", []).append(str(reason)[:2000])

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", err[1])

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", err[1])

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        parent = getattr(test, "test_case", test)
        self._record(parent, "skipped", reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure", err[1])

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            status = "failed" if issubclass(err[0], test.failureException) else "error"
            self._record(test, status, "%s: %s" % (subtest.id(), err[1]))

    def stopTest(self, test):
        record = self._records.get(id(test))
        if record is not None:
            record["duration_seconds"] = round(time.monotonic() - self._started.get(id(test), time.monotonic()), 6)
        if self._previous_state is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self._previous_state
        self._state.cleanup()
        super().stopTest(test)


def revision(application=False):
    paths = set(runtime_files(ROOT))
    if application:
        fixtures, documents = application_inputs(ROOT)
        paths.update(fixtures | documents)
    paths.update(path for path in (ROOT / "install.py",) if path.is_file())
    paths.update((ROOT / "tests").rglob("*.py"))
    paths.update((ROOT / "tools").rglob("*.py"))
    paths.update((ROOT / "tools").rglob("*.sh"))
    paths.update(path for path in (ROOT / "tests" / "fixtures").rglob("*")
                 if path.is_file() and "__pycache__" not in path.parts)
    paths.update(path for path in (ROOT / "examples/disktest/policy.example.json", ROOT / "examples/disktest/preferences.example.json")
                 if path.is_file())
    paths.add(ROOT / "docs" / "PHYSICAL_QUALIFICATION_TEMPLATE.json")
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(paths) if not adaptive_input(path.relative_to(ROOT))}


def input_hash_groups(before):
    """Categorize each authored validation input exactly once.

    Shell tools are tool evidence, not fixture/config data.
    """
    return {
        "support_source_hashes": {name: digest for name, digest in before.items() if name == "install.py"},
        "test_source_hashes": {name: digest for name, digest in before.items()
                               if name.startswith("tests/") and name.endswith(".py")},
        "tool_source_hashes": {name: digest for name, digest in before.items()
                               if name.startswith("tools/") and name.endswith((".py", ".sh"))},
        "document_hashes": {name: digest for name, digest in before.items() if name.startswith("docs/") or ("/" not in name and name.endswith(".md"))},
        "fixture_and_config_hashes": {name: digest for name, digest in before.items()
                                      if "/" in name and not name.endswith(".py")
                                      and not name.startswith(("docs/", "source/disktest/", "tools/"))},
    }


def part(suite, slot, count):
    """Keep whole discovery groups together, including module and class fixtures."""
    return suite if count == 1 else unittest.TestSuite(list(suite)[slot::count])


def summary(result):
    # Never send live TestCases, file objects or tracebacks between processes.
    return {
        "test_methods_run": result.testsRun,
        "failure_entries": len(result.failures),
        "error_entries": len(result.errors),
        "failure_tests": [case.id() for case, _ in result.failures],
        "error_tests": [case.id() for case, _ in result.errors],
        "skips": [{"test": case.id(), "reason": reason} for case, reason in result.skipped],
        "expected_failures": [case.id() for case, _ in result.expectedFailures],
        "unexpected_successes": [case.id() for case in result.unexpectedSuccesses],
        "test_outcomes": result.test_outcomes,
        "suite_successful": result.wasSuccessful(),
    }


def combine(parts, catalog):
    merged = {key:sum(group[key] for group in parts)
              for key in ("test_methods_run", "failure_entries", "error_entries")}
    for key in ("failure_tests", "error_tests", "skips", "expected_failures",
                "unexpected_successes", "test_outcomes"):
        merged[key] = [row for group in parts for row in group[key]]
    rows = merged["test_outcomes"]
    identifiers = {row["test_id"] for row in rows}
    merged["test_outcomes_complete_and_unique"] = (
        len(rows) == merged["test_methods_run"] == len(identifiers)
        and all(row["status"] != "running" for row in rows)
        and (catalog is None or (bool(catalog) and identifiers == set(catalog))))
    merged["suite_successful"] = all(group["suite_successful"] for group in parts)
    return merged


def run_group(application, verbose, slot, count):
    # The operator release default is now enabled for meaningful helpers
    # and simulations. Never let test invocations write the real user's state.
    keys = ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME")
    previous = {k:os.environ.get(k) for k in keys}
    with tempfile.TemporaryDirectory(prefix="disktest-offline-state-") as isolated_state:
        os.environ["XDG_STATE_HOME"] = isolated_state
        try:
            if application:
                os.environ["HOME"] = isolated_state
                os.environ["XDG_CONFIG_HOME"] = str(Path(isolated_state)/"config")
                suite = unittest.defaultTestLoader.discover(str(ROOT/"tests/engine"), top_level_dir=str(ROOT))
            else:
                suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
            result = unittest.TextTestRunner(verbosity=2 if verbose else 1,
                                             resultclass=EvidenceTestResult).run(part(suite,slot,count))
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
    return summary(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-json", required=True, type=Path)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--application", action="store_true",
                        help="run only the current tests.engine catalog in a clean Git checkout")
    parser.add_argument("--expected-python", default=None,
                        help="require the exact CPython build reported by the application lane")
    parser.add_argument("--jobs", type=int, choices=(1,2,3), default=1,
                        help="isolated processes for the application suite")
    args = parser.parse_args()
    if args.jobs != 1 and not args.application:
        parser.error("--jobs requires --application")
    if args.expected_python is not None and not args.application:
        parser.error("--expected-python requires --application")
    if args.application:
        from assemble_validation import validate_application_suite, ReceiptError, require_tracked_inputs
        from qualify_software083 import test_catalog
        commit = clean_snapshot(ROOT)
    before = revision(args.application)
    if args.application:
        try:
            require_tracked_inputs(ROOT,before)
        except ReceiptError as exc:
            parser.error(str(exc))
        catalog = test_catalog(ROOT, application=True)
    runtime_before = runtime_binding(ROOT)
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    tick = time.monotonic()
    if args.jobs == 1:
        groups = [run_group(args.application, args.verbose, 0, 1)]
    else:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(args.jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
            pending = [pool.submit(run_group, True, args.verbose, slot, args.jobs) for slot in range(args.jobs)]
            groups = [task.result() for task in pending]
    results = combine(groups, catalog if args.application else None)
    after = revision(args.application)
    unchanged = before == after
    success = results["suite_successful"] and results["test_outcomes_complete_and_unique"] and unchanged
    report = {
        "schema": 3,
        **runtime_before,
        "scope": OFFLINE_SCOPE,
        "started_utc": started,
        "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "interpreter": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "duration_seconds": round(time.monotonic() - tick, 3),
        **results,
        "source_tests_and_fixtures_unchanged": unchanged,
        "source_sha256": before["run.py"],
        **input_hash_groups(before),
        "changed_files": sorted(name for name in set(before) | set(after)
                                if before.get(name) != after.get(name)),
        "status": "passed" if success else "failed",
    }
    if args.application:
        report.update(schema=4, suite="tests.engine", source_commit=commit,
                      physical_qualification_performed=False)
        if report["status"] == "passed":
            try:
                expected = platform.python_version() if args.expected_python is None else args.expected_python
                validate_application_suite(report, ROOT, expected)
            except ReceiptError as exc:
                report.update(status="failed", rejection=str(exc))
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Validation revision: " + report["source_sha256"])
    print("Runtime, test and fixture bytes unchanged during run: " + str(unchanged))
    print("Report: " + str(args.report_json))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
