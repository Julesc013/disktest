"""A04/A13/A22/A23/A28, F30–F32. Isolated real processes, regular files only."""
from contextlib import contextmanager
from dataclasses import replace
from time import monotonic
from unittest import TestCase, skipUnless
import sys

from .bench import GOOD, Report
from .test_file_workloads import exercise
from disktest.binding import guard
from disktest.controls import Actor, Command, ControlRequest
from disktest.evidence import replay


@contextmanager
def ready(mode="read"):
    with exercise(mode) as (s, worker, root, file):
        target = s.plan.target
        initial = s.launch(s.choose(0), target, 0)
        s.settle(initial, Report(target, "ok", GOOD), 0)
        t = s.launch(s.choose(0), target, 0)
        yield s, t, root, worker, file


def observe(job, predicate):
    deadline = monotonic()+10
    while not predicate():
        if monotonic() > deadline:
            raise AssertionError("test harness did not observe the requested state")
        job.poll(1, timeout=0.05)


@skipUnless(sys.platform.startswith("linux"), "Linux child subreaper trial")
class Supervision(TestCase):
    def test_leader_exit_and_closed_streams_do_not_release_an_owned_descendant(self):
        from disktest.supervision import supervised_read
        with ready() as (s, t, root, worker, file):
            with supervised_read(s, t, file, hold=True, noise=2**20) as job:
                observe(job, lambda: job.leader_exited)
                self.assertEqual(job.diagnostic_bytes, 2**20)
                self.assertLessEqual(len(job.tail), 4096)
                self.assertFalse(job.settled)
                self.assertIs(s.active, t)
                with self.assertRaises(PermissionError):
                    s.settle(t, Report(s.plan.target, "ok", captured_for=t), 1)
                with self.assertRaises(PermissionError):
                    worker.execute(t)
                with self.assertRaises(BlockingIOError), guard(root, s.binding.observe):
                    self.fail("second lease")
                self.assertTrue(s.control(ControlRequest(s.control_revision, t.sequence, Command.END)))
                self.assertEqual(s.actor, Actor.DRAINING)
                with self.assertRaises(PermissionError):
                    s.control(ControlRequest(s.control_revision, t.sequence, Command.EXIT))
                self.assertEqual(s.choose(1).method, "settle")
                self.assertEqual(s.gaps(), ((0, 9),))
                job.release()
                observe(job, lambda: job.settled)
                self.assertEqual(job.reaped, 2)
                self.assertEqual(s.gaps(), ())
                self.assertIsNone(s.active)
                self.assertEqual(s.choose(1).method, "verify")
                self.assertEqual(replay(root, s.journal_witness).history.review.decision, s.decision())

    def test_bad_descendant_or_early_context_exit_never_grants_coverage(self):
        from disktest.supervision import supervised_read
        for early in (False, True):
            with self.subTest(early=early), ready() as (s, t, root, worker, file):
                with supervised_read(s, t, file, hold=True) as job:
                    observe(job, lambda: job.leader_exited)
                    if not early:
                        job.release(success=False)
                        observe(job, lambda: job.settled)
                self.assertTrue(job.settled)
                self.assertEqual(job.reaped, 2)
                self.assertEqual(s.gaps(), ((0, 9),))
                self.assertFalse(s.failures)
                self.assertIsNone(s.decision().grade)
                self.assertEqual(s.attempts["read"], 1)

    def test_reject_other_storage_mutation_and_equal_but_uncorrelated_ticket(self):
        from disktest.supervision import supervised_read
        for mode in ("read", "write"):
            with ready(mode) as (s, t, root, worker, file):
                for supplied, resource in ((replace(t), file), (t, object())):
                    with self.assertRaises((PermissionError, ValueError)), supervised_read(s, supplied, resource):
                        self.fail("unexpected spawn")
                if mode == "write":
                    with self.assertRaises(PermissionError), supervised_read(s, t, file):
                        self.fail("read provider accepted a mutation")
                else:
                    with supervised_read(s, t, file) as job:
                        observe(job, lambda: job.settled)
                        self.assertEqual(job.reaped, 1)
                    self.assertEqual(s.gaps(), ())
                    self.assertEqual(s.choose(1).method, "write")

    def test_independent_owner_progresses_and_changed_object_stays_uncredited(self):
        from disktest.supervision import supervised_read
        with ready() as (s, t, root, worker, file), ready() as (other, ticket, _, _, source):
            with supervised_read(s, t, file, hold=True) as a, supervised_read(other, ticket, source) as b:
                observe(a, lambda: a.leader_exited)
                observe(b, lambda: b.settled)
                self.assertEqual(other.gaps(), ())
                self.assertIs(s.active, t)
                s.binding.observe = lambda: replace(s.binding.opened, handle=object())
                a.release()
                observe(a, lambda: a.settled)
                self.assertEqual(s.gaps(), ((0, 9),))
                self.assertTrue(s.lost)
                self.assertFalse(s.approved)

    def test_lost_gate_before_worker_start_is_a_refused_read_without_a_stranded_actor(self):
        from disktest.supervision import supervised_read
        from unittest.mock import patch
        import subprocess
        spawn = subprocess.Popen
        with ready() as (s, t, root, worker, file):
            def changed(*args, **kwargs):
                child = spawn(*args, **kwargs)
                s.binding.observe = lambda: replace(s.binding.opened, handle=object())
                return child
            with patch("subprocess.Popen", side_effect=changed):
                with self.assertRaises(PermissionError), supervised_read(s, t, file):
                    self.fail("gate was not held")
            self.assertTrue(s.lost)
            self.assertIsNone(s.active)
            self.assertIsNone(s.possible)
            self.assertEqual(s.gaps(), ((0, 9),))
            self.assertEqual(replay(root, s.journal_witness).history.review.method, "custody")

    def test_file_name_replaced_at_drain_cannot_claim_read_on_the_new_object(self):
        from disktest.supervision import supervised_read
        with ready() as (s, t, root, worker, file):
            with supervised_read(s, t, file, hold=True) as job:
                observe(job, lambda: job.leader_exited)
                old = file.path.with_name("original")
                file.path.rename(old)
                try:
                    file.path.write_bytes(bytes(file.capacity))
                    job.release()
                    observe(job, lambda: job.settled)
                    self.assertTrue(s.lost)
                    self.assertEqual(s.gaps(), ((0, 9),))
                    self.assertEqual(file.path.read_bytes(), bytes(file.capacity))
                finally:
                    file.path.unlink()
                    old.rename(file.path)

    def test_damaged_guardian_reply_keeps_the_ticket(self):
        from disktest.supervision import supervised_read
        with ready() as (s, t, root, worker, file):
            with supervised_read(s, t, file, hold=True) as job:
                observe(job, lambda: job.leader_exited)
                job.release()
                # Remove the already read leader marker. The process still
                # reaps its full family. Only the parent's receipt is damaged.
                job.status = b""
                observe(job, lambda: job.uncertain)
            self.assertIs(s.active, t)
            self.assertEqual(s.actor, Actor.UNCERTAIN)
            self.assertEqual(s.choose(10).method, "settle")
            self.assertEqual(s.gaps(), ((0, 9),))
