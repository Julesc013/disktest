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
