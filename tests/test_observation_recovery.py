"""Deadline after a scratch effect. Count native launches independently of the verdict."""
import unittest

from disktest import simulation
from support.workflow import complete


class ObservationRecovery(unittest.TestCase):
    def exercise(self, name, *, faults=1, mode="", **settings):
        class Deadline(simulation.SimRunner):
            seen = 0

            def command_finished(self, result, provenance):
                if result.argv[0] == name and ("--all" not in result.argv or mode == "writer"):
                    self.seen += 1
                    if self.seen <= faults:
                        result.timed_out = result.interrupted = True
                        result.stop_kind, result.returncode = "timeout", -15
                        result.stdout = ""
                        result.stderr = "e2fsck 1.47.2 (1-Jan-2025)\n" if name == "e2fsck" else ""
                        if mode == "mixed":
                            result.stderr += "Input/output error"
                        if mode == "partial":
                            result.stdout = "Partial output"
                        if mode == "consumer":
                            self.device.mounts = ["/synthetic"]
                        if mode == "truncated":
                            result.truncated = True
                        if mode == "unsettled":
                            result.cleanup_causes = ("still active",)
                        if mode == "replacement":
                            self.device.serial = "OTHER-INSTANCE"
                    elif mode == "bad-response":
                        if name == "wipefs":
                            result.stdout = '{"signatures":[{"type":"gpt"}]}'
                        else:
                            result.returncode = 4
                return super().command_finished(result, provenance)
        return complete("hpe-hdd", Deadline, **settings)

    def test_deadline_repeats_only_the_check_and_rejoins_the_procedure(self):
        for name in ("e2fsck", "wipefs"):
            with self.subTest(name=name):
                out, flow, runner, _ = self.exercise(name)
                commands = runner.history
                checks = [a for a in commands if a[0] == name and "--all" not in a]
                self.assertEqual(len(checks), 2)
                self.assertEqual(checks[0], checks[1])
                self.assertEqual(checks[0][1:-1], ["-f", "-n"] if name == "e2fsck" else ["--json"])
                self.assertEqual(sum(a[0] == "mkfs.ext4" for a in commands), 1)
                self.assertEqual(sum(a[0] == "parted" for a in commands), 2)
                wipes = [a[-1] for a in commands if a[:2] == ["wipefs", "--all"]]
                self.assertEqual(len(wipes), 2)
                self.assertEqual(len(set(wipes)), 2)
                self.assertEqual(out.disposition, "pass", (out.internal_errors, out.failures))
                self.assertEqual(out.assessment.pass_category, "recovered")
                self.assertTrue({"filesystem", "teardown", "read", "post"} <= set(out.completed))
                self.assertTrue(flow.evidence.current_post())
                self.assertEqual([r["state"] for r in out.findings if r["category"] == "timeout"], ["resolved"])

    def test_two_deadlines_share_one_budget_and_both_remain_in_history(self):
        out, _, runner, _ = self.exercise("e2fsck", faults=2, retries=2)
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(runner.seen, 3)
        self.assertEqual(sum(a[0] == "mkfs.ext4" for a in runner.history), 1)
        self.assertEqual([r["state"] for r in out.findings if r["category"] == "timeout"],
                         ["resolved", "resolved"])

    def test_stop_blockers_and_non_observations_cannot_repeat(self):
        for name in ("e2fsck", "wipefs"):
            for case in (dict(retries=0), dict(recovery="stop"), dict(mode="truncated"),
                         dict(mode="unsettled"), dict(mode="mixed"), dict(mode="replacement"),
                         dict(mode="consumer"), dict(mode="partial")):
                with self.subTest(name=name, case=case):
                    out, _, runner, _ = self.exercise(name, **case)
                    self.assertEqual(runner.seen, 1)
                    if case.get("mode") == "mixed":
                        self.assertEqual(out.disposition, "error-connection")
                        self.assertFalse(out.media_failed)
                        self.assertIn("deadline", " ".join(out.failures).lower())
                        self.assertIn("I/O", " ".join(out.failures))
                    self.assertNotIn(out.disposition, ("pass", "pass-fast"))
                    self.assertNotIn("read", out.completed)
        for name in ("mkfs.ext4", "wipefs"):
            with self.subTest(writer=name):
                out, _, runner, _ = self.exercise(name, mode="writer")
                self.assertEqual(runner.seen, 1)
                self.assertNotIn(out.disposition, ("pass", "pass-fast"))

    def test_repeated_failure_or_adverse_answer_cannot_clear_the_original_gap(self):
        for name in ("wipefs", "e2fsck"):
            for case in (dict(faults=8, retries=1), dict(mode="bad-response")):
                with self.subTest(name=name, case=case):
                    out, _, runner, _ = self.exercise(name, **case)
                    self.assertEqual(runner.seen, 2)
                    self.assertNotIn(out.disposition, ("pass", "pass-fast"))
                    self.assertNotIn("read", out.completed)
                    self.assertIn("unresolved", [r["state"] for r in out.findings if r["category"] == "timeout"])
