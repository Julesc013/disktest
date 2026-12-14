"""Canonical selections/owners and provenance: no physical device work."""
import argparse
import copy
import dataclasses
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from disktest import cli_schema, constants, journal, models, operator_review
from disktest import plan_model, runtime_errors, saved_settings, settings, simulation, terminal_ui


# One representative accepted and rejected text per registered input family;
# named range and cross-field controls remain in the existing focused suites.
INPUTS = {
    'surface_action': ('smart-long', 'erase'), 'surface_area': ('distributed', 'unknown'),
    'surface_cycles': ('2', '1000001'), 'surface_seconds': ('7200', '31536001'),
    'surface_minimum': ('full', 'nothing'),
    'self_test': ('both', 'unknown'), 'sample_bytes': ('8MiB', '0'),
    'scratch_bytes': ('64MiB', '1MiB'), 'read_engine': ('libaio', 'unknown'),
    'read_engine_policy': ('strict', 'unknown'), 'read_depth': ('4', '65'),
    'timeout': ('120', 'nan'), 'selftest_timeout': ('300', '-1'),
    'poll_seconds': ('2', '0'), 'heartbeat': ('3', '0'),
    'watch_seconds': ('1', '61'), 'stall_seconds': ('0', '-1'),
    'cooldown_seconds': ('60', '-1'), 'max_temperature': ('42', 'nan'),
    'recovery': ('stop', 'unknown'), 'retries': ('0', '6'),
    'fault_rounds': ('7', '11'), 'fault_write_rounds': ('1', '11'),
    'fault_incident_seconds': ('900', '1801'), 'fault_regions': ('25', '65'),
    'fault_total_seconds': ('3600', '14401'),
    'audit_output': ('concise', 'unknown'), 'log_level': ('verbose', 'unknown'),
    'log_history': ('display', 'unknown'),
    'progress': ('plain', 'unknown'), 'color': ('never', 'unknown'),
    'input_mode': ('line', 'unknown'), 'inventory_mode': ('kernel', 'unknown'),
    'inventory_timeout': ('0.1', '31'), 'inventory_argv': ('["fixture", "two words", ""]', '{}'),
    'operator_log_dir': ('~/DiskTest/Activity', 'relative'),
    'internal_debug_dir': ('/SYNTHETIC/private-debug', '~/../elsewhere'),
    'recovery_state_dir': ('/SYNTHETIC/jobs', '/'),
    'qualification_report_dir': ('~/DiskTest/Reports', '/SYNTHETIC/$HOME'),
}


class CanonicalSelections(unittest.TestCase):
    def test_context_group_partition_and_detached_operation(self):
        owners = (models.ProcedureSelections, models.TargetExpectations,
                  models.ObservedCapabilityContext, models.ReviewedScopeContext)
        groups = [set(f.name for f in dataclasses.fields(owner)) for owner in owners]
        self.assertEqual(sum(map(len, groups)), len(set.union(*groups)))
        self.assertEqual(set.union(*groups), {f.name for f in dataclasses.fields(models.ProcedureContext)})
        self.assertTrue(all("__init__" not in owner.__dict__ and "__repr__" not in owner.__dict__
                            and "__eq__" not in owner.__dict__ for owner in owners))
        # Every concrete context still gets a complete generated constructor
        # and independent mutable defaults; only unused owner construction
        # is removed.
        first, second = models.ProcedureContext(), models.ProcedureContext()
        first.step_overrides["short"] = "off"
        first.tool_features["fixture"] = True
        first.exceptions.append({"fixture": True})
        self.assertEqual(second.step_overrides, {})
        self.assertEqual(second.tool_features, {})
        self.assertEqual(second.exceptions, [])
        self.assertEqual(second.sample_bytes, constants.GIB)
        self.assertEqual(dataclasses.replace(second, read_depth=4).read_depth, 4)
        self.assertEqual(second, models.ProcedureContext())

        config = models.Config(read_depth=4, tool_snapshot={'fio': True},
            tool_features={'fio': {'engines': ['libaio']}}, approved_plan_digest='reviewed',
            _selection_origins={'read_depth': 'invocation'})
        snap = settings.step_config(config, 'read')
        config.tool_features['fio']['engines'].append('psync')
        config.approved_plan_digest = ''
        config.read_depth = 1
        self.assertEqual(snap.read_depth, 4)
        self.assertEqual(snap.tool_features['fio']['engines'], ('libaio',))
        self.assertEqual(snap.approved_plan_digest, 'reviewed')
        self.assertFalse(hasattr(snap, '_selection_origins'))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            snap.read_depth = 1
        with self.assertRaises(TypeError):
            snap.tool_features['fio']['engines'] = ('psync',)

    def test_each_registered_input_resolves_canonical_type_and_origin(self):
        self.assertEqual(set(INPUTS), set(settings.SETTING_BY_NAME))
        parser = cli_schema.argument_parser()
        actions = {action.dest: action for action in parser._actions}
        for name, (valid, invalid) in INPUTS.items():
            with self.subTest(field=name):
                value = settings.setting_value(name, valid)
                settings.validate_setting_canonical(name, value)
                flag = actions[name].option_strings[0]
                parsed = parser.parse_args([flag, valid])
                self.assertEqual(getattr(parsed, name), value)
                config = models.Config(**{name: value})
                settings.explicit_selection_origins(config, parser, {flag})
                if name == 'self_test':  # Actual request construction owns semantic origin.
                    config.self_test_origin = 'invocation'
                elif name == 'log_level':
                    config.log_origin = 'explicit invocation'
                row = settings.selection_metadata(config, name)
                self.assertEqual(row['origin'], 'explicit invocation')
                self.assertEqual(row['value'], value)
                self.assertEqual(row['default'], getattr(models.Config(), name))
                with self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                    settings.setting_value(name, invalid)

    def test_boolean_fields_never_accept_ambiguous_internal_values(self):
        fields = set(settings.BOOLEAN_SELECTIONS) | {'allow_destructive', 'yes', 'audited',
            'hotplug_confirmed', 'accept_optional_smart_gap', 'interactive', 'plan_only',
            'log_setup_done', 'log_explicit', 'control_terminal', 'advanced'}
        for name in sorted(fields):
            for value in ('true', 1, None):
                with self.subTest(field=name, value=value), self.assertRaisesRegex(runtime_errors.CheckError, name):
                    settings.validate_config(dataclasses.replace(models.Config(), **{name: value}))

    def test_explicit_same_default_and_preferences_do_not_invent_origin(self):
        parser = cli_schema.argument_parser()
        config = models.Config(read_depth=5)
        self.assertEqual(settings.selection_origin(config, 'read_depth'), 'selection; input origin unspecified')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'preferences.json'
            path.write_text(json.dumps({'schema_version': 2, 'preferences': {
                'read_depth': 8, 'retries': 2, 'inventory_argv': ['fixture', 'literal']}}))
            config = models.Config(preferences_file=str(path))
            settings.explicit_selection_origins(config, parser, {'--read-depth'})
            prefs = settings.apply_preferences(config, parser, {'--read-depth'})
            settings.resolve_inventory_preference(config, {'--read-depth'}, prefs, {})
            self.assertEqual((config.read_depth, settings.selection_origin(config, 'read_depth')), (0, 'explicit invocation'))
            self.assertEqual((config.retries, settings.selection_origin(config, 'retries')), (2, 'preference file'))
            self.assertEqual((config.inventory_mode, settings.selection_origin(config, 'inventory_mode')), ('custom', 'derived from preference file'))
            self.assertEqual(settings.selection_origin(config, 'inventory_argv'), 'preference file')
        cloned = dataclasses.replace(config)
        settings.record_origin(cloned, 'read_depth', 'editor')
        self.assertEqual(settings.selection_origin(config, 'read_depth'), 'explicit invocation')
        self.assertEqual(settings.selection_origin(cloned, 'read_depth'), 'interactive selection')

    def test_all_direct_editor_fields_reject_invalid_and_preserve_pending_review(self):
        device = simulation.simulated_device('sata-ssd')
        for name, (valid, invalid) in INPUTS.items():
            if name in ('log_level', 'log_history'):
                continue  # Recording changes are tested through journal_setup, never an unbound field edit.
            with self.subTest(field=name):
                config = models.Config(job_check='yes', allow_destructive=True, approved_plan_digest='pending')
                before = copy.deepcopy(config)
                ui = terminal_ui.UI('never', io.StringIO())
                with mock.patch('builtins.input', side_effect=[invalid, 'back']):
                    self.assertFalse(operator_review.edit_setting(config, name, device, ui))
                self.assertEqual(config, before)
                with mock.patch('builtins.input', side_effect=[valid]):
                    self.assertTrue(operator_review.edit_setting(config, name, device, ui))
                self.assertEqual(getattr(config, name), settings.setting_value(name, valid))
                self.assertEqual(settings.selection_origin(config, name), 'interactive selection')
                self.assertIn('Selected / default', ui.stream.getvalue())
                if name in models.MATERIAL_PARAMETER_FIELDS and getattr(before, name) != getattr(config, name):
                    self.assertEqual(config.approved_plan_digest, '')
                    self.assertFalse(config.allow_destructive)
                elif name not in models.MATERIAL_PARAMETER_FIELDS:
                    self.assertEqual(config.approved_plan_digest, 'pending')

    def test_recovery_replaces_only_adopted_provenance_and_clears_current_review(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config(simulate='sata-hdd', self_test='long', read_depth=4,
            step_parameters={'read': {'read_depth': 4}})
        settings.record_origin(config, 'read_depth', 'invocation')
        with tempfile.TemporaryDirectory() as directory:
            log = journal.EvidenceLog(isolated=False)
            ui = terminal_ui.UI('never', io.StringIO(), log=log)
            runner = simulation.SimRunner('sata-hdd', ui)
            try:
                log.open(Path(directory) / 'synthetic.log.txt', lambda _fd, status: stat.S_ISDIR(status.st_mode))
                writer = saved_settings.RecoveryJournal(log, runner, device, config, now=100)
                self.assertTrue(writer.checkpoint('interrupted', 'baseline', now=110), writer.failure_reason)
                record = saved_settings.parse_recovery_record(Path(writer.path).read_bytes(), device, now=120)
            finally:
                log.close()
        current = models.Config(audit_output='concise', log_level='none', log_setup_done=True,
            log_origin='explicit invocation', preserve_data=True, read_engine_policy='strict',
            allow_destructive=True, approved_plan_digest='previous', _classification_review={'test': 'current'},
            _selection_origins={'audit_output': 'invocation', 'preserve_data': 'invocation',
                                'read_engine_policy': 'invocation', 'step.zero': 'editor'})
        restored = saved_settings.restore_recovery_settings(current, device, record)
        self.assertTrue(restored.preserve_data)
        self.assertEqual(restored.read_engine_policy, 'strict')
        self.assertEqual(restored.audit_output, 'concise')
        self.assertEqual(restored.log_level, 'none')
        self.assertFalse(restored.allow_destructive or restored.approved_plan_digest or restored._classification_review)
        self.assertEqual(settings.selection_origin(restored, 'audit_output'), 'explicit invocation')
        self.assertEqual(settings.selection_origin(restored, 'log_level'), 'explicit invocation')
        self.assertEqual(settings.selection_origin(restored, 'preserve_data'), 'explicit invocation')
        self.assertEqual(settings.selection_origin(restored, 'read_engine_policy'), 'explicit invocation')
        self.assertEqual(settings.selection_origin(restored, 'read_depth'), 'restored selection; earlier origin unavailable')
        self.assertEqual(settings.selection_origin(restored, 'step.read.read_depth'), 'restored selection; earlier origin unavailable')
        self.assertNotIn('step.zero', restored._selection_origins)
        self.assertTrue(current.allow_destructive)
        self.assertIn('step.zero', current._selection_origins)


if __name__ == '__main__':
    unittest.main()
