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


class ReadCoverageCard(unittest.TestCase):
    def test_completed_samples_cannot_hide_a_gap_in_the_requested_read(self):
        from support.workflow import session

        class Recurring(read_faults.ReadFaultRunner):
            outcomes = iter((True, False, True))

            def fault_at_location(self):
                return next(self.outcomes, False)

        out, _, text, flow = session("hpe-hdd", runner_class=Recurring)
        size = 2 * 1024**3 + 512
        self.assertEqual(out.read_bytes, size)
        self.assertEqual(flow.evidence.stage_current_ranges("read", "read"),
                         ((0, read_faults.LOCATION), (read_faults.LOCATION + 4 * MIB, size)))
        self.assertIn("read", out.required_missing)
        self.assertIn("Coverage across all steps", text)
        self.assertIn("Read cycle 1: 2,143,289,856 of 2,147,484,160 bytes credited", text)
        self.assertIn("4,194,304 bytes unverified", text)
        self.assertNotIn("1 missing required checks", text)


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


    def test_prior_failed_range_requires_its_own_identical_terminal_observation(self):
        from disktest.pending_work import read_challenge
        def decide(**changes):
            f = dict(id="F1", state="unresolved", category="path-or-media", step="read",
                     target_epoch="live", source_observation_ids=["C1"],
                     evidence=dict(causes=["path-or-media"], provenance=dict(command_id="C1")))
            f.update(changes)
            return read_challenge("read", "live", [f], {"C1"}).action
        self.assertEqual(decide(), "retain-gap")
        for change in (dict(source_observation_ids=[]), dict(source_observation_ids=["C2"]),
                       dict(source_observation_ids=["C1", "C2"]), dict(state="open-required"),
                       dict(target_epoch="old"), dict(step="compare"), dict(category="connection"),
                       dict(evidence=dict(causes=["path-or-media"], provenance=dict(command_id="C2"))),
                       dict(evidence=dict(causes=["path-or-media", "connection"], provenance=dict(command_id="C1")))):
            with self.subTest(change=change):
                self.assertEqual(decide(**change), "blocked")


class RepeatedFaults(unittest.TestCase):
    """A later transient failure cannot erase an earlier gap or unrelated work."""
    def exercise(self, faults, **options):
        from support.workflow import session

        class Trace(read_faults.ReadFaultRunner):
            def __init__(self, *args):
                super().__init__(*args)
                self.device.size = len(faults) * CHECKPOINT + 512
                self.device.block_geometry["size"] = self.device.size
                self.hits = [0] * len(faults)
                self.status_samples = []

            def _run(self, argv, **kwargs):
                span = read_faults.read_span(argv)
                context = getattr(self, "status_context", None)
                if callable(context):
                    self.status_samples.append((span, context()))
                if span is None:
                    return super()._run(argv, **kwargs)
                index = span[0] // CHECKPOINT
                location = -1
                if index < len(faults) and faults[index] != "clean":
                    location = index * CHECKPOINT + 1024 * MIB
                    if span[0] <= location < sum(span):
                        self.hits[index] += 1
                        self.persistent = faults[index] != "transient" or self.hits[index] == 1
                        self.mixed = faults[index] == "mixed"
                with patch.object(read_faults, "LOCATION", location):
                    return super()._run(argv, **kwargs)

        with patch("subprocess.Popen", side_effect=AssertionError("No native workers")):
            out, runner, _, execution = session("hpe-hdd", runner_class=Trace, **options)
        self.assertFalse(out.internal_errors)
        self.assertTrue(execution.evidence.current_post())
        self.assertFalse(any("if=/dev/zero" in cmd for cmd in runner.history))
        self.assertFalse(any(i.writes for i in execution.fault_budget.regions))
        return out, runner, execution.evidence.stage_current_ranges("read", "read")

    def test_an_open_first_gap_does_not_block_the_tail_after_a_clean_second_challenge(self):
        out, runner, spans = self.exercise(("persistent", "transient", "clean"))
        self.assertEqual(out.disposition, "error-incomplete")
        self.assertIn("read", out.required_missing)
        self.assertEqual(runner.hits[1], 5)
        self.assertEqual(runner.read_attempts[-1], (3 * CHECKPOINT, 512))
        self.assertEqual(spans, ((0, 1024 * MIB), (1028 * MIB, CHECKPOINT + 1024 * MIB),
                                 (CHECKPOINT + 1028 * MIB, 3 * CHECKPOINT + 512)))

    def test_every_selected_round_limit_keeps_later_initial_reads(self):
        for limit in range(7):
            with self.subTest(limit=limit):
                out, runner, spans = self.exercise(("transient", "clean"), fault_rounds=limit)
                self.assertLessEqual(len(runner.read_attempts), 3 + limit)
                self.assertEqual(out.disposition == "pass", limit == 6)
                self.assertEqual(runner.read_attempts[-2:], [(CHECKPOINT, CHECKPOINT), (2 * CHECKPOINT, 512)])
                self.assertEqual(spans[-1][1], 2 * CHECKPOINT + 512)
                if limit == 0:
                    self.assertTrue(any("%d unverified bytes" % CHECKPOINT in reason for reason in out.limitations))
                if limit < 6:
                    self.assertIn("read", out.required_missing)
                    self.assertFalse(any(lo <= 1024 * MIB < hi for lo, hi in spans))

    def test_status_tracks_the_active_read_and_retires_its_instructions_at_post(self):
        out, runner, _ = self.exercise(("transient", "clean"), fault_rounds=0)
        self.assertEqual(out.disposition, "error-incomplete")
        later = [row for span, row in runner.status_samples if span == (CHECKPOINT, CHECKPOINT)]
        self.assertEqual(len(later), 1)
        self.assertTrue(later[0]["incident_id"])
        self.assertEqual(later[0]["confirmed_bytes"], 0)
        self.assertIn(str(CHECKPOINT) + " unverified bytes", later[0]["reason"])
        post = [row for _, row in runner.status_samples if row["stage"].lower().startswith("final health")]
        self.assertTrue(post, set(row["stage"] for _, row in runner.status_samples))
        with self.subTest(phase="independent read"):
            self.assertEqual(later[0].get("next_action"), "Continue independent approved reads")
            self.assertNotIn("remaining_seconds", later[0])
        with self.subTest(phase="post"):
            self.assertTrue(all("next_action" not in row and "incident_id" not in row for row in post))

    def test_status_identifies_the_current_probe(self):
        _, runner, _ = self.exercise(("transient", "clean"))
        probes = [row for span, row in runner.status_samples if span == (1024 * MIB, 4 * MIB)]
        self.assertEqual(len(probes), 4)
        for row in probes:
            self.assertEqual(row["next_action"], "Fresh exact read")
            self.assertIn("remaining_seconds", row)

    def test_mixed_cause_and_operator_stop_still_fence_later_work(self):
        for faults, options in ((("persistent", "mixed", "clean"), {}),
                                (("mixed", "clean"), {"fault_rounds": 0}),
                                (("transient", "clean"), {"recovery": "stop", "fault_rounds": 0}),
                                (("transient", "clean"), {"recovery": "ask", "fault_rounds": 0})):
            with self.subTest(faults=faults, options=options):
                out, runner, spans = self.exercise(faults, **options)
                self.assertNotEqual(out.disposition, "pass")
                self.assertFalse(any(s >= (len(faults) - 1) * CHECKPOINT for s, n in runner.read_attempts))
