#!/usr/bin/env python3
"""Record actual independent companion/installer tests with exact source bindings."""
import argparse
import datetime
import importlib.util
import json
from pathlib import Path
import platform
import sys
import time
import unittest

from source_metadata import runtime_files
from build_release import ALSBLK_INPUTS, atomic_write, clean_snapshot, digest
from verify_companion import verify

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION_TESTS = ("test_install_090.py", "test_launcher_090.py", "test_shell_adoption_090.py")


def inputs(root):
    root = Path(root)
    paths = {root / "install.py"}
    paths.update(root / "tests" / name for name in INTEGRATION_TESTS)
    paths.update((root / "tools").glob("*.py"))
    for prefix in ALSBLK_INPUTS:
        paths.update(path for path in (root / prefix).rglob("*")
                     if path.is_file() and "__pycache__" not in path.parts)
    # Companion installation integration positively references the independently
    # selected DiskTest source; include those bytes without claiming its suite ran.
    paths.update(runtime_files(root))
    paths.add(root / "docs/INSTALLATION.md")
    paths.add(root / "tests/run_suite_08.py")
    return {path.relative_to(root).as_posix(): digest(path.read_bytes()) for path in sorted(paths)}


def suite(root):
    root = Path(root)
    result = unittest.TestSuite()
    groups = [(root / name, "test_*.py") for name in
              ("tests/alsblk", "tests/delivery/alsblk", "tests/integration/alsblk")]
    groups.extend((root / "tests", name) for name in INTEGRATION_TESTS)
    for directory, pattern in groups:
        result.addTests(unittest.TestLoader().discover(str(directory), pattern=pattern, top_level_dir=str(directory)))
    return result


def method_ids(items):
    for item in items:
        if isinstance(item, unittest.TestSuite):
            yield from method_ids(item)
        else:
            yield item.id()


def qualify(root):
    root = Path(root).resolve()
    commit = clean_snapshot(root)
    before = inputs(root)
    verify(root)
    spec = importlib.util.spec_from_file_location("companion_receipts", root / "tests/run_suite_08.py")
    receipts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(receipts)
    tests = suite(root)
    expected = set(method_ids(tests))
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    tick = time.monotonic()
    result = unittest.TextTestRunner(verbosity=1, resultclass=receipts.EvidenceTestResult).run(tests)
    after = inputs(root)
    ids = [row["test_id"] for row in result.test_outcomes]
    success = (result.wasSuccessful() and not result.skipped and not result.expectedFailures and
               not result.unexpectedSuccesses and before == after and
               len(ids) == len(expected) == result.testsRun and set(ids) == expected and
               all(row["status"] == "passed" for row in result.test_outcomes))
    clean_snapshot(root, commit)
    return {"schema": 1, "report_type": "adaptive-lsblk-distribution-qualification", "status": "passed" if success else "failed",
            "product": "adaptive-lsblk", "package_version": "2.0.0", "runtime_version": "2.0", "commit": commit,
            "scope": "Frozen renderer regression and independent installer/launcher tests; no physical disk qualification",
            "started_utc": started, "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "duration_seconds": round(time.monotonic() - tick, 3), "python_version": platform.python_version(),
            "interpreter": sys.executable, "test_methods_run": result.testsRun, "test_outcomes": result.test_outcomes,
            "source_hashes": before, "source_unchanged": before == after,
            "failure_entries": len(result.failures), "error_entries": len(result.errors),
            "skips": [{"test": case.id(), "reason": reason} for case, reason in result.skipped]}


def validate(record, root, commit):
    expected = set(method_ids(suite(root)))
    rows = record.get("test_outcomes", [])
    ids = [row.get("test_id") for row in rows]
    if not (record.get("schema") == 1 and record.get("report_type") == "adaptive-lsblk-distribution-qualification" and
            record.get("status") == "passed" and record.get("commit") == commit and
            record.get("product") == "adaptive-lsblk" and record.get("package_version") == "2.0.0" and
            record.get("runtime_version") == "2.0" and record.get("source_unchanged") is True and
            record.get("source_hashes") == inputs(root) and record.get("failure_entries") == record.get("error_entries") == 0 and
            not record.get("skips") and len(ids) == len(expected) == record.get("test_methods_run") and
            set(ids) == expected and all(row.get("status") == "passed" for row in rows)):
        raise ValueError("Companion qualification is missing, stale, failed or incomplete")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = qualify(ROOT)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(args.output, (json.dumps(report, indent=2) + "\n").encode())
    except (OSError, ValueError, RuntimeError) as error:
        print("Companion qualification rejected: " + str(error), file=sys.stderr)
        return 1
    print("Companion qualification: %s, %d methods" % (report["status"], report["test_methods_run"]))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
