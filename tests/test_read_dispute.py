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

    def test_later_cycle_withdraws_only_the_disputed_bytes(self):
        for mode in ("read", "compare"):
            for cycles in (1, 2):
                with self.subTest(mode=mode, cycles=cycles):
                    if mode == "read":
                        out, _, _, flow = self.run_case("S" * (cycles-1) + "FSF", surface_cycles=cycles)
                        lo = LOCATION
                    else:
                        from disktest import surface_recovery
                        from support.stage_faults import StageFaultRunner
                        schedule = iter("S" * (cycles-1) + "FSF")

                        class Relapse(StageFaultRunner):
                            def _run(self, argv, **kwargs):
                                native = surface_recovery.checked_extent(argv, self.device.logical)
                                self.failed = not (native and native.mode == "compare" and not native.offset
                                                   and next(schedule, "S") == "F")
                                return super()._run(argv, **kwargs)

                        out, _, _, flow = session("sas-hdd", runner_class=Relapse,
                                                 surface_action="write-compare", surface_cycles=cycles)
                        lo = 0
                        for kind in ("write", "persist"):
                            self.assertEqual(flow.evidence.stage_current_ranges("zero", kind), ((0, flow.device.size),))
                        self.assertEqual(out.full_compared_bytes, 0)
                    expected = (((0, lo),) if lo else ()) + ((lo + 4194304, flow.device.size),)
                    for kind in {mode, "read"}:
                        self.assertEqual(flow.evidence.stage_current_ranges(mode, kind), expected)
                    self.assertEqual(out.surface[mode]["completed"], cycles - 1)
                    self.assertTrue(flow.evidence.current_post())
                    self.assertEqual(out.required_missing, [mode])
                    self.assertEqual(out.disposition, "hold")
                    self.assertIn("4194304 unverified bytes", out.limitations[-1])

    def test_last_sector_cannot_buy_an_out_of_scope_control(self):
        for profile, size in (("sata-ssd", 512), ("nvme-4kn", 4096)):
            for pattern in ("F", "FSF", "*"):
                with self.subTest(profile=profile, pattern=pattern), patch(
                        "support.read_faults.LOCATION", 2147483648):
                    out, runner, _, flow = self.run_case(pattern, profile)
                    self.assertEqual(out.disposition, "hold")
                    self.assertEqual(flow.evidence.stage_current_ranges("read", "read"), ((0, 2147483648),))
                    self.assertEqual(runner.read_attempts[1:], [(2147483648, size)] * (4 if pattern == "F" else 3))
                    self.assertEqual(out.assessment.read_dispute, "no-control" if pattern == "F" else "logical-block")
