"""Captured SMART evidence plus a fabricated Linux topology; no disk is opened.

The captures are partial physical runs, not completed qualification results.
See fixtures/field_06/PROVENANCE.json for source hashes and redactions.
"""
import hashlib
import json
import unittest
from pathlib import Path

from disktest_core import health_observation
from disktest_core import disk_health
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors

from test_probe import LinuxFixture


ROOT = Path(__file__).parent / "fixtures" / "field_06"
CASES = ("ata_hdd_a", "ata_hdd_b", "scsi_hdd_pi", "ata_ssd_a", "ata_ssd_b")


def capture(case, label="initial"):
    return json.loads((ROOT / (case + "_" + label + ".json")).read_text())


def install_field(fixture, case):
    obj = capture(case)
    model = obj.get("model_name", obj.get("scsi_product"))
    logical = obj["logical_block_size"]
    physical = obj.get("physical_block_size", logical)
    fixture.size = obj["user_capacity"]["bytes"]
    fixture.smart = obj
    fixture.smart_status = obj["smartctl"]["exit_status"]
    fixture.nodes[0].update(size=fixture.size, model=model[:16] if case.startswith("ata") else model,
                           serial=obj["serial_number"], vendor=obj.get("scsi_vendor", "ATA"),
                           rev=obj.get("firmware_version", obj.get("scsi_revision")), tran="sas",
                           rota=obj["rotation_rate"] != 0, wwn=disk_health.smart_wwn(obj),
                           **{"log-sec": logical, "phy-sec": physical})
    fixture.write(fixture.base / "size", str(fixture.size // 512))
    fixture.write(fixture.base / "queue/logical_block_size", str(logical))
    fixture.write(fixture.base / "queue/physical_block_size", str(physical))
    old_run = fixture.runner.run
    def run(argv, **kwargs):
        if argv[0] == "sg_requests":
            fixture.runner.history.append(list(argv))
            return models.CommandResult(argv, 0, (ROOT / "scsi_hdd_pi_requestsense.txt").read_text())
        return old_run(argv, **kwargs)
    fixture.runner.run = run


class FieldProvenanceTests(unittest.TestCase):
    def test_every_artifact_matches_its_provenance_digest_and_length(self):
        manifest = json.loads((ROOT / "PROVENANCE.json").read_text())
        self.assertEqual(len(manifest["sources"]), 6)
        self.assertEqual(len(manifest["artifacts"]), 12)
        self.assertIn("not a final qualification result", manifest["limits"])
        for entry in manifest["artifacts"]:
            data = (ROOT / entry["file"]).read_bytes()
            self.assertEqual(len(data), entry["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])

    def test_fixture_identifiers_are_explicitly_replaced(self):
        for case in CASES:
            for label in ("initial", "latest"):
                obj = capture(case, label)
                self.assertRegex(obj["serial_number"], r"^FIELD-FIXTURE-\d{2}$")
                self.assertRegex(disk_health.smart_wwn(obj), r"^0x500000000000000[1-5]$")
                self.assertEqual(obj["device"]["name"], "/dev/sdz")

    def test_blocked_ibm_excerpt_has_no_fabricated_raw_json_or_recovery(self):
        excerpt = (ROOT / "blocked_scsi_excerpt.txt").read_text()
        self.assertIn("Actual failed SMART subcommand remains unknown", excerpt)
        self.assertIn("SMART returned an unresolved command error", excerpt)
        self.assertIn("FINAL CONCLUSION - NOT STARTED / HOLD", excerpt)
        self.assertNotIn('"smartctl":', excerpt)
        self.assertNotIn("Alternative diagnostics succeeded", excerpt)


class FieldParserTests(unittest.TestCase):
    def test_captured_json_status_and_health_are_read_without_coercion(self):
        for case in CASES:
            for label in ("initial", "latest"):
                with self.subTest(case=case, label=label):
                    source = capture(case, label)
                    obj = disk_health.smart_response(models.CommandResult(["smartctl", "--json=o", "-x", "/dev/sdz"],
                                                             source["smartctl"]["exit_status"], json.dumps(source)))
                    health = health_observation.decode_health(obj)
                    self.assertIs(health["passed"], True)
                    self.assertEqual(health["invalid"], [])
                    self.assertGreater(obj["user_capacity"]["bytes"], 0)

    def test_last_captured_snapshot_has_no_new_media_error_delta(self):
        for case in CASES:
            with self.subTest(case=case):
                failures, warnings = disk_health.compare_health(health_observation.decode_health(capture(case)),
                                                       health_observation.decode_health(capture(case, "latest")))
                self.assertEqual(failures, [])
                self.assertEqual(warnings, [])

    def test_ata_sas_transport_model_and_identity_reconcile(self):
        for case in ("ata_hdd_a", "ata_hdd_b", "ata_ssd_a", "ata_ssd_b"):
            with self.subTest(case=case), LinuxFixture() as fixture:
                install_field(fixture, case)
                dev = fixture.probe.discover("sdz")
                self.assertEqual(dev.reasons, [])
                self.assertEqual((dev.protocol, dev.transport), ("ata", "sas"))
                self.assertEqual(dev.model, capture(case)["model_name"])
                self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, "hdd" if "hdd" in case else "ssd")
                if "hdd" in case:
                    self.assertTrue(dev.identity_notes)

    def test_native_scsi_4kn_is_eligible_with_captured_current_sense(self):
        with LinuxFixture() as fixture:
            install_field(fixture, "scsi_hdd_pi")
            dev = fixture.probe.discover("sdz")
            self.assertEqual(dev.reasons, [])
            self.assertEqual((dev.protocol, dev.logical, dev.physical), ("scsi", 4096, 4096))
            self.assertIs(dev.selftest_active, False)
            self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, "hdd")

    def test_scsi_structured_product_mismatch_is_not_ignored(self):
        with LinuxFixture() as fixture:
            install_field(fixture, "scsi_hdd_pi")
            fixture.smart["scsi_product"] = "DIFFERENT-DISK"
            dev = fixture.probe.discover("sdz")
            self.assertTrue(any("model" in reason.lower() or "identity" in reason.lower() for reason in dev.reasons), dev.reasons)
            self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, "inventory")

    def test_scsi_structured_vendor_mismatch_is_not_ignored(self):
        with LinuxFixture() as fixture:
            install_field(fixture, "scsi_hdd_pi")
            fixture.smart["scsi_vendor"] = "DIFFERENT"
            dev = fixture.probe.discover("sdz")
            self.assertTrue(dev.reasons)
            self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, "inventory")

    def test_scsi_firmware_mismatch_is_not_ignored(self):
        with LinuxFixture() as fixture:
            install_field(fixture, "scsi_hdd_pi")
            fixture.smart["scsi_revision"] = "OTHER"
            dev = fixture.probe.discover("sdz")
            self.assertTrue(any("firmware" in reason.lower() for reason in dev.reasons), dev.reasons)
            self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, "inventory")

    def test_conflicting_legacy_and_native_scsi_aliases_are_rejected(self):
        for legacy in ("vendor", "product", "revision"):
            with self.subTest(legacy=legacy):
                obj = capture("scsi_hdd_pi")
                obj[legacy] = "CONFLICTING"
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.smart_response(models.CommandResult(["smartctl", "--json=o", "-x", "/dev/sdz"],
                                                       0, json.dumps(obj)))

    def test_capture_current_sense_does_not_invent_completed_selftest(self):
        result = models.CommandResult(["sg_requests", "--hex", "--maxlen=252", "/dev/sdz"], 0,
                                  (ROOT / "scsi_hdd_pi_requestsense.txt").read_text())
        running, description = disk_health.scsi_sense_state(result)
        self.assertIs(running, False)
        self.assertIn("no completion result", description)

    def test_normal_background_scan_does_not_become_active_selftest(self):
        obj = capture("scsi_hdd_pi")
        self.assertIn("scsi_background_scan", obj)
        obj["_disktest_scsi_sense"] = {"running": False, "summary": "Captured current NO SENSE response"}
        running, record, summary = disk_health.selftest_state(obj, "scsi")
        self.assertIs(running, False)
        self.assertIs(record[0], True)

    def test_ata_sct_background_activity_is_not_selftest_activity(self):
        for case in ("ata_ssd_a", "ata_ssd_b"):
            obj = capture(case)
            self.assertIn("ata_sct_status", obj)
            self.assertIs(disk_health.selftest_state(obj, "ata")[0], False)

    def test_oem_raw_timeout_value_is_not_reinterpreted_as_new_media_error(self):
        initial = health_observation.decode_health(capture("ata_hdd_a"))
        latest = health_observation.decode_health(capture("ata_hdd_a", "latest"))
        self.assertEqual(initial["attributes"]["188"], 8590065666)
        self.assertEqual(disk_health.compare_health(initial, latest), ([], []))

    def test_current_native_scsi_log_record_changes_after_captured_short_test(self):
        before = capture("scsi_hdd_pi")
        after = capture("scsi_hdd_pi", "latest")
        self.assertEqual(before["scsi_self_test_0"]["power_on_time"]["hours"], 0)
        self.assertEqual(after["scsi_self_test_0"]["power_on_time"]["hours"], 49051)
        self.assertEqual(after["scsi_self_test_0"]["result"]["value"], 0)
        self.assertEqual(after["scsi_self_test_1"], before["scsi_self_test_0"])


if __name__ == "__main__":
    unittest.main()
