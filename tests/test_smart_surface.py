"""Firmware and host observations remain distinct on every SMART Long route."""
import io
import unittest
from unittest.mock import patch

from disktest import completion_actions, execution_flow, models, operator_review, terminal_ui, transcript
from support.workflow import complete, environment


class SmartSurface(unittest.TestCase):
    def test_firmware_long_substitution(self):
        for profile in ("hpe-hdd", "sata-hdd", "hpe-ssd", "sata-ssd", "sas-hdd", "nvme-4kn"):
            with self.subTest(profile=profile):
                out, flow, runner, _ = complete(profile, surface_action="smart-long")
                self.assertEqual(out.disposition, "pass-fast")
                self.assertIn("long", out.completed)
                self.assertTrue(flow.evidence.current_post())
                self.assertFalse(flow.evidence.completed_host_pass())
                self.assertFalse({"zero", "read", "compare"}.intersection(out.completed))
                self.assertFalse(runner.firmware_actor)

    def test_known_unsupported_does_not_launch_or_suppress_post(self):
        for profile in ("unsupported-selftest", "nvme-legacy-dell"):
            out, flow, runner, message = complete(profile, surface_action="smart-long")
            self.assertEqual(out.disposition, "pass-fast")
            self.assertNotIn("long", out.completed)
            self.assertIn("long", out.skipped)
            self.assertIn("SMART Long unavailable", message)
            self.assertTrue(flow.evidence.current_post())
            self.assertFalse(runner.firmware_actor)

    def test_new_prelaunch_unavailability(self):
        flow = execution_flow.Execution(*environment("sata-ssd", surface_action="smart-long"))
        telemetry = flow.runner.telemetry

        def availability(*args, **kwargs):
            obj = telemetry(*args, **kwargs)
            if flow.active_step and flow.active_step.key == "long":
                obj["ata_smart_data"]["capabilities"]["self_tests_supported"] = False
            return obj
        flow.runner.telemetry = availability
        out = flow.execute()
        self.assertIn("long", out.skipped)
        self.assertTrue(flow.evidence.current_post())
        self.assertEqual(out.disposition, "pass-fast")
        self.assertFalse(flow.runner.firmware_actor)

    def test_mandatory_host_or_firmware_request_is_never_silently_dropped(self):
        for profile, request in (("sata-ssd", {"full_read_required": True}),
                                 ("unsupported-selftest", {"self_test": "both"})):
            out, flow, _, _ = complete(profile, surface_action="smart-long", **request)
            self.assertEqual(out.disposition, "hold")
            self.assertTrue(flow.evidence.current_post())

    def test_failed_extended_result_is_not_an_unavailable_test(self):
        flow = execution_flow.Execution(*environment("sata-ssd", surface_action="smart-long"))
        telemetry = flow.runner.telemetry

        def failed(*args, **kwargs):
            obj = telemetry(*args, **kwargs)
            if flow.runner.selftest_kind == 2 and not flow.runner.selftest_active:
                obj["ata_smart_data"]["self_test"]["status"] = {"value": 112, "string": "Completed: read failure"}
                obj["ata_smart_self_test_log"]["standard"]["table"][0]["status"] = {
                    "value": 112, "string": "Completed: read failure"}
            return obj
        flow.runner.telemetry = failed
        out = flow.execute()
        self.assertFalse(out.internal_errors)
        self.assertNotIn(out.disposition, ("pass", "pass-fast"))
        self.assertNotIn("long", out.completed)
        self.assertNotIn("long", out.skipped)
        self.assertIsNone(flow.runner.firmware_actor)
        self.assertTrue(flow.evidence.current_post())
        flow.decision = {"decision_id": "d" * 64}
        review = completion_actions.propose(flow, flow.runner, "change", "read")
        self.assertEqual(review.unresolved, flow.decision["decision_id"])
        device, config, runner, probe, ui = environment("sata-ssd", surface_action="read")
        config._prior_firmware_failure = review.unresolved
        config._retry_parent = review.parent
        from disktest import plan_model
        plan_model.approve_plan(device, config)
        retry = execution_flow.Execution(device, config, runner, probe, ui)
        retried = retry.execute()
        self.assertEqual(retried.disposition, "hold")
        self.assertTrue(retry.evidence.current_post())
        self.assertIn("read", retried.completed)

    def test_selector_and_change_share_compact_actions(self):
        for profile, unavailable in (("unsupported-selftest", True), ("hpe-hdd", False)):
            device, _, _, _, ui = environment(profile)
            config = models.Config(surface_area="distributed", surface_cycles=20)
            with patch.object(ui, "question", return_value="skip") as question:
                operator_review.surface_options(config, device, ui, "Review")
            self.assertEqual(question.call_count, 1)
            self.assertEqual(config.surface_action, "skip")
            self.assertEqual(config.surface_cycles, 1)
            self.assertEqual(config.surface_area, "full")
            self.assertEqual("smart-long" not in question.call_args.args[2], unavailable)
            self.assertEqual("SMART Long unavailable" in ui.stream.getvalue(), unavailable)

    def test_finish_full_replaces_only_the_requested_firmware_substitute(self):
        _, flow, runner, _ = complete("hpe-hdd", surface_action="smart-long")
        flow.decision = {"decision_id": "e" * 64}
        proposal = completion_actions.propose(flow, runner, "full")
        self.assertEqual(proposal.choices["surface_action"], "read")
        self.assertEqual(proposal.choices["surface_minimum"], "full")
        self.assertFalse(proposal.apply(flow.device, models.Config()).allow_destructive)

    def test_sas_raw_progress_and_first_poll_survive_grouping(self):
        flow = execution_flow.Execution(*environment("sas-hdd", surface_action="smart-long"))
        telemetry = flow.runner.telemetry
        events, active = [], []
        flow.ui.events.add_sink(events.append)

        def delayed(advance=True):
            if advance and flow.runner.selftest_kind == 2 and flow.runner.selftest_active:
                if not active:
                    flow.runner.selftest_polls = -5
                active.append(True)
            obj = telemetry(advance)
            if flow.runner.selftest_active and len(active) >= 3:
                progress = "80%" if len(active) == 3 else "70%" if len(active) < 6 else "60%"
                if len(active) >= 4:
                    obj["temperature"]["current"] = 33
                obj["smartctl"]["output"] = [line.replace("90%", progress) for line in obj["smartctl"]["output"]]
            return obj
        flow.runner.telemetry = delayed
        self.assertEqual(flow.execute().disposition, "pass-fast")
        self.assertEqual(len(active), 7)
        projection = transcript.NativeProjection()
        polls = []
        visible, text = set(), []
        for event in events:
            row = event.as_dict()
            if row["kind"] == "command.start" and row["payload"]["presentation_purpose"] == "Self-test poll":
                polls.append(row["command_id"])
            blocks = projection.feed(row) or ()
            text.extend(block.text for block in blocks)
            if any(block.layout == "command" and block.minimum == "verbose" for block in blocks):
                visible.add(row["command_id"])
        # Short start, short completion. Long start, repeat, change,
        # simultaneous temperature and text change, repeat, change, completion.
        self.assertEqual([key in visible for key in polls], [True, True, True, False, True, True, False, True, True])
        self.assertIn("70% of test remaining", "".join(text))

    def test_clock_only_refreshes_do_not_emit_evidence(self):
        ui = terminal_ui.UI("never", io.StringIO())
        before = ui.events.sequence
        with patch.object(ui, "_refresh_terminal"), patch.object(ui, "_draw_progress") as draw:
            ui.live = True
            for second in range(3600):
                ui.firmware_timer("long", 48, second, 60 - second % 60, 7200)
            self.assertEqual(draw.call_count, 3600)
            self.assertEqual(before, ui.events.sequence)
            self.assertIn("ETA", draw.call_args[0][0])
