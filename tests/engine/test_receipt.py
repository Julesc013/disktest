"""B07–12. Verify order evidence independently of the wording on screen."""
import json
import sys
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
        self.assertEqual(job.text.count("Not applicable"), 2)
        self.assertIn("128 MiB", job.text)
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
                  patch("disktest.cli.missing_tools", return_value=[]),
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

    def test_native_io_error_cannot_borrow_a_progress_count(self):
        # B07 and B10. A diagnostic can mention the entire request even if no
        # byte crossed the descriptor. Never count progress text as coverage.
        original = Commands.run
        for mode in ("read", "zero"):
            for count in (0, 512):
                def run(commands, argv, **kwargs):
                    if argv[0] != "dd":
                        return original(commands, argv, **kwargs)
                    operation = f"os.read(0, {count})" if mode == "read" else f"os.write(1, bytes({count}))"
                    script = ("import os; " + operation +
                              f"; os.write(2, b'Input/output error\\n{LENGTH} bytes copied'); "
                              "raise SystemExit(1)")
                    result = original(commands, (sys.executable, "-IBS", "-c", script), **kwargs)
                    commands.end = True
                    return result

                with self.subTest(mode=mode, count=count), patch.object(Commands, "run", run):
                    job = Bench().run(["--mode", mode, "fictional"])
                    event = self.receipt(job)
                    self.assertIn("    Input/output error", job.text.splitlines())
                    self.assertEqual(event["long_confirmed"], [0, count])
                    self.assertEqual(event["long_outstanding"], [count, LENGTH])
                    self.assertTrue(event["sample_verified"] and event["final_observed"])
                    self.assertIsNone(event["grade"])
                    self.assertEqual(job.code, 2)
                    prefix = bytes(count) if mode == "zero" else job.before[:count]
                    self.assertEqual(job.after[:1024], prefix + job.before[count:1024])

    def test_failed_table_read_is_not_a_successful_skip_or_a_drive_failure(self):
        # B08. A cleanup result controls what can follow a failed layout attempt.
        for cleared in (False, True):
            with (self.subTest(cleared=cleared), patch.object(policy, "LAYOUT_MIN", 1),
                  patch("disktest.cli.missing_tools", return_value=[]),
                  patch.object(filesystem, "create_partition", side_effect=OSError(5, "Input/output error")),
                  patch.object(filesystem, "exercise_filesystem") as exercise,
                  patch.object(filesystem, "clean_layout", return_value=cleared) as cleanup):
                job = Bench().run(["fictional"])
                result = self.receipt(job)
                exercise.assert_not_called()
                cleanup.assert_called_once()
                self.assertIn("Input/output error", job.text)
                self.assertEqual(job.phases, ["initial", "after failure", "final"])
                self.assertEqual(result["long_confirmed"], [0, LENGTH if cleared else 0])
                self.assertFalse(result["complete"])
                self.assertIsNone(result["grade"])
                self.assertEqual(job.code, 2)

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
