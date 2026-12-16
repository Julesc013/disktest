"""T13-12: actual PTY redraw between principal-worker and helper events."""
import os
import unittest
from unittest.mock import patch

from disktest import terminal_ui, events
from support.display import Terminal


class StageProgressHandoff(unittest.TestCase):
    def test_stage_row_survives_durable_lines_and_helper_completion(self):
        for level in ("concise", "normal", "verbose"):
            with self.subTest(level=level), patch.dict(os.environ, {"TERM": "xterm-256color"}):
                terminal = Terminal(100)
                self.addCleanup(terminal.close)
                ui = terminal_ui.UI("never", terminal.stream, output=level)
                records = []
                ui.events.add_sink(lambda event: records.append(event.as_dict()))
                ui.events.bind_target("synthetic")
                ui.event("stage.start", {"key": "read", "title": "Full read", "index": 1, "total": 1,
                                     "surface_total": 8192, "surface_logical": 512})
                ui.event("surface.traversal", {"cycle": 1, "cycles": 1, "planned_bytes": 8192,
                                         "seconds": 0, "active_seconds": 0}, "debug")
                ui.event("coverage.accepted", {"step": "read", "kind": "read",
                                         "range_start": 0, "range_bytes": 4096})
                terminal.read()
                ui.say("Checking drive", "WARN")
                after_notice = terminal.read()
                self.assertIn("Checking drive", after_notice)
                self.assertIn("50.0%", after_notice.split("\n")[-1])
                count = len(records)
                ui.finish_progress(retain_stage=True)
                self.assertTrue(ui._progress_active)
                self.assertIn("50.0%", terminal.read().split("\n")[-1])
                # Restoring a cursor row is not a second proof or event.
                self.assertEqual(len(records), count)
                ui.event("coverage.invalidated", {"step": "read", "kind": "read",
                                         "range_start": 2048, "range_bytes": 2048})
                self.assertIn("25.0%", terminal.read().split("\n")[-1])
                ui.event("surface.pause", {"stage": "read"}, "debug")
                ui.finish_progress()
                ui.say("Paused")
                self.assertFalse(ui._progress_active)
                self.assertNotIn("25.0%", terminal.read().split("\n")[-1])
                ui.event("surface.resume", {"stage": "read", "accepted_control": "resume"}, "debug")
                self.assertIn("25.0%", terminal.read().split("\n")[-1])
                ui.event("stage.terminal", {"key": "read", "title": "Full read", "attempted": True,
                                           "status": "STOPPED", "elapsed": 1})
                self.assertFalse(ui._progress_active)
                ui.say("Next")
                self.assertNotIn("25.0%", terminal.read().split("\n")[-1])
                # Canonical human projection contains no terminal escapes.
                self.assertNotIn("\x1b", "".join(events.project_events(records, level)))
