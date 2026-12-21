"""W14-03 A04–A06/A13/A23. No second writer or ambiguous evidence root."""
from contextlib import ExitStack
from dataclasses import replace
import os
import resource
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_guarded_dispatch import DISK, intake, scope
from .test_supervision import ready, observe
from disktest.binding import guard
from disktest.disposable import disposable_file
from disktest.evidence import new_journal
from disktest.supervision import supervised_write
from disktest.topology import Edge, Use


class ParallelCustody(TestCase):
    def test_two_private_journal_folders_cannot_lease_one_actual_object(self):
        with ExitStack() as stack:
            a, b = (stack.enter_context(TemporaryDirectory()) for _ in range(2))
            files = [stack.enter_context(disposable_file(DISK.blocks*DISK.logical)) for _ in range(2)]
            view = replace(scope(), handle=files[0])
            with guard(a, lambda: view) as first:
                for folder in (a, b):
                    with self.subTest(folder=folder == a), self.assertRaises(BlockingIOError):
                        with guard(folder, lambda: view):
                            self.fail("same opened file admitted twice")
                with guard(b, lambda: replace(view, handle=files[1])) as other:
                    other.check(DISK)
                first.check(DISK)
            with guard(b, lambda: view) as next_run:
                next_run.check(DISK)

    def test_distinct_evidence_stores_cannot_share_one_approval_lease(self):
        with ExitStack() as stack:
            live = scope()
            def folder():
                return stack.enter_context(TemporaryDirectory())
            held = stack.enter_context(guard(folder(), lambda: live))
            first, second = (intake(journal=stack.enter_context(new_journal(folder())),
                                    session_id=name, binding=held) for name in ("first", "second"))
            first.answer("approve")
            with self.assertRaises((PermissionError, ValueError)):
                second.answer("approve")
            self.assertIsNone(second.session)
            self.assertIsNone(second.journal.history.review)
            self.assertEqual(first.session.choose(0).method, "baseline")

    def test_forged_physical_parent_and_dual_partition_are_not_independent(self):
        live = scope()
        backing = live.backing[0]
        with TemporaryDirectory() as root:
            for edge in (Edge(live.device, backing, "partition"), Edge(live.device, backing, "holder"),
                         Edge(backing, (8, 16), "holder"), Edge((8, 1), backing, "partition"),
                         Edge((8, 1), backing, "holder")):
                graph = replace(live.graph, edges=live.graph.edges+(edge,), uses=(Use(backing, "records"),))
                with self.subTest(edge=edge), self.assertRaises((PermissionError, ValueError)):
                    with guard(root, lambda: replace(live, graph=graph)):
                        self.fail("ambiguous graph accepted")
            independent = replace(live.graph, uses=(Use(backing, "records"), Use((8, 16), "mount")))
            with guard(root, lambda: replace(live, graph=independent)) as held:
                held.check(DISK)

    def test_open_descriptor_count_cannot_strand_a_completed_worker(self):
        if resource.getrlimit(resource.RLIMIT_NOFILE)[0] < 1100:
            self.skipTest("requires a descriptor above FD_SETSIZE")
        with ready("write") as (s, t, root, worker, file), ExitStack() as stack:
            for _ in range(513):
                for fd in os.pipe():
                    stack.callback(os.close, fd)
            job = None
            try:
                with supervised_write(s, t, file) as job:
                    self.assertGreater(job.process.stdout.fileno(), 1023)
                    observe(job, lambda: job.settled)
                self.assertIsNone(s.active)
                self.assertEqual(s.choose(1).method, "flush")
                self.assertEqual(file.read(0, 512), bytes([165])*512)
            finally:
                if job and not job.settled:
                    job.process.wait(timeout=5)
                    job.process.stdout.close()
                    job.process.stderr.close()
