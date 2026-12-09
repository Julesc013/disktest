"""Actual protected journal lifecycle on owned temporary files, no device I/O."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from disktest_core import journal, journal_setup, log_backing, models, runtime_errors, simulation, terminal_ui


class RecordingSegments(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='disktest-segments-')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.ui = terminal_ui.UI('never', io.StringIO(), log=journal.EvidenceLog(level='none'))
        self.ui.log.discard()
        self.config = models.Config(simulate='sata-ssd', interactive=True, log_level='none', log_setup_done=True)
        self.runner = simulation.SimRunner('sata-ssd', self.ui)
        self.addCleanup(lambda: self.ui.log.close() if self.ui.log and not self.ui.log.closed else None)
        self.guard = mock.patch.object(log_backing, 'log_directory_guard', return_value={'fstype': 'simulation', 'volatile': False})
        self.guard.start()
        self.addCleanup(self.guard.stop)
        proposed = mock.patch.object(journal_setup, 'default_log_destination', return_value=str(self.root / 'proposed.log'))
        proposed.start()
        self.addCleanup(proposed.stop)

    def select(self, *answers):
        with mock.patch('builtins.input', side_effect=list(answers)):
            journal_setup.enable_recording(self.config, self.runner.device, self.ui, self.runner)

    def test_none_summary_full_none_full_and_segment_bounds(self):
        self.ui.record('earlier screen-only marker\n')
        summary, debug, second = (self.root / name for name in ('summary.log', 'debug.jsonl', 'second.jsonl'))
        self.select('concise', str(summary))
        first = self.ui.log
        self.ui.record('summary marker\n')
        self.select('debug', str(debug))
        self.assertTrue(first.closed_cleanly)
        first_bytes = summary.read_bytes()
        self.assertIn(b'summary marker', first_bytes)
        self.assertNotIn(b'earlier screen-only marker', first_bytes)
        self.ui.record('debug marker\n')
        current = self.ui.log
        self.select('debug')  # Same active level is an actual no-op.
        self.assertIs(self.ui.log, current)
        self.select('none')
        self.assertTrue(current.closed_cleanly)
        records = [json.loads(line) for line in debug.read_text().splitlines()]
        opened = next(row for row in records if row['kind'] == 'journal.open')
        boundary = next(row for row in records if row['kind'] == 'journal.capture_boundary')
        self.assertEqual(boundary['payload']['previous_level'], 'concise')
        self.assertEqual(boundary['payload']['previous_last_synchronized_sequence'], first.last_synchronized_sequence)
        self.assertEqual(opened['payload']['segment_start_sequence'], records[0]['sequence'])
        self.assertEqual(opened['payload']['first_retained_sequence'], records[0]['sequence'])
        self.assertEqual(records[-1]['kind'], 'journal.close')
        self.assertTrue(self.ui.log.discarded)
        self.assertFalse(self.ui.log.active)
        self.ui.record('omitted marker\n')
        self.select('verbose', str(second))
        self.ui.record('new segment marker\n')
        self.assertTrue(self.ui.log.close())
        self.assertEqual(summary.read_bytes(), first_bytes)
        self.assertNotIn(b'earlier screen-only marker', debug.read_bytes())
        self.assertNotIn(b'omitted marker', second.read_bytes())
        self.assertIn(b'new segment marker', second.read_bytes())
        self.assertIn(b'previous last synchronized sequence', second.read_bytes())
        self.assertNotIn(b'previous_last_synchronized_sequence', second.read_bytes())
        self.assertEqual(set(p.name for p in self.root.iterdir()), {'summary.log', 'debug.jsonl', 'second.jsonl'})

    def test_startup_collision_displays_destination_not_drive_action(self):
        occupied = self.root / "existing"
        occupied.write_bytes(b"untouched")
        self.config.log_level = "debug"
        self.config.log_explicit = False
        self.config.log_setup_done = False
        self.ui.log = journal.EvidenceLog()
        with mock.patch("builtins.input", side_effect=["debug", str(occupied), "none"]):
            journal_setup.configure_logging(self.config, self.runner.device, self.ui, self.runner)
        output = self.ui.stream.getvalue()
        self.assertIn("Change destination", output)
        self.assertIn("No activity file", output)
        self.assertNotIn("Change drive", output)
        self.assertEqual(occupied.read_bytes(), b"untouched")
        self.assertEqual(self.config.log_origin, "explicit setup opt-out")
        self.assertEqual(self.config._selection_origins["log_level"], "editor")
        self.assertFalse(self.ui.log.active)

    def test_back_and_unresolved_actor_do_not_replace_current_segment(self):
        path = self.root / 'existing.jsonl'
        replacement = self.root / 'replacement.log'
        self.select('debug', str(path))
        old = self.ui.log
        self.select('verbose', 'back')
        self.assertIs(self.ui.log, old)
        self.assertTrue(old.active)
        self.assertFalse(replacement.exists())
        self.runner.advisory_actor = {'state': 'unresolved', 'label': 'fixture', 'kind': 'Advisory provider'}
        with self.assertRaisesRegex(runtime_errors.CheckError, 'custody is unresolved'):
            self.select('verbose', str(replacement))
        self.assertIs(self.ui.log, old)
        self.assertFalse(replacement.exists())
        self.runner.advisory_actor = None

    def test_failed_previous_close_blocks_new_segment_and_native_work(self):
        path = self.root / 'existing.jsonl'
        replacement = self.root / 'replacement.log'
        self.select('debug', str(path))
        old = self.ui.log
        with mock.patch.object(old, 'close', return_value=False), self.assertRaisesRegex(runtime_errors.CheckError, 'did not finalize'):
            self.select('verbose', str(replacement))
        self.assertIs(self.ui.log, old)
        self.assertFalse(replacement.exists())
        self.assertIn('no new segment or work is permitted', self.runner.blocked_reason)
        with self.assertRaises(runtime_errors.CheckError):
            self.runner.run(['dd', '--version'])  # Synthetic runner only; no command is permitted.


if __name__ == '__main__':
    unittest.main()
