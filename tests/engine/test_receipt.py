"""B07–12. Verify order evidence independently of the wording on screen."""
import json
import unittest
from unittest.mock import Mock, patch

from disktest import filesystem, policy
from disktest.command import Commands
from disktest.model import Completion, Unsafe
from .bench import Bench, LENGTH


class OrderEvidence(unittest.TestCase):
    def receipt(self, job):
        rows = [json.loads(line) for line in job.debug[0].splitlines()]
        records = [row for row in rows if row["kind"] == "order-outcome"]
        self.assertEqual(len(records), 1)
        self.assertEqual(job.logs[0], job.text)
        return records[0]

    def test_full_transfer_and_declined_start(self):
        declined = Bench().run(["fictional"], "Q\nBrand\ny\nn\n")
        self.assertNotIn("order-outcome", declined.debug[0])
        job = Bench().run(["fictional"])
        result = self.receipt(job)
        self.assertEqual(result["grade"], "PASS")
        self.assertTrue(result["complete"])
        self.assertEqual(result["long_confirmed"], [0, LENGTH])
        self.assertIsNone(result["long_outstanding"])
        self.assertEqual(result["layout"]["cleanup"], "not applicable")
        self.assertTrue(result["sample_verified"])
        self.assertTrue(result["final_observed"])

    def test_missing_last_bytes_have_one_exact_range_and_no_false_completion(self):
        for cancelled in (True, False):
            def cut(target, span, mode, cmd):
                cmd.end = True
                return 512, Completion(("dd",), -15, "", "", cancelled=cancelled)
            with patch("disktest.media.transfer", cut):
                job = Bench().run(["fictional"])
            result = self.receipt(job)
            self.assertEqual(result["grade"], "PASS" if cancelled else None)
            self.assertFalse(result["complete"])
            self.assertEqual(result["long_outstanding"], [512, LENGTH])
            self.assertIn(f"[512, {LENGTH:,})", job.text)
            self.assertTrue(result["ended"])
            self.assertEqual(result["long_attempts"], 1)

    def test_creation_skipped_still_checks_cleanup_and_reports_remaining_layout(self):
        for clean in (False, True):
            with (patch.object(policy, "LAYOUT_MIN", 1),
                  patch("shutil.which", return_value="/example/helper"),
                  patch.object(filesystem, "create_partition", return_value=None),
                  patch.object(filesystem, "exercise_filesystem") as exercise,
                  patch.object(filesystem, "clean_layout", return_value=clean) as cleanup):
                job = Bench().run(["fictional"])
            exercise.assert_not_called()
            cleanup.assert_called_once()
            result = self.receipt(job)
            self.assertFalse(result["complete"])
            self.assertEqual(result["layout"]["filesystem"], "not run")
            self.assertEqual(result["layout"]["cleanup"], "verified" if clean else "unconfirmed")
            self.assertEqual(result["long_confirmed"], [0, LENGTH if clean else 0])
            if not clean:
                self.assertIn("Check remaining layout", job.text)

    def test_identity_loss_never_claims_a_final_measurement(self):
        job = Bench()
        def check(target):
            raise Unsafe("Lost target")
        job.verify = check
        job.run(["fictional"])
        result = self.receipt(job)
        self.assertFalse(result["final_observed"])
        self.assertFalse(result["sample_verified"])
        self.assertIsNone(result["grade"])
        self.assertFalse(result["complete"])

    def test_typo_cannot_resume_an_interrupted_order(self):
        cmd = Commands(Mock())
        cmd.log.ask.side_effect = ["unknown", "e"]
        cmd.interrupted = True
        with patch("select.select", return_value=([1], [], [])):
            self.assertTrue(cmd.stop_requested())
        self.assertTrue(cmd.end)
        self.assertEqual(cmd.log.ask.call_count, 2)
