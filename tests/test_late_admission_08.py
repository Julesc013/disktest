"""Late recovery boundaries use current safety facts, never selection as permission.

Every device is synthetic. No subprocess or storage endpoint is opened.
"""
import copy
import dataclasses
import unittest
from unittest import mock

from disktest import command_builders
from disktest import constants
from disktest import models
from disktest import operation_catalog
from disktest import plan_model
from disktest import runtime_errors

from support.host_model import disk, execution


class LateCoolingAdmissionTests(unittest.TestCase):
    def make(self, profile="hdd"):
        device = disk(health={"passed": True, "temperature": 60,
                              "attributes": {"5": 0, "197": 0, "198": 0, "199": 0}})
        exe, runner, probe = execution(profile=profile, device=device, max_temperature=None)
        exe.active_step = next(step for step in exe.plan if step.key == ("zero" if profile == "hdd" else "read"))
        current = copy.deepcopy(device)
        current.health["temperature"] = 30
        return exe, runner, probe, current

    def test_new_encryption_signature_during_cooling_holds_pending_write(self):
        exe, runner, probe, current = self.make()
        current.storage_signatures = [{"type": "crypto_LUKS", "path": current.path}]
        self.assertEqual(current.identity(), exe.device.identity())
        with mock.patch.object(probe, "revalidate", return_value=current):
            with self.assertRaisesRegex(runtime_errors.ReviewRequired, "eligibility changed.*encryption"):
                exe.temperature_ready(exe.device)
        self.assertEqual(runner.history, [])
        self.assertEqual(exe.outcome.findings[0]["state"], "investigating")
        self.assertFalse(exe._cooling)

    def test_new_security_uncertainty_during_cooling_holds_pending_write(self):
        exe, runner, probe, current = self.make()
        current.admission_findings = [models.AdmissionFinding("H-SECURITY-EVIDENCE", "security",
            "Security configuration unresolved: conflicting lock fields", operation_catalog.MUTATING_OPERATIONS, False)]
        with mock.patch.object(probe, "revalidate", return_value=current):
            with self.assertRaisesRegex(runtime_errors.ReviewRequired, "eligibility changed.*Security"):
                exe.temperature_ready(exe.device)
        self.assertEqual(runner.history, [])

    def test_encrypted_layout_still_allows_an_already_admitted_read(self):
        exe, runner, probe, current = self.make(profile="read")
        current.storage_signatures = [{"type": "crypto_LUKS", "path": current.path}]
        with mock.patch.object(probe, "revalidate", side_effect=lambda _: probe.capture_device(current)):
            self.assertIs(exe.temperature_ready(exe.device), current)
        self.assertEqual(exe.outcome.findings[0]["state"], "resolved")
        # Only the fresh synthetic thermal observation is admitted; no read
        # workload or mutation starts while this boundary is being resolved.
        self.assertEqual(runner.history, [command_builders.smart_command(exe.device)])

    def test_cooling_uses_original_approval_configuration_not_step_local_copy(self):
        exe, runner, probe, current = self.make()
        exe.config = dataclasses.replace(exe.base_config, timeout=999)
        with mock.patch.object(probe, "revalidate", side_effect=lambda _: probe.capture_device(current)):
            with mock.patch.object(plan_model, "operation_gate_reasons", return_value=[]) as admission:
                self.assertIs(exe.temperature_ready(exe.device), current)
        admission.assert_called_once_with(current, exe.base_config, "zero")
        self.assertEqual(exe.base_config.timeout, 0)
        self.assertEqual(runner.history, [command_builders.smart_command(exe.device)])


class BoundedDiagnosticReadAdmissionTests(unittest.TestCase):
    def make(self, **settings):
        exe, runner, probe = execution(profile="hdd", full_compare=True,
                                      step_overrides={"read": "off"}, **settings)
        exe.active_step = next(step for step in exe.plan if step.key == "compare")
        exe.last_result = models.CommandResult(command_builders.read_range_command(exe.device, exe.device.path, 0, exe.device.size), 1,
            stderr="%s bytes copied, 1 s\ndd: error reading: Input/output error\n" % constants.MIB, actor_state="terminated")
        return exe, runner, probe

    def test_unselected_full_read_does_not_prohibit_bounded_diagnostic_reads(self):
        exe, runner, probe = self.make()
        before = plan_model.plan_fingerprint(exe.device, exe.base_config)
        self.assertTrue(plan_model.operation_gate_reasons(exe.device, exe.base_config, "read"))
        self.assertEqual(plan_model.diagnostic_read_reasons(exe.device, exe.base_config), [])
        exe.investigate_range()
        self.assertEqual(probe.checks, 4)
        # Revalidation now retains four distinct read-only SMART receipts.
        # The original two exact payload reads remain the only data commands.
        self.assertEqual([a[0] for a in runner.history], ["smartctl", "dd", "smartctl", "smartctl", "dd", "smartctl"])
        for argv in runner.history:
            if argv[0] == "smartctl":
                self.assertEqual(argv, command_builders.smart_command(exe.device))
                continue
            self.assertEqual(argv[0], "dd")
            self.assertIn("of=/dev/null", argv)
            self.assertIn("count=%s" % (4 * constants.MIB), argv)
        self.assertEqual(plan_model.plan_fingerprint(exe.device, exe.base_config), before)
        self.assertEqual(exe.outcome.read_bytes, 0)
        self.assertEqual(exe.outcome.full_compared_bytes, 0)
        self.assertEqual(exe.outcome.coverage, {})
        self.assertTrue(all("Original fault remains" in f["resolution"] for f in exe.outcome.findings))

    def test_new_owner_or_firmware_activity_stops_before_first_diagnostic_read(self):
        for message in ("An autonomous self-test is active", "Other processes hold target", "Kernel exclusive-use probe failed"):
            with self.subTest(message=message):
                exe, runner, probe = self.make()
                with mock.patch.object(probe, "revalidate", side_effect=runtime_errors.CheckError(message)) as check:
                    self.assertTrue(exe.investigate_range())
                self.assertTrue(any(message in note for note in exe.outcome.diagnostic_notes))
                check.assert_called_once_with(exe.device)
                self.assertEqual(runner.history, [])

    def test_ownership_and_idle_are_revalidated_before_each_attempt(self):
        exe, runner, probe = self.make()
        with mock.patch.object(probe, "revalidate", side_effect=[exe.device, runtime_errors.CheckError("Other processes hold target")]) as check:
            self.assertTrue(exe.investigate_range())
        self.assertTrue(any("Other processes" in note for note in exe.outcome.diagnostic_notes))
        self.assertEqual(check.call_count, 2)
        self.assertEqual(len(runner.history), 1)

    def test_current_read_scoped_admission_blocks_reread_without_reopening_plan(self):
        exe, runner, probe = self.make()
        current = copy.deepcopy(exe.device)
        current.admission_findings = [models.AdmissionFinding("H-READ", "safety", "Read scope held", ("read",), False)]
        with mock.patch.object(probe, "revalidate", return_value=current):
            exe.investigate_range()
        self.assertEqual(runner.history, [])
        self.assertTrue(any("Read scope held" in n for n in exe.outcome.diagnostic_notes))

    def test_encrypted_layout_does_not_block_nonmutating_diagnostic_read(self):
        exe, runner, probe = self.make()
        current = copy.deepcopy(exe.device)
        current.storage_signatures = [{"type": "crypto_LUKS", "path": current.path}]
        with mock.patch.object(probe, "revalidate", return_value=current):
            exe.investigate_range()
        self.assertEqual(len(runner.history), 2)
        self.assertTrue(all("of=/dev/null" in argv for argv in runner.history))
        self.assertEqual(exe.outcome.coverage, {})

    def test_changed_binding_stops_even_if_test_probe_did_not_enforce_identity(self):
        exe, runner, probe = self.make()
        current = copy.deepcopy(exe.device)
        current.serial = "REPLACEMENT"
        with mock.patch.object(probe, "revalidate", return_value=current):
            self.assertTrue(exe.investigate_range())
        self.assertTrue(exe.outcome.stopped_unsafe)
        self.assertTrue(any("binding changed" in note for note in exe.outcome.diagnostic_notes))
        self.assertEqual(runner.history, [])

    def test_temperature_stops_reads_but_media_delta_allows_read_only_diagnosis(self):
        for mutation in ("temperature", "media"):
            with self.subTest(mutation=mutation):
                exe, runner, probe = self.make(max_temperature=None)
                exe.device.health["temperature"] = 30
                current = copy.deepcopy(exe.device)
                if mutation == "temperature":
                    current.health["temperature"] = 60
                else:
                    current.health["attributes"]["197"] = 1
                with mock.patch.object(probe, "revalidate", return_value=current):
                    self.assertTrue(exe.investigate_range())
                if mutation == "temperature":
                    self.assertEqual(runner.history, [])
                else:
                    self.assertTrue(exe.outcome.media_failed)
                    self.assertEqual(len(runner.history), 2)
                    self.assertTrue(all("of=/dev/null" in argv for argv in runner.history))
                    self.assertEqual(exe.outcome.coverage, {})

    def test_unverified_dd_contract_is_not_used_just_because_executable_exists(self):
        exe, runner, probe = self.make()
        exe.base_config.tool_snapshot = {"smartctl": True, "lsblk": True, "dd": False}
        exe.investigate_range()
        # Admission may establish fresh health but no unverified data backend starts.
        self.assertEqual(runner.history, [command_builders.smart_command(exe.device)])
        self.assertTrue(any("backend was not verified" in n for n in exe.outcome.diagnostic_notes))

    def test_inventory_and_prohibited_geometry_cannot_authorize_diagnostic_payload_reads(self):
        exe, runner, probe = self.make()
        self.assertTrue(plan_model.diagnostic_read_reasons(exe.device, dataclasses.replace(exe.base_config, profile="inventory")))
        unusual = dataclasses.replace(exe.device, logical=520)
        self.assertTrue(plan_model.diagnostic_read_reasons(unusual, exe.base_config))
        specialist = dataclasses.replace(exe.device, vendor="EMC")
        self.assertEqual(plan_model.diagnostic_read_reasons(specialist, exe.base_config), [])
        self.assertTrue(plan_model.diagnostic_read_reasons(
            dataclasses.replace(specialist, logical=520), exe.base_config))
        self.assertTrue(plan_model.diagnostic_read_reasons(
            specialist, dataclasses.replace(exe.base_config, profile="inventory")))


if __name__ == "__main__":
    unittest.main()
