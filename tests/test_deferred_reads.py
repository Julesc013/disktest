"""C01, C04, C16 and C17. A deferred read still owes independent proof."""
import unittest
from unittest.mock import patch

from support.read_faults import LOCATION, ReadFaultRunner
from support.workflow import session

MIB = 1024 * 1024


class DeferredReadTests(unittest.TestCase):
    def run_trace(self, scenario, signal, schedule, **options):
        class Trace(ReadFaultRunner):
            short = signal == "short"
            hits = 0

            def fault_at_location(self):
                self.hits += 1
                return schedule == "*" or schedule[self.hits-1:self.hits] == "F"

        with patch("subprocess.Popen", side_effect=AssertionError("No native command")):
            outcome, runner, _, engine = session(scenario, runner_class=Trace, **options)
        self.assertFalse(outcome.internal_errors)
        self.assertIn("post", outcome.completed)
        self.assertTrue(engine.evidence.current_post())
        self.assertFalse(outcome.media_failed)
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
        self.assertTrue(all(item.writes == 0 for item in engine.fault_budget.regions))
        return outcome, runner, engine

    def test_three_failures_defer_then_prove_every_byte_and_challenge(self):
        for scenario in ("hpe-hdd", "sata-ssd", "nvme-ssd"):
            for signal in ("EIO", "short"):
                with self.subTest(scenario=scenario, signal=signal):
                    outcome, runner, engine = self.run_trace(scenario, signal, "FFF")
                    self.assertEqual(outcome.disposition, "pass")
                    self.assertEqual(runner.failures, 3)
                    self.assertEqual(engine.evidence.stage_current_ranges("read", "read"),
                                     ((0, engine.device.size),))
                    attempts = runner.read_attempts
                    exact = (LOCATION, 4 * MIB)
                    self.assertEqual(attempts[1:3], [exact, exact])
                    self.assertEqual(attempts[3], (0, LOCATION))
                    self.assertEqual(attempts[4:6], [(LOCATION, 2 * MIB), (LOCATION + 2 * MIB, 2 * MIB)])
                    self.assertEqual(attempts[6:9], [exact] * 3)
                    self.assertGreaterEqual(attempts[9][0], LOCATION + 4 * MIB)
                    self.assertEqual(attempts[10], exact)
                    proof, = [e["evidence"] for finding in outcome.findings for e in finding["events"]
                              if e.get("evidence", {}).get("remedy") == "incident-read-recovery"]
                    self.assertEqual(len(set(proof["subdivision_ids"])), 2)
                    self.assertFalse(set(proof["subdivision_ids"]).intersection(
                        proof["stable_ids"] + proof["accepted_ids"]))
                    self.assertEqual(len(proof["prior_failure_ids"]), 2)
                    self.assertIn("read", outcome.completed)

    def test_persistent_and_late_faults_leave_hole_and_independent_siblings(self):
        for schedule in ("*", "FFFSF", "FFFSSSSF"):
            with self.subTest(schedule=schedule):
                out, runner, engine = self.run_trace("hpe-hdd", "EIO", schedule)
                self.assertNotEqual(out.disposition, "pass")
                self.assertGreater(runner.failures, 3)
                self.assertIn("read", out.required_missing)
                self.assertEqual(engine.evidence.stage_current_ranges("read", "read"),
                                 ((0, LOCATION), (LOCATION + 4 * MIB, engine.device.size)))
                self.assertLessEqual(len(runner.read_attempts), 65)

    def test_recurrence_gets_a_different_question_after_independent_work(self):
        for scenario in ("hpe-hdd", "sata-ssd", "nvme-4kn"):
            for signal, schedule in (("EIO", "FSF"), ("short", "FSSF"), ("EIO", "FSSSF"),
                                     ("short", "FFSF"), ("EIO", "FSFF")):
                with self.subTest(scenario=scenario, signal=signal, schedule=schedule):
                    out, runner, engine = self.run_trace(scenario, signal, schedule)
                    self.assertNotEqual(out.disposition, "pass")
                    self.assertIn("read", out.required_missing)
                    incident, = engine.fault_budget.regions
                    self.assertEqual(incident.trend, "relapse")
                    self.assertEqual(len(incident.sources), len(set(incident.sources)))
                    self.assertEqual(incident.rounds, len(incident.sources))
                    attempts = runner.read_attempts[:incident.rounds + 1]
                    split = [(LOCATION, 2 * MIB), (LOCATION + 2 * MIB, 2 * MIB)]
                    if schedule == "FSFF":
                        split[1:1] = [(LOCATION, MIB), (LOCATION + MIB, MIB)]
                    self.assertEqual(attempts[-len(split):], split)
                    self.assertIn((0, LOCATION), attempts[:-2])
                    self.assertEqual(engine.evidence.stage_current_ranges("read", "read"),
                                     ((0, LOCATION), (LOCATION + 4 * MIB, engine.device.size)))
                    self.assertEqual(runner.failures, schedule.count("F"))

    def test_selected_limit_cannot_be_extended_to_afford_a_different_probe(self):
        for limit in (4, 5, 6):
            with self.subTest(limit=limit):
                out, runner, engine = self.run_trace("hpe-hdd", "EIO", "FSF", fault_rounds=limit)
                # Only six pays for both smaller probes. Their settled
                # disagreement warrants review without closing the finding.
                self.assertEqual(out.disposition, "hold" if limit == 6 else "error-incomplete")
                self.assertEqual(out.assessment.read_dispute, "relapse" if limit == 6 else "")
                self.assertEqual(len(runner.read_attempts), 7 if limit == 6 else 5)
                self.assertIn((0, LOCATION), runner.read_attempts)
                self.assertLessEqual(engine.fault_budget.regions[0].rounds, limit)

    def test_explicit_limits_and_preservation_cannot_be_lost_on_return(self):
        for options in (dict(recovery="stop"), dict(recovery="ask"), dict(fault_rounds=4),
                        dict(fault_rounds=9), dict(fault_total_seconds=0), dict(preserve_data=True)):
            with self.subTest(options=options):
                out, runner, engine = self.run_trace("hpe-hdd", "EIO", "FFF", **options)
                self.assertNotEqual(out.disposition, "pass")
                if "preserve_data" in options:
                    self.assertFalse(out.mutation_attempted)
                else:
                    self.assertIn("read", out.required_missing)
                    self.assertLessEqual(len(runner.read_attempts), 1 + options.get("fault_rounds", 0))

    def test_verifier_reconstructs_entire_route_even_when_closure_omits_probes(self):
        from disktest import evidence_ledger, runtime_errors

        validate = evidence_ledger.EvidenceLedger.validate_incident_read_recovery
        checked = []

        def observe(ledger, finding, state, evidence):
            halves = evidence["subdivision_ids"]
            failures = evidence["prior_failure_ids"]
            # Reject a reversed prefix against dispatch order before using
            # either disputed failure to reconstruct a parent observation.
            with patch.object(ledger, "source", wraps=ledger.source) as sources:
                with self.assertRaises(runtime_errors.CheckError):
                    validate(ledger, finding, state, dict(evidence, prior_failure_ids=failures[::-1]))
                for call in sources.call_args_list:
                    argument = call.args[0]
                    identifier = getattr(getattr(argument, "provenance", None), "command_id", argument)
                    self.assertNotIn(identifier, failures)
            for damaged in (
                dict(evidence, subdivision_ids=[]),
                dict(evidence, subdivision_ids=halves[::-1]),
                dict(evidence, subdivision_ids=halves[:1] * 2),
                dict(evidence, subdivision_ids=evidence["stable_ids"][:2]),
                dict(evidence, prior_failure_ids=failures[::-1]),
                dict(evidence, prior_failure_ids=[], subdivision_ids=[]),
                dict(evidence, prior_failure_ids=failures[:1]),
            ):
                try:
                    validate(ledger, finding, state, damaged)
                except runtime_errors.CheckError:
                    checked.append("rejected")
                else:
                    checked.append("accepted")
            return validate(ledger, finding, state, evidence)

        with patch.object(evidence_ledger.EvidenceLedger, "validate_incident_read_recovery", observe):
            out, _, _ = self.run_trace("hpe-hdd", "EIO", "FFF")
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(checked, ["rejected"] * 7)

    def test_complete_partition_even_at_odd_and_boundary_extents(self):
        from disktest import pending_work
        for logical in (512, 4096):
            for blocks in range(2, 16):
                for first in range(blocks):
                    for last in range(first + 1, blocks + 1):
                        offset = 7 * logical
                        size = (last - first) * logical
                        start = offset + first * logical
                        plan = pending_work.deferred_read(offset, blocks * logical, start, size, logical)
                        if min(last - first, blocks - last + first) < 2:
                            self.assertIsNone(plan)
                            continue
                        self.assertIsNotNone(plan)
                        pieces = (plan.advance, *plan.subdivisions, plan.control)
                        observed = []
                        for lo, count in pieces:
                            self.assertEqual((lo % logical, count % logical), (0, 0))
                            self.assertGreater(count, 0)
                            observed.extend(range(lo, lo + count, logical))
                        self.assertEqual(sorted(observed), list(range(offset, offset + blocks * logical, logical)))
                        self.assertEqual(sum(n for _, n in plan.subdivisions), size)
                        self.assertEqual(plan.subdivisions[0][0], start)
        for args in ((0, 512, -512, 512, 512), (0, 1024, 512, 1024, 512), (1, 2048, 512, 512, 512),
                     (0, 1024, 0, 0, 512), (0, 1024, False, 512, 512)):
            with self.assertRaises(ValueError):
                pending_work.deferred_read(*args)


class AdvisoryDuringRecoveryTests(unittest.TestCase):
    def test_isolated_firmware_alarm_preserves_recovered_read_and_post(self):
        for schedule in ("F", "FFF"):
            with self.subTest(schedule=schedule):
                class Returning(ReadFaultRunner):
                    def fault_at_location(self):
                        return self.failures < len(schedule)

                control, cold, _, _ = session("nvme-ssd", runner_class=Returning)
                hot, runner, _, flow = session("nvme-temperature", runner_class=Returning)
                self.assertEqual(control.disposition, "pass")
                self.assertEqual(hot.disposition, "pass", hot.failures)
                self.assertEqual(runner.read_attempts, cold.read_attempts)
                self.assertEqual(hot.completed, control.completed)
                self.assertTrue(flow.evidence.current_post())
                self.assertEqual(hot.final_health["critical_warning"], 2)
                self.assertEqual(hot.final_health["media_errors"], 0)
                self.assertFalse(hot.thermal_fault)
                self.assertTrue(hot.warnings)

    def test_independent_warning_or_guard_never_inherits_advisory_disposition(self):
        for changed in (dict(critical_warning=6), dict(media_errors=1), {}):
            with self.subTest(changed=changed):
                class Adverse(ReadFaultRunner):
                    def telemetry(self, advance=True):
                        report = super().telemetry(advance)
                        if getattr(self, "failures", 0):
                            report["nvme_smart_health_information_log"].update(changed)
                        return report

                out, runner, _, _ = session("nvme-temperature", runner_class=Adverse,
                                            max_temperature=0 if changed else 70, cooldown_seconds=0)
                self.assertFalse(out.internal_errors)
                self.assertNotEqual(out.disposition, "pass")
                if not changed:
                    self.assertFalse(runner.read_attempts)
