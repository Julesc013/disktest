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
                for fd in kwargs["pass_fds"]:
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
