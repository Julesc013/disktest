"""Diagnostic holds are not evidence that a different test system is required.

All execution cases use the in-memory simulator. No physical target is opened.
"""
import dataclasses
import unittest
from unittest import mock

import os
from disktest_core import command_contracts
from disktest_core import constants
from disktest_core import evidence_ledger
from disktest_core import models
from disktest_core import plan_model
from disktest_core import policy_rules
from disktest_core import result_model
from disktest_core import simulation

from test_evidence_07 import session


class DiagnosticDispositionTests(unittest.TestCase):
    def test_permission_and_bridge_failures_are_local_holds(self):
        for scenario in ("nvme-permission-denied", "usb-limited"):
            with self.subTest(scenario=scenario):
                out, runner, text, engine = session(scenario)
                self.assertEqual(out.verdict, "DISKTEST ERROR — DIAGNOSTICS ONLY")
                self.assertEqual(result_model.outcome_exit(out), 3)
                self.assertFalse(engine.policy.transfer_required)
                self.assertNotIn("Testing needs a compatible system", text)
                self.assertFalse(any(command_contracts.command_effect(argv) != "observe" for argv in runner.history))
                self.assertEqual(out.written_bytes, 0)
                self.assertEqual(out.read_bytes, 0)

    def test_locked_drive_stops_without_active_io_and_names_the_owner(self):
        out, runner, text, engine = session("sed-locked")
        self.assertEqual(out.verdict, "STOP — DIAGNOSTICS ONLY")
        self.assertEqual(result_model.outcome_exit(out), 4)
        self.assertTrue(engine.policy.transfer_required)
        self.assertIn("owning system", " ".join(text.split()))
        self.assertFalse(any(command_contracts.command_effect(argv) != "observe" for argv in runner.history))
        self.assertEqual((out.read_bytes, out.written_bytes), (0, 0))

    def test_native_formats_and_explicit_specialist_routes_stop(self):
        for scenario in ("emc-520", "scsi-8k-native"):
            with self.subTest(scenario=scenario):
                out, runner, text, engine = session(scenario)
                self.assertEqual(out.verdict, "STOP — DIAGNOSTICS ONLY")
                self.assertTrue(engine.policy.transfer_required)
                self.assertEqual(result_model.outcome_exit(out), 4)
                self.assertIn("Testing needs a compatible system", text)
                self.assertIn("Why:", text)
                self.assertIn("Next:", text)
                route = {"emc-520": "Identify the exact array family",
                         "sun-disk": "Identify the applicable Solaris or storage fixture",
                         "scsi-8k-native": "validated native 8192-byte logical-sector backend"}[scenario]
                self.assertIn(route, " ".join(text.split()))
                self.assertFalse(any(command_contracts.command_effect(argv) != "observe" for argv in runner.history))

    def test_unresolved_smart_command_is_not_a_specialist_route(self):
        device = simulation.simulated_device("sas-hdd")
        device.reasons.append("One or more health/identity commands failed; inspect before active qualification")
        policy = plan_model.derive_policy(device, models.Config())
        self.assertEqual(policy.profile, "inventory")
        self.assertFalse(policy.transfer_required)
        result = evidence_ledger.EvidenceLedger(result_model.Outcome(), device.size).assess(
            policy.required_keys, policy.profile, policy.transfer_required)
        self.assertEqual(result.verdict, "DISKTEST ERROR — DIAGNOSTICS ONLY")
        self.assertTrue(result.required_missing)

    def test_server_acceptance_requirement_does_not_reclassify_local_query_failure(self):
        device = simulation.simulated_device("sata-hdd")
        device.reasons.append("One or more health/identity commands failed; inspect before active qualification")
        for platform in ("generic-linux", "dell-poweredge", "hp-proliant", "ibm-system-x"):
            with self.subTest(platform=platform):
                policy = plan_model.derive_policy(device, models.Config(platform=platform))
                self.assertEqual(policy.profile, "inventory")
                self.assertFalse(policy.transfer_required)
        policy = plan_model.derive_policy(device, models.Config(platform="netapp"))
        self.assertTrue(policy.transfer_required)

    def test_work_order_conflicts_require_local_resolution(self):
        device = simulation.simulated_device("sata-hdd")
        for changes in ({"part_match": "no"}, {"system_match": "no"}, {"order_reviewed": "no"}):
            with self.subTest(changes=changes):
                policy = plan_model.derive_policy(device, models.Config(**changes))
                self.assertEqual(policy.profile, "inventory")
                self.assertFalse(policy.transfer_required)

    def test_unknown_capacity_does_not_invent_a_specialist_format(self):
        device = dataclasses.replace(simulation.simulated_device("sas-hdd"), size=0)
        policy = plan_model.derive_policy(device, models.Config())
        self.assertEqual(policy.profile, "inventory")
        self.assertFalse(policy.transfer_required)

    def test_missing_or_malformed_logical_size_needs_evidence_not_transfer(self):
        for logical in (None, 0, -1, False, True, "512", 512.0):
            with self.subTest(logical=logical):
                device = dataclasses.replace(simulation.simulated_device("sas-hdd"), logical=logical)
                policy = plan_model.derive_policy(device, models.Config())
                self.assertEqual(policy.profile, "inventory")
                self.assertFalse(policy.transfer_required)

    def test_large_block_transfer_depends_on_the_actual_geometry_issue(self):
        size, logical = 8 * constants.GIB, 8192
        device = dataclasses.replace(simulation.simulated_device("sas-hdd"), logical=logical, size=size,
            block_geometry={"logical": logical, "size": size, "ioctl_verified": True})
        with mock.patch.object(os, "sysconf", return_value=4096):
            supported = plan_model.derive_policy(device, models.Config())
            self.assertEqual(supported.profile, "hdd")
            self.assertFalse(supported.transfer_required)
            for changes in ({"size": 0}, {"size": size + 512},
                            {"block_geometry": {"logical": logical, "size": size + logical,
                                                "ioctl_verified": True}}):
                with self.subTest(changes=changes):
                    policy = plan_model.derive_policy(dataclasses.replace(device, **changes), models.Config())
                    self.assertEqual(policy.profile, "inventory")
                    self.assertFalse(policy.transfer_required)
            unverified = dataclasses.replace(device,
                block_geometry={"logical": logical, "size": size, "ioctl_verified": False})
            policy = plan_model.derive_policy(unverified, models.Config())
            self.assertEqual(policy.profile, "inventory")
            self.assertTrue(policy.transfer_required)

    def test_supported_data_lengths_and_separate_pi_do_not_require_transfer(self):
        for scenario in ("sata-hdd-1k", "sata-hdd-2k", "sas-4kn-pi2"):
            with self.subTest(scenario=scenario):
                policy = plan_model.derive_policy(simulation.simulated_device(scenario), models.Config())
                self.assertEqual(policy.profile, "hdd")
                self.assertFalse(policy.transfer_required)

    def test_unresolved_intended_system_requires_classification_not_transfer(self):
        for options in ({"platform": "unknown"}, {"target_system": "unknown"},
                        {"target_system": "Unresolved intended deployment"}):
            with self.subTest(options=options):
                policy = plan_model.derive_policy(simulation.simulated_device("sas-hdd"), models.Config(**options))
                self.assertEqual(policy.profile, "inventory")
                self.assertFalse(policy.transfer_required)

    def test_custom_restrictions_distinguish_caps_unknown_and_real_routes(self):
        for effect, transfer in (({"max_profile": "inventory"}, False),
                                 ({"route_to": "unknown"}, False),
                                 ({"route_to": "netapp"}, True),
                                 ({"route_to": "site-test"}, True)):
            with self.subTest(effect=effect):
                document = {"schema_version": 1, "policy_id": "synthetic-disposition",
                    "sources": [], "platforms": [{"id": "site-test", "title": "Synthetic station",
                        "station_hint": "Approved external test bench", "requirements": ["Review target"],
                        "sources": ["project"]}],
                    "rules": [{"id": "disposition", "match": {}, "effect": effect,
                        "reason": "Synthetic policy restriction", "sources": ["project"]}]}
                config = models.Config(policy_data=policy_rules.validate_policy_document(document))
                policy = plan_model.derive_policy(simulation.simulated_device("sas-hdd"), config)
                self.assertEqual(policy.profile, "inventory")
                self.assertIs(policy.transfer_required, transfer)

    def test_media_path_and_safety_failures_keep_precedence_over_diagnostic_disposition(self):
        for field, expected in (("stopped_unsafe", "STOPPED UNSAFE"),
                                ("media_failed", "FAIL DRIVE"),
                                ("thermal_fault", "DISKTEST ERROR — THERMAL"),
                                ("path_fault", "DISKTEST ERROR — CONNECTION")):
            for transfer in (True, False):
                with self.subTest(field=field, transfer=transfer):
                    out = result_model.Outcome()
                    setattr(out, field, True)
                    self.assertEqual(evidence_ledger.EvidenceLedger(out, 4096).assess(
                        (), "inventory", transfer).verdict, expected)


if __name__ == "__main__":
    unittest.main()
