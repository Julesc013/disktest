"""B12. A private operator can locate the first stop without exporting the record."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from .bench import Bench, LENGTH

INDEX = Path(__file__).resolve().parents[2] / "tools/order_index.py"


def index(stream):
    return subprocess.run([sys.executable, "-IBS", INDEX], input=stream,
                          text=True, capture_output=True, timeout=10)


class OrderIndex(unittest.TestCase):
    def test_real_receipt_and_decline_with_identifiers_excluded(self):
        for answer in ("y", "n"):
            job = Bench().run(["fictional"], f"PRIVATEQA\nPRIVATEBRAND\ny\n{answer}\n")
            result = index(job.debug[0])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("inspection", result.stdout)
            self.assertNotIn("PRIVATE", result.stdout)
            self.assertNotIn("fictional", result.stdout)
            if answer == "y":
                self.assertIn("approved", result.stdout)
                self.assertIn("dd exit 0", result.stdout)
                self.assertIn(f"confirmed [0, {LENGTH})", result.stdout)
                self.assertIn("recorded PASS, complete yes", result.stdout)
            else:
                self.assertIn("No approval recorded", result.stdout)
                self.assertIn("No assessment recorded", result.stdout)
                self.assertNotIn("PASS", result.stdout)

    def test_partial_helper_and_private_diagnostics(self):
        rows = [{"kind": "started"}, {"kind": "approved"},
                {"kind": "health", "phase": "initial", "fields": {"PRIVATE": 0}, "gaps": []},
                {"kind": "launch", "argv": ["smartctl", "/dev/PRIVATE"]},
                {"kind": "return", "argv": ["smartctl", "/dev/PRIVATE"],
                 "status": 4, "stderr": "PRIVATE", "timed_out": True},
                {"kind": "launch", "argv": ["dd", "PRIVATE"]},
                {"kind": "stopped", "error": "PRIVATE"}]
        data = "".join(json.dumps(dict(row, monotonic_ns=n * 1000000000)) + "\n"
                       for n, row in enumerate(rows))
        result = index(data)
        self.assertIn("smartctl exit 4 timeout", result.stdout)
        self.assertIn("line 6", result.stdout)
        self.assertIn("No return recorded", result.stdout)
        self.assertIn("No assessment recorded", result.stdout)
        self.assertNotIn("PRIVATE", result.stdout + result.stderr)
        self.assertIn("stopped", result.stdout)

    def test_incomplete_or_joined_stream(self):
        start = '{"kind":"started","monotonic_ns":123}\n'
        for data in ("", start * 2, start + '{"PRIVATE":', start + '[]\n'):
            with self.subTest(data=data):
                result = index(data)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Cannot index", result.stderr)
                self.assertNotIn("PRIVATE", result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_only_the_matching_helper_can_supply_a_return(self):
        rows = [{"kind": "started"},
                {"kind": "launch", "argv": ["PRIVATE", "SECRET"]},
                {"kind": "return", "argv": ["dd", "SECRET"], "status": 0}]
        for matching in (False, True):
            if matching:
                rows[-1]["argv"] = rows[1]["argv"]
            result = index("".join(json.dumps(dict(row, monotonic_ns=i)) + "\n"
                                   for i, row in enumerate(rows)))
            self.assertEqual(result.returncode, 0 if matching else 2)
            self.assertNotIn("PRIVATE", result.stdout + result.stderr)
            self.assertNotIn("SECRET", result.stdout + result.stderr)
            if matching:
                self.assertIn("other helper exit 0", result.stdout)
            else:
                self.assertIn("line 3", result.stderr)

    def test_settled_evidence_and_delivery_survive_without_a_transcript(self):
        job = Bench().run(["fictional"], "Example\nTest\nn\ny\n")
        rows = [json.loads(line) for line in job.debug[0].splitlines()]
        self.assertFalse(job.logs)
        self.assertEqual(rows[0]["schema"], 2)
        self.assertEqual([r["seq"] for r in rows], list(range(1, len(rows)+1)))
        self.assertEqual(len({r["session"] for r in rows}), 1)
        transfer, = [r for r in rows if r["kind"] == "settled"]
        self.assertEqual(transfer["extent"], [0, LENGTH])
        self.assertEqual(transfer["flush"], "returned")
        self.assertEqual(rows[-1]["kind"], "delivery")
        self.assertEqual(rows[-1]["intended_exit"], job.code)
        self.assertEqual(rows[-1]["human"], "not requested")
        self.assertEqual(job.text.count("Session   "), 2)
        self.assertEqual(index(job.debug[0]).returncode, 0)
        self.assertIn("Delivery unknown", index("".join(job.debug[0].splitlines(True)[:-1])).stdout)
        for event, key, value in (("started", "schema", 999), ("approved", "generation", 99),
                                  ("launch", "seq", 0), ("return", "session", "PRIVATE"),
                                  ("settled", "extent", [512, LENGTH]), ("settled", "flush", "missing"),
                                  ("order-outcome", "long_confirmed", [0, 512])):
            with self.subTest(kind=event, key=key):
                data = "".join(json.dumps(dict(r, **{key: value}) if r["kind"] == event else r)
                               + "\n" for r in rows)
                result = index(data)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertNotIn("PRIVATE", result.stdout + result.stderr)

    def test_another_device_closes_one_session_without_predicting_the_next_exit(self):
        job = Bench().run(["fictional"], "first\nBrand\ny\na\nfictional\nsecond\nBrand\ny\nn\n")
        self.assertEqual(len(job.debug), 2)
        sessions = [index(stream) for stream in job.debug]
        self.assertEqual([r.returncode for r in sessions], [0, 0])
        self.assertEqual(sum("another device" in r.stdout for r in sessions), 1)
        self.assertFalse(job.preparations)

    def test_contradictory_coverage_and_terminal_health(self):
        job = Bench().run(["fictional"])
        rows = list(map(json.loads, job.debug[0].splitlines()))

        def changed(thing, event):
            if thing == "initial" and event.get("phase") == "initial":
                return None
            if thing == "flush" and event["kind"] == "work-return" and "Flush" in event["label"]:
                return None
            if thing == "serial" and event["kind"] == "health":
                return dict(event, unit_serial=event["phase"])
            if thing == "mode" and event["kind"] == "order-outcome":
                return dict(event, mode="read")
            if thing == "status" and event["kind"] in ("return", "settled"):
                return dict(event, status=1)
            if thing == "argv" and event["kind"] == "launch":
                return dict(event, argv=[None])
            return event

        for thing in ("initial", "flush", "serial", "mode", "status", "argv"):
            with self.subTest(fact=thing):
                edited = [row for event in rows if (row := changed(thing, event))]
                data = "".join(json.dumps(dict(row, seq=i)) + "\n" for i, row in enumerate(edited, 1))
                result = index(data)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("recorded PASS", result.stdout)

    def test_genuine_rejected_final_identity_is_still_indexable(self):
        from dataclasses import replace
        job = Bench()
        observe = job.observe
        job.observe = lambda disk, phase, *rest: replace(observe(disk, phase, *rest), unit_serial=phase)
        job.run(["fictional"])
        self.assertEqual(job.code, 2)
        result = index(job.debug[0])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recorded no grade", result.stdout)

    def test_launch_belongs_to_one_operation_and_requires_valid_completion(self):
        rows = list(map(json.loads, Bench().run(["fictional"]).debug[0].splitlines()))
        for event, edit in (("launch", {"operation": 999}), ("settled", {"cancelled": True}),
                            ("sample", {"verified": 1}), ("approved", {"mode": "bogus"}),
                            ("order-outcome", {"sample_verified": 1})):
            altered = [dict(row, **edit) if row["kind"] == event else row for row in rows]
            with self.subTest(tag=event):
                result = index("".join(json.dumps(row) + "\n" for row in altered))
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("recorded PASS", result.stdout)

    def test_verified_sample_needs_ordered_work_and_health_follows_settlement(self):
        for mode in ("read", "zero"):
            job = Bench().run(["--mode", mode, "fictional"])
            rows = list(map(json.loads, job.debug[0].splitlines()))
            self.assertEqual(index(job.debug[0]).returncode, 0)
            final = next(r for r in rows if r.get("phase") == "final")
            settled = next(r for r in rows if r["kind"] == "settled")
            for change in ("early final", "failed read", "absent read", "absent write", "wrong effect"):
                edited = rows.copy()
                if change == "early final":
                    edited.remove(final)
                    edited.insert(edited.index(settled), final)
                elif change == "absent read":
                    edited = [r for r in edited if r.get("label") != "Read back the sample"]
                elif change == "absent write":
                    edited = [r for r in edited if "sample bytes at" not in r.get("label", "")]
                else:
                    edit = {"kind": "work-error"} if change == "failed read" else {"effect": "other"}
                    edited = [dict(r, **edit) if r["kind"] == "work-return"
                              and r["label"] == "Read back the sample" else r for r in edited]
                stream = "".join(json.dumps(dict(r, seq=i+1, monotonic_ns=rows[i]["monotonic_ns"])) + "\n"
                                 for i, r in enumerate(edited))
                with self.subTest(mode=mode, change=change):
                    result = index(stream)
                    self.assertEqual(result.returncode, 2)
                    self.assertNotIn("recorded PASS", result.stdout)
