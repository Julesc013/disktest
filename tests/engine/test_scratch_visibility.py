"""A04/A11/A14/A16/A23/A28. Keep one live worker across delayed mapping changes."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.report import verify_saved_report
from disktest.simulation import rehearse
from disktest.simulation.sas_trial import HpeSSD
from .test_ext4_order import SIZE, tool, trial
from .test_scratch_file import step


class Visibility(TestCase):
    def test_an_older_poll_cannot_consume_a_later_child_transition(self):
        for name in ("label", "clear"):
            with self.subTest(stage=name), trial() as row, patch.object(ext4, "_invoke", side_effect=tool):
                s, layout, worker, image, _, _, _ = row
                for before in ("baseline label activity health read" if name == "clear" else "baseline").split():
                    step(s, layout, worker, before)
                change = layout.notify
                layout.notify = lambda present: None
                t = s.launch(s.choose(0), s.plan.target, 0)
                poll = layout.submit(t, 1)
                poll(60)
                change(name == "label")
                with patch.object(image, "write", wraps=image.write) as writes:
                    with self.assertRaises(ValueError):
                        poll(1)
                    writes.assert_not_called()
                    self.assertIs(s.active, t)
                    self.assertNotIn(name, s.proofs)
                    poll(60)
                    self.assertEqual(writes.call_count, int(name == "label"))
                self.assertEqual(s.clock, 60)
                self.assertEqual(s.proofs[name], t.sequence)

    def test_a_live_reader_cannot_settle_at_a_time_before_a_held_descendant(self):
        from disktest.supervision import supervised_read
        from .test_scratch_file import ready
        with ready() as (s, layout, worker, image, _, _, _):
            for name in "baseline label activity health".split():
                step(s, layout, worker, name)
            t = s.launch(s.choose(0), s.plan.target, 0)
            with supervised_read(s, t, image, hold=True) as job:
                job.poll(60, timeout=0.01)
                with self.assertRaises(ValueError):
                    job.poll(59)
                self.assertIs(s.active, t)
                job.release()
            self.assertEqual(s.clock, 60)
            self.assertTrue(job.settled)
            self.assertEqual(s.proofs["read"], t.sequence)

    def test_public_rehearsal_observes_the_mapping_after_notification(self):
        change, guard = HpeSSD.change, rehearse.guard
        for delayed in (None, True, False):
            with self.subTest(delayed=delayed), TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
                pending, sent = [], []
                def notify(trial, present):
                    sent.append(present)
                    if present is delayed:
                        pending.append((trial, present))
                    else:
                        change(trial, present)
                def watch(directory, observe, **options):
                    def view():
                        old = observe()
                        if pending:
                            change(*pending.pop())
                        return old
                    return guard(directory, view, **options)
                folder, out = Path(tmp)/"records", StringIO()
                with patch.object(HpeSSD, "change", notify), patch.object(rehearse, "guard", watch):
                    result = rehearse.exercise("read", out, fixture="hpe-ssd", keep=folder)
                self.assertEqual(sent, [True, False])
                self.assertFalse(pending)
                self.assertEqual(result, 0)
                self.assertIn("Result  PASS", out.getvalue())
                verify_saved_report(folder, BytesIO(out.getvalue().encode()))

    def test_staged_filesystem_survives_a_lag_and_end_without_reissuing_the_pair(self):
        for unit in (512, 4096):
            for stop in (None, "label", "clear"):
                with self.subTest(unit=unit, stop=stop), trial(unit) as row, \
                        patch.object(ext4, "_invoke", side_effect=tool) as tools:
                    s, layout, worker, image, changes, _, root = row
                    change, pending = layout.notify, []
                    layout.notify = pending.append
                    with patch.object(image, "write", wraps=image.write) as writes:
                        for _ in range(16):
                            name = s.choose(0).method
                            if name == "review":
                                break
                            if name not in ("label", "clear"):
                                step(s, layout, worker, name)
                                continue
                            t = s.launch(s.choose(0), s.plan.target, 0)
                            observe = layout.submit(t, 0)
                            self.assertTrue(callable(observe))
                            self.assertEqual(pending, [name == "label"])
                            if stop == name:
                                self.assertTrue(control(s, Command.END))
                            for _ in range(3):
                                observe(0)
                                self.assertIs(s.active, t)
                                self.assertNotIn(name, s.proofs)
                                self.assertEqual(writes.call_count, 2 if name == "label" else 6)
                            change(pending.pop())
                            observe(0)
                            self.assertIsNone(s.active)
                            with self.assertRaises((ValueError, PermissionError)):
                                observe(0)
                        self.assertEqual(writes.call_count, 6 if stop else 7)
                    self.assertEqual(changes, [True, False])
                    self.assertEqual(tools.call_count, 2)
                    self.assertEqual(s.choose(0).method, "review")
                    self.assertTrue(control(s, Command.EXIT))
                    state = replay(root, s.journal_witness)
                    self.assertTrue(state.verified and not state.history.unresolved)
                    self.assertEqual(state.history.metadata_bytes, 68608 if unit == 512 else 90112)
                    self.assertEqual(state.history.child_bytes, 2*SIZE)
                    self.assertEqual(state.history.sample_bytes, 0 if stop else unit)
                    self.assertEqual(state.history.review.decision.grade, None if stop else "PASS")
                    self.assertTrue({"clear", "verify", "post"}.issubset(s.proofs))
                    if stop:
                        self.assertEqual(image.read(0, image.capacity), bytes(image.capacity))

    def test_a_change_while_awaiting_the_slot_cannot_be_hidden_by_restoration(self):
        for fault in ("front", "tail", "child", "intent"):
            with self.subTest(fault=fault), trial() as row, patch.object(ext4, "_invoke", side_effect=tool):
                s, layout, worker, image, _, _, _ = row
                change = layout.notify
                layout.notify = lambda present: None
                step(s, layout, worker, "baseline")
                t = s.launch(s.choose(0), s.plan.target, 0)
                observe = layout.submit(t, 0)
                with patch.object(image, "write", side_effect=AssertionError("repeated or stale write")):
                    if fault == "intent":
                        with patch.object(s, "check_pending_intent", side_effect=OSError("journal lost")):
                            observe(0)
                    else:
                        pos = {"front": 0, "tail": image.capacity-1, "child": 17408+4096}[fault]
                        old = os.pread(image._file_fd, 1, pos)
                        os.pwrite(image._file_fd, bytes([old[0]^1]), pos)
                        observe(0)
                        os.pwrite(image._file_fd, old, pos)
                    change(True)
                    with self.assertRaises((ValueError, PermissionError)):
                        observe(0)
                self.assertIsNone(s.active)
                self.assertIsNone(s.decision().grade)
                self.assertNotIn("label", s.proofs)
                self.assertEqual(s.journal.history.child_bytes, 0)
