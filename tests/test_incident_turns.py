"""T10-55. Selected ceilings remain binding even if they equal a default."""
import unittest

from disktest_core import incidents, models, plan_model, runtime_errors, settings
from support.workflow import environment


class IncidentTurnTests(unittest.TestCase):
    def test_wait_for_a_controller_does_not_renew_write_authority_or_expire_auto_reads(self):
        now = [0.]
        budget = incidents.Budget(models.Config(), clock=lambda: now[0])
        item = budget.incident("epoch", 0, 4096, 8192)
        with budget.investigation(item):
            budget.charge(item)
            budget.request(item, 120)
            now[0] += 901
        now[0] += 12 * 3600
        self.assertTrue(budget.available(item))
        self.assertFalse(budget.available(item, write=True))
        with budget.investigation(item):
            self.assertEqual(budget.request(item, 120), 120)
        self.assertEqual(item.rounds, 1)
        self.assertEqual(budget.total, 901)

    def test_more_than_32_regions_do_not_cancel_the_first_one(self):
        budget = incidents.Budget(models.Config())
        regions = [budget.incident("epoch", 4096 * i, 4096, 4096 * 40) for i in range(33)]
        self.assertTrue(budget.available(regions[0]))
        self.assertTrue(budget.available(regions[32]))
        self.assertFalse(budget.available(regions[32], write=True))

    def test_explicit_default_limits_are_part_of_the_review(self):
        for name in ("fault_incident_seconds", "fault_total_seconds", "fault_regions"):
            with self.subTest(name=name):
                device, config, *_ = environment("sata-ssd")
                settings.record_origin(config, name, "invocation")
                with self.assertRaises(runtime_errors.AuthorityConflict):
                    plan_model.validate_approved_plan(device, config)

    def test_explicit_time_and_region_limits_cannot_consume_an_unrelated_region(self):
        config = models.Config()
        for name in ("fault_incident_seconds", "fault_regions", "fault_total_seconds"):
            settings.record_origin(config, name, "preferences")
        now = [0.]
        b = incidents.Budget(config, clock=lambda: now[0])
        regions = [b.incident("epoch", 512 * i, 512, 512 * 40) for i in range(33)]
        self.assertFalse(b.available(regions[32]))
        self.assertTrue(b.available(regions[0]))
        now[0] += 901
        self.assertFalse(b.available(regions[0]))
        with self.assertRaises(runtime_errors.CheckError):
            b.request(regions[0], 10)

    def test_real_synthetic_read_reaches_late_region_but_cannot_expand_a_selected_limit(self):
        from disktest_core import execution_flow
        from test_rc10_recovery import ReadFaultRunner
        for explicit in (False, True):
            with self.subTest(explicit=explicit):
                device, config, runner, probe, ui = environment("hpe-hdd", ReadFaultRunner)
                if explicit:
                    settings.record_origin(config, "fault_regions", "invocation")
                    plan_model.approve_plan(device, config)
                flow = execution_flow.Execution(device, config, runner, probe, ui)
                now = [1.]

                class Delayed(incidents.Budget):
                    def incident(self, *args):
                        region = super().incident(*args)
                        if len(self.regions) == 33:
                            now[0] += 901
                        return region

                flow.fault_budget = Delayed(config, clock=lambda: now[0])
                for index in range(32):
                    flow.fault_budget.incident(flow.evidence.target.epoch, index * 4096, 4096, device.size)
                outcome = flow.execute()
                self.assertFalse(outcome.internal_errors)
                self.assertEqual(len(flow.fault_budget.regions), 33)
                self.assertEqual("read" in outcome.completed, not explicit)
                self.assertIn("post", outcome.completed)
                self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
