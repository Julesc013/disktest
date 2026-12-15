"""T10-44. A snapshot taken before a later diagnostic read cannot close post."""

import json
import subprocess
import unittest
from unittest.mock import patch

from disktest import simulation
from support.workflow import session


class LateRead(simulation.SimRunner):
    def telemetry(self, advance=True):
        data = super().telemetry(advance)
        changed = self.bulk_written and self.scenario == "crc-error"
        entry = {"error_number": 10, "error_description": "UNC at LBA = 0x20 = 32"}
        data["ata_smart_error_log"] = {"extended": {
            "count": 10 if changed else 9, "table": [entry] if changed else []}}
        if self.reads():
            data["temperature"]["current"] = 39
        return data

    def reads(self):
        return [i for i, a in enumerate(self.history) if a[0] == "dd" and "of=/dev/null" in a]


class FinalObservationTests(unittest.TestCase):
    def observe(self, name, runner=simulation.SimRunner):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Simulation only")):
            out, sim, _, flow = session(name, runner_class=runner, accept_optional_smart_gap=True)
        self.assertFalse(out.internal_errors)
        self.assertTrue(sim.simulated)
        self.assertIn("post", [step.key for step in flow.plan])
        return out, sim, flow

    def source(self, sim, flow):
        self.assertIn("post", flow._stage_attempts)
        details = flow.evidence._stages["post"]["details"]
        return json.loads(sim._terminal_sources[details["health_source_id"]].stdout)

    def test_late_reads_replace_provisional_observation(self):
        out, sim, flow = self.observe("crc-error", LateRead)
        self.assertEqual(len(sim.reads()), 2)
        self.assertNotEqual(out.disposition, "pass")
        self.assertEqual(out.final_health["temperature"], 39)
        self.assertEqual(self.source(sim, flow)["temperature"]["current"], 39)

    def test_late_diagnostic_work_precedes_the_accepted_health_sample(self):
        from disktest import command_builders, execution_flow
        from support.workflow import environment
        flow = execution_flow.Execution(*environment("sata-hdd", LateRead))
        diagnostics = flow.diagnostics
        calls = []

        def observe():
            diagnostics()
            if flow.active_step.key == "post":
                calls.append(flow.active_step.key)
                # A late read-only diagnostic may arrive after the first health sample.
                flow.runner.run(command_builders.read_range_command(flow.device, flow.target(), 0, 4096),
                                timeout=30, display=False)
        flow.diagnostics = observe
        out = flow.execute()
        self.assertEqual(calls, ["post"])
        self.assertEqual(len(flow.runner.reads()), 1)
        self.assertEqual(out.disposition, "pass", (out.failures, out.internal_errors))
        self.assertEqual(out.final_health["temperature"], 39)
        self.assertTrue(flow.evidence.current_post())
        self.assertEqual(sum(row["key"] == "post" for row in out.stage_results), 1)

    def test_final_observation_after_failure_has_a_matching_work_selection(self):
        from disktest import execution_flow
        from support.workflow import environment
        for scenario in ("sata-hdd", "flush-error", "write-local-fault", "cancel", "identity-change"):
            with self.subTest(scenario=scenario):
                flow = execution_flow.Execution(*environment(scenario))
                events = []
                flow.ui.events.add_sink(lambda row: events.append(row.as_dict()))
                outcome = flow.execute()
                post = [r for r in events if r["payload"].get("key") == "post"
                        and (r["kind"] in ("stage.start", "stage.terminal")
                             or r["kind"] == "procedure.selection" and r["payload"].get("action") == "attempt")]
                if scenario == "identity-change":
                    self.assertFalse(any(r["kind"] == "stage.start" for r in post))
                    self.assertFalse(outcome.final_health)
                else:
                    self.assertEqual([r["kind"] for r in post],
                                     ["procedure.selection", "stage.start", "stage.terminal"])
                    self.assertTrue(flow.evidence.current_post())
                self.assertFalse(outcome.internal_errors)

    def test_unchanged_control(self):
        out, sim, flow = self.observe("sata-hdd", LateRead)
        self.assertEqual(sim.reads(), [])
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(self.source(sim, flow)["temperature"]["current"], 32)

    def test_rejection_keeps_final_observation(self):
        for name in ("medium-error", "ata-pending", "write-growing-fault"):
            with self.subTest(name=name):
                out, sim, flow = self.observe(name)
                self.assertTrue(out.disposition.startswith("fail"))
                self.assertTrue(self.source(sim, flow))

    def test_failed_effect_or_interrupted_child_does_not_cancel_post(self):
        for name in ("flush-error", "write-local-fault", "cancel"):
            with self.subTest(name=name):
                out, sim, flow = self.observe(name)
                self.assertNotEqual(out.disposition, "pass")
                self.assertTrue(self.source(sim, flow))

    def test_unavailable_health_must_be_attempted(self):
        for name in ("usb-limited", "nvme-permission-denied", "diagnostic-command-gap"):
            with self.subTest(name=name):
                out, _, flow = self.observe(name)
                self.assertNotEqual(out.disposition, "pass")
                self.assertIn("post", flow._stage_attempts)
                self.assertFalse(flow.evidence._stages.get("post", {}).get("details", {}).get("health_source_id"))

    def test_replaced_target_forbids_post(self):
        out, _, flow = self.observe("identity-change")
        self.assertNotIn("post", flow._stage_attempts)
        self.assertFalse(out.final_health)
        self.assertNotEqual(out.disposition, "pass")

    def test_adverse_and_unavailable_have_distinct_receipts(self):
        for name, state in (("medium-error", "current"), ("diagnostic-command-gap", "attempted-unavailable"),
                            ("identity-change", "prohibited")):
            with self.subTest(name=name):
                out, _, _ = self.observe(name)
                self.assertEqual(getattr(out, "final_observation", {}).get("state"), state)
                if state != "current":
                    self.assertTrue(out.final_observation["reason"])

    def test_ledger_rejects_a_later_barrier_or_mutated_final_value(self):
        out, sim, flow = self.observe("sata-hdd")
        self.assertNotIn("post", flow.missing_requirements())
        late = {"argv": ["blockdev", "--flushbufs", flow.device.path]}
        with patch.object(sim, "observations", list(sim.observations) + [late]):
            self.assertIn("post", flow.missing_requirements())
        out.final_health["temperature"] = 99
        self.assertIn("post", flow.missing_requirements())

    def test_authorized_detach_barriers_precede_final_source(self):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Simulation only")):
            out, sim, _, flow = session("sas-hdd", remove="scsi", hotplug_confirmed=True, slot="MOCK-1")
        self.assertEqual(out.disposition, "pass")
        self.assertIn("remove", out.completed)
        key = flow.evidence._stages["post"]["details"]["health_source_id"]
        observed = next(i for i, row in enumerate(sim.observations) if row["command_id"] == key)
        barriers = [i for i, row in enumerate(sim.observations) if row["argv"][0] == "sg_sync"]
        self.assertTrue(barriers)
        self.assertLess(max(barriers), observed)
        self.assertTrue(any(row["argv"][0] == "sg_start" for row in sim.observations[observed+1:]))
