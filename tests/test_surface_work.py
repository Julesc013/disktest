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

    def test_cadence_does_not_determine_cycle_length(self):
        for durations in ([60] * 121, [600] * 49, [3600] * 100, [44, 875, 2, 11, 2104, 62], [9] * 1001):
            job = self.progress(len(durations))
            summaries = []
            for n, duration in enumerate(durations, 1):
                job.begin([(0, 512)])
                self.now += duration
                job.credited = 512
                job.complete()
                level = job.summary_level(final=job.stopped())
                if level:
                    summaries.append((n, self.now, level))
            normal = [(n, now) for n, now, level in summaries if level == "normal"]
            self.assertLessEqual(len(normal), 10)
            self.assertEqual(normal[-1][0], len(durations))
            for left, right in zip(normal, normal[1:-1]):
                self.assertGreaterEqual(right[1] - left[1], 1800)
            self.assertEqual(job.elapsed(), sum(durations))
            self.assertIsNone(job.summary_level(final=True))

    def test_short_cycles_are_grouped_at_both_levels(self):
        job = self.progress(61)
        emitted = {}
        for cycle in range(1, 62):
            job.begin([(0, 4096)])
            self.now += 60
            job.credited = 4096
            job.complete()
            level = job.summary_level(final=job.stopped())
            if level:
                emitted[cycle] = level
        self.assertEqual(emitted, {10: "verbose", 20: "verbose", 30: "normal",
                                   40: "verbose", 50: "verbose", 60: "normal", 61: "normal"})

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

    def test_distributed_read_uses_measured_sample_as_a_hint_only(self):
        sample = 1024 ** 3
        capacity = 14000519643136
        rate = work.observed_read_rate({"jobs": [{"read": {"io_bytes": sample, "runtime": 5120}}]}, sample)
        self.assertEqual(rate, 200 * 1024 ** 2)
        window = work.distributed_window(capacity, 4096, rate, sample)
        ranges = work.ranges(capacity, 4096, "distributed", 1, window)
        seconds = sum(length for _, length in ranges) / rate
        self.assertTrue(2698 <= seconds <= 2700)
        self.assertEqual(work.distributed_window(capacity, 4096, 0, sample), sample)
        for bad in (0, -1, 1, True, "1000", None):
            self.assertEqual(work.observed_read_rate({"jobs": [{"read": {"io_bytes": sample, "runtime": bad}}]}, sample), 0)
