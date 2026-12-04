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

from test_foundation import dc


ROOT = Path(__file__).resolve().parents[1]


class StartupTests(unittest.TestCase):
    def menu(self, answers, config=None, width=80, color="never", scenario="sata-hdd"):
        config = config or dc.Config()
        stream = io.StringIO()
        ui = dc.UI(color=color, stream=stream)
        prompts = []
        supplied = iter(answers)

        def answer(prompt):
            prompts.append(prompt)
            return next(supplied)

        with mock.patch.dict(os.environ, {"COLUMNS": str(width), "LINES": "24"}), \
                mock.patch("builtins.input", side_effect=answer):
            dc.settings_menu(config, dc.SimRunner(scenario).device, ui)
        return config, stream.getvalue(), prompts

    def test_enter_returns_to_plan_without_changing_any_setting_or_authority(self):
        config = dc.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="existing-approval")
        original = copy.deepcopy(config)
        config, output, prompts = self.menu([""], config)
        self.assertEqual(config, original)
        self.assertEqual(prompts, ["Setting [0]: "])
        self.assertRegex(output, r"0\s+Return to plan\s+Enter")
        self.assertNotIn("8 Return", output)

    def test_group_headings_are_not_numbered_and_menu_fits_80_by_24(self):
        for scenario in ("sata-hdd", "sata-ssd", "hpe-hdd", "hpe-unknown-defects", "hpe-ssd"):
            with self.subTest(scenario=scenario):
                _, output, prompts = self.menu(["0"], scenario=scenario)
                expected = [str(n) for n in range(1, 14)
                            if n != 5 or scenario in ("sata-ssd", "hpe-unknown-defects", "hpe-ssd")] + ["0"]
                self.assertEqual(re.findall(r"^\s+(\d+)\s+", output, re.M), expected)
                self.assertEqual("Final SSD discard" in output, scenario in ("sata-ssd", "hpe-unknown-defects", "hpe-ssd"))
                for heading in ("TEST COVERAGE", "RUN CONTROLS", "OUTPUT"):
                    self.assertIn("\n" + heading + "\n", output)
                self.assertLessEqual(len(output.splitlines()) + len(prompts), 24)

    def test_coverage_change_requires_a_fresh_order_check_and_start_approval(self):
        config = dc.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="existing-approval")
        config, output, _ = self.menu(["2", "32MiB", "0"], config)
        self.assertEqual(config.sample_bytes, 32 * dc.MIB)
        self.assertEqual(config.job_check, "unknown")
        self.assertFalse(config.allow_destructive)
        self.assertEqual(config.approved_plan_digest, "")
        self.assertIn("Procedure changed", output)

    def test_presentation_change_preserves_the_same_confirmed_procedure(self):
        config = dc.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="existing-approval")
        config, _, _ = self.menu(["11", "readable", "0"], config)
        self.assertEqual(config.audit_output, "readable")
        self.assertEqual(config.job_check, "yes")
        self.assertTrue(config.allow_destructive)

    def test_hdd_cannot_enable_ssd_discard_from_the_menu(self):
        config, output, _ = self.menu(["5", "0"])
        self.assertFalse(config.discard)
        self.assertIn("requires an eligible SSD", output)

    def test_menu_wraps_to_terminal_cells_with_or_without_colour(self):
        for width in (20, 40, 80):
            for color in ("always", "never"):
                with self.subTest(width=width, color=color):
                    _, output, _ = self.menu(["0"], width=width, color=color)
                    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
                    self.assertTrue(all(dc.display_cells(line) <= width
                                        for line in plain.splitlines()))
                    if color == "always":
                        self.assertIn("\x1b[1;36m", output)
                    else:
                        self.assertNotIn("\x1b", output)

    def test_work_order_uses_labels_and_empty_answer_requires_confirmed_quit(self):
        config = dc.Config()
        device = dc.SimRunner("sata-hdd").device
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=["", "yes"]) as questions:
            accepted = dc.audit_job(config, device, dc.derive_policy(device, config),
                                    dc.UI("never", stream))
        output = stream.getvalue()
        self.assertFalse(accepted)
        self.assertEqual(config.job_check, "no")
        for label in ("Order:", "Part:", "System:", "Coverage:"):
            self.assertIn(label, output)
        self.assertNotRegex(output, r"(?m)^\s*[1-4]\. ")
        self.assertIn("Not started", output)
        self.assertTrue(questions.call_args_list[-1].args[0].startswith("Quit this run? [Yes / No (Enter)]"))

    def test_compact_plan_keeps_erasure_scope_and_missing_evidence_visible(self):
        device = dc.SimRunner("sata-hdd").device
        config = dc.Config(step_overrides={"front": "off"})
        policy = dc.derive_policy(device, config)
        stream = io.StringIO()
        dc.print_plan(device, config, policy, dc.build_plan(device, config, policy),
                      dc.UI("never", stream))
        output = stream.getvalue()
        self.assertIn("Erases existing partitions and data", output)
        self.assertIn("full readback off", output)
        self.assertIn("Required front: OFF", output)
        self.assertIn("cannot PASS without it", output)
        self.assertIn("Sector format, PI and security/encryption", output)

    def test_actual_simulated_start_defaults_to_no_without_running_workload(self):
        run = subprocess.run(
            [sys.executable, str(ROOT / "disktest.py"), "--simulate", "sata-hdd",
             "--interactive", "--no-log", "--output", "readable", "--color", "never"],
            input="\nyes\n\nyes\n\nyes\n", text=True, capture_output=True, timeout=20,
            env=dict(os.environ, COLUMNS="80", LINES="24"))
        self.assertEqual(run.returncode, 130, run.stdout + run.stderr)
        self.assertIn("Start this procedure [Yes / No (Enter)]:", run.stdout)
        self.assertIn("Not started — you chose to quit", " ".join(run.stdout.split()))
        self.assertIn("Quit this run? [Yes / No (Enter)]", run.stdout)
        self.assertNotIn("CMD [SYNTHETIC]", run.stdout)

    def test_ssd_finish_summary_tracks_selected_tail_and_discard_operations(self):
        device = dc.SimRunner("sata-ssd").device
        cases = (
            (dc.Config(), True),
            (dc.Config(step_overrides={"tail": "off"}), False),
            (dc.Config(discard=True), False),
            (dc.Config(discard=True, step_overrides={"discard": "off"}), True),
        )
        for config, residue_warning in cases:
            with self.subTest(discard=config.discard, overrides=config.step_overrides):
                policy = dc.derive_policy(device, config)
                stream = io.StringIO()
                dc.print_plan(device, config, policy, dc.build_plan(device, config, policy),
                              dc.UI("never", stream))
                self.assertEqual("verified tail sample remains" in " ".join(stream.getvalue().split()),
                                 residue_warning)


if __name__ == "__main__":
    unittest.main()
