"""B05. Captured shapes with no personal or manufacturer identifiers."""
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from disktest import health
from disktest.model import Completion
from .bench import Bench


def response(data, code=0):
    return Completion(("smartctl",), code, json.dumps(data), "")


class HealthObservations(unittest.TestCase):
    def setUp(self):
        self.disk = Bench()
        self.disk.image = Path("fixture")
        self.disk = self.disk.resolve("fictional")

    def parse(self, data, code=0):
        return health.parse_health(self.disk, response(data, code), "initial", 0, 0)

    def test_ata(self):
        page = {"smart_status": {"passed": True},
                "ata_smart_attributes": {"table": [
                    {"id": 5, "raw": {"value": 0}},
                    {"id": 197, "raw": {"value": 0}},
                    {"id": 198, "raw": {"value": 0}}]}}
        self.assertFalse(self.parse(page, 4).gaps)
        self.assertFalse(self.parse(page, 4).adverse_evidence)
        page["ata_smart_attributes"]["table"].pop()
        self.assertTrue(self.parse(page).gaps)
        self.assertTrue(self.parse({"smart_status": {"passed": False}}, 8).adverse_evidence)

    def test_sas_and_nvme(self):
        good = {"smart_status": {"passed": True}, "scsi_grown_defect_list": 0,
                "scsi_error_counter_log": {key: {"total_uncorrected_errors": 0}
                                           for key in ("write", "read")}}
        self.assertFalse(self.parse(good).gaps)
        page = {"critical_warning": 0, "media_errors": 0, "percentage_used": 99,
                "available_spare": 100, "available_spare_threshold": 10}
        self.assertFalse(self.parse({"nvme_smart_health_information_log": page}).adverse_evidence)
        page["percentage_used"] = 100
        self.assertTrue(self.parse({"nvme_smart_health_information_log": page}).adverse_evidence)

    def test_empty_or_wrong_types(self):
        for value in ({}, [], {"smart_status": {"passed": "yes"}},
                      {"temperature": {"current": 28}}, {"model_name": "x"}):
            self.assertFalse(self.parse(value).fields)

    def test_failed_helper_is_not_a_drive_failure(self):
        commands = Mock()
        commands.run.return_value = Completion(("smartctl",), 127, "", "missing")
        result = health.observe(self.disk, "initial", 1, commands)
        self.assertFalse(result.fields)
        self.assertFalse(result.adverse_evidence)
        self.assertGreaterEqual(commands.run.call_count, 1)
        self.assertLess(commands.run.call_count, 6)

    def test_wrong_identity_and_malformed_native_values(self):
        data = {"serial_number":"other", "smart_status":{"passed": True}}
        self.assertFalse(self.parse(data).fields)
        self.assertFalse(self.parse({"smart_status":{"passed": True}}, 2).fields)
        self.assertFalse(self.parse({"nvme_smart_health_information_log":{"media_errors": -1}}).fields)
        self.assertFalse(self.parse({"nvme_smart_health_information_log":{"media_errors": True}}).fields)
        self.assertTrue(self.parse({"smart_status":{"passed": False}}, 8).adverse_evidence)

    def test_threshold_failure_survives_missing_page(self):
        self.assertTrue(self.parse({}, 16).adverse_evidence)
        mixed = self.parse({"smart_status": {"passed":False}}, 10)
        self.assertTrue(mixed.adverse_evidence or mixed.conflicts)
        self.assertFalse(self.parse({}, 127).adverse_evidence)

    def test_contradiction_at_one_checkpoint(self):
        from dataclasses import replace
        data = {"smart_status":{"passed":True}, "scsi_grown_defect_list":0,
                "scsi_error_counter_log":{"read":{"total_uncorrected_errors":0}}}
        cmd = Mock()
        cmd.run.side_effect = [response(data), response({}, 2), Completion(("sg_logs","--page=3"),0,
                               "Total uncorrected errors = 11",""),
                               Completion(("sg_logs","--page=2"),0,"Total uncorrected errors = 0","")]
        snapshot = health.observe(replace(self.disk,path=Path("sdx")), "final", 3, cmd)
        self.assertIn("defects", cmd.run.call_args_list[1].args[0])
        self.assertIn("Conflicting read_uncorrected", snapshot.conflicts)
        self.assertNotIn("read_uncorrected", snapshot.fields)

    def test_detect_serial_replacement_behind_same_bridge(self):
        from dataclasses import replace
        from disktest.assessment import assess
        disk = replace(self.disk, serial=None, transport="usb")
        readings = [health.parse_health(disk, response({"serial_number":serial,
                     "smart_status":{"passed":True}}), phase, i, i)
                    for i, (serial, phase) in enumerate((("AAA", "initial"), ("BBB", "final")))]
        result = assess(verified=True, confirmed=10, requested=10, observations=readings)
        self.assertIsNone(result.grade)
        self.assertIn("identity", " ".join(result.reasons))

    def test_overflow_signal_or_no_smart_program_cannot_fabricate_a_fault(self):
        for status in (125, 127, -9):
            result = self.parse({}, status)
            self.assertFalse(result.adverse_evidence)
            self.assertFalse(result.conflicts)

    def test_fallback_keeps_critical_gaps_and_marks_an_identity_conflict(self):
        from dataclasses import replace
        cmd = Mock()
        cmd.end = False
        cmd.run.side_effect = [response({"serial_number":"A", "smart_status":{"passed":True}}),
                               response({"serial_number":"B", "smart_status":{"passed":True}}),
                               Completion(("sg_logs","--page=3"),1,"","unsupported"),
                               Completion(("sg_logs","--page=2"),1,"","unsupported")]
        state = health.observe(replace(self.disk, path=Path("sdx"), serial=None, transport="usb"),
                               "initial", 0, cmd)
        self.assertIn("health identity mismatch",state.gaps)


class PartialPages(unittest.TestCase):
    def test_counter_scope_and_gaps_do_not_depend_on_arrival_order(self):
        from dataclasses import replace
        bench = Bench(("unit", "hba", "scsi", "HDD"))
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        basic = response({"smart_status": {"passed": True}})
        counters = response({"device": {"protocol": "SCSI"},
                             "scsi_transport_protocol": {"name": "SAS (SPL-4)"},
                             "scsi_error_counter_log": {"read": {"total_uncorrected_errors": 0}}})
        first, second = [health.parse_page(disk, page, "initial", 0, 0) for page in (basic, counters)]
        for a, b in ((first, second), (second, first)):
            joint = health.combine(a, b)
            self.assertEqual(joint.fields, {"passed": True, "read_uncorrected": 0})
            self.assertEqual(set(joint.gaps), {"grown_defects", "write_uncorrected"})
            self.assertEqual((joint.protocol, joint.attachment), ("SCSI", "SAS"))
            for left, right in ((joint, replace(second, fields={"read_uncorrected": 1})),
                                (replace(second, fields={"read_uncorrected": 1}), joint)):
                conflict = health.combine(left, right)
                self.assertIn("read_uncorrected", conflict.disputed)
                self.assertIn("read_uncorrected", conflict.gaps)

    def test_smart_absolute_command_and_usb_do_not_change_unit_protocol(self):
        from dataclasses import replace
        bench = Bench(("unit", "bridge", "usb", "SSD"))
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        reply = response({"device": {"protocol": "SCSI"},
                          "scsi_transport_protocol": {"name": "SAS (SPL-4)"}}, 8)
        for exe in ("smartctl", "/usr/sbin/smartctl"):
            page = health.parse_page(disk, replace(reply, argv=(exe,)), "initial", 0, 0)
            self.assertTrue(page.adverse_evidence)
            self.assertEqual((page.protocol, page.attachment), ("SCSI", "USB"))

    def test_nvme_warning_has_the_same_meaning_via_both_tools(self):
        disk = Bench(("unit", "pcie", "nvme", "SSD"))
        disk.image = Path("nvme1n1")
        disk = disk.resolve("fictional")
        for bits in (0, 2, 4, 6, 16, 32):
            page = {"critical_warning": bits}
            smart = {"smart_status": {"passed": not bits, "nvme": {"value": bits}},
                     "nvme_smart_health_information_log": page}
            for reply in (response(smart, 8 if bits else 0), Completion(("nvme",), 0, json.dumps(page), "")):
                h = health.parse_health(disk, reply, "initial", 1, 0)
                self.assertEqual(bool(h.adverse_evidence or h.conflicts), bits not in (0, 2), (bits, h))
        smart["smart_status"]["nvme"]["value"] = 2
        self.assertTrue(health.parse_health(disk, response(smart, 8), "initial", 0, 0).conflicts)
        self.assertTrue(health.parse_health(disk, response(smart, 127), "initial", 0, 0).conflicts)
        missing = Completion(("smartctl",), 127, "", "missing", helper_error=True)
        self.assertFalse(health.parse_health(disk, missing, "initial", 0, 0).conflicts)
