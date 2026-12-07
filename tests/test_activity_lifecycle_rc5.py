"""Combined current-actor and stage lifecycle evidence, no physical I/O."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

from disktest_core import command_runner, events, status_board, terminal_ui

ROOT = Path(__file__).resolve().parents[1]


class ActivityLifecycleTests(unittest.TestCase):
    def test_actual_bounded_local_worker_status_is_observed_and_removed_on_settlement(self):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = command_runner.Runner(ui, heartbeat=.1)
        records = []
        ui.events.add_sink(lambda event: records.append(event.as_dict()))
        def callback():
            time.sleep(.35)
            return {"ordinary_fixture": True}
        self.assertEqual(runner.local_io("Disposable bounded observation", callback, timeout=2),
                         {"ordinary_fixture": True})
        boards = [r["payload"] for r in records if r["kind"] == "activity.snapshot"]
        self.assertTrue(boards)
        local = next(actor for actor in boards[0]["additional_actors"] if actor["kind"] == "Local I/O")
        self.assertGreater(local["pid"], 0)
        self.assertIn("result pending", local["state"])
        self.assertFalse(boards[0]["coverage_validated"] or boards[0]["hardware_quiescence_established"])
        self.assertIsNone(runner.internal_actor)
        self.assertFalse(status_board.snapshot(runner)["additional_actors"])
        self.assertEqual(len([r for r in records if r["kind"] == "internal_io.terminal"]), 1)

    def test_firmware_and_advisory_are_distinct_and_verbose_projection_not_duplicated(self):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = command_runner.Runner(ui)
        runner.set_firmware_actor("Existing firmware test", "observed running; cannot suspend firmware", "fixture state")
        runner.advisory_actor = {"kind": "Advisory provider", "label": "fixture", "state": "unresolved",
                                "activity_id": "Cfixture", "pid": None}
        board = status_board.snapshot(runner, primary_present=True)
        self.assertEqual([actor["kind"] for actor in board["additional_actors"]], ["Advisory provider", "Firmware"])
        event = ui.event("activity.snapshot", board)
        verbose = events.render_event(event, "verbose")
        self.assertEqual(verbose.count("  Firmware:"), 1)
        self.assertEqual(verbose.count("  Advisory provider:"), 1)
        self.assertIn("no coverage or hardware quiescence", verbose)
        self.assertFalse(json.loads(events.render_event(event, "debug"))["payload"]["hardware_quiescence_established"])
        runner.set_firmware_actor("Existing firmware test", "idle", active=False)
        self.assertIsNone(runner.firmware_actor)
        self.assertEqual(status_board.snapshot(runner)["additional_actors"][0]["state"], "unresolved")

    def test_actual_synthetic_cli_every_attempt_has_one_terminal_and_conditional_not_attempted(self):
        for scenario in ("sas-hdd", "identity-change"):
            with self.subTest(scenario=scenario):
                run = subprocess.run([sys.executable, "-B", str(ROOT / "disktest.py"),
                    "--simulate", scenario, "--job-checked", "--allow-destructive", "--yes",
                    "--output", "debug", "--no-log"], text=True, capture_output=True, timeout=30)
                records = [json.loads(line) for line in run.stdout.splitlines()]
                starts = [r["payload"] for r in records if r["kind"] == "stage.start"]
                terminals = [r["payload"] for r in records if r["kind"] == "stage.terminal"]
                self.assertTrue(starts and terminals, run.stderr)
                self.assertEqual(len({r["key"] for r in terminals}), len(terminals))
                self.assertEqual({r["key"] for r in starts}, {r["key"] for r in terminals if r["attempted"]})
                self.assertTrue(all(r["simulated"] for r in starts + terminals))
                if scenario == "sas-hdd":
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertTrue(any(r["status"] == "NOT NEEDED" and not r["attempted"] for r in terminals))
                else:
                    self.assertNotEqual(run.returncode, 0)
                    self.assertTrue(any(r["status"] in ("STOPPED", "INTERRUPTED") for r in terminals))


if __name__ == "__main__":
    unittest.main()
