"""A01–A04/A13/A16/A20–A23/A28. Linux custody of disposable byte writes."""
from dataclasses import replace
import hashlib
import subprocess
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch

from .test_supervision import ready, observe
from .test_file_workloads import exercise, report
from disktest.binding import guard
from disktest.controls import Actor, Command, ControlRequest
from disktest.disposable import UncertainWrite
from disktest.evidence import replay
from disktest.model import Report


@skipUnless(sys.platform.startswith("linux"), "Linux subreaper trial")
class WriterCustody(TestCase):
    def test_exited_leader_does_not_complete_a_mutation_or_release_a_lease(self):
        from disktest.supervision import supervised_write
        with ready("write") as (s, t, root, worker, file):
            with supervised_write(s, t, file, hold=True, noise=131072) as job:
                observe(job, lambda: job.leader_exited)
                history = replay(root, s.journal_witness).history
                self.assertEqual((history.outstanding, history.unresolved), (True, False))
                self.assertIs(s.active, t)
                self.assertEqual(file.path.read_bytes(), b"\xa5"*512 + b"z"*4096)
                self.assertEqual(job.diagnostic_bytes, 131072)
                with self.assertRaises(PermissionError):
                    s.settle(t, Report(s.plan.target, "ok", captured_for=t), 1)
                with self.assertRaises(PermissionError):
                    worker.execute(t)
                with self.assertRaises(BlockingIOError), guard(root, s.binding.observe):
                    self.fail("second writer")
                self.assertTrue(s.control(ControlRequest(s.control_revision, t.sequence, Command.END)))
                self.assertEqual(s.choose(1).method, "settle")
                job.release()
                observe(job, lambda: job.settled)
                self.assertEqual(job.reaped, 2)
            self.assertIsNone(s.active)
            self.assertEqual(file.read(0, 512), b"\xa5"*512)
            history = replay(root, s.journal_witness).history
            self.assertFalse(history.unresolved or history.outstanding)
            self.assertEqual(history.review.content.actual, hashlib.sha256(b"\xa5"*512).hexdigest())
            self.assertEqual(history.review.decision, s.decision())
            self.assertEqual(s.surface.write_budget, 0)

    def test_unsettled_or_failed_descendant_cannot_issue_another_write(self):
        from disktest.supervision import supervised_write
        for damaged in (False, True):
            with self.subTest(damaged=damaged), ready("write") as (s, t, root, worker, file):
                with supervised_write(s, t, file, hold=True) as job:
                    observe(job, lambda: job.leader_exited)
                    job.release(success=damaged)
                    if damaged:
                        job.status = b""
                    observe(job, lambda: job.uncertain or job.settled)
                if damaged:
                    self.assertIs(s.active, t)
                    self.assertEqual(s.actor, Actor.UNCERTAIN)
                    self.assertEqual(s.choose(1000).method, "settle")
                else:
                    self.assertIsNone(s.active)
                    self.assertEqual(s.possible, (0, 1))
                    self.assertEqual(s.choose(1000).method, "reconcile")
                history = replay(root, s.journal_witness).history
                self.assertEqual((history.outstanding, history.unresolved), (damaged, not damaged))
                self.assertIsNone(s.decision().grade)
                self.assertFalse(s.failures)
                self.assertEqual(s.surface.write_budget, 0)
                with self.assertRaises(UncertainWrite):
                    file.write(0, b"z")
                self.assertEqual(file.read(0, 1), b"\xa5")

    def test_pre_gate_identity_loss_and_no_spawn_preserve_the_sample(self):
        from disktest.supervision import supervised_write
        launch = subprocess.Popen
        for changed in (False, True):
            with self.subTest(changed=changed), ready("write") as (s, t, root, worker, file):
                def start(*args, **kwargs):
                    if not changed:
                        raise OSError("synthetic launch failure")
                    process = launch(*args, **kwargs)
                    s.binding.observe = lambda: replace(s.binding.opened, handle=object())
                    return process
                with patch("subprocess.Popen", side_effect=start):
                    with self.assertRaises(OSError), supervised_write(s, t, file):
                        self.fail("write gate was not held")
                self.assertIsNone(s.active)
                self.assertIsNone(s.possible)
                self.assertEqual(s.lost, changed)
                self.assertEqual(s.surface.write_budget, 1)
                history = replay(root, s.journal_witness).history
                self.assertFalse(history.unresolved or history.outstanding)
                self.assertEqual(file.read(0, file.capacity), b"z"*file.capacity)
                self.assertIsNone(s.decision().grade)

    def test_only_the_live_byte_mutation_can_enter_the_writer(self):
        from disktest.supervision import supervised_write
        for mode in ("read", "write"):
            with ready(mode) as (s, t, root, worker, file):
                initial = file.path.read_bytes()
                for token, handle in ((replace(t), file), (t, object())):
                    with self.assertRaises((ValueError, PermissionError)), supervised_write(s, token, handle):
                        self.fail("wrong authority")
                if mode == "read":
                    with self.assertRaises(PermissionError), supervised_write(s, t, file):
                        self.fail("writer accepted read")
                self.assertEqual(file.read(0, file.capacity), initial)

    def test_supervised_sample_and_principal_with_independent_readback(self):
        from disktest.supervision import supervised_write
        for mode in ("write", "verify"):
            for size in (512, 4096):
                with self.subTest(mode=mode, size=size), exercise(mode, size) as (s, worker, root, file):
                    spans = []
                    for _ in range(50):
                        action = s.choose(s.clock)
                        if action.method == "review":
                            break
                        limit = min(4, action.span[1]-action.span[0]) if action.method == s.plan.surface else None
                        ticket = s.launch(action, s.plan.target, s.clock, limit=limit)
                        if action.method in ("write", "pattern", "zero"):
                            spans.append((action.method, ticket.action.span))
                            with supervised_write(s, ticket, file) as job:
                                observe(job, lambda: job.settled)
                        else:
                            s.settle(ticket, report(s, worker, ticket), s.clock)
                    method = "pattern" if mode == "verify" else "zero"
                    self.assertEqual(spans, [("write", (0, 1)), (method, (0, 4)),
                                             (method, (4, 8)), (method, (8, 9))])
                    expected = worker.pattern.reference(0, 9) if mode == "verify" else bytes(file.capacity)
                    self.assertEqual(file.read(0, file.capacity), expected)
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertEqual(replay(root, s.journal_witness).history.review.decision, s.decision())
