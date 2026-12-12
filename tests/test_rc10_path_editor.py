"""RC10 path settings through operator review; no target I/O."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from disktest_core import journal, models, operator_review, plan_model, simulation, terminal_ui
from test_ui_09 import QuestionPTY


class RC10PathEditorTests(unittest.TestCase):
    def setUp(self):
        self.device = simulation.simulated_device('sata-hdd')
        self.stream = io.StringIO()
        self.ui = terminal_ui.UI('never', self.stream)
        self.config = models.Config(simulate='sata-hdd', log_level='none')

    def test_four_directories_reachable_in_display_option_group(self):
        rows = operator_review.settings_rows(self.config, self.device, self.ui)['display']
        self.assertIn('directories', [row.key for row in rows])
        # Existing display menu order is preserved; route through actual
        # Option group / Setting and the visible numbered submenu.
        with mock.patch('builtins.input', side_effect=[
                '3', str(len(rows)), '1', '/SYNTHETIC/operator',
                '0', '0', '0']):
            operator_review.settings_menu(self.config, self.device, self.ui)
        self.assertEqual(self.config.operator_log_dir, '/SYNTHETIC/operator')
        self.assertEqual(self.config.log_level, 'none')
        self.assertFalse(self.config.allow_destructive)
        for label in ('Operator activity directory', 'Private Debug directory',
                      'Durable job-state directory', 'Qualification report directory'):
            self.assertIn(label, self.stream.getvalue())

    def test_explicit_default_resets_path_without_enabling_activity(self):
        self.config.operator_log_dir = '/SYNTHETIC/previous'
        def answer(_label, _default, _choices, validator, **_kw):
            return validator('default')
        with mock.patch.object(self.ui, 'question', side_effect=answer):
            self.assertTrue(operator_review.edit_setting(self.config, 'operator_log_dir', self.device, self.ui))
        self.assertEqual(self.config.operator_log_dir, '')
        self.assertEqual(self.config.log_level, 'none')

    def test_open_private_debug_cannot_be_relocated_by_editor(self):
        with tempfile.TemporaryDirectory() as temp:
            internal = journal.EvidenceLog(level='debug', isolated=False, role='internal-debug')
            self.ui.internal_log = internal
            internal.open(Path(temp) / 'private.jsonl', lambda _fd, _info: True)
            try:
                original = internal.path
                self.config.internal_debug_dir = '/SYNTHETIC/previous'
                with mock.patch.object(self.ui, 'question', return_value='/SYNTHETIC/new') as ask:
                    self.assertFalse(operator_review.edit_setting(self.config, 'internal_debug_dir', self.device, self.ui))
                    ask.assert_not_called()
                self.assertEqual(self.config.internal_debug_dir, '/SYNTHETIC/previous')
                self.assertEqual(internal.path, original)
            finally:
                internal.close()

    def test_plan_review_discloses_independent_destinations_and_no_implicit_open(self):
        self.config.operator_log_dir = '/SYNTHETIC/activity'
        self.config.internal_debug_dir = '/SYNTHETIC/debug'
        self.config.recovery_state_dir = '/SYNTHETIC/jobs'
        self.config.qualification_report_dir = '/SYNTHETIC/reports'
        policy = plan_model.derive_policy(self.device, self.config)
        plan = plan_model.build_plan(self.device, self.config, policy)
        with mock.patch.object(journal.EvidenceLog, 'open', side_effect=AssertionError('Review opens no evidence destination')):
            operator_review.print_plan(self.device, self.config, policy, plan, self.ui)
        out = self.stream.getvalue()
        for label in ('Recording destinations', 'Activity', 'Private Debug', 'Recovery state', 'Report'):
            self.assertIn(label, out)
        self.assertIn('off', out.lower())
        self.assertIsNone(self.ui.log)
        self.assertFalse(self.config.allow_destructive)

    def test_explicit_file_destinations_override_future_preferences(self):
        self.config.log_path = '/SYNTHETIC/chosen.log.txt'
        self.config.report_path = '/SYNTHETIC/chosen.qualification.json'
        self.config.log_level = 'normal'
        self.config.job_check = 'yes'
        self.config.allow_destructive = True
        self.config.approved_plan_digest = plan_model.plan_fingerprint(self.device, self.config)
        before = self.config.approved_plan_digest
        with mock.patch.object(self.ui, 'question', side_effect=lambda label, default, choices, validator, **kw:
                               validator('/SYNTHETIC/future')):
            for name in ('operator_log_dir', 'qualification_report_dir'):
                self.assertTrue(operator_review.edit_setting(self.config, name, self.device, self.ui))
        self.assertEqual(self.config.log_path, '/SYNTHETIC/chosen.log.txt')
        self.assertEqual(self.config.report_path, '/SYNTHETIC/chosen.qualification.json')
        self.assertEqual(self.config.approved_plan_digest, before)
        self.assertTrue(self.config.allow_destructive)
        self.assertEqual(self.config.job_check, 'yes')
        out = self.stream.getvalue()
        self.assertIn('Current activity-file destination is unchanged', out)
        self.assertIn('Selected report file is unchanged', out)

    def test_actual_pty_validates_reset_and_restores_terminal(self):
        process = QuestionPTY(self, """from disktest_core import operator_review
c=d.Config(simulate='sata-hdd', log_level='none', operator_log_dir='/SYNTHETIC/old')
device=d.simulated_device('sata-hdd')
operator_review.edit_setting(c, 'operator_log_dir', device, ui)
print('RESULT', repr(c.operator_log_dir), c.log_level, c.allow_destructive, flush=True)""",
                              mode='line', term='dumb', width=58)
        self.addCleanup(process.close)
        process.wait('Operator activity directory')
        process.send('relative/path\n')
        process.wait('literal absolute path')
        process.send('default\n')
        process.wait("RESULT '' none False")
        process.wait('RESTORED True')

    def test_directory_edit_is_a_data_preference_even_before_recording(self):
        before = self.config.log_level
        with mock.patch.object(self.ui, 'question', side_effect=lambda label, default, choices, validator, **kw:
                               validator('/SYNTHETIC/new')):
            self.assertTrue(operator_review.edit_setting(self.config, 'qualification_report_dir', self.device, self.ui))
        self.assertEqual(self.config.qualification_report_dir, '/SYNTHETIC/new')
        self.assertIsNone(self.config.report_path)
        self.assertEqual(self.config.log_level, before)
        self.assertFalse(self.config.allow_destructive)
