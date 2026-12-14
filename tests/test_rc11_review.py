"""Independent RC11 review reproductions, using synthetic targets only."""
import dataclasses
import json
import unittest
from unittest.mock import patch

from disktest import (completion_actions, control_state, execution_flow, models, plan_model,
                      runtime_errors, saved_settings, simulation, surface_work)
from support.workflow import complete, environment
from support.state import StateFixture


class LinkedReview(unittest.TestCase):
    def test_no_scope_downgrade_even_with_a_new_approval(self):
        for facts in (dict(platform="hp-3par"), dict(target_system="3PAR"), dict(brand="EMC"),
                      dict(system_match="no"), dict(full_write_required="yes"), dict(part_match="no")):
            with self.subTest(facts=facts):
                out, flow, runner, _ = complete("sata-hdd", surface_action="skip", **facts)
                flow.decision = {"decision_id": "a" * 64}
                if "no" in facts.values():
                    self.assertEqual(flow.policy.profile, "inventory")
                    with self.assertRaises(runtime_errors.CheckError):
                        completion_actions.propose(flow, runner, "change", "read")
                    continue
                proposal = completion_actions.propose(flow, runner, "change", "read")
                fresh = proposal.apply(flow.device, models.Config())
                for name, value in facts.items():
                    self.assertEqual(getattr(fresh, name), value)
                    with self.assertRaises(runtime_errors.CheckError):
                        proposal.validate_scope(flow.device, dataclasses.replace(fresh, **{name: getattr(models.Config(), name)}))
                self.assertFalse(fresh.audited or fresh.yes or fresh.allow_destructive)
                if "full_write_required" in facts:
                    self.assertTrue({"zero", "compare"} <= plan_model.plan_requirements(flow.device, fresh))
                else:
                    self.assertFalse(any(step.mutation for step in plan_model.build_plan(flow.device, fresh)))

    def test_uncertainty_alone_cannot_pass(self):
        for action in ("read", "skip"):
            out, flow, runner, _ = complete("hpe-hdd", surface_action=action)
            out.partial_io_unknown = True
            assessment = flow.evidence.assess(flow.required_steps, flow.policy.profile)
            self.assertEqual(assessment.disposition, "hold")

    def test_inventory_and_control_reopened_without_grant(self):
        out, flow, runner, _ = complete("sata-hdd", surface_action="skip", inventory_mode="none",
                                        inventory_timeout=1, control_terminal=True)
        flow.decision = {"decision_id": "a" * 64}
        for action in ("new", "retry"):
            args = completion_actions.propose(flow, runner, action).arguments
            self.assertEqual(args[args.index("--inventory") + 1], "none")
            self.assertEqual(float(args[args.index("--inventory-timeout") + 1]), 1)
            self.assertIn("--control-terminal", args)
            self.assertNotIn("--allow-destructive", args)

    def test_uncertain_discard_and_conflicting_tail(self):
        _, flow, runner, _ = complete("discard-error", discard=True)
        flow.decision = {"decision_id": "b" * 64}
        for action in ("retry", "change"):
            with self.assertRaises(runtime_errors.CheckError):
                completion_actions.propose(flow, runner, action, "read")
        for option in (dict(full_compare=True), dict(full_write_required="yes")):
            with self.assertRaises(runtime_errors.CheckError):
                environment("sata-hdd", step_overrides={"tail": "on"}, **option)


class SurfaceAdmission(unittest.TestCase):
    def test_sparse_write_does_not_expand_or_reissue_intervals(self):
        for extra in ("hole", "whole", "duplicate"):
            flow = execution_flow.Execution(*environment("sata-hdd", surface_action="write",
                                                        surface_area="key", sample_bytes=4*1024**2))
            original = flow.surface_checkpoints

            def misplaced(size, label):
                yield (134217728 if extra == "hole" else 0), size if extra == "whole" else 4194304
                yield from original(size, label)
            flow.surface_checkpoints = misplaced
            result = flow.execute()
            self.assertEqual(result.disposition, "stopped-unsafe")
            self.assertFalse(any(row["step"] == "zero" for row in flow.evidence._effects))

    def test_finish_at_prelaunch_gate_starts_no_new_surface_work(self):
        for action in ("read", "write", "write-compare"):
            flow = execution_flow.Execution(*environment("sata-hdd", surface_action=action))
            gate = flow.gate

            def finish(*args, **kwargs):
                reply = gate(*args, **kwargs)
                session = flow.runner.surface_session
                if session and session.progress.started:
                    session.request("finish")
                return reply
            flow.gate = finish
            out = flow.execute()
            self.assertFalse(out.internal_errors)
            self.assertTrue(flow.evidence.current_post())
            self.assertFalse(any(row["step"] in surface_work.STAGES and row["kind"] != "stage"
                                 for row in out.completion_records))
            self.assertFalse(any(row[0] == "dd" for row in flow.runner.history))

    def test_settled_interruption_retries_exact_sparse_window(self):
        for fixture in ("read-resume", "write-resume"):
            out, flow, runner, _ = complete(fixture, surface_area="key", surface_cycles=2)
            self.assertEqual(out.disposition, "pass-fast", out.failures)
            self.assertFalse(flow.evidence.completed_host_pass())
            self.assertTrue(flow.evidence.current_post())
            self.assertEqual(next(iter(out.surface.values()))["completed"], 2)

    def test_only_suspended_wait_is_excluded(self):
        for autonomous in (True, False):
            flow = execution_flow.Execution(*environment("hpe-hdd"))
            with patch.object(flow.runner, "pause_point", return_value=17), \
                    patch.object(control_state.CONTROL_MAILBOX, "consume_pause", return_value=True):
                flow.idle_wait(0, "recovery pause", autonomous)
            self.assertEqual(flow.runner.paused_seconds, 0 if autonomous else 17)


class ActivationAndHistory(unittest.TestCase):
    setUp = StateFixture.setUp
    invoke = StateFixture.invoke

    def test_reject_unavailable_or_conflicting_preview(self):
        for scenario, action, area in (("sata-ssd", "write", "full"), ("hpe-hdd", "compare", "full"),
                                       ("sata-hdd", "write-compare", "key")):
            proc = self.invoke("--simulate", scenario, "--no-log", "--plan-only",
                               "--surface-action", action, "--surface-area", area)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Surface selection unavailable", proc.stdout)
            self.assertNotIn("Step 1 of", proc.stdout)

    def test_sampled_decision_has_usable_sidecar_and_effective_minimum(self):
        report = self.root / "report.json"
        operator = self.root / "operator.txt"
        proc = self.invoke("--simulate", "hpe-hdd", "--yes", "--allow-destructive", "--job-checked",
                           "--surface-area", "key", "--surface-cycles", "2", "--log", str(operator),
                           "--log-level", "debug", "--report", str(report))
        self.assertEqual(proc.returncode, 5, proc.stderr + proc.stdout[-800:])
        row = json.loads(report.read_text())
        self.assertEqual(row["surface_request"]["effective_minimum"], "fast")
        sidecar, = self.root.rglob("*.recovery.json")
        device = simulation.simulated_device("hpe-hdd")
        record = saved_settings.parse_recovery_record(sidecar.read_bytes(), device)
        self.assertIn("SAMPLED", [s["status"] for s in record["stages"]])
        self.assertEqual(record["status"], "finished")
