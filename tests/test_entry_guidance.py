"""Source and installer help should be useful before requesting a target."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class EntryGuidance(unittest.TestCase):
    def help_text(self, entry, width=80):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = dict(os.environ, COLUMNS=str(width), HOME=temporary, XDG_STATE_HOME=str(root/"state"),
                       XDG_CONFIG_HOME=str(root/"config"), NO_COLOR="1")
            result = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT/entry), "--help"],
                                    cwd=root, env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(root.iterdir()), [])
            return result.stdout

    def test_safe_trial_and_write_warning_precede_options(self):
        for width in (60, 80, 132):
            with self.subTest(width=width):
                lines = self.help_text("run.py", width).splitlines()
                first = " ".join(" ".join(lines[:16]).split())
                self.assertIn("--simulate sata-hdd --interactive --no-log", first)
                self.assertIn("erase data", first)
                self.assertIn("--plan-only", first)
                self.assertIn("--doctor", first)
                self.assertNotIn("--allow-destructive", first)

    def test_groups_keep_reference_and_retire_old_result_language(self):
        help_text = self.help_text("run.py")
        for section in ("Drive and work order", "Required identity", "Approval and review",
                        "Procedure and coverage", "Recovery and supervision", "Output and evidence"):
            self.assertIn(section, help_text)
        self.assertIn("--simulate SCENARIO", help_text)
        self.assertIn("--list-scenarios", help_text)
        self.assertIn("--expect-serial", help_text)
        self.assertNotIn("mismatch holds", help_text)
        self.assertIn("Private Debug remains on", " ".join(help_text.split()))

    def test_installer_leads_with_preview_and_has_no_implicit_consent(self):
        lines = self.help_text("install.py").splitlines()
        first = " ".join(" ".join(lines[:12]).split())
        self.assertIn("setup --scope user", first)
        self.assertIn("preview", first)
        self.assertIn("APPLY", first)
        self.assertIn("status", first)
        self.assertNotIn("--apply", first)


class SimulationGuidance(unittest.TestCase):
    """The last screen may be the only part of a saved terminal buffer."""

    def test_normal_review_distinguishes_selected_limits_from_inactive_correction_settings(self):
        for options in ([], ["--fault-regions", "32", "--fault-rounds", "0"], ["--recovery", "ask"]):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as temporary:
                env = dict(os.environ, HOME=temporary, XDG_STATE_HOME=temporary, XDG_CONFIG_HOME=temporary)
                result = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"),
                    "--simulate", "sata-hdd", "--plan-only", "--no-log", "--color", "never", *options],
                    cwd=temporary, env=env, text=True, capture_output=True, timeout=40)
                self.assertEqual(result.returncode, 0, result.stderr)
                text = " ".join(result.stdout.split())
                self.assertIn("Local correction attempts per incident: 0", text)
                self.assertNotIn("local write rounds", text)
                self.assertIn("Read investigation", text)
                if options:
                    self.assertIn("regions=32", text)
                    self.assertIn("rounds=0" if "0" in options else "rounds=10", text)
                else:
                    self.assertNotIn("32 regions", text)
                    self.assertIn("No default queue or region cutoff", text)

    def test_terminal_decision_and_history_retain_simulation_scope(self):
        for scenario, code, verdict in (("sata-hdd", 0, "PASS"), ("ata-pending", 2, "FAIL")):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                env = dict(os.environ, HOME=temporary, XDG_STATE_HOME=str(root / "state"),
                           XDG_CONFIG_HOME=str(root / "config"), NO_COLOR="1")
                report = root / "demo.json"
                def run(*args):
                    return subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"), *args],
                                          cwd=root, env=env, text=True, capture_output=True, timeout=60)
                completed = run("--simulate", scenario, "--yes", "--job-checked", "--allow-destructive",
                                "--no-log", "--color", "never", "--report", str(report))
                self.assertEqual(completed.returncode, code, completed.stderr)
                job, = root.rglob("*.job.jsonl")
                inspected = run("job", "inspect", str(job), "--json", "--no-log")
                self.assertEqual(inspected.returncode, 0, inspected.stderr)
                decision = json.loads(inspected.stdout)["decision"]
                self.assertTrue(json.loads(report.read_text())["simulated"])
                self.assertEqual(decision["card"]["verdict"], verdict)
                card = completed.stdout.rsplit("\nResult\n", 1)[-1]
                self.assertIn(decision["decision_id"], card)
                self.assertIn("Target: SIMULATION", card)
                self.assertTrue(decision["card"]["target"].startswith("SIMULATION"))
                self.assertIn("No real drive", decision["card"]["next_action"])
                self.assertIn(decision["card"]["next_action"], card)
                self.assertNotIn("Return to stock", card)
                self.assertNotIn("Keep this drive out of service", card)

    def test_recorded_success_contracts_require_the_scoped_target_and_action(self):
        mapping = json.loads((ROOT / "docs/0.9.0/rc10/screen-evidence.json").read_text(encoding="utf-8"))
        success, = [row for row in mapping["screens"] if row["screen_id"] == "S64"]
        for kind in ("hdd", "ssd"):
            with self.subTest(kind=kind):
                frame, = [item for item in success["evidence"] if item["case"] == kind + "-success-recorded"]
                tokens = frame["tokens"]
                self.assertIn("Target: SIMULATION | /dev/sdz | SIM-SATA-" + kind.upper(), tokens)
                self.assertTrue(any(token.startswith("Next: No real drive was tested") for token in tokens))
                self.assertIn("Coverage:", tokens)
                self.assertIn("Decision ID:", tokens)
                self.assertEqual(len(tokens), len(set(tokens)))
