"""Exercise the public procedure with the ordinary shared synthetic fixtures."""
import unittest
from unittest.mock import patch

from disktest import execution_flow, plan_model, runtime_errors, settings, models, events, surface_work, transcript
from support.workflow import environment
from support.worker_pty import PtySession


class SurfaceProcedure(unittest.TestCase):
    def run_case(self, profile="hpe-hdd", control=None, **options):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected native process")):
            flow = execution_flow.Execution(*environment(profile, **options))
            if control:
                read = flow.read_extent

                def observe(*args, **kwargs):
                    session = flow.runner.surface_session
                    result = read(*args, **kwargs)
                    if session:
                        control(session)
                    return result
                flow.read_extent = observe
            out = flow.execute()
            self.assertFalse(out.internal_errors, out.internal_errors)
            self.assertIsNone(flow.runner.surface_session)
            self.assertTrue(flow.evidence.current_post())
            return out, flow

    def test_skip_is_explicit_and_keeps_core(self):
        for profile in ("hpe-hdd", "sata-hdd", "sata-ssd", "nvme-4kn"):
            with self.subTest(profile=profile):
                out, flow = self.run_case(profile, surface_action="skip")
                self.assertEqual(out.disposition, "pass-fast")
                self.assertEqual(out.assessment.exit_code, 5)
                self.assertEqual(out.assessment.public_verdict.value, "PASS · FAST")
                self.assertTrue({"prepare", "front", "filesystem", "teardown", "tail", "post"} <= set(out.completed))
                self.assertFalse({"long", "read", "zero", "compare"}.intersection(out.completed))
                self.assertFalse(flow.evidence.completed_host_pass())
                self.assertEqual(out.surface["read"]["completed"], 0)

    def test_full_minimum_and_incomplete_core_cannot_pass(self):
        for opts in (dict(surface_minimum="full"), dict(full_read_required=True),
                     dict(step_overrides={"tail": "off"}), dict(step_overrides={"front": "off"})):
            with self.subTest(opts=opts):
                out, _ = self.run_case(surface_action="skip", **opts)
                self.assertEqual(out.disposition, "hold")
                self.assertEqual(out.assessment.exit_code, 6)
                self.assertTrue(out.required_missing)

    def test_first_cycle_earns_full_and_no_extra_cycle_starts(self):
        def finish(session):
            self.assertEqual(session.progress.started, 1)
            session.request("cycle")
        out, _ = self.run_case(surface_cycles=4, control=finish)
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(out.surface["read"]["completed"], 1)
        self.assertEqual(out.surface["read"]["cycles"], 4)

    def test_partial_finish_and_completed_repeat(self):
        observed = []

        def finish(session):
            observed.append(dict(session.status()))
            session.request("finish")
        out, _ = self.run_case(surface_area="key", surface_cycles=4, control=finish)
        self.assertEqual(out.disposition, "pass-fast")
        self.assertEqual(out.surface["read"]["completed"], 0)
        self.assertGreater(out.surface["read"]["cycle_bytes"], 0)
        self.assertIn("FAST possible", observed[0]["Coverage"])
        self.assertNotIn("long", out.completed)
        self.assertNotIn("read", out.completed)

    def test_finish_repeated_at_one_checkpoint_keeps_earliest_boundary(self):
        for choices, messages in (
                (("finish", "cycle"), (True, False)), (("cycle", "finish"), (True, True)),
                (("finish", "finish"), (True, False))):
            with self.subTest(choices=choices):
                receipts = []

                def choose(session):
                    session.ui.events.add_sink(lambda event: receipts.append(event.as_dict()["payload"])
                                                if event.kind == "surface.control" else None)
                    for choice in choices:
                        session.request(choice)

                out, _ = self.run_case(surface_area="key", surface_cycles=4, control=choose)
                self.assertEqual(out.disposition, "pass-fast")
                self.assertEqual([r["request"] for r in receipts], list(choices))
                self.assertEqual([r["changed"] for r in receipts], list(messages))
                self.assertEqual(receipts[-1]["finish_after"], 0)
                self.assertEqual(out.surface["read"]["reason"], "operator finish at checkpoint")
                self.assertEqual(out.surface["read"]["completed"], 0)

    def test_reached_deadline_remains_the_stop_reason_after_a_finish_request(self):
        now = [0]
        progress = surface_work.Progress("read", 4, 5, "full", lambda: now[0])
        self.assertTrue(progress.begin([(0, 4096)]))
        now[0] = 5
        self.assertFalse(progress.request("finish"))
        self.assertTrue(progress.stopped())
        self.assertEqual(progress.reason, "active time limit")

    def test_sampled_cycle_does_not_claim_full_coverage(self):
        for area in ("key", "distributed"):
            with self.subTest(area=area):
                out, flow = self.run_case(surface_area=area, surface_cycles=2)
                self.assertEqual(out.disposition, "pass-fast")
                self.assertFalse(flow.evidence.completed_host_pass())
                self.assertEqual(out.surface["read"]["completed"], 2)

    def test_same_procedure_for_multiple_full_actions(self):
        for profile, action, required in (("sata-hdd", "read", ("read",)),
                ("hpe-hdd", "write", ("zero",)), ("sata-hdd", "compare", ("zero", "compare")),
                ("hpe-hdd", "write-compare", ("zero", "compare"))):
            with self.subTest(profile=profile, action=action):
                out, flow = self.run_case(profile, surface_action=action, surface_cycles=2)
                self.assertEqual(out.disposition, "pass")
                self.assertTrue(flow.evidence.completed_host_pass())
                for key in required:
                    repeats = 1 if key == "zero" and "compare" in required else 2
                    self.assertEqual(out.surface[key]["completed"], repeats)

    def test_resumed_write_and_its_barriers_remain_in_verbose(self):
        flow = execution_flow.Execution(*environment("write-resume"))
        captured = []
        flow.ui.events.add_sink(captured.append)
        self.assertEqual(flow.execute().disposition, "pass")
        rows = [item.as_dict() for item in captured]
        start = next(i for i, row in enumerate(rows) if row["kind"] == "stage.start" and row["payload"]["key"] == "zero")
        end = next(i for i, row in enumerate(rows) if row["kind"] == "stage.terminal" and row["payload"]["key"] == "zero")
        section = rows[start:end + 1]
        full = "".join(events.project_events(section, "verbose"))
        expected = [transcript.command_text(row["payload"]).strip() for row in section if row["kind"] == "command.start"]
        self.assertEqual([line.strip() for line in full.splitlines() if line.startswith("  $ ")], expected)

    def test_invalid_and_unapproved_selections(self):
        for options in (dict(surface_seconds=0, surface_cycles=0), dict(surface_cycles=True),
                        dict(surface_seconds=-1), dict(surface_action="skip", surface_area="key"),
                        dict(surface_action="read", step_overrides={"zero": "on"})):
            with self.assertRaises(runtime_errors.CheckError):
                settings.validate_config(models.Config(**options))
        for profile, action in (("sata-ssd", "write"), ("hpe-hdd", "compare")):
            with self.assertRaises(runtime_errors.CheckError):
                environment(profile, surface_action=action)
        device, config, *_ = environment("hpe-hdd")
        config.surface_cycles = 2
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config)


class SurfaceControls(unittest.TestCase):
    def test_real_pty_keeps_the_owned_worker(self):
        setup = """
from types import SimpleNamespace
from disktest.surface_session import SurfaceSession
config = SimpleNamespace(sample_bytes=512, surface_area="full", surface_cycles=4, surface_seconds=7200)
ledger = SimpleNamespace(open_findings=lambda: [], open_notices=lambda: [])
r.surface_session = SurfaceSession("read", config, r, r.ui, ledger, None, True)
p = r.surface_session.progress
p.started, p.completed, p.planned = 2, 1, 4096
r.surface_session.full = True
"""
        for answer, decision in (("cycle", "Finishing after cycle 2"), ("finish", "Finishing surface work")):
            with self.subTest(answer=answer):
                session = PtySession(self, mode="boundary", duration=20, timeout=25, setup=setup,
                                     lock=True, controlled_release=True)
                try:
                    pid = session.ready()
                    session.interrupt()
                    session.wait("Resume this run")
                    session.wait("Finish after cycle")
                    for label in ("FULL coverage earned", "cycle 2", "1 completed of 4", "Active time",
                                  "Issues", "Finish surface now", "PID %d" % pid):
                        self.assertIn(label, " ".join(session.text.split()))
                    session.answer(answer)
                    session.wait(decision)
                    session.wait("RESUME_CHECK_OK")
                    session.release_marker.touch(mode=0o600, exist_ok=False)
                    result = session.result()
                    self.assertEqual(result["returncode"], 0)
                    self.assertFalse(result["skipped"])
                finally:
                    session.close()


class PartialOverwrite(unittest.TestCase):
    def run_write(self, **options):
        flow = execution_flow.Execution(*environment("sata-hdd", **options))
        result = flow.execute()
        self.assertTrue(flow.evidence.current_post())
        self.assertFalse(result.internal_errors)
        return flow, result

    def test_sample_requires_settled_partial_write_and_never_changes_complete_zero_pattern(self):
        flow, out = self.run_write(surface_area="key", surface_action="write")
        self.assertEqual(out.disposition, "pass-fast")
        self.assertNotIn("zero", out.completed)
        self.assertIn("tail", out.completed)
        self.assertEqual(out.full_written_bytes, 0)
        self.assertIn("Partial zero overwrite", out.final_state)
        self.assertEqual(next(step.condition for step in flow.plan if step.key == "tail"), "settled-shortening")
        _, full = self.run_write()
        self.assertNotIn("tail", full.completed)
        self.assertIn("zero", full.completed)
        self.assertEqual(full.disposition, "pass")
        self.assertIn("full exposed range zero-written", full.final_state)

    def test_order_and_unapproved_tail_are_not_waived(self):
        for options in (dict(surface_minimum="full"), dict(step_overrides={"tail": "off"})):
            with self.subTest(options=options):
                _, out = self.run_write(surface_area="key", **options)
                self.assertEqual(out.disposition, "hold")
                self.assertNotIn("tail", out.completed)
                self.assertIn("zero", out.required_missing)
