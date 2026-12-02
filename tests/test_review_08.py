"""Review/exception UI regressions; synthetic identities only."""
import dataclasses
import io
import json
import unittest
from unittest import mock
import argparse

from test_foundation import dc


class Review08Tests(unittest.TestCase):
    def ui(self):
        output = io.StringIO()
        return dc.UI("never", output, log=dc.EvidenceLog()), output

    def test_exception_argument_requires_every_explicit_confirmation(self):
        good = {"code": "layout-member", "reference": "QO-SYNTHETIC-001", "reason": "Authorized disposable stock",
                "acknowledge": True, "confirmation": "SIM-SERIAL QO-SYNTHETIC-001"}
        self.assertEqual(dc.parse_exception_request(json.dumps(good)), good)
        for bad in ({}, dict(good, acknowledge=False), dict(good, acknowledge=1),
                    dict(good, confirmation=""), dict(good, reason="hidden\ncommand"),
                    dict(good, force=True)):
            with self.subTest(value=bad), self.assertRaises(argparse.ArgumentTypeError):
                dc.parse_exception_request(json.dumps(bad))
        with self.assertRaises(argparse.ArgumentTypeError):
            dc.parse_exception_request('{"code":"one","code":"two"}')

    def test_no_eligible_exception_does_not_ask_for_a_force_switch(self):
        ui, out = self.ui()
        cfg, device = dc.Config(), dc.simulated_device("sata-hdd")
        with mock.patch.object(dc, "exception_candidates", return_value=[]), mock.patch.object(ui, "question") as question:
            self.assertIs(dc.exceptions_menu(device, cfg, ui), cfg)
        question.assert_not_called()
        self.assertIn("No eligible exception", out.getvalue())
        self.assertFalse(cfg.exceptions)

    def candidate(self):
        return dc.AdmissionFinding("layout-member", "layout", "Inactive non-encrypted member metadata would be destroyed",
                                   ("prepare", "zero"), hard=False, waivable=True, source="SYNTHETIC")

    def test_exception_decline_is_default_and_has_no_side_effect(self):
        ui, out = self.ui()
        cfg, device = dc.Config(), dc.simulated_device("sata-hdd")
        with mock.patch.object(dc, "exception_candidates", return_value=[self.candidate()]), \
             mock.patch.object(ui, "question", side_effect=["1", "no"]) as question, \
             mock.patch.object(dc, "grant_exception") as grant:
            dc.exceptions_menu(device, cfg, ui)
        self.assertEqual(question.call_args_list[1].args[1], "no")
        grant.assert_not_called()
        self.assertFalse(cfg.exceptions)

    def test_second_confirmation_empty_cancels_without_default_acceptance(self):
        ui, out = self.ui()
        cfg, device = dc.Config(), dc.simulated_device("sata-hdd")
        with mock.patch.object(dc, "exception_candidates", return_value=[self.candidate()]), \
             mock.patch.object(ui, "question", side_effect=["1", "yes", "QO-SIM", "Erasure authorized", ""]), \
             mock.patch.object(dc, "grant_exception") as grant:
            dc.exceptions_menu(device, cfg, ui)
        grant.assert_not_called()
        self.assertFalse(cfg.exceptions)
        self.assertIn("No exception recorded", out.getvalue())

    def test_exact_confirmation_is_sent_to_gate_then_requires_fresh_start(self):
        ui, out = self.ui()
        cfg, device = dc.Config(allow_destructive=True, job_check="yes", approved_plan_digest="old"), dc.simulated_device("sata-hdd")
        identity = device.serial + " QO-SIM"
        with mock.patch.object(dc, "exception_candidates", return_value=[self.candidate()]), \
             mock.patch.object(ui, "question", side_effect=["1", "yes", "QO-SIM", "Erasure authorized", identity]), \
             mock.patch.object(dc, "grant_exception", return_value={"code": "layout-member", "reference": "QO-SIM"}) as grant:
            dc.exceptions_menu(device, cfg, ui)
        self.assertEqual(grant.call_args.kwargs["confirmation"], identity)
        self.assertTrue(grant.call_args.kwargs["confirmed_risk"])
        self.assertEqual(cfg.approved_plan_digest, "")
        self.assertFalse(cfg.allow_destructive)
        self.assertEqual(cfg.job_check, "unknown")
        self.assertIn("Review the new procedure", " ".join(out.getvalue().split()))

    def test_investigation_never_accepts_replaced_identity(self):
        ui, out = self.ui()
        device, cfg = dc.simulated_device("sata-hdd"), dc.Config()
        replacement = dataclasses.replace(device, serial="DIFFERENT-DRIVE")
        probe = mock.Mock()
        probe.discover.return_value = replacement
        with self.assertRaisesRegex(dc.CheckError, "identity or format changed"):
            dc.investigate_setup(device, cfg, probe, ui)

    def test_safe_reinvestigation_invalidates_approval(self):
        ui, out = self.ui()
        device = dc.simulated_device("sata-hdd")
        cfg = dc.Config(approved_plan_digest="old", expect_serial=device.serial)
        probe = mock.Mock()
        probe.discover.return_value = dataclasses.replace(device)
        self.assertEqual(dc.investigate_setup(device, cfg, probe, ui).identity(), device.identity())
        self.assertEqual(cfg.approved_plan_digest, "")
        probe.discover.assert_called_once_with(device.path, verbose=True)

    def test_restricted_interactive_target_reaches_review_not_old_early_exit(self):
        ui, out = self.ui()
        def answer(label, default="", *args, **kwargs):
            if label.startswith(("Start this procedure", "Collect the diagnostic")):
                return "no"
            if label.startswith("Brand/OEM"):
                return "unknown"
            return default
        with mock.patch.object(ui, "question", side_effect=answer), mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("No real subprocess in simulation")):
            code = dc._run_main(["--simulate", "usb-limited", "--interactive", "--no-log"], ui)
        self.assertEqual(code, 130)
        self.assertIn("Procedure for this drive", out.getvalue())
        self.assertIn("Declined", out.getvalue())

    def test_required_missing_read_plan_is_not_labelled_information_only(self):
        ui, out = self.ui()
        device, cfg = dc.simulated_device("sata-hdd"), dc.Config(step_overrides={"zero": "off"})
        policy = dc.derive_policy(device, cfg)
        dc.print_plan(device, cfg, policy, dc.build_plan(device, cfg, policy), ui)
        self.assertIn("Sector format, PI and security/encryption configuration", out.getvalue())
        self.assertIn("Required zero", out.getvalue())
        self.assertNotIn("Information collection only", out.getvalue())

    def test_bold_command_role_and_raw_native_preservation(self):
        out = io.StringIO()
        ui = dc.UI("always", out)
        ui.say("$ dd if=/dev/SYNTHETIC of=/dev/null")
        self.assertIn("\x1b[1;36m$ dd", out.getvalue())
        out.seek(0); out.truncate(0)
        native = "MODEL: FAILED-SMART-NAME\nunchanged raw evidence\n"
        ui.raw(native)
        self.assertEqual(out.getvalue(), native)


if __name__ == "__main__":
    unittest.main()
