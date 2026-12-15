"""R12-04/18. The ordinary gate owes the same identity checks as Go."""
import subprocess
import unittest
from unittest.mock import patch

from disktest import completion_actions, execution_flow, settings
from support.workflow import environment, complete
from support.restore import RestoreFixture


class ReviewedBinding(unittest.TestCase):
    def test_classification_changes_after_review_block_first_stage_write(self):
        for key, value in (("vendor", "OTHER"), ("vendor", "HPE"), ("rpm", 5400),
                           ("transport", "USB"), ("diskseq", "228877"), ("vendor", None)):
            with self.subTest(field=key, replacement=value), patch.object(
                    subprocess, "Popen", side_effect=AssertionError("Simulation only")):
                device, config, runner, probe, ui = environment("sata-hdd", surface_action="write")
                flow = execution_flow.Execution(device, config, runner, probe, ui)
                boundary = []

                def swap(event):
                    if event.kind == "stage.start" and event.as_dict()["payload"]["key"] == "zero":
                        boundary.append(len(runner.history))
                        if value is not None:
                            setattr(runner.device, key, value)

                ui.events.add_sink(swap)
                outcome = flow.execute()
                self.assertEqual(len(boundary), 1)
                effects = [argv for argv in runner.history[boundary[0]:] if "if=/dev/zero" in argv]
                self.assertEqual(len(effects), int(value is None))
                self.assertEqual(outcome.disposition == "pass", value is None)
                self.assertFalse(outcome.internal_errors)

    def test_late_classification_or_new_activity_prevents_final_pass(self):
        from disktest import simulation
        for failure in ("vendor", "activity", "rpm", "unknown", "clean"):
            marker = []
            class Final(simulation.SimRunner):
                def telemetry(self, advance=True):
                    post = bool(marker and advance)
                    if post and marker[0] and failure == "activity":
                        self.selftest_active, self.selftest_polls = True, -100
                    obj = super().telemetry(advance)
                    if post and marker[0]:
                        if failure == "rpm":
                            obj["rotation_rate"] = 5400
                        if failure == "unknown":
                            obj["ata_smart_data"]["self_test"].pop("status", None)
                    if post:
                        marker[0] += 1
                    return obj
            device, config, runner, probe, ui = environment("sata-hdd", Final, surface_action="read")
            def start(event):
                if event.kind == "stage.start" and event.as_dict()["payload"]["key"] == "post":
                    marker.append(0)
                    if failure == "vendor":
                        runner.device.vendor = "EMC"
            ui.events.add_sink(start)
            with self.subTest(failure=failure):
                out = execution_flow.Execution(device, config, runner, probe, ui).execute()
                self.assertTrue(marker)
                self.assertFalse(out.internal_errors)
                self.assertEqual(out.disposition.startswith("pass"), failure == "clean")

    def test_changed_preview_values_keep_their_actual_origin(self):
        _, flow, _, _ = complete("sata-hdd", surface_action="skip", fault_write_rounds=2)
        for name in ("surface_action", "fault_write_rounds"):
            settings.record_origin(flow.base_config, name, "invocation")
        before = dict(flow.base_config._selection_origins)
        _, changed, _, _ = completion_actions.live_preview(flow)
        self.assertEqual((flow.base_config.surface_action, flow.base_config.fault_write_rounds), ("skip", 2))
        self.assertEqual(flow.base_config._selection_origins, before)
        self.assertEqual((changed.surface_action, changed.fault_write_rounds), ("read", 0))
        self.assertEqual(settings.selection_origin(changed, "surface_action"), "interactive selection")
        self.assertEqual(settings.selection_origin(changed, "fault_write_rounds"), "live continuation restriction")




class SurfaceOriginTests(RestoreFixture):
    def test_fresh_surface_selector_retires_old_individual_override(self):
        from disktest import saved_settings
        recovered = saved_settings.restore_recovery_settings(self.cli(surface_action="read"), self.device,
            self.record("0.9.0-rc.11", step_overrides={"zero": "on", "short": "on"}))
        self.assertEqual(recovered.surface_action, "read")
        self.assertEqual(recovered.step_overrides, {"short": "on"})
        self.assertFalse(recovered.allow_destructive)

    def test_fresh_individual_override_retires_old_surface_write(self):
        from disktest import models, saved_settings
        config = models.Config(step_overrides={"read": "on"})
        settings.record_origin(config, "step.read", "invocation")
        recovered = saved_settings.restore_recovery_settings(config, self.device,
            self.record("0.9.0-rc.11", surface_action="write"))
        self.assertEqual(recovered.surface_action, models.Config().surface_action)
        self.assertEqual(recovered.step_overrides, {"read": "on"})
        self.assertFalse(recovered.allow_destructive)

    def test_long_firmware_request_and_long_override_supersede_incompatible_history(self):
        from disktest import models, saved_settings
        firmware = saved_settings.restore_recovery_settings(self.cli(surface_action="smart-long"), self.device,
            self.record("0.9.0-rc.11", step_overrides={"short": "on", "long": "off"}))
        self.assertEqual(firmware.step_overrides, {"short": "on"})
        self.assertEqual(firmware.surface_action, "smart-long")
        config = models.Config(step_overrides={"long": "off"})
        settings.record_origin(config, "step.long", "invocation")
        disabled = saved_settings.restore_recovery_settings(config, self.device,
            self.record("0.9.0-rc.11", surface_action="smart-long"))
        self.assertEqual(disabled.step_overrides, {"long": "off"})
        self.assertNotEqual(disabled.surface_action, "smart-long")


class LaterMedia(unittest.TestCase):
    def test_standalone_health_cannot_change_kernel_only_media_or_supply_a_new_vendor(self):
        from disktest import disk_health, runtime_errors, simulation, terminal_ui
        for profile, field, value in (("sata-hdd", "rotation_rate", 0), ("sata-ssd", "rotation_rate", 7200),
                                      ("sas-hdd", "vendor", "EMC")):
            with self.subTest(profile=profile):
                runner = simulation.SimRunner(profile, terminal_ui.UI("never"))
                dev = runner.device
                if field == "vendor":
                    dev.vendor = ""
                else:
                    dev.rpm = None
                original = runner.telemetry()
                original.pop(field, None)
                disk_health.validate_smart_binding(dev, original, reviewed=True)
                with self.assertRaises(runtime_errors.IdentityConflict):
                    disk_health.validate_smart_binding(dev, dict(original, **{field: value}), reviewed=True)
