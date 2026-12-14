"""Reusable cycle, time-budget and range contracts with no native I/O."""
import unittest

from disktest import surface_work as work


class SurfaceContract(unittest.TestCase):
    def progress(self, cycles=10, seconds=0):
        self.now = 0.0
        return work.Progress("read", cycles, seconds, "full", lambda: self.now)

    def test_cycle_requires_its_own_receipt(self):
        job = self.progress()
        for cycle in range(1, 11):
            self.assertTrue(job.begin([(0, 12), (12, 90)]))
            self.assertFalse(job.complete())
            job.credited += 12
            self.assertFalse(job.complete())
            job.credited += 90
            self.assertTrue(job.complete())
            self.assertFalse(job.complete())
            self.assertEqual(job.snapshot()["completed"], cycle)
        self.assertFalse(job.begin([(0, 1)]))

    def test_scheduled_finish_and_immediate_finish_are_distinct(self):
        for action, expected in (("finish", 1), ("cycle", 2)):
            job = self.progress()
            job.begin([(0, 512)])
            job.credited = 512
            job.complete()
            job.begin([(0, 512)])
            job.request(action)
            if not job.stopped():
                job.credited += 512
                job.complete()
            self.assertTrue(job.stopped())
            self.assertEqual(job.completed, expected)

    def test_between_cycles_never_extends_time_limit(self):
        job = self.progress(0, 51)
        job.request("cycle")
        job.begin([(0, 512)])
        self.now = 51
        self.assertTrue(job.stopped())
        self.assertEqual(job.completed, 0)
        self.assertEqual(job.reason, "active time limit")

    def test_active_hour_and_final_remainder(self):
        for duration, expected in ((60, [60, 120, 121]), (600, list(range(6, 121, 6)) + [121]),
                                   (3600, list(range(1, 122)))):
            job = self.progress(121)
            summaries = []
            for n in range(1, 122):
                job.begin([(0, 512)])
                self.now += duration
                job.credited = 512
                job.complete()
                if job.summary_due():
                    summaries.append(n)
            if job.summary_due(final=True):
                summaries.append(job.completed)
            self.assertEqual(summaries, expected)
            self.assertFalse(job.summary_due(final=True))

    def test_logical_boundaries_all_profiles(self):
        for block in (512, 4096):
            for size in (block, block * 3, block * 65, 14000519643136, 8001563222016, 7681501126656):
                for area in ("full", "key", "distributed"):
                    for cycle in (1, 2, 65535):
                        items = work.ranges(size, block, area, cycle, 4194304)
                        self.assertEqual(items[0][0], 0)
                        self.assertEqual(sum(items[-1]), size)
                        end = 0
                        for start, length in items:
                            self.assertGreater(length, 0)
                            self.assertEqual((start % block, length % block), (0, 0))
                            self.assertGreaterEqual(start, end)
                            if area == "full":
                                self.assertEqual(start, end)
                            end = start + length
        arguments = (14000519643136, 4096, "distributed")
        self.assertNotEqual(work.ranges(*arguments, 1, 4194304), work.ranges(*arguments, 2, 4194304))
