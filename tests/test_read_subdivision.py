"""U01 and C04. Every further question has a smaller, charged byte range."""
import unittest
from unittest.mock import patch

from disktest import completion_checks, evidence_ledger, execution_flow, plan_model, runtime_errors, settings
from support.read_faults import LOCATION, ReadFaultRunner
from support.workflow import environment


class ReadSubdivision(unittest.TestCase):
    def exercise(self, count, scenario="hpe-hdd", *, short=False, limit=None):
        class Returning(ReadFaultRunner):
            def fault_at_location(self):
                return self.failures < count

        Returning.short = short
        device, config, runner, probe, ui = environment(scenario, Returning)
        if limit is not None:
            config.fault_rounds = limit
            settings.record_origin(config, "fault_rounds", "invocation")
            plan_model.approve_plan(device, config)
        with patch("subprocess.Popen", side_effect=AssertionError("No real worker")):
            engine = execution_flow.Execution(device, config, runner, probe, ui)
            out = engine.execute()
        self.assertIn("post", out.completed)
        self.assertTrue(engine.evidence.current_post())
        self.assertFalse(out.internal_errors)
        self.assertFalse(out.media_failed)
        self.assertFalse(any("if=/dev/zero" in cmd for cmd in runner.history))
        self.assertFalse(any(region.writes for region in engine.fault_budget.regions))
        return out, engine

    def test_later_recovery_needs_strictly_smaller_probes_before_whole_proof(self):
        for scenario in ("hpe-hdd", "sata-ssd", "nvme-ssd", "nvme-4kn"):
            for short in (False, True):
                for count in (4, 12):
                    with self.subTest(scenario=scenario, short=short, failures=count):
                        out, flow = self.exercise(count, scenario, short=short)
                        self.assertEqual(out.disposition, "pass")
                        self.assertEqual(flow.runner.failures, count)
                        self.assertEqual(flow.evidence.stage_current_ranges("read", "read"), ((0, flow.device.size),))
                        incident, = flow.fault_budget.regions
                        self.assertEqual(incident.rounds, 10 + 2 * (count - 3))
                        self.assertEqual(incident.rounds, len(set(incident.sources)))
                        tail = [] if scenario == "hpe-hdd" else [(2147483648, flow.device.logical)]
                        self.assertEqual(flow.runner.read_attempts[incident.rounds + 1:], tail)
                        self.assertEqual(flow.runner.read_attempts[0], (0, 2147483648 if tail else flow.device.size))
                        at_fault = [n for lo, n in flow.runner.read_attempts if lo <= LOCATION < lo + n]
                        self.assertEqual(at_fault[-4:], [4194304] * 4)
                        self.assertTrue(all(a > b for a, b in zip(at_fault[2:-5], at_fault[3:-4])))
                        self.assertEqual(at_fault[-5], 4194304 >> (count - 2))

    def test_explicit_round_ceiling_including_default_is_absolute(self):
        for limit in (9, 10):
            out, flow = self.exercise(4, limit=limit)
            self.assertNotEqual(out.disposition, "pass")
            self.assertLessEqual(len(flow.runner.read_attempts), limit + 1)
            self.assertIn("read", out.required_missing)
            self.assertIn("fault_rounds", flow.fault_budget.restrictions)

    def test_permanent_fault_exhausts_geometry_without_same_block_polling(self):
        out, flow = self.exercise(100000)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        hits = [n for lo, n in flow.runner.read_attempts if lo <= LOCATION < lo + n]
        self.assertEqual(hits[-1], flow.device.logical)
        self.assertEqual(hits.count(flow.device.logical), 1)
        self.assertLessEqual(len(flow.runner.read_attempts), 65)
        self.assertEqual(flow.evidence.stage_current_ranges("read", "read"),
                         ((0, LOCATION), (LOCATION + 4194304, flow.device.size)))

    def test_odd_right_branch_is_a_partition_but_independent_second_fault_is_not(self):
        good = [(512, 1024, True), (1536, 1536, False), (1536, 512, True), (2048, 1024, True)]
        completion_checks.verify_subdivision(512, 2560, 512, good)
        distinct = [(512, 1024, False), (512, 512, True), (1024, 512, True)] + good[1:]
        for broken in (good[::-1], good[1:], good[:-1], good + good[-1:], distinct,
                       good[:2] + [(1536, 1024, True), (2560, 512, True)],
                       [(512, 1024, 1)] + good[1:]):
            with self.assertRaises(runtime_errors.CheckError):
                completion_checks.verify_subdivision(512, 2560, 512, broken)

    def test_closure_cannot_hide_or_reorder_a_failed_subdivision(self):
        validate = evidence_ledger.EvidenceLedger.validate_incident_read_recovery
        checked = []

        def observe(ledger, finding, state, proof):
            result = validate(ledger, finding, state, proof)
            failures = proof["failed_subdivision_ids"]
            self.assertEqual(len(failures), 3)
            leaves = proof["subdivision_ids"]
            for changed in (dict(failed_subdivision_ids=[]),
                            dict(failed_subdivision_ids=failures[::-1]),
                            dict(subdivision_ids=leaves[1:]),
                            dict(subdivision_ids=leaves[::-1]),
                            dict(failed_subdivision_ids=leaves[:1] + failures[1:])):
                with self.assertRaises(runtime_errors.CheckError):
                    validate(ledger, finding, state, dict(proof, **changed))
                checked.append(True)
            return result

        with patch.object(evidence_ledger.EvidenceLedger, "validate_incident_read_recovery", observe):
            out, _ = self.exercise(6)
        self.assertEqual(out.disposition, "pass")
        self.assertGreaterEqual(len(checked), 5)
