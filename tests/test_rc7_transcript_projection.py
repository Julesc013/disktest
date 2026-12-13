"""Text-only same-event parity, five separate levels and native listing policy."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from disktest_core import events, journal, journal_setup, models, result_model, simulation, startup_inventory, terminal_ui


class TranscriptProjection(unittest.TestCase):
    def test_same_event_stream_all_twenty_five_sink_choices(self):
        for screen_level in events.DISPLAY_LEVELS:
            for file_level in events.LOG_LEVELS:
                with self.subTest(screen=screen_level, file=file_level), tempfile.TemporaryDirectory() as tmp:
                    log = journal.EvidenceLog(level=file_level, isolated=False)
                    stream = io.StringIO()
                    ui = terminal_ui.UI('never', stream, output=screen_level, log=log, progress='plain')
                    captured = []
                    ui.events.add_sink(captured.append)
                    ui.text('Selected drive SIMULATED', minimum='concise')
                    path = Path(tmp) / 'evidence.log'
                    if file_level != 'none':
                        log.open(path, lambda fd, info: True)
                    ui.text('Approved: test scope', minimum='concise')
                    ui.text('Phase 1 of 2', minimum='normal')
                    ui.command(['fixture', 'literal words'], minimum='verbose')
                    ui.events.start_command('Cfixture', ['fixture', 'literal words'], simulated=True)
                    ui.events.native_bytes('Cfixture', 'stdout', b'Native fixture\n')
                    ui.events.finish_command('Cfixture', {'status': 0, 'simulated': True})
                    ui.transfer(512, 1024, 1, final=True)
                    ui.result('PASS - required checks complete', 'Verified fixture', 'Accept under work order', verdict='PASS')
                    log.close()
                    self.assertEqual(stream.getvalue(), ''.join(events.render_event(e, screen_level) for e in captured))
                    if file_level == 'none':
                        self.assertFalse(path.exists())
                    else:
                        self.assertEqual(path.read_text(), ''.join(events.render_event(e, file_level) for e in captured))
                    if screen_level == file_level and file_level != 'none':
                        self.assertEqual(stream.getvalue(), path.read_text())
                    if screen_level in ('concise', 'normal'):
                        self.assertNotIn('  $ ', stream.getvalue())
                        self.assertEqual(stream.getvalue().count('\nResult\n'), 1)

    def test_long_token_does_not_force_surrounding_prose_to_soft_wrap_midword(self):
        from disktest_core import text_formatting
        token = "/SYNTHETIC/" + "very-long-identifier-" * 7
        reason = "Log destination shares physical backing with the selected drive."
        lines = text_formatting.wrap_cells("Cannot open " + token + " " + reason, 40,
                                           subsequent_indent="  ", preserve_tokens=True)
        self.assertEqual(sum(token in row for row in lines), 1)
        self.assertTrue(all(text_formatting.display_cells(row) <= 40 for row in lines if token not in row))
        self.assertIn(reason, " ".join(" ".join(lines).split()))

    def test_native_columns_and_wide_terminal_have_no_arbitrary_ceiling(self):
        profiles = {'39':'NAME,SIZE', '40':'NAME,SIZE,RO,MOUNTPOINT',
                    '60':'NAME,SIZE,SERIAL,RO,FSTYPE,MOUNTPOINT',
                    '80':'NAME,SIZE,MODEL,SERIAL,RO,PTTYPE,FSTYPE,MOUNTPOINT',
                    '100':'NAME,SIZE,TYPE,MODEL,SERIAL,TRAN,ROTA,RO,FSTYPE,MOUNTPOINT',
                    '120':'NAME,SIZE,TYPE,MODEL,SERIAL,TRAN,ROTA,RO,PTTYPE,FSTYPE,MOUNTPOINTS',
                    '160':'NAME,SIZE,TYPE,MODEL,SERIAL,TRAN,ROTA,RO,PTTYPE,FSTYPE,LOG-SEC,PHY-SEC,MOUNTPOINTS'}
        for width, columns in profiles.items():
            self.assertEqual(startup_inventory.native_listing_candidates(int(width))[0], columns)
        self.assertIn('FSUSE%', startup_inventory.native_listing_candidates(200)[0])
        self.assertEqual(startup_inventory.native_listing_candidates(200), startup_inventory.native_listing_candidates(300))

    def test_identity_filename_and_collision_suffixes(self):
        dev = simulation.simulated_device('sas-short-same-hour')
        with tempfile.TemporaryDirectory() as tmp:
            identity = {'home': tmp, 'route': 'ordinary-user', 'uid': 123, 'gid': 123}
            config = models.Config(brand='DELL', order_ref='qo123456')
            first = Path(journal_setup.target_log_destination('debug', identity, 'fixture', config, dev))
            self.assertEqual(first.parent, Path(tmp))
            self.assertTrue(first.name.startswith('QO123456_DELL_'))
            self.assertIn(dev.serial, first.name)
            self.assertEqual(first.suffix, '.jsonl')
            first.touch()
            second = Path(journal_setup.target_log_destination('debug', identity, 'fixture', config, dev))
            self.assertEqual(second.name, first.stem + '_2.jsonl')
            self.assertTrue(Path(journal_setup.target_log_destination('normal', identity, 'fixture', config, dev)).name.endswith('.log.txt'))

    def test_public_outcomes_do_not_expose_internal_cause_codes_as_verdicts(self):
        for disposition, verdict in (('pass','PASS'),('fail-drive','FAIL'),('stop-local','STOP'),
                                     ('stopped-unsafe','STOP'),('error-connection','DISKTEST ERROR'),('interrupted','DISKTEST ERROR')):
            outcome = result_model.Outcome(disposition=disposition)
            self.assertEqual(result_model.outcome_assessment(outcome).public_verdict.value, verdict)


if __name__ == '__main__':
    unittest.main()
