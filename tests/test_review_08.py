"""Review/exception UI regressions; synthetic identities only."""
import dataclasses
import io
import json
import unittest
from unittest import mock
import argparse

import subprocess
from disktest_core import admission
from disktest_core import constants
from disktest_core import engine
from disktest_core import models
from disktest_core import cli_schema
from disktest_core import operator_review
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui



class Review08Tests(unittest.TestCase):
    def ui(self):
        output = io.StringIO()
        return terminal_ui.UI("never", output, log=journal_store.EvidenceLog()), output

    def test_exception_argument_requires_every_explicit_confirmation(self):
        good = {"code": "layout-member", "reference": "QO-SYNTHETIC-001", "reason": "Authorized disposable stock",
                "acknowledge": True, "confirmation": "SIM-SERIAL QO-SYNTHETIC-001"}
        self.assertEqual(cli_schema.parse_exception_request(json.dumps(good)), good)
        for bad in ({}, dict(good, acknowledge=False), dict(good, acknowledge=1),
                    dict(good, confirmation=""), dict(good, reason="hidden\ncommand"),
                    dict(good, force=True)):
            with self.subTest(value=bad), self.assertRaises(argparse.ArgumentTypeError):
                cli_schema.parse_exception_request(json.dumps(bad))
        with self.assertRaises(argparse.ArgumentTypeError):
            cli_schema.parse_exception_request('{"code":"one","code":"two"}')

    def test_no_eligible_exception_does_not_ask_for_a_force_switch(self):
        ui, out = self.ui()
        cfg, device = models.Config(), simulation.simulated_device("sata-hdd")
        with mock.patch.object(admission, "exception_candidates", return_value=[]), mock.patch.object(ui, "question") as question:
            self.assertIs(operator_review.exceptions_menu(device, cfg, ui), cfg)
        question.assert_not_called()
        self.assertIn("No eligible exception", out.getvalue())
        self.assertFalse(cfg.exceptions)

    def exception_setup(self):
        ui, out = self.ui()
        runner = simulation.SimRunner("inactive-member", ui)
        probe = simulation.SimProbe(runner, ui)
        device = probe.discover(runner.device.path, verbose=False)
        cfg = models.Config(audited=True, job_check="yes", log_level="none")
        capabilities.snapshot_tool_availability(cfg, device, runner)
        return device, cfg, ui, out

    def test_exception_menu_is_read_only_and_does_not_add_an_approval_question(self):
        device, cfg, ui, out = self.exception_setup()
        with mock.patch.object(ui, "question") as question:
            self.assertIs(operator_review.exceptions_menu(device, cfg, ui), cfg)
        question.assert_not_called()
        self.assertFalse(cfg.exceptions)
        self.assertFalse(cfg.allow_destructive)
        self.assertEqual(cfg.approved_plan_digest, "")
        self.assertIn("Scoped continuation", out.getvalue())
        self.assertNotIn("Second confirmation", out.getvalue())

    def test_exception_preview_describes_actual_additions_without_mutating_original_plan(self):
        device, cfg, ui, out = self.exception_setup()
        before = plan_model.build_plan(device, cfg)
        preview = operator_review.exception_preview(device, cfg)
        self.assertIsNotNone(preview)
        self.assertFalse(cfg.exceptions)
        self.assertFalse(any(step.key == "zero" for step in before))
        self.assertTrue(any(step.key == "zero" for step in preview["added"]))
        operator_review.print_exception_review(device, preview, ui)
        compact = " ".join(out.getvalue().split())
        self.assertIn("Adds:", compact)
        self.assertIn("full zero write", compact)
        self.assertIn("Erases existing partitions and data", compact)
        self.assertIn(device.serial, compact)
        self.assertNotIn("Procedure for this drive", compact)

    def test_changed_material_settings_reject_an_existing_exception_preview(self):
        device, cfg, ui, out = self.exception_setup()
        preview = operator_review.exception_preview(device, cfg)
        cfg.sample_bytes = constants.MIB * 32
        with self.assertRaisesRegex(runtime_errors.CheckError, "scoped proposal changed"):
            operator_review.accept_exception_preview(device, cfg, preview, ui, answer="yes")
        self.assertFalse(cfg.exceptions)
        self.assertFalse(cfg.allow_destructive)
        self.assertEqual(cfg.approved_plan_digest, "")

    def test_investigation_never_accepts_replaced_identity(self):
        ui, out = self.ui()
        device, cfg = simulation.simulated_device("sata-hdd"), models.Config()
        replacement = dataclasses.replace(device, serial="DIFFERENT-DRIVE")
        probe = mock.Mock()
        probe.runner = simulation.SimRunner("sata-hdd", ui)
        probe.discover.return_value = replacement
        with self.assertRaisesRegex(runtime_errors.CheckError, "identity or format changed"):
            operator_review.investigate_setup(device, cfg, probe, ui)

    def test_safe_reinvestigation_invalidates_approval(self):
        ui, out = self.ui()
        device = simulation.simulated_device("sata-hdd")
        cfg = models.Config(approved_plan_digest="old", expect_serial=device.serial)
        probe = mock.Mock()
        probe.runner = simulation.SimRunner("sata-hdd", ui)
        probe.discover.return_value = dataclasses.replace(device)
        self.assertEqual(operator_review.investigate_setup(device, cfg, probe, ui).identity(), device.identity())
        self.assertEqual(cfg.approved_plan_digest, "")
        probe.discover.assert_called_once_with(device.path, verbose=True)

    def test_restricted_interactive_target_reaches_review_not_old_early_exit(self):
        ui, out = self.ui()
        def answer(label, default="", *args, **kwargs):
            if label == "Device":
                return "1"
            if label.startswith(("Start this procedure", "Collect these diagnostics")):
                return "no"
            if label.startswith("Does this model"):
                return "yes"
            if label.startswith("Brand/OEM"):
                return "unknown"
            return default
        with mock.patch.object(ui, "question", side_effect=answer), mock.patch.object(subprocess, "Popen", side_effect=AssertionError("No real subprocess in simulation")):
            code = engine._run_main(["--simulate", "usb-limited", "--interactive", "--no-log"], ui)
        self.assertEqual(code, 130)
        self.assertIn("Procedure for this drive", out.getvalue())
        self.assertIn("Not started — you chose to quit", out.getvalue())
        self.assertIn("Why:", out.getvalue())
        self.assertIn("Next:", out.getvalue())

    def test_required_missing_read_plan_is_not_labelled_information_only(self):
        ui, out = self.ui()
        device, cfg = simulation.simulated_device("sata-hdd"), models.Config(step_overrides={"zero": "off"})
        policy = plan_model.derive_policy(device, cfg)
        operator_review.print_plan(device, cfg, policy, plan_model.build_plan(device, cfg, policy), ui)
        self.assertIn("Sector format, PI and security/encryption configuration", out.getvalue())
        self.assertIn("Required zero", out.getvalue())
        self.assertNotIn("Information collection only", out.getvalue())

    def test_bold_command_role_and_raw_native_preservation(self):
        out = io.StringIO()
        ui = terminal_ui.UI("always", out)
        ui.say("$ dd if=/dev/SYNTHETIC of=/dev/null")
        self.assertIn("\x1b[1;36m[", out.getvalue())
        self.assertIn("$ dd if=/dev/SYNTHETIC of=/dev/null", out.getvalue())
        self.assertIn("dd if=/dev/SYNTHETIC of=/dev/null\x1b[0m", out.getvalue())
        self.assertIn("$ dd if=/dev/SYNTHETIC of=/dev/null", out.getvalue().replace("\x1b[1;36m", "").replace("\x1b[0m", ""))
        out.seek(0); out.truncate(0)
        native = "MODEL: FAILED-SMART-NAME\nunchanged raw evidence\n"
        ui.raw(native)
        self.assertEqual(out.getvalue(), native)


if __name__ == "__main__":
    unittest.main()
