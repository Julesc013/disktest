"""T10-55. Selected ceilings remain binding even if they equal a default."""
import unittest

from disktest import incidents, models, plan_model, runtime_errors, settings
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
        self.assertTrue(budget.eligibility(item).allowed)
        self.assertFalse(budget.eligibility(item, write=True).allowed)
        with budget.investigation(item):
            self.assertEqual(budget.request(item, 120), 120)
        self.assertEqual(item.rounds, 1)
        self.assertEqual(budget.total, 901)

    def test_more_than_32_regions_do_not_cancel_the_first_one(self):
        budget = incidents.Budget(models.Config())
        regions = [budget.incident("epoch", 4096 * i, 4096, 4096 * 40) for i in range(33)]
        self.assertTrue(budget.eligibility(regions[0]).allowed)
        self.assertTrue(budget.eligibility(regions[32]).allowed)
        self.assertFalse(budget.eligibility(regions[32], write=True).allowed)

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
        self.assertFalse(b.eligibility(regions[32]).allowed)
        self.assertTrue(b.eligibility(regions[0]).allowed)
        now[0] += 901
        self.assertFalse(b.eligibility(regions[0]).allowed)
        with self.assertRaises(runtime_errors.CheckError):
            b.request(regions[0], 10)

    def test_real_synthetic_read_reaches_late_region_but_cannot_expand_a_selected_limit(self):
        from disktest import execution_flow
        from support.read_faults import ReadFaultRunner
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


class AdmissionTests(unittest.TestCase):
    def test_bridging_two_incidents_cannot_recover_a_spent_region_allowance(self):
        budget = incidents.Budget(models.Config(fault_regions=1))
        first = budget.incident("epoch", 0, 4096, 16384)
        last = budget.incident("epoch", 8192, 4096, 16384)
        self.assertIs(budget.incident("epoch", 2048, 8192, 16384), first)
        self.assertEqual((first.start, first.end), (0, 12288))
        with self.assertRaises(runtime_errors.CheckError):
            budget.charge(first, write=True)
        self.assertEqual(first.writes, 0)
        with self.assertRaises(runtime_errors.CheckError):
            budget.request(last, 30)

    def test_bridged_history_keeps_all_windows_without_pooling_or_write_authority(self):
        for changes, expected in ((("exact", "error"), "relapse"), (("exact", "exact"), "incomparable")):
            with self.subTest(changes=changes):
                b = incidents.Budget(models.Config())
                first = b.incident("epoch", 0, 4096, 24576)
                last = b.incident("epoch", 8192, 4096, 24576)
                for item, hits in ((first, ("exact", "exact")), (last, changes)):
                    recipe = incidents.Exposure(item.epoch, "path", 1, "read", "direct", "steady", 512,
                                                 ((item.start, 4096),))
                    for i, status in enumerate(hits):
                        command = "%s-%d" % (item.identifier, i)
                        item.sources.append(command)
                        item.windows.append(incidents.Window(recipe, i, (incidents.Sample(0, 0, command, status),),
                                                             separation="control-" + command if i else ""))
                    item.trend = incidents.trend(item.windows)
                merged = b.incident("epoch", 2048, 8192, 24576)
                self.assertEqual(merged.trend, expected)
                self.assertTrue(b.eligibility(merged).allowed)
                self.assertFalse(b.eligibility(merged, write=True).allowed)
                with b.investigation(merged):
                    self.assertFalse(b.can_finish_correction(merged, 2))
                self.assertEqual(len(merged.windows), 2)
                witness, = merged.linked
                self.assertEqual((witness.identifier, witness.start, witness.end), (last.identifier, 8192, 12288))
                self.assertEqual(witness.windows, tuple(last.windows))
                self.assertEqual(witness.sources, tuple(last.sources))
                last.windows.clear()
                last.sources.clear()
                self.assertEqual(len(witness.windows), 2)
                self.assertEqual(len(witness.sources), 2)
                self.assertEqual(merged.observed_trend(), expected)
                self.assertEqual(merged.observed_trend(disqualified=True), "adverse")
                with self.assertRaises(runtime_errors.CheckError):
                    b.eligibility(last)
                other_epoch = b.incident("replacement", 2048, 8192, 24576)
                self.assertFalse(other_epoch.linked)
                self.assertEqual(other_epoch.trend, "initial")

    def test_nested_bridges_do_not_drop_an_already_retired_source(self):
        b = incidents.Budget(models.Config())
        a, b1, c = [b.incident("epoch", pos, 1024, 16384) for pos in (0, 4096, 8192)]
        for item in (a, b1, c):
            item.sources.append("source-" + item.identifier)
        c.trend = "adverse"
        b.incident("epoch", 4608, 4096, 16384)
        merged = b.incident("epoch", 512, 4096, 16384)
        self.assertEqual(merged.trend, "adverse")
        self.assertEqual(merged.observed_trend(), "adverse")
        self.assertEqual({row.identifier for row in merged.linked}, {b1.identifier, c.identifier})
        self.assertEqual(merged.sources, ["source-I001", "source-I002", "source-I003"])
        self.assertFalse(b.eligibility(merged, write=True).allowed)

    def test_new_observations_cannot_silently_drop_a_linked_relapse_from_the_transition(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from disktest import execution_flow
        flow = execution_flow.Execution(*environment("hpe-hdd"))
        epoch = flow.evidence.target.epoch
        budget = flow.fault_budget
        first = budget.incident(epoch, 0, 4096, 16384)
        second = budget.incident(epoch, 8192, 4096, 16384)
        second.trend = "relapse"
        merged = budget.incident(epoch, 2048, 8192, 16384)
        recipe = incidents.Exposure(epoch, "path", 1, "read", "direct", "steady", 512, ((0, 4096),))
        clean = [(SimpleNamespace(provenance=SimpleNamespace(command_id=x)), True) for x in ("A", "B")]
        with patch.object(flow, "fault_read_attempt", side_effect=clean), patch.object(flow.ui, "event") as event:
            from disktest import read_recovery
            read_recovery.check_suspect_range(flow, merged, None, None, recipe)
            read_recovery.check_suspect_range(flow, merged, None, None, recipe, "disjoint")
            flow.incident_notice(merged, "unresolved", "Independent attribution remains open")
        self.assertEqual(incidents.trend(first.windows), "stable-candidate")
        self.assertEqual(merged.trend, "relapse")
        name, data, level = event.call_args.args
        self.assertEqual((name, level, data["id"], data["trend"]),
                         ("incident.transition", "debug", first.identifier, "relapse"))
        self.assertEqual(data["linked_incidents"], [{"id": second.identifier, "range_start": 8192,
                                                     "range_bytes": 4096, "trend": "relapse"}])

    def test_foreign_copied_and_absorbed_incidents_cannot_spend(self):
        import copy
        first = incidents.Budget(models.Config())
        other = incidents.Budget(models.Config())
        live = first.incident("same", 0, 4096, 16384)
        copied = copy.copy(live)
        foreign = other.incident("same", 0, 4096, 16384)
        absorbed = first.incident("same", 8192, 4096, 16384)
        first.incident("same", 2048, 8192, 16384)
        for item in (copied, foreign, absorbed):
            for op in ("charge", "request", "investigate"):
                with self.subTest(item=item.identifier, operation=op), self.assertRaises(runtime_errors.CheckError):
                    if op == "charge":
                        first.charge(item)
                    elif op == "request":
                        first.request(item, 30)
                    else:
                        with first.investigation(item):
                            pass

    def test_all_decisions_require_explicit_eligibility_and_machine_readable_reason(self):
        from disktest import recovery_control
        for mode in ("auto", "stop"):
            _, config, runner, _, ui = environment("sata-ssd", recovery=mode)
            controller = recovery_control.RecoveryController(config, runner, ui)
            route = controller.route("investigation", target_epoch="epoch")
            budget = incidents.Budget(config)
            incident = budget.incident("epoch", 0, 4096, 4096)
            route_choice = controller.eligibility(route)
            budget_choice = budget.eligibility(incident)
            self.assertIs(type(route_choice), type(budget_choice))
            self.assertIs(route_choice.allowed, mode == "auto")
            self.assertIs(budget_choice.allowed, True)
            self.assertEqual(route_choice.reason_code, "disabled" if mode == "stop" else "")
            for choice in (route_choice, budget_choice):
                with self.assertRaises(TypeError):
                    bool(choice)
            incident.rounds = config.fault_rounds
            refusal = budget.eligibility(incident)
            self.assertIs(refusal.allowed, False)
            self.assertEqual(refusal.reason_code, "round-limit")
            self.assertTrue(refusal.reason)

    def test_request_needs_a_live_charged_turn_and_valid_duration(self):
        budget = incidents.Budget(models.Config(fault_regions=1, fault_rounds=1))
        first = budget.incident("epoch", 0, 4096, 16384)
        with self.assertRaises(runtime_errors.CheckError):
            budget.request(first, 30)
        budget.charge(first)
        self.assertEqual(budget.request(first, 30), 30)
        for value in (True, -1, 0, float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(runtime_errors.CheckError):
                budget.request(first, value)
        budget.incident("epoch", 8192, 4096, 16384)
        budget.incident("epoch", 2048, 8192, 16384)
        with self.assertRaises(runtime_errors.CheckError):
            budget.request(first, 30)
        self.assertEqual(first.subrequests, 1)
