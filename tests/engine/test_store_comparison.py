"""A28/A29. Require equal evidence semantics before comparing file costs."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_ranges import CASES


class StoreComparison(TestCase):
    def test_both_backends_handle_the_same_interruption_and_corruption(self):
        ref = run_path(str(CASES / "compare_journals.py"))
        self.assertTrue("challenge" in ref)
        results = []
        for method in ("append", "sqlite"):
            with TemporaryDirectory() as d:
                results.append(ref["challenge"](method, Path(d)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]["trusted"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(results[0]["rejected"], ["unwitnessed", "missing", "corrupt", "foreign"])
        self.assertEqual(results[0]["charged"], [512, 512, 0, 512, 512, 512])
        self.assertEqual(results[0]["open"], [True, True, False, True, True, False])

    def test_both_backends_replay_every_prefix_of_the_same_private_filesystem_orders(self):
        from dataclasses import replace
        from disktest.evidence import _History, new_journal, replay
        ref = run_path(str(CASES / "compare_journals.py"))
        for unit in (512, 4096):
            for case in ("complete", "deferred", "late", "conflict", "copy", "removal", "backup", "front"):
                with self.subTest(unit=unit, case=case), TemporaryDirectory() as a, TemporaryDirectory() as b:
                    rows, final = self.filesystem_order(unit, case)
                    left = list(ref["_store"](Path(a), "append", rows))
                    right = list(ref["_store"](Path(b), "sqlite", rows))
                    self.assertEqual(left, right)
                    self.assertEqual(left[-1], final)
                    expected = _History()
                    for witness, item in zip(left, rows):
                        expected = expected.accept(item)
                        for folder, backend in ((a, "append"), (b, "sqlite")):
                            self.assertEqual(ref["_inspect"](Path(folder), backend, witness),
                                             (expected, rows[:witness.sequence]))
                            other = replace(witness, digest="0"*64)
                            self.assertEqual(ref["_inspect"](Path(folder), backend, other), (None, ()))
                    with TemporaryDirectory() as restored, new_journal(restored) as store:
                        self.assertEqual(store.restore_prefix(rows, final), final)
                        self.assertEqual(replay(restored, final).history, expected)

    def filesystem_order(self, unit, case):
        from unittest.mock import patch
        from disktest import ext4
        from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
        from disktest.evidence import replay
        from .test_ext4_order import ORDER, SIZE, TOOLS, tool, trial
        from .test_scratch_file import step
        with trial(unit, fault="late-removal" if case == "late" else "") as row:
            s, layout, worker, image, changes, live, root = row
            blank, issue = live[0], image.write
            first, end = s.journal.history.preview.scratch.extent
            calls = []

            def invoke(name, fd, identifier):
                calls.append(name)
                if case == "deferred" and name == TOOLS[1] and len(calls) == 2:
                    raise OSError("scripted checker outage")
                if case == "conflict" and name == TOOLS[0]:
                    issue(first+17, b"!")
                return tool(name, fd, identifier)

            def transfer(offset, data):
                result = issue(offset, data)
                stage = "removal" if "label" in s.proofs else "copy"
                if ((case == stage and len(data) == SIZE) or (case == "backup" and offset == end)
                        or (case == "front" and offset == 0)):
                    return None
                return result

            with patch.object(ext4, "_invoke", invoke), patch.object(image, "write", transfer):
                for method in ORDER:
                    ticket = step(s, layout, worker, method)
                    if not s.possible:
                        continue
                    if case not in ("late", "deferred"):
                        break
                    if case == "late":
                        live[0] = blank
                    receipt = EffectReceipt(ticket, s.plan.target, True, Effect.COMPLETE, "fresh-readback")
                    self.assertTrue(s.resolve_effect(receipt))
            completed = case in ("complete", "late", "deferred")
            self.assertEqual(s.decision().grade, "PASS" if completed else None)
            if completed:
                self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.EXIT)))
            result = replay(root, s.journal_witness)
            self.assertTrue(result.verified)
            self.assertEqual(result.history.unresolved, not completed)
            self.assertEqual(result.history.conflict, case == "conflict")
            self.assertEqual(result.history.pending_metadata is not None, case in ("backup", "front"))
            if case in ("copy", "removal"):
                self.assertFalse(result.history.last_child.synced)
            return result.synced, s.journal_witness
