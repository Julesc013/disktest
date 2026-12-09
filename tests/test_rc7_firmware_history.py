"""Sanitized field chronology and adversarial firmware completion paths."""
import copy
import io
import unittest
from disktest_core import disk_health, execution_flow, models, runtime_errors, simulation, terminal_ui
from test_qualification_083 import environment


def snapshot(rows):
    obj = {"_disktest_scsi_sense": {"running": False},
           "smartctl": {"output": ["No self-tests have been logged"]}}
    obj.update({"scsi_self_test_%d" % index: value for index, value in enumerate(rows)})
    return obj


class OrderedHistory(unittest.TestCase):
    def setUp(self):
        record = simulation.SimRunner.scsi_record
        self.rows = [record(code, hour) for code, hour in ((1, 100), (0, 78), (0, 76), (0, 74), (7, 2), (1, 0))]
        self.record = record

    def fresh(self, old, new, witness=False):
        return disk_health.selftest_freshness(snapshot(old), snapshot(new), "scsi", witness)

    def test_identical_top_and_real_shift(self):
        self.assertEqual(self.fresh(self.rows, [copy.deepcopy(self.rows[0])] + self.rows), "ordered-history-insertion")

    def test_full_rotation_and_no_change(self):
        full = [self.record(1, 100 - index) for index in range(20)]
        self.assertEqual(self.fresh(full, [full[0]] + full[:-1]), "ordered-history-insertion")
        unchanged = [full[0]] * 20
        self.assertFalse(self.fresh(unchanged, unchanged))
        self.assertFalse(self.fresh(unchanged, unchanged, True))
        self.assertFalse(self.fresh(self.rows, self.rows))

    def test_lost_rewritten_sparse_or_ambiguous_history(self):
        rewritten = [self.record(1, 100), self.record(1, 120)] + self.rows[1:]
        for new in ([], self.rows[:1], rewritten, self.rows[1:]):
            with self.subTest(new=new):
                self.assertFalse(self.fresh(self.rows, new))
        malformed = snapshot([self.rows[0]] + self.rows)
        malformed.pop("scsi_self_test_2")
        self.assertFalse(disk_health.selftest_freshness(snapshot(self.rows), malformed, "scsi"))
        malformed = snapshot([self.rows[0]] + self.rows)
        malformed["scsi_self_test_00"] = self.rows[0]
        self.assertFalse(disk_health.selftest_freshness(snapshot(self.rows), malformed, "scsi"))

    def test_wrong_kind_and_failure_do_not_prove_success(self):
        wrong = snapshot([self.record(2, 100)] + self.rows)
        failed = snapshot([self.record(1, 100)] + self.rows)
        failed["scsi_self_test_0"]["result"] = {"value": 3, "string": "Failed"}
        self.assertEqual(disk_health.selftest_state(wrong, "scsi")[1][1], 2)
        self.assertFalse(disk_health.selftest_state(failed, "scsi")[1][0])

    def test_full_execution_credits_new_record_and_resumes(self):
        device, config, runner, probe, ui = environment("sas-short-same-hour")
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        outcome = workflow.execute()
        self.assertEqual(outcome.disposition, "pass")
        self.assertIn("short", outcome.completed)
        self.assertIn("zero", outcome.completed)
        self.assertEqual(outcome.full_written_bytes, device.size)
        self.assertFalse(outcome.partial_io_unknown)
        self.assertFalse(any(event["route"] == "investigation" for event in outcome.recovery_events))

    def test_firmware_only_stop_does_not_claim_payload_transfer(self):
        device, config, runner, probe, ui = environment("sas-short-same-hour")
        # The device returns the unchanged history after acknowledging the start.
        original = runner.telemetry
        rows = copy.deepcopy(runner.scsi_history)
        def stale(advance=True):
            value = original(advance)
            for key in tuple(value):
                if key.startswith("scsi_self_test_") and key[-1:].isdigit():
                    del value[key]
            value.update({"scsi_self_test_%d" % index: item for index, item in enumerate(rows)})
            return value
        runner.telemetry = stale
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        result = workflow.execute()
        self.assertNotEqual(result.disposition, "pass")
        self.assertFalse(result.partial_io_unknown)
        self.assertFalse(result.mutation_attempted)
        self.assertEqual(result.written_bytes, 0)
        self.assertNotIn("short", result.completed)
        self.assertNotIn("zero", result.completed)

    def test_temperature_peak_includes_bound_intermediate_sample(self):
        device, config, runner, probe, ui = environment("sas-short-same-hour", max_temperature=0)
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        workflow.check_health_delta(dict(device.health, temperature=67))
        workflow.check_health_delta(dict(device.health, temperature=31))
        self.assertEqual(workflow.outcome.peak_temperature, 67)
        self.assertFalse(workflow.outcome.thermal_fault)


if __name__ == "__main__":
    unittest.main()
