"""One approved workflow owns effects, remaining obligations and final observation."""
import unittest
from unittest.mock import patch

from disktest import completion_checks, execution_flow, pending_work, plan_model, reporting, runtime_errors, simulation
from support.invocation import invoke
from support.workflow import environment


class Workflow(unittest.TestCase):
    def test_show_only_compiles_the_visible_commands_once(self):
        for scenario in ("sata-hdd", "emc-520"):
            with self.subTest(scenario=scenario), patch.object(
                    plan_model, "command_plan", wraps=plan_model.command_plan) as commands, patch.object(
                    plan_model, "approve_plan", side_effect=AssertionError("A preview cannot approve work")):
                status, output, prompts, runners = invoke([
                    "--simulate", scenario, "--plan-only", "--no-preferences", "--no-log", "--color", "never"])
                self.assertEqual(status, 0)
                self.assertIn("Command detail - review before starting", output)
                self.assertIn("PLAN ONLY: no test", output)
                self.assertEqual(prompts, [])
                self.assertFalse(runners[0].payload_mutations)
                self.assertEqual(commands.call_count, 1)

    def run_order(self, problem="", **settings):
        class FailedCheck(simulation.SimRunner):
            checks = 0

            def command_finished(self, result, provenance):
                if result.argv[0] == "e2fsck":
                    self.checks += 1
                    if problem not in ("healthy", "late-healthy"):
                        result.returncode, result.stop_kind = -15, "timeout"
                        result.timed_out = result.interrupted = True
                        result.stdout = result.stderr = ""
                        if self.checks == 3:
                            if problem == "consumer":
                                self.device.mounts = ["/synthetic"]
                            if problem == "target":
                                self.device.diskseq = "OTHER"
                            if problem == "scratch":
                                self.device.children[0].size -= 4096
                            if problem == "paused":
                                result.pause_requested = True
                            if problem == "missing-frames":
                                result.progress_frames_omitted = 1
                            if problem == "stall-reason":
                                result.stall_reason = "different fault"
                            if problem == "mixed":
                                result.stderr = "Input/output error"
                            if problem == "partial":
                                result.stdout = "partial"
                            if problem == "unsettled":
                                result.cleanup_causes = [{"reason": "worker lost"}]
                if problem == "writer" and result.argv[0] == "mkfs.ext4":
                    result.returncode, result.stop_kind = -15, "timeout"
                    result.timed_out = result.interrupted = True
                    result.stdout = result.stderr = ""
                if problem == "signature" and result.argv[:2] == ["wipefs", "--json"]:
                    result.stdout = '{"signatures": [{"type": "gpt"}]}'
                return super().command_finished(result, provenance)

        class Order(execution_flow.Execution):
            def accept_attempt(self, step, started, prior_limitations):
                if step.key == "front":
                    self.earlier = list(self._stage_sources)
                return super().accept_attempt(step, started, prior_limitations)

            def retain_unverified_check(self, step, error):
                if problem == "stale" and step.key == "filesystem":
                    self._stage_sources[1] = next(r for r in self.earlier if r.argv == self._stage_sources[1].argv)
                if problem == "reordered" and step.key == "filesystem":
                    error.exhausted_checks = error.exhausted_checks[::-1]
                return super().retain_unverified_check(step, error)

            def flush(self, *args, **kwargs):
                result = super().flush(*args, **kwargs)
                if self.active_step.key == "teardown" and problem in ("late-healthy", "late-exhausted"):
                    self.runner.device.children[0].start += 4096
                return result

        with patch("subprocess.Popen", side_effect=AssertionError("unexpected native command")):
            flow = Order(*environment("hpe-hdd", FailedCheck, **settings))
            out = flow.execute()
        commands = flow.runner.history
        wipes = [cmd[-1] for cmd in commands if cmd[:2] == ["wipefs", "--all"]]
        self.assertEqual(sum(a[0] == "mkfs.ext4" for a in commands), 1)
        return out, flow, wipes

    def test_verification_exhaustion_rejoins_only_cleanup_and_final_health(self):
        for surface in ("skip", "auto"):
            with self.subTest(surface=surface):
                out, flow, wipes = self.run_order(surface_action=surface)
                self.assertEqual(flow.runner.checks, 3)
                self.assertEqual(len(set(wipes)), 2)
                self.assertEqual(len(wipes), 2)
                self.assertIsNone(flow.partition)
                self.assertTrue({"teardown", "post"} <= set(out.completed))
                self.assertTrue(flow.evidence.current_post())
                self.assertIn("filesystem", out.required_missing)
                self.assertNotIn("filesystem", out.completed)
                self.assertFalse(out.internal_errors or out.media_failed or out.partial_io_unknown)
                self.assertIn(out.disposition, ("hold", "blocked-requirements"))
                self.assertEqual(len([r for r in out.findings if r["category"] == "timeout"
                                      and r["state"] == "unresolved"]), 3)
                self.assertFalse(any(a[0] in ("dd", "fio", "mkfs.ext4") for a in
                                 flow.runner.history[next(i for i, a in enumerate(flow.runner.history)
                                                          if a[0] == "e2fsck") + 1:]))
                self.assertEqual([r["key"] for r in out.stage_results].count("post"), 1)

    def test_uncertain_or_unapproved_work_cannot_open_cleanup(self):
        for problem, options in (("mixed", {}), ("unsettled", {}), ("target", {}), ("consumer", {}),
                                 ("scratch", {}), ("partial", {}), ("writer", {}),
                                 ("late-healthy", {}), ("late-exhausted", {}), ("paused", {}),
                                 ("missing-frames", {}), ("stall-reason", {}), ("stale", {}), ("reordered", {}),
                                 ("", {"recovery": "stop"}), ("", {"retries": 0})):
            with self.subTest(problem=problem, options=options):
                out, flow, wipes = self.run_order(problem, **options)
                self.assertFalse(out.disposition.startswith("pass"))
                self.assertEqual(wipes, [])
                self.assertNotIn("teardown", out.completed)
                self.assertFalse(out.internal_errors, out.internal_errors)

    def test_unsuccessful_teardown_is_never_credited_or_repeated(self):
        out, flow, wipes = self.run_order("signature")
        self.assertEqual(len(wipes), 2)
        self.assertNotIn("teardown", out.completed)
        self.assertFalse(out.disposition.startswith("pass") or out.media_failed)
        self.assertTrue(flow._topology_pending)

    def test_cancelled_first_read_never_established_readback(self):
        flow = execution_flow.Execution(*environment("cancel"))
        out = flow.execute()
        self.assertEqual(out.disposition, "interrupted")
        # Sample bytes cannot supply the missing full logical read.
        self.assertNotIn('read', out.completed)
        self.assertFalse(flow.evidence.stage_current_ranges('read', 'read'))
        description = reporting.readback_description(out, flow.device, flow.required_steps)
        self.assertTrue(description.startswith("not established"), description)
        self.assertNotIn("not selected", description)

    def test_clean_order_still_completes_every_selected_operation(self):
        out, flow, wipes = self.run_order("healthy")
        self.assertEqual(len(wipes), 2)
        self.assertEqual(out.disposition, "pass")
        self.assertTrue({"filesystem", "teardown", "read", "post"} <= set(out.completed))
        self.assertEqual(len(out.stage_results), len(flow.plan))
        self.assertIn("full logical read complete", reporting.readback_description(out, flow.device, flow.required_steps))


class AttemptOwnership(unittest.TestCase):
    def test_unsettled_actor_always_blocks_post_stop_dispatch(self):
        for actor in ("internal_actor", "active", "firmware_actor"):
            with self.subTest(actor=actor):
                flow = execution_flow.Execution(*environment("sata-hdd"))
                flow._observation_admitted = True
                setattr(flow.runner, actor, object())
                with patch.object(flow, "run_operation") as launch:
                    flow.observe_after_stop(None, None)
                launch.assert_not_called()
                self.assertFalse(flow._stage_attempts)

    def test_restricted_scope_cannot_be_bypassed_by_bad_proposal(self):
        flow = execution_flow.Execution(*environment("hpe-hdd"))
        reviewed = {s.key: s for s in flow.plan}
        done = set(reviewed) - {"read", "post"}
        decision = pending_work.select(flow.plan, done, done, cleanup_only=True)
        self.assertEqual((decision.key, decision.action), ("read", "blocked"))
        with self.assertRaises(runtime_errors.SupervisionError):
            completion_checks.verify_selection(pending_work.Decision("attempt", "read"), reviewed["read"],
                reviewed, done, done, None, False, cleanup_only=True)
        self.assertEqual(pending_work.select(flow.plan, done | {"read"}, done, cleanup_only=True).key, "post")
        self.assertEqual(pending_work.select(flow.plan, done, done, active=True, cleanup_only=True).action, "settle")

    def test_qualified_path_records_one_attempt_and_terminal_per_effect(self):
        flow = execution_flow.Execution(*environment("sata-ssd", surface_action="skip"))
        with patch.object(flow, "run_operation", wraps=flow.run_operation) as dispatch:
            out = flow.execute()
        calls = [item.args[0].key for item in dispatch.call_args_list]
        self.assertEqual(out.disposition, "pass-fast")
        self.assertEqual(calls, [r["key"] for r in out.stage_results if r["attempted"]])
        self.assertEqual(len(calls), len(set(calls)))
        self.assertEqual(calls[-1], "post")
