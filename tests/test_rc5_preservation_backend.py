"""Reviewed restrictive scopes and backend selection, synthetic targets only."""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock

from disktest_core import command_builders, command_contracts, models, operation_catalog
from disktest_core import operator_review, plan_model, runtime_errors, saved_settings
from disktest_core import settings, simulation, terminal_ui
from test_remedies_09 import environment
from disktest_core import execution_flow


class PreservationSelection(unittest.TestCase):
    def test_complete_scope_keeps_original_requirements_and_hard_holds(self):
        for scenario in ('sata-hdd', 'sata-ssd', 'hpe-hdd'):
            with self.subTest(scenario=scenario):
                device = simulation.simulated_device(scenario)
                ordinary = models.Config()
                selected = dataclasses.replace(ordinary, preserve_data=True, discard=True,
                    step_overrides={'zero':'on','short':'on','remove':'auto'})
                original = plan_model.plan_requirements(device, dataclasses.replace(selected, preserve_data=False))
                policy = plan_model.derive_policy(device, selected)
                self.assertEqual(set(policy.allowed_operations), {'baseline','read','post'})
                self.assertFalse(policy.transfer_required)
                self.assertTrue(original <= plan_model.plan_requirements(device, selected, policy))
                self.assertEqual({s.key for s in plan_model.build_plan(device, selected, policy)}, {'baseline','read','post'})
                self.assertFalse(any(s.mutation for s in plan_model.build_plan(device, selected, policy)))
                blocked = dataclasses.replace(device, mounts=['/'])
                self.assertEqual(plan_model.derive_policy(blocked, selected).profile, 'inventory')
                self.assertTrue(plan_model.operation_gate_reasons(device, selected, 'zero'))

    def test_review_is_default_no_and_dirty_plan_never_keeps_approval(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config(audited=True, allow_destructive=True, job_check='yes')
        plan_model.approve_plan(device, config)
        previous = config.approved_plan_digest
        ui = terminal_ui.UI('never', io.StringIO())
        with mock.patch.object(ui, 'question', return_value='no') as question:
            self.assertFalse(operator_review.edit_preservation(device, config, ui))
            self.assertEqual(question.call_args.args[1], 'no')
        self.assertFalse(config.preserve_data)
        self.assertEqual(config.approved_plan_digest, previous)
        with mock.patch.object(ui, 'question', return_value='yes'):
            self.assertTrue(operator_review.edit_preservation(device, config, ui))
        self.assertTrue(config.preserve_data)
        self.assertFalse(config.allow_destructive)
        self.assertEqual(config.approved_plan_digest, '')
        self.assertEqual(config.job_check, 'unknown')
        self.assertIn('Unperformed ordinary requirements remain missing', ' '.join(ui.stream.getvalue().split()))

    def test_synthetic_execution_records_read_not_a_full_procedure_pass(self):
        device, config, runner, probe, ui = environment('sata-hdd', preserve_data=True)
        ex = execution_flow.Execution(device, config, runner, probe, ui)
        result = ex.execute()
        self.assertEqual(result.read_bytes, device.size)
        self.assertFalse(result.verdict.startswith('PASS'))
        self.assertEqual(runner.payload_mutations, 0)
        self.assertTrue({'zero','prepare','front'} <= set(result.required_missing))
        self.assertFalse(any(command_contracts.command_effect(argv) in ('metadata','payload','deallocate','detach','self-test') for argv in runner.history))

    def test_specialist_and_site_restrictions_remain(self):
        for scenario in ('EMC', 'SUN', '3PARDATA'):
            with self.subTest(scenario=scenario):
                device = dataclasses.replace(simulation.simulated_device('sata-hdd'), vendor=scenario)
                policy = plan_model.derive_policy(device, models.Config(preserve_data=True, step_overrides={'zero':'on'}))
                self.assertTrue(policy.transfer_required)
                self.assertTrue(policy.intended_system_gaps)
                self.assertNotIn('zero', {s.key for s in plan_model.build_plan(device, models.Config(preserve_data=True))})

    def test_selection_extension_is_strict_and_not_authority(self):
        config = models.Config(preserve_data=True, read_engine_policy='strict', read_engine='psync')
        retained = saved_settings.recovery_settings(config)
        self.assertEqual(retained['selection_extensions'], {'preserve_data':True, 'read_engine_policy':'strict'})
        parsed, _, _ = saved_settings._validated_recovery_settings(retained, '0.9.0-rc.5')
        self.assertTrue(parsed['preserve_data'])
        self.assertEqual(parsed['read_engine_policy'], 'strict')
        for extension in ({'allow_destructive':True}, {'preserve_data':1}, {'read_engine_policy':'auto'}, {}):
            altered = copy.deepcopy(retained)
            altered['selection_extensions'] = extension
            with self.subTest(extension=extension), self.assertRaises(runtime_errors.CheckError):
                saved_settings._validated_recovery_settings(altered, '0.9.0-rc.5')
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings._validated_recovery_settings(retained, '0.9.0-rc.4')


class EngineSelection(unittest.TestCase):
    def test_requested_engine_resolves_same_in_plan_and_builder(self):
        device = simulation.simulated_device('sata-ssd')
        base = models.Config(read_engine='io_uring', tool_snapshot={'fio':True,'dd':True,
            'lsblk':True,'smartctl':True}, tool_features={'fio_engines':['psync']}, command_backends={'read':'fio'})
        for mode, expected in (('preferred','ON'), ('strict','UNSUPPORTED')):
            with self.subTest(mode=mode):
                config = dataclasses.replace(base, read_engine_policy=mode)
                rows = {s.key:s for s in plan_model.operation_states(device, config)}
                self.assertEqual(rows['read'].state, expected)
                self.assertTrue(rows['read'].required)
                choice = command_builders.read_choice(device, config)
                if mode == 'strict':
                    self.assertIn('Strict', choice.unavailable)
                    with self.assertRaises(runtime_errors.CheckError):
                        command_builders.read_commands(device, config, '/SYNTHETIC', device.size)
                else:
                    self.assertIn('unavailable', choice.reason)
                    self.assertEqual((choice.tool,choice.engine,choice.depth), ('fio','psync',1))
                    self.assertTrue(all('--ioengine=psync' in args for args,_ in command_builders.read_commands(device, config, '/SYNTHETIC', device.size)))
    def test_preferred_missing_fio_can_use_qualified_dd_but_strict_cannot(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config(read_engine='io_uring', tool_snapshot={'fio':False,'dd':True},
                               command_backends={'read':'dd'})
        self.assertEqual(command_builders.read_choice(device, config).tool,'dd')
        self.assertTrue(command_builders.read_choice(device, dataclasses.replace(config, read_engine_policy='strict')).unavailable)

    def test_strict_runtime_initialization_failure_has_no_alternative_attempt(self):
        device, config, runner, probe, ui = environment('async-fallback', read_engine='libaio', read_engine_policy='strict')
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        outcome = workflow.execute()
        reads = [argv for argv in runner.history if argv[0]=='fio' and '--rw=read' in argv and '--verify=0' in argv]
        self.assertTrue(reads)
        self.assertFalse(any('--ioengine=psync' in argv for argv in reads))
        self.assertFalse(workflow.read_backend_fallback)
        self.assertFalse(outcome.verdict.startswith('PASS'))
        self.assertTrue(any('Strict read-engine selection' in note and 'remains uncredited' in note for note in outcome.diagnostic_notes))
        self.assertIn('Strict read-engine selection', ui.stream.getvalue())

    def test_changed_engine_mode_changes_approval_binding(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config()
        plan_model.approve_plan(device, config)
        config.read_engine_policy = 'strict'
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config)
