"""A03/A16/A23/A28. One evidence checkpoint may need many bounded buffers."""
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch
import os
import subprocess

from .test_file_workloads import report
from .test_checkpoints import checkpoint_work
from disktest.supervision import supervised_write, supervised_read
from disktest.console import progress, panel
from disktest.evidence import replay


class Streaming(TestCase):
    def test_one_worker_streams_every_byte_without_staging_the_pass(self):
        for mode in ("verify", "read", "write"):
            for unit in (512, 4096):
                with self.subTest(mode=mode, logical=unit):
                    self.exercise(mode, unit)

    def test_damage_in_the_last_chunk_denies_the_whole_comparison(self):
        self.exercise("verify", 512, damage=True)

    def exercise(self, mode, unit, damage=False):
        blocks = 2*(1 << 20)//unit+1
        with checkpoint_work(mode, blocks, unit, None) as (s, w, root):
            store = w.storage
            commands = []
            spawn = subprocess.Popen
            def record(argv, **kwargs):
                from disktest.supervision import _HELPER
                helper = kwargs["pass_fds"][-1]
                self.assertEqual(argv[4], "/proc/self/fd/%d" % helper)
                self.assertEqual(os.pread(helper,len(_HELPER)+1,0),_HELPER)
                for fd in kwargs["pass_fds"][:-1]:
                    info = os.fstat(fd)
                    if info.st_nlink == 0:
                        self.assertLessEqual(info.st_size, 256)
                commands.append(argv[4])
                return spawn(argv, **kwargs)
            methods = []
            for _ in range(25):
                a = s.choose(s.clock)
                if a.method == "review":
                    break
                t = s.launch(a, s.plan.target, s.clock)
                methods.append(a.method)
                if damage and a.method == "readback":
                    pos = store.capacity-1
                    store.write(pos, bytes([store.read(pos, 1)[0]^1]))
                if a.method in ("read", "write", "zero", "pattern", "readback"):
                    launch = supervised_read if a.method in ("read", "readback") else supervised_write
                    with patch("subprocess.Popen", record), launch(s, t, store) as job:
                        while not job.settled and not job.uncertain:
                            job.poll(s.clock, timeout=.05)
                        self.assertTrue(job.settled)
                        self.assertEqual(job.reaped, 1)
                    if a.method in ("pattern", "zero", "readback"):
                        data = store.read(0, store.capacity)
                        observed = replay(root, s.journal_witness).history.review.content
                        self.assertEqual(observed.actual, sha256(data).hexdigest())
                        if a.method == "pattern":
                            parts = [w.pattern.reference(i, min(64, blocks-i)) for i in range(0, blocks, 64)]
                            self.assertEqual(data, b"".join(parts))
                        elif a.method == "zero":
                            self.assertEqual(data, bytes(store.capacity))
                    if damage and a.method == "readback":
                        self.assertNotEqual(observed.actual, observed.expected)
                        self.assertEqual(s.surface.coverage.count("compared"), 0)
                        self.assertIsNone(s.decision().grade)
                        return
                else:
                    s.settle(t, report(s, w, t), s.clock)
            self.assertFalse(damage)
            self.assertEqual(len(commands), 3 if mode == "verify" else 2)
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(methods.count(s.plan.surface), 1)
            self.assertIsNone(s.active)
            self.assertFalse(s.journal.history.outstanding)

    def test_verify_is_only_half_finished_when_readback_begins(self):
        with checkpoint_work("verify", blocks=32, window=8) as (s, w, _):
            while s.choose(0).method != "readback":
                t = s.launch(s.choose(0), s.plan.target, 0)
                s.settle(t, report(s, w, t), 0)
            status = progress(s, 8, 80)
            self.assertIn("2/2  50%", status)
            self.assertIn("ETA 00:00:08", status)
            self.assertIn("Missing comparison  [0, 32)", panel(s, 8))
            t = s.launch(s.choose(0), s.plan.target, 0)
            s.settle(t, report(s, w, t), 0)
            self.assertIn("2/2  62%", progress(s, 10, 80))

    def test_reported_motion_is_independent_of_success_or_early_helper_failure(self):
        from .test_supervision import observe
        for mode, launch in (("read", supervised_read), ("write", supervised_write)):
            for success in (True, False):
                with self.subTest(mode=mode, success=success), checkpoint_work(
                        mode, blocks=4097, unit=512, window=None) as (s, w, root):
                    target = s.plan.target
                    while s.choose(0).method != s.plan.surface:
                        t = s.launch(s.choose(0), target, 0)
                        s.settle(t, report(s, w, t), 0)
                    ticket = s.launch(s.choose(0), target, 0)
                    with launch(s, ticket, w.storage, hold=True) as job:
                        observe(job, lambda: job.leader_exited)
                        before = progress(s, 1, 75)
                        moved = s.last_progress
                        self.assertEqual(s.surface.coverage.count(s.surface.proof), 0)
                        job.release(success=success)
                        observe(job, lambda: job.settled)
                    self.assertEqual(moved, target.blocks*target.logical)
                    self.assertNotIn(">", before)
                    self.assertIn("  0%", before)
                    self.assertNotIn("#", before)
                    self.assertNotIn(">", progress(s, 2, 75))
                    self.assertEqual(s.surface.coverage.count(s.surface.proof),
                                     target.blocks if success else 0)


class ComparedRanges(TestCase):
    """A16/A19/A20. The file and supervised readers must settle at the first discrepancy."""

    def test_mismatch_is_not_lost_to_a_later_host_error_or_short_read(self):
        for failure in ("short","eio",None):
            with self.subTest(failure=failure), checkpoint_work("verify", blocks=16, window=None) as (s, worker, root):
                while s.choose(0).method != "readback":
                    t = s.launch(s.choose(0),s.plan.target,0)
                    s.settle(t,report(s,worker,t),0)
                t = s.launch(s.choose(0),s.plan.target,0)
                actual, reads = worker.storage.read, []
                def read(offset, length):
                    reads.append(offset)
                    data = actual(offset,length)
                    if offset == 1024:
                        return bytes([data[0]^1])+data[1:]
                    if offset == 2048:
                        if failure == "short":
                            return data[:-512]
                        if failure == "eio":
                            raise OSError("host read failed")
                    return data
                with patch("disktest.file_provider._MAX_CHUNK",1024), patch.object(worker.storage,"read",read):
                    s.settle(t,worker.execute(t),0)
                self.assertIn("comparison",s.concerns)
                self.assertEqual(reads,[0,1024])
                self.assertEqual(s.surface.coverage.count("compared"),2)
                self.assertEqual(replay(root,s.journal_witness).history.review.read_hole,(2,4))

    def test_isolated_process_records_first_bad_request_before_reading_the_rest(self):
        from disktest.supervision import _MAX_IO
        unit = 512
        blocks = _MAX_IO//unit
        with checkpoint_work("verify",blocks=2*blocks+1,unit=unit,window=None) as (s,w,root):
            while s.choose(0).method != "readback":
                t = s.launch(s.choose(0),s.plan.target,0)
                s.settle(t,report(s,w,t),0)
            t = s.launch(s.choose(0), s.plan.target,0)
            before = w.storage.read(_MAX_IO,_MAX_IO)
            damaged = bytes([before[0]^1])+before[1:]
            w.storage.write(_MAX_IO,damaged)
            with supervised_read(s,t,w.storage) as job:
                while not job.settled and not job.uncertain:
                    job.poll(0,timeout=.05)
            self.assertTrue(job.settled)
            self.assertIn("comparison",s.concerns)
            self.assertEqual(s.surface.coverage.count("compared"),blocks)
            record = replay(root,s.journal_witness).history.review
            self.assertEqual(record.read_hole,(blocks,2*blocks))
            self.assertEqual(record.content.actual,sha256(damaged).hexdigest())
            self.assertEqual(record.content.expected,sha256(before).hexdigest())
            self.assertEqual(s.choose(0).span,(2*blocks,2*blocks+1))
            self.assertIsNone(s.decision().grade)

    def test_partial_agreement_or_foreign_extent_cannot_create_a_prefix(self):
        from types import SimpleNamespace
        from disktest.supervision import _READBACK, _MAX_IO
        blocks = _MAX_IO//512
        for first, end, different in ((0,blocks,False), (1,blocks+1,True), (blocks,3*blocks,True)):
            with self.subTest(first=first,end=end), checkpoint_work(
                    "verify",blocks=2*blocks+1,unit=512,window=None) as (s,w,root):
                while s.choose(0).method != "readback":
                    t = s.launch(s.choose(0),s.plan.target,0)
                    s.settle(t,report(s,w,t),0)
                t = s.launch(s.choose(0),s.plan.target,0)
                def altered(data):
                    _, _, actual, expected = _READBACK.unpack(data)
                    return first, end, bytes(32) if different else actual, expected
                with supervised_read(s,t,w.storage) as job, patch(
                        "disktest.supervision._READBACK",SimpleNamespace(size=_READBACK.size,unpack=altered)):
                    while not job.settled and not job.uncertain:
                        job.poll(0,timeout=.05)
                self.assertTrue(job.uncertain)
                self.assertIs(s.active, t)
                self.assertEqual(s.surface.coverage.count("compared"),0)
                self.assertIsNone(s.decision().grade)
