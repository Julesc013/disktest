"""A12-20/22. Independently bound negative decisions after a recurring read."""
import unittest
from unittest.mock import patch

from disktest import result_model
from support.read_faults import LOCATION, ReadFaultRunner
from support.workflow import session


class ReadDisputeTests(unittest.TestCase):
    def run_case(self, pattern, profile="hpe-hdd", short=False, **options):
        attempts = iter(pattern)

        class Trace(ReadFaultRunner):
            def fault_at_location(self):
                return pattern == "*" or next(attempts, "S") == "F"

        Trace.short = short
        with patch("subprocess.Popen", side_effect=AssertionError("No real targets")):
            out, runner, text, execution = session(profile, runner_class=Trace, **options)
        self.assertFalse(out.internal_errors)
        self.assertTrue(execution.evidence.current_post())
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
        self.assertFalse(any(item.writes for item in execution.fault_budget.regions))
        return out, runner, text, execution

    def test_fresh_health_and_split_probes_do_not_clear_recurring_read(self):
        for profile in ("hpe-hdd", "sata-ssd", "nvme-4kn"):
            for pattern in ("FSF", "FSSSF", "*", "FFFSF", "FFFSSSSF"):
                with self.subTest(profile=profile, pattern=pattern):
                    out, runner, text, flow = self.run_case(pattern, profile, pattern in ("FSSSF", "FFFSF"))
                    self.assertEqual(out.required_missing, ["read"])
                    self.assertFalse(out.media_failed or out.partial_io_unknown)
                    self.assertEqual(flow.evidence.stage_current_ranges("read", "read"),
                                     ((0, LOCATION), (LOCATION + 4194304, flow.device.size)))
                    self.assertEqual(len(flow.open_findings()), 1)
                    self.assertIn("long", out.completed)
                    self.assertEqual(out.disposition, "hold")
                    self.assertEqual(result_model.outcome_exit(out), 6)
                    self.assertIn("isolate", text.lower())
                    self.assertIn("4,194,304", text)
                    if pattern == "*":
                        self.assertEqual(runner.read_attempts.count((LOCATION, flow.device.logical)), 1)
                        self.assertIn("logical block", text.lower())

    def test_clean_and_recovered_controls_still_prove_every_byte(self):
        for pattern in ("", "F", "FFF", "FFFF"):
            out, _, _, flow = self.run_case(pattern)
            self.assertEqual(out.disposition, "pass")
            self.assertEqual(flow.evidence.stage_current_ranges("read", "read"), ((0, flow.device.size),))

    def test_independent_fault_or_incomplete_proof_cannot_borrow_dispute(self):
        for damage in ("later", "unrelated", "observation", "receipt", "interval"):
            with self.subTest(damage=damage):
                out, runner, _, flow = self.run_case("FSF")
                self.assertEqual(out.disposition, "hold")
                if damage == "later":
                    out.final_health = {}
                elif damage == "unrelated":
                    out.limitations.append("Unexplained loss of evidence")
                elif damage == "observation":
                    flow.evidence.finding("media", "Separate cause", step="read")
                elif damage == "receipt":
                    flow.recovery.dispatch_receipts.popitem()
                else:
                    flow.evidence._current_stage_ranges[("read", "read")] = [(0, LOCATION)]
                self.assertEqual(flow.evidence.assess(flow.required_steps, flow.policy.profile).disposition,
                                 "error-incomplete")

    def test_short_limit_cannot_fund_a_new_observation(self):
        out, runner, _, _ = self.run_case("FSF", fault_rounds=4)
        self.assertNotIn(out.disposition, ("hold", "pass", "fail-drive"))
        self.assertEqual(len(runner.read_attempts), 5)

    def test_route_requires_complete_ordered_questions_and_a_real_relapse(self):
        from disktest.completion_checks import read_dispute_reason

        clean, failed = (512, 1024, True), (512, 1024, False)
        advance, control = (0, 512, True), (1536, 512, True)
        left, right = (512, 512, True), (1024, 512, True)
        fault = (512, 512, False)
        complete = [clean, failed, advance, control, left, right]
        check = lambda trace: read_dispute_reason(512, 1024, 512, trace)
        self.assertEqual(check(complete), "relapse")
        self.assertEqual(check([failed, failed, advance, fault, right, control]), "logical-block")
        self.assertEqual(check([failed, failed, advance, left, right, failed, control]), "failed-validation")
        for trace in (complete[:-1], complete[:-2] + [right, left], complete + [clean],
                      [failed, failed, advance, left, right, control], [clean, clean, advance, left, right],
                      [clean, failed, left, right], [clean, failed, advance, fault, (1024, 512, False)]):
            with self.subTest(trace=trace):
                self.assertEqual(check(trace), "")

    def test_failed_child_after_relapse_must_answer_both_grandchildren(self):
        for pattern in ("FSFF", "FFSSSFF", "FSFFFFF"):
            with self.subTest(pattern=pattern):
                out, runner, _, flow = self.run_case(pattern, "nvme-4kn", short=True)
                span = runner.read_attempts
                first = span.index((LOCATION, 2097152))
                self.assertEqual(span[first+1], (LOCATION, 1048576))
                self.assertEqual(span.count((LOCATION + 1048576, 1048576)), 1)
                self.assertEqual(span.count((LOCATION + 2097152, 2097152)), 1)
                self.assertEqual(span[-1], (2147483648, 4096))
                self.assertEqual(flow.fault_budget.regions[0].trend, "relapse")
                self.assertEqual(out.disposition, "hold")
                self.assertEqual(out.required_missing, ["read"])
                self.assertEqual(flow.fault_budget.regions[0].live_reads, [])

    def test_explicit_ceiling_never_refills_after_a_failed_half(self):
        out, runner, _, flow = self.run_case("FSFF", fault_rounds=6)
        self.assertEqual(len(runner.read_attempts), 7)
        self.assertEqual(flow.fault_budget.regions[0].refinements, [])
        self.assertFalse(out.assessment.read_dispute)
        self.assertIn("read", out.required_missing)
