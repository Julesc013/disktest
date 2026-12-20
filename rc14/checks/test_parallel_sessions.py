"""R7. Actual cooperative locks, executor and decision stream on disposable files."""
from unittest import TestCase


class ParallelSessions(TestCase):
    def test_delayed_writer_does_not_block_other_file_sessions(self):
        from .measure_sessions import batch
        for reverse in (False, True):
            result = batch(3, reverse)
            self.assertEqual(result["order"][-1], 0)
            self.assertEqual(set(result["order"][:2]), {1, 2})
            self.assertEqual(len(result["sessions"]), 3)
            for row in result["sessions"]:
                self.assertEqual(row["grade"], "PASS")
                self.assertEqual(row["sample_submissions"], 1)
                self.assertEqual(row["principal_bytes"], 9 * row["unit"])
                self.assertGreater(row["journal_bytes"], 0)
                self.assertGreater(row["pss_kib"], 0)
                self.assertGreater(row["rss_kib"], 0)
                self.assertGreaterEqual(row["control_us"], 0)
                self.assertEqual(row["store_replaced"], row["index"] == 1)
                self.assertEqual(row["duplicate_excluded"], True)
