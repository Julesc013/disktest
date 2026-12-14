"""A disputed observation must not prevent the next independent read."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from support import local_correction, read_faults


MIB = 1024**2
CHECKPOINT = 16 * 1024**3
TAIL = 14 * CHECKPOINT
WINDOW = 13 * CHECKPOINT + 92 * MIB
SECTOR_BYTE = WINDOW + 608 * 1024


class ReadContinuation(unittest.TestCase):
    def exercise(self, evidence):
        with tempfile.TemporaryDirectory() as folder, patch.object(
                local_correction, "LOCATION", SECTOR_BYTE), patch.object(read_faults, "LOCATION", SECTOR_BYTE):
            out, runner, _, execution = local_correction.run_medium(
                Path(folder), fault=evidence, runner_type=local_correction.TransientMedium,
                execution_type=local_correction.BoundKernelExecution)
        self.assertEqual(runner.failures, 1)
        self.assertEqual(runner.local_writes, [])
        self.assertFalse(out.internal_errors)
        self.assertIn("post", out.completed)
        self.assertEqual(runner.read_attempts[:14], [(i * CHECKPOINT, CHECKPOINT) for i in range(14)])
        return out, runner, execution.evidence.stage_current_ranges("read", "read")

    def test_clean_interval_can_close_and_finish(self):
        out, runner, spans = self.exercise("no-events")
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(runner.read_attempts[-1], (TAIL, 512))
        self.assertEqual(spans, ((0, TAIL + 512),))

    def test_media_evidence_keeps_window_open_and_finishes_independent_tail(self):
        for shape in ("missing-cdb", "medium"):
            with self.subTest(shape=shape):
                out, runner, spans = self.exercise(shape)
                self.assertEqual(out.disposition, "error-incomplete")
                self.assertFalse(out.path_fault or out.media_failed or out.stopped_unsafe)
                self.assertIn("read", out.required_missing)
                self.assertTrue(any(f["category"] == "media" and f["state"] == "open-required"
                                    for f in out.findings))
                self.assertEqual(runner.read_attempts.count((WINDOW, 4 * MIB)), 4)
                self.assertEqual(runner.read_attempts.count((TAIL, 512)), 1)
                self.assertEqual(spans, ((0, WINDOW), (WINDOW + 4 * MIB, TAIL + 512)))

    def test_mixed_controller_failure_cannot_borrow_media_only_continuation(self):
        out, runner, spans = self.exercise("mixed")
        self.assertTrue(out.path_fault)
        self.assertNotIn((TAIL, 512), runner.read_attempts)
        self.assertEqual(spans, ((0, 13 * CHECKPOINT),))
        self.assertNotEqual(out.disposition, "pass")


class ChallengeDecision(unittest.TestCase):
    def test_only_an_open_same_target_read_can_be_deferred(self):
        from disktest.pending_work import read_challenge
        report = dict(id="F002", state="open-required", category="media", step="read",
                      target_epoch="epoch", evidence=dict(scope="target", causes=["media"]))

        self.assertEqual(read_challenge("read", "epoch", []).action, "validate")
        self.assertEqual(read_challenge("read", "epoch", [report]).action, "retain-gap")
        self.assertEqual(read_challenge("compare", "epoch", [report]).action, "blocked")
        for change in (dict(category="connection"), dict(category="kernel-attribution"),
                       dict(category="path-or-media"), dict(target_epoch="old"), dict(step="zero"),
                       dict(evidence=dict(scope="shared", causes=["media"])), dict(state="investigating"),
                       dict(evidence=dict(scope="target", causes=["media", "connection"]))):
            with self.subTest(change=change):
                result = read_challenge("read", "epoch", [report, dict(report, id="F003", **change)])
                self.assertEqual(result.action, "blocked")
