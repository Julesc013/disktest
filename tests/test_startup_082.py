"""Opening-screen contracts, using synthetic devices and captured terminal text."""
import copy
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from disktest import constants
from disktest import models
from disktest import operator_review
from disktest import plan_model
from disktest import simulation
from disktest import terminal_ui
from disktest import text_formatting



ROOT = Path(__file__).resolve().parents[1]


class StartupTests(unittest.TestCase):
    def menu(self, answers, config=None, width=80, color="never", scenario="sata-hdd"):
        config = config or models.Config()
        stream = io.StringIO()
        ui = terminal_ui.UI(color=color, stream=stream)
        prompts = []
        supplied = iter(answers)

        def answer(prompt):
            prompts.append(prompt)
            return next(supplied)

        with mock.patch.dict(os.environ, {"COLUMNS": str(width), "LINES": "24"}), \
                mock.patch("builtins.input", side_effect=answer):
            operator_review.settings_menu(config, simulation.SimRunner(scenario).device, ui)
        return config, stream.getvalue(), prompts

    def test_enter_returns_to_plan_without_changing_any_setting_or_authority(self):
        config = models.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="existing-approval")
        original = copy.deepcopy(config)
        config, output, prompts = self.menu([""], config)
        self.assertEqual(config, original)
        self.assertEqual(prompts, ["Option group [Back]: "])
        self.assertRegex(output, r"(?m)^\s+0\s+Back to Review\s*$")
        self.assertNotRegex(output, r"Back to Review\s+Enter")
        self.assertNotIn("8 Return", output)

    def test_three_group_actions_are_visible_and_menu_fits_80_by_24(self):
        for scenario in ("sata-hdd", "sata-ssd", "hpe-hdd", "hpe-unknown-defects", "hpe-ssd"):
            with self.subTest(scenario=scenario):
                _, output, prompts = self.menu(["0"], scenario=scenario)
                expected = ["1", "2", "3", "0"]
                self.assertEqual(re.findall(r"^\s+(\d+)\s+", output, re.M), expected)
                for heading in ("Test coverage", "Run behaviour", "Display and recording", "Advanced"):
                    self.assertIn(heading, output)
                self.assertLessEqual(len(output.splitlines()) + len(prompts), 24)

    def test_coverage_change_requires_a_fresh_order_check_and_start_approval(self):
        config = models.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="existing-approval")
        config, output, _ = self.menu(["1", "2", "32MiB", "0", "0"], config)
        self.assertEqual(config.sample_bytes, 32 * constants.MIB)
        self.assertEqual(config.job_check, "unknown")
        self.assertFalse(config.allow_destructive)
        self.assertEqual(config.approved_plan_digest, "")
        self.assertIn("Procedure changed", output)

    def test_presentation_change_preserves_the_same_confirmed_procedure(self):
        config = models.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="existing-approval")
        config, _, _ = self.menu(["3", "1", "concise", "0", "0"], config)
        self.assertEqual(config.audit_output, "concise")
        self.assertEqual(config.job_check, "yes")
        self.assertTrue(config.allow_destructive)

    def test_hdd_cannot_enable_ssd_discard_from_the_menu(self):
        device = simulation.simulated_device("sata-hdd")
        rows = operator_review.settings_rows(models.Config(), device, terminal_ui.UI("never", io.StringIO()))["coverage"]
        self.assertNotIn("discard", [item.key for item in rows])
        config, output, _ = self.menu(["1", str(len(rows) + 1), "0", "0"])
        self.assertFalse(config.discard)
        self.assertIn("Choose a displayed option; ? for help.", output)
        self.assertNotIn("Final SSD discard", output)

    def test_menu_wraps_to_terminal_cells_with_or_without_colour(self):
        for width in (20, 40, 80):
            for color in ("always", "never"):
                with self.subTest(width=width, color=color):
                    _, output, _ = self.menu(["0"], width=width, color=color)
                    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
                    self.assertIn("Back", plain)  # redirected menu stays a full logical transcript
                    if color == "always":
                        self.assertIn("\x1b[1;36m", output)
                    else:
                        self.assertNotIn("\x1b", output)

    def test_work_order_uses_labels_and_empty_answer_requires_confirmed_quit(self):
        config = models.Config()
        device = simulation.SimRunner("sata-hdd").device
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=["", "yes"]) as questions:
            accepted = operator_review.audit_job(config, device, plan_model.derive_policy(device, config),
                                    terminal_ui.UI("never", stream))
        output = stream.getvalue()
        self.assertFalse(accepted)
        self.assertEqual(config.job_check, "no")
        for label in ("Order:", "Part:", "System:", "Coverage:"):
            self.assertIn(label, output)
        self.assertNotRegex(output, r"(?m)^\s*[1-4]\. ")
        self.assertIn("Not started", output)
        self.assertTrue(questions.call_args_list[-1].args[0].startswith("Quit this run? [No]"))

    def test_compact_plan_keeps_erasure_scope_and_missing_evidence_visible(self):
        device = simulation.SimRunner("sata-hdd").device
        config = models.Config(step_overrides={"front": "off"})
        policy = plan_model.derive_policy(device, config)
        stream = io.StringIO()
        operator_review.print_plan(device, config, policy, plan_model.build_plan(device, config, policy),
                      terminal_ui.UI("never", stream))
        output = stream.getvalue()
        self.assertIn("Erases existing partitions and data", output)
        self.assertIn("full readback off", output)
        self.assertIn("Required front: OFF", output)
        self.assertIn("cannot PASS without it", output)
        self.assertIn("Sector format, PI and security/encryption", output)

    def test_actual_simulated_start_defaults_to_no_without_running_workload(self):
        run = subprocess.run(
            [sys.executable, str(ROOT / "run.py"), "--simulate", "sata-hdd",
             "--interactive", "--no-log", "--output", "readable", "--color", "never"],
            input="1\nyes\n\nyes\n\nyes\n", text=True, capture_output=True, timeout=20,
            env=dict(os.environ, COLUMNS="80", LINES="24"))
        self.assertEqual(run.returncode, 130, run.stdout + run.stderr)
        self.assertIn("Start this procedure [No]:", run.stdout)
        self.assertIn("Not started — you chose to quit", " ".join(run.stdout.split()))
        self.assertIn("Quit this run? [No]", run.stdout)
        self.assertNotIn("  $ ", run.stdout)

    def test_ssd_finish_summary_tracks_selected_tail_and_discard_operations(self):
        device = simulation.SimRunner("sata-ssd").device
        cases = (
            (models.Config(), True),
            (models.Config(step_overrides={"tail": "off"}), False),
            (models.Config(discard=True), False),
            (models.Config(discard=True, step_overrides={"discard": "off"}), True),
        )
        for config, residue_warning in cases:
            with self.subTest(discard=config.discard, overrides=config.step_overrides):
                policy = plan_model.derive_policy(device, config)
                stream = io.StringIO()
                operator_review.print_plan(device, config, policy, plan_model.build_plan(device, config, policy),
                              terminal_ui.UI("never", stream))
                self.assertEqual("verified tail sample remains" in " ".join(stream.getvalue().split()),
                                 residue_warning)


if __name__ == "__main__":
    unittest.main()
