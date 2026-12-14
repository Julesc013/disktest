"""T10-49/58. A roster precedes the worker and every file belongs to its job."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support.paths import ROOT

SHIFT = ROOT / "tools" / "verify" / "shift.py"


class ElapsedShift(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.batch = Path(directory.name) / "batch"

    def invoke(self, *args):
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(SHIFT), str(self.batch), *args],
                              stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=180)

    def test_predeclared_requests_reconcile_then_crossed_and_missing_evidence_fail(self):
        result = self.invoke("--width", "2", "--seconds", "0")
        self.assertEqual(result.returncode, 0, result.stderr[-800:])
        report = json.loads(result.stdout)
        self.assertEqual((report["jobs"], report["waves"], report["complete"]), (2, 1, True))
        self.assertFalse(report["physical_qualification"])
        self.assertFalse(report["promotion_ready"])
        wave = self.batch / "000001"
        roster = json.loads((wave / "requests.json").read_text())
        self.assertEqual(len(roster), 2)
        exports = []
        for item in roster:
            work = wave / item["id"]
            start = json.loads((work / "started.json").read_text())
            self.assertGreaterEqual(start["monotonic"], item["registered"])
            self.assertGreater(start["pid"], 0)
            exports.append(work / "qualification.json")
        self.assertEqual(self.invoke("--inspect").returncode, 0)
        self.assertNotEqual(self.invoke("--width", "1", "--seconds", "0").returncode, 0)
        first = exports[0].read_bytes()
        exports[0].write_bytes(exports[1].read_bytes())
        self.assertNotEqual(self.invoke("--inspect").returncode, 0)
        exports[0].write_bytes(first)
        edited = json.loads(first)
        edited["causes"]["warnings"].append("post-close evidence edit")
        exports[0].write_text(json.dumps(edited))
        self.assertNotEqual(self.invoke("--inspect").returncode, 0)
        exports[0].write_bytes(first)
        console = exports[0].with_name("console.txt")
        original = console.read_bytes()
        console.write_bytes(original.replace(edited["decision_id"].encode(), b"0" * 64))
        self.assertNotEqual(self.invoke("--inspect").returncode, 0)
        console.write_bytes(original)
        journal, = exports[0].parent.rglob("session-*.jsonl")
        journal.unlink()
        self.assertNotEqual(self.invoke("--inspect").returncode, 0)

    def test_a_close_timestamp_cannot_supply_missing_elapsed_work(self):
        result = self.invoke("--width", "1", "--seconds", "0")
        self.assertEqual(result.returncode, 0, result.stderr)
        wave = self.batch / "000001"
        worker, = (p for p in wave.iterdir() if p.is_dir())
        start, exit_ = worker / "started.json", worker / "exited.json"
        plan, close = self.batch / "shift.json", self.batch / "closed.json"
        begun = json.loads(start.read_text())
        end = json.loads(exit_.read_text())
        deadline = json.loads(plan.read_text())["started"] + 43200
        for label, changes in (
                ("unobserved shift", {plan: dict(seconds=43200), close: dict(finished=deadline)}),
                ("backdated plan", {plan: dict(started=0, seconds=int(end["monotonic"] - begun["monotonic"]) + 10)}),
                ("job after close", {close: dict(finished=begun["monotonic"])}),
                ("mixed batch start", {plan: dict(started=True)}),
                ("boolean count", {plan: dict(width=True)}),
                ("no process", {start: dict(pid=0), exit_: dict(pid=0)}),
                ("bad status", {exit_: dict(status=False)}),
                ("no elapsed work", {start: dict(monotonic=end["monotonic"])})):
            with self.subTest(label=label):
                originals = {file: file.read_bytes() for file in changes}
                try:
                    for file, updates in changes.items():
                        file.write_text(json.dumps(dict(json.loads(originals[file]), **updates)))
                    inspected = self.invoke("--inspect")
                    self.assertNotEqual(inspected.returncode, 0, label)
                    self.assertIn("Shift evidence incomplete", inspected.stderr)
                finally:
                    for file, original in originals.items():
                        file.write_bytes(original)
        self.assertEqual(self.invoke("--inspect").returncode, 0)

    def test_relative_parent_is_resolved_before_supplying_any_storage_path(self):
        child = self.batch.parent / "child"
        child.mkdir()
        self.batch = child / ".." / "roster"
        result = self.invoke("--width", "1", "--seconds", "0")
        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        self.assertEqual(self.invoke("--inspect").returncode, 0)

    def test_no_device_argument_or_implicit_long_run(self):
        for args in (("--device", "anything"), (), ("--width", "17", "--seconds", "0"),
                     ("--seconds", "-1"), ("--seconds", "1", "--interval", "0")):
            self.assertNotEqual(self.invoke(*args).returncode, 0)
            self.assertFalse(self.batch.exists())
        self.assertTrue(SHIFT.is_file())
