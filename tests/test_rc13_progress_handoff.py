"""T13-12: actual PTY redraw between principal-worker and helper events."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from disktest import terminal_ui, events, journal
from support.display import Terminal


class StageProgressHandoff(unittest.TestCase):
    def test_revalidation_does_not_retain_progress_between_surface_checkpoints(self):
        output = io.StringIO()
        ui = terminal_ui.UI("never", output, progress="plain")
        ui.events.bind_target("approved")
        ui.event("stage.start", {"key": "read", "title": "Full read", "index": 1, "total": 1,
                                 "surface_total": 8192, "surface_logical": 512})
        ui.event("surface.traversal", {"cycle": 1, "cycles": 1, "planned_bytes": 8192,
                                     "seconds": 0, "active_seconds": 0}, "debug")
        for offset in range(0, 4096, 512):
            ui.event("coverage.accepted", {"step": "read", "kind": "read",
                                           "range_start": offset, "range_bytes": 512})
            ui.events.bind_target("linux-inquiry")
            ui.events.bind_target("approved")
        self.assertNotIn("%", output.getvalue())
        ui.event("surface.pause", {"stage": "read"}, "debug")
        self.assertEqual(output.getvalue().count("50.0%"), 1)
        ui.events.bind_target("approved")
        self.assertEqual(output.getvalue().count("50.0%"), 1)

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

    def test_separate_debug_and_plain_projections_keep_same_confirmed_fact(self):
        for level in ("concise", "normal", "verbose", "debug"):
            with self.subTest(level=level), patch.dict(os.environ, {"TERM": "xterm-256color"}):
                machine = io.StringIO()
                ui = terminal_ui.UI("never", machine, output=level, progress="plain" if level != "debug" else "auto")
                terminal = None
                if level == "debug":
                    terminal = Terminal(100)
                    self.addCleanup(terminal.close)
                    ui.control_stream = terminal.stream
                records = []
                ui.events.add_sink(lambda event: records.append(event.as_dict()))
                ui.events.bind_target("synthetic")
                ui.event("stage.start", {"key": "read", "title": "Full read", "index": 1, "total": 1,
                                         "surface_total": 8192, "surface_logical": 512})
                ui.event("surface.traversal", {"cycle": 1, "cycles": 1, "planned_bytes": 8192,
                                             "seconds": 0, "active_seconds": 0}, "debug")
                ui.event("coverage.accepted", {"step": "read", "kind": "read", "range_start": 0, "range_bytes": 4096})
                if terminal:
                    terminal.read()
                    terminal.resize(52)
                ui.say("Checking drive")
                if terminal:
                    self.assertIn("50.0%", terminal.read().split("\n")[-1])
                    terminal.resize(100)
                ui.finish_progress(retain_stage=True)
                if terminal:
                    self.assertIn("50.0%", terminal.read().split("\n")[-1])
                ui.event("coverage.invalidated", {"step": "read", "kind": "read", "range_start": 2048, "range_bytes": 2048})
                if terminal:
                    self.assertIn("25.0%", terminal.read().split("\n")[-1])
                ui.event("surface.pause", {"stage": "read"}, "debug")
                ui.finish_progress()
                ui.say("Paused")
                if terminal:
                    self.assertNotIn("25.0%", terminal.read().split("\n")[-1])
                ui.event("surface.resume", {"stage": "read", "accepted_control": "resume"}, "debug")
                if terminal:
                    self.assertIn("25.0%", terminal.read().split("\n")[-1])
                ui.event("stage.terminal", {"key": "read", "title": "Full read", "attempted": True,
                                           "status": "STOPPED", "elapsed": 1})
                self.assertNotIn("\x1b", machine.getvalue())
                self.assertEqual(sum(row["kind"] == "coverage.accepted" for row in records), 1)
                self.assertEqual(sum(row["kind"] == "coverage.invalidated" for row in records), 1)
                if terminal:
                    self.assertEqual([json.loads(line) for line in machine.getvalue().splitlines()], records)
                    self.assertIn("2 KiB / 8 KiB confirmed", terminal.read())
                else:
                    self.assertEqual(machine.getvalue(), "".join(events.project_events(records, level)))
                    self.assertEqual(machine.getvalue().count("2 KiB / 8 KiB confirmed"), 1)

    def test_handoff_keeps_exact_semantic_log_and_export_across_all_sink_pairs(self):
        for history in events.LOG_HISTORY_MODES:
            for display in events.DISPLAY_LEVELS:
                for level in events.LOG_LEVELS:
                    with self.subTest(history=history, display=display, level=level), tempfile.TemporaryDirectory() as tmp:
                        log = journal.EvidenceLog(level=level, isolated=False, history=history)
                        path = Path(tmp) / "operator.log"
                        output = io.StringIO()
                        ui = terminal_ui.UI("never", output, output=display, log=log, progress="plain")
                        records = []
                        ui.events.add_sink(lambda event: records.append(event.as_dict()))
                        if level != "none":
                            log.open(path, lambda _fd, _info: True)
                        ui.events.bind_target("synthetic")
                        ui.event("stage.start", {"key": "read", "title": "Full read", "index": 1, "total": 1,
                                                 "surface_total": 8192, "surface_logical": 512})
                        ui.event("surface.traversal", {"cycle": 1, "cycles": 1, "planned_bytes": 8192,
                                                     "seconds": 0, "active_seconds": 0}, "debug")
                        ui.event("coverage.accepted", {"step": "read", "kind": "read", "range_start": 0, "range_bytes": 4096})
                        ui.say("Checking drive")
                        ui.finish_progress(retain_stage=True)
                        ui.event("coverage.invalidated", {"step": "read", "kind": "read", "range_start": 2048, "range_bytes": 2048})
                        ui.event("surface.pause", {"stage": "read"}, "debug")
                        ui.finish_progress()
                        ui.event("surface.resume", {"stage": "read", "accepted_control": "resume"}, "debug")
                        ui.event("stage.terminal", {"key": "read", "title": "Full read", "attempted": True,
                                                   "status": "STOPPED", "elapsed": 1})
                        log.close()
                        self.assertEqual(output.getvalue(), "".join(events.project_events(records, display)))
                        if level == "none":
                            self.assertFalse(path.exists())
                        else:
                            text = path.read_text(encoding="utf-8")
                            self.assertEqual(text, "".join(events.project_events(records, level, history)))
                            self.assertNotIn("\x1b", text)
                            if level != "debug":
                                self.assertEqual(text.count("2 KiB / 8 KiB confirmed"), 1)
                            else:
                                self.assertEqual(sum(json.loads(line)["kind"] == "coverage.accepted" for line in text.splitlines()), 1)
                                self.assertEqual(sum(json.loads(line)["kind"] == "coverage.invalidated" for line in text.splitlines()), 1)
