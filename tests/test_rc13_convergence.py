"""RC13 cleanup predicates are tested against producer receipts, not canned success."""
import copy
import gc
import unittest
from unittest.mock import patch

from disktest import command_builders, completion_checks, execution_flow, history_effects, plan_model, runtime_errors, simulation
from support.workflow import environment


class Capture(execution_flow.Execution):
    def accept_attempt(self, step, *args):
        if step.key == "teardown":
            gc.collect()
        return super().accept_attempt(step, *args)

    def operation_proof(self, key, predicate, details=None, sources=()):
        if key == "prepare":
            self.child = copy.deepcopy(details["child"])
        if key == "teardown":
            self.cleanup_receipts = list(self._stage_sources) + list(sources)
            self.cleanup_details = copy.deepcopy(details)
        return super().operation_proof(key, predicate, details, sources)


class CleanupProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected native command")):
            cls.flow = Capture(*environment("hpe-hdd"))
            cls.out = cls.flow.execute()
        assert cls.out.disposition == "pass", cls.out
        cls.receipts = cls.flow.cleanup_receipts
        cls.details = cls.flow.cleanup_details
        cls.target = cls.flow.evidence.target

    def live(self, rows):
        completion_checks.validate_stage_completion("teardown", rows, self.details, self.target)

    def historical(self, rows):
        reader = history_effects.EffectReview(dict(epoch=1, path=self.target.path,
            protocol=self.target.protocol, sg=self.target.sg, logical=self.target.logical,
            size=self.target.size), "named")
        reader.child = self.flow.child
        for i, row in enumerate(self.receipts):
            reader.intent(str(i), "teardown", row.argv, 1)
            reader.advance(str(i), "settled", {"actor_state": "terminated"})
        ids = [str(next(i for i, source in enumerate(self.receipts) if source is row)) for row in rows]
        reader._stage_sources("teardown", ids, set(ids), self.details)

    def test_complete_ordered_receipts(self):
        self.live(self.receipts)
        self.historical(self.receipts)

    def test_missing_or_reordered_receipts_are_not_cleanup(self):
        for altered in ([r for r in self.receipts if r.argv[:2] != ["wipefs", "--all"]],
                        self.receipts[::-1],
                        *[self.receipts[:i] + self.receipts[i+1:]
                          for i, r in enumerate(self.receipts)
                          if r.argv[0] in ("blockdev", "sg_sync", "lsblk") or r.argv[0] == "wipefs"]):
            for reviewer in (self.live, self.historical):
                with self.subTest(reviewer=reviewer.__name__, commands=[r.argv for r in altered]):
                    with self.assertRaises(runtime_errors.CheckError):
                        reviewer(altered)


class CleanupConvergence(unittest.TestCase):
    def test_required_notification_deadline_uses_only_later_matching_observations(self):
        for fault in (None, "mixed-io", "linger", "stop"):
            with self.subTest(fault=fault):
                class RefreshTimeout(simulation.SimRunner):
                    refreshes = 0

                    def command_finished(self, result, provenance):
                        if result.argv[0] == "partprobe":
                            self.refreshes += 1
                            if self.refreshes == 2:
                                result.returncode, result.stop_kind = -15, "timeout"
                                result.timed_out = result.interrupted = True
                                result.stdout = ""
                                result.stderr = "Input/output error" if fault == "mixed-io" else ""
                        return super().command_finished(result, provenance)

                with patch("subprocess.Popen", side_effect=AssertionError("unexpected native command")):
                    flow = Capture(*environment("hpe-hdd", RefreshTimeout,
                                                recovery="stop" if fault == "stop" else "auto"))
                    observe = flow.pending_parent_state

                    def view():
                        current = observe()
                        if flow.runner.refreshes == 1 or fault == "linger":
                            current.children = [flow.partition]
                        return current

                    flow.pending_parent_state = view
                    out = flow.execute()
                self.assertEqual(flow.runner.refreshes, 2)
                self.assertEqual(sum(a[:2] == ["wipefs", "--all"] for a in flow.runner.history), 2)
                deadline, = [finding for finding in out.findings if finding["category"] == "timeout"]
                self.assertEqual(deadline["step"], "teardown")
                if fault:
                    self.assertNotIn("teardown", out.completed)
                    self.assertNotIn("read", out.completed)
                    self.assertNotEqual(deadline["state"], "resolved")
                    self.assertTrue(flow._topology_pending)
                    continue
                self.assertEqual(out.disposition, "pass", out.failures)
                self.assertTrue({"teardown", "tail", "read", "post"} <= set(out.completed))
                self.assertEqual(deadline["state"], "resolved")
                self.assertEqual(flow.runner.history.count(command_builders.cleanup_view_command(flow.device.path)), 2)
                self.assertTrue(flow.evidence.current_post())

    def test_tool_contract_matches_target_scoped_cleanup(self):
        device, config, *_ = environment("hpe-hdd")
        self.assertEqual(plan_model.operation_tools(device, config, "teardown"),
                         {"wipefs", "partprobe", "lsblk", "blockdev", "sg_sync"})
        self.assertEqual(plan_model.operation_tools(device, config, "prepare"),
                         {"parted", "wipefs", "partprobe", "lsblk", "blockdev", "sg_sync"})

    def test_already_converged_parent_does_not_depend_on_second_notification(self):
        class RefreshTimeout(simulation.SimRunner):
            refreshes = 0

            def command_finished(self, result, provenance):
                if result.argv[0] == "partprobe":
                    self.refreshes += 1
                    if self.refreshes == 2:
                        result.returncode, result.stop_kind = -15, "timeout"
                        result.timed_out = result.interrupted = True
                        result.stdout = result.stderr = ""
                return super().command_finished(result, provenance)

        with patch("subprocess.Popen", side_effect=AssertionError("unexpected native command")):
            flow = Capture(*environment("hpe-hdd", RefreshTimeout))
            out = flow.execute()
        wipes = [a[-1] for a in flow.runner.history if a[:2] == ["wipefs", "--all"]]
        self.assertEqual(len(wipes), 2)
        self.assertEqual(len(set(wipes)), 2)
        self.assertEqual(flow.runner.refreshes, 1)
        self.assertEqual(flow.runner.history.count(command_builders.cleanup_view_command(flow.device.path)), 2)
        self.assertFalse(out.internal_errors)
        self.assertEqual(out.disposition, "pass")
        self.assertTrue({"teardown", "tail", "read", "post"} <= set(out.completed))
        self.assertTrue(flow.evidence.current_post())

    def test_metadata_only_cleanup_uses_its_accepted_filesystem_binding(self):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected native command")):
            flow = Capture(*environment("sata-hdd", profile="metadata", surface_action="skip"))
            out = flow.execute()
        self.assertNotIn("front", out.completed)
        self.assertTrue({"filesystem", "teardown", "post"} <= set(out.completed), out.failures)
        self.assertFalse(flow._topology_pending)

    def test_later_parent_view_contradiction_cannot_credit_cleanup(self):
        class WrongView(simulation.SimRunner):
            views = 0

            def command_finished(self, result, provenance):
                if result.argv == command_builders.cleanup_view_command(self.device.path):
                    self.views += 1
                    if self.views == 2:
                        import json
                        obj = json.loads(result.stdout)
                        obj["blockdevices"][0]["children"] = [{"name": "/dev/other"}]
                        result.stdout = json.dumps(obj)
                return super().command_finished(result, provenance)

        with patch("subprocess.Popen", side_effect=AssertionError("unexpected native command")):
            flow = Capture(*environment("hpe-hdd", WrongView))
            out = flow.execute()
        self.assertNotIn("teardown", out.completed)
        self.assertNotIn("read", out.completed)
        self.assertFalse(out.disposition.startswith("pass"))
        self.assertTrue(flow._topology_pending)
        self.assertEqual(sum(a[:2] == ["wipefs", "--all"] for a in flow.runner.history), 2)
