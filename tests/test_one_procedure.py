"""One-procedure acceptance: independent selection, consent and migration checks.

All devices and jobs are synthetic. Public migration checks forbid discovery and
command execution; no test in this module issues a real storage command.
"""
import contextlib
import dataclasses
import io
import unittest
from unittest import mock

from disktest import cli_schema
from disktest import command_runner
from disktest import constants
from disktest import engine
from disktest import execution_flow
from disktest import linux_discovery
from disktest import models
from disktest import operator_review
from disktest import plan_model
from disktest import policy_rules
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui

from support.invocation import invoke


def restrictive_document(effect, match=None):
    return {
        'schema_version': 1, 'policy_id': 'synthetic-one-procedure',
        'sources': [], 'platforms': [],
        'rules': [{'id': 'restriction', 'match': match or {}, 'effect': effect,
                   'reason': 'Synthetic acceptance restriction', 'sources': ['project']}],
    }


class AutomaticProcedureAcceptance(unittest.TestCase):
    def test_default_configuration_is_automatic_and_has_no_context_switch(self):
        config = models.Config()
        self.assertEqual(config.profile, 'auto')
        self.assertEqual(config.job_check, 'unknown')
        self.assertNotIn('context', {field.name for field in dataclasses.fields(config)})
        self.assertFalse(config.allow_destructive)

    def test_measured_media_selects_preserved_stage_sequences_without_job_authorization(self):
        sequences = {
            'hdd': ['baseline', 'short', 'prepare', 'front', 'filesystem', 'teardown', 'zero', 'tail', 'long', 'post'],
            'ssd': ['baseline', 'short', 'prepare', 'front', 'filesystem', 'teardown', 'tail', 'read', 'long', 'post'],
            'metadata': ['baseline', 'short', 'prepare', 'filesystem', 'teardown', 'read', 'long', 'post'],
        }
        for scenario, expected in (('sata-hdd', 'hdd'), ('sas-hdd', 'hdd'),
                                   ('sata-ssd', 'ssd'), ('nvme-ssd', 'ssd'),
                                   ('nvme-4kn', 'ssd'), ('hpe-hdd', 'hdd')):
            with self.subTest(scenario=scenario):
                config = models.Config(self_test='both')
                device = simulation.simulated_device(scenario)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, expected)
                expected_sequence = sequences['ssd'] if scenario == 'hpe-hdd' else sequences[expected]
                steps = plan_model.build_plan(device, config, policy)
                self.assertEqual([step.key for step in steps], expected_sequence)
                if "zero" in expected_sequence:
                    tail = next(row for row in steps if row.key == "tail")
                    self.assertEqual(tail.condition, "settled-partial-write")
                    self.assertFalse(tail.required)
                self.assertEqual(config.job_check, 'unknown')
                self.assertFalse(config.allow_destructive)

    def test_hpe_defaults_to_samples_metadata_and_read_without_full_zero(self):
        device = simulation.simulated_device('hpe-hdd')
        config = models.Config(job_check='yes', allow_destructive=True)
        policy = plan_model.derive_policy(device, config)
        plan = plan_model.build_plan(device, config, policy)
        keys = {step.key for step in plan}
        self.assertEqual(policy.profile, 'hdd')
        self.assertTrue({'prepare', 'front', 'filesystem', 'teardown', 'tail', 'read'} <= keys)
        self.assertFalse(keys & {'zero', 'compare', 'discard'})
        self.assertTrue(any(step.mutation for step in plan), 'Samples and temporary layout changes need ordinary destructive approval')
        self.assertNotIn('zero', plan_model.plan_requirements(device, config, policy))

    def test_supported_sector_sizes_and_unsupported_formats_are_not_user_choices(self):
        for size in (512, 4096, 520, 528, 0):
            with self.subTest(logical=size):
                device = simulation.simulated_device('sata-hdd')
                device.logical = size
                if size == 4096:
                    device.size = 2 * constants.GIB
                device.block_geometry.update(logical=size, size=device.size)
                config = models.Config(job_check='yes', allow_destructive=True, yes=True)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, 'hdd' if size in (512, 4096) else 'inventory')
                if size not in (512, 4096):
                    self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))
                    self.assertTrue(policy.reasons)

    def test_measured_restricted_oem_cannot_be_erased_by_a_dell_label(self):
        for vendor in ('EMC', 'SUN'):
            with self.subTest(vendor=vendor):
                device = simulation.simulated_device('sata-hdd')
                device.vendor = vendor
                config = models.Config(brand='Dell', job_check='yes', allow_destructive=True, yes=True)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, 'read')
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))
        device = simulation.simulated_device('nvme-ssd')
        device.vendor = ''
        self.assertEqual(plan_model.derive_policy(device, models.Config(brand='Dell')).profile, 'ssd')

    def test_readonly_and_unknown_media_are_explained_restrictions(self):
        for change in ({'readonly': True}, {'media': 'unknown'}):
            with self.subTest(change=change):
                device = simulation.simulated_device('sata-hdd')
                for key, value in change.items():
                    setattr(device, key, value)
                config = models.Config(job_check='yes', allow_destructive=True)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, 'read')
                self.assertTrue(policy.limitations or policy.notes)
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))

    def test_known_job_mismatch_or_specialist_destination_overrides_positive_attestation(self):
        for settings in ({'part_match': 'no'}, {'system_match': 'no'}, {'platform': 'emc-vnx2'}):
            with self.subTest(settings=settings):
                device = simulation.simulated_device('sata-hdd')
                config = models.Config(job_check='yes', allow_destructive=True, **settings)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, 'read' if settings.get('platform') == 'emc-vnx2' else 'inventory')
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))

    def test_full_write_requirement_never_promotes_ssd_to_hdd_writes(self):
        for scenario in ('sata-ssd',):
            with self.subTest(scenario=scenario):
                config = models.Config(job_check='yes', allow_destructive=True, full_write_required='yes')
                device = simulation.simulated_device(scenario)
                policy = plan_model.derive_policy(device, config)
                plan = plan_model.build_plan(device, config, policy)
                self.assertNotIn('zero', {step.key for step in plan})
                self.assertIn('read', {step.key for step in plan})
                self.assertTrue({'zero', 'compare'} <= plan_model.plan_requirements(device, config, policy))
                self.assertTrue(policy.acceptance_gaps)
        self.assertEqual(plan_model.derive_policy(simulation.simulated_device('sata-hdd'),
            models.Config(job_check='yes', full_write_required='yes')).profile, 'hdd')

    def test_read_restriction_is_derived_and_does_not_require_an_alternative_mode(self):
        config = models.Config(job_check='yes', policy_data=restrictive_document({'max_profile': 'read'}))
        device = simulation.simulated_device('sata-hdd')
        policy = plan_model.derive_policy(device, config)
        self.assertEqual(config.profile, 'auto')
        self.assertEqual(policy.profile, 'read')
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))
        self.assertTrue(policy.notes)


class TargetSystemRecordAcceptance(unittest.TestCase):
    def test_exact_equallogic_record_blocks_positive_job_attestation_in_policy_and_cli(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config(target_system='Dell EqualLogic', job_check='yes', allow_destructive=True)
        route = policy_rules.routing_decision(device, config)
        policy = plan_model.derive_policy(device, config)
        self.assertIn('dell-equallogic', route['routes'])
        self.assertEqual(policy.profile, 'inventory')
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))
        code, output, prompts, runners = invoke([
            '--simulate', 'sata-hdd', '--target-system', 'Dell EqualLogic',
            '--job-checked', '--allow-destructive', '--yes', '--color', 'never'])
        self.assertEqual(code, 4, output)
        self.assertFalse(runners[0].payload_mutations)
        self.assertNotIn('  $ parted', output)

    def test_unresolved_record_keeps_acceptance_open_without_fuzzy_brand_inference(self):
        for record in ('Unlisted rack system', 'Dell', 'not Dell EqualLogic'):
            with self.subTest(record=record):
                device = simulation.simulated_device('sata-hdd')
                config = models.Config(target_system=record, job_check='yes', allow_destructive=True)
                route = policy_rules.routing_decision(device, config)
                policy = plan_model.derive_policy(device, config)
                self.assertIn('unknown', route['routes'])
                self.assertNotIn('dell-equallogic', route['routes'])
                self.assertEqual(policy.profile, 'hdd')
                self.assertTrue(policy.acceptance_gaps)
                self.assertTrue(any('not classified' in message or 'no classified' in message for message in policy.acceptance_gaps))

    def test_explicit_local_record_does_not_substitute_for_job_confirmation(self):
        for record in ('generic-linux', policy_rules.PLATFORMS['generic-linux']['title']):
            with self.subTest(record=record):
                ui = terminal_ui.UI('never', io.StringIO())
                runner = simulation.SimRunner('sata-hdd', ui)
                config = models.Config(target_system=record, allow_destructive=True)
                self.assertEqual(plan_model.derive_policy(runner.device, config).profile, 'hdd')
                ex = execution_flow.Execution(runner.device, config, runner, simulation.SimProbe(runner, ui), ui)
                with mock.patch.object(runner, 'run', side_effect=AssertionError('A local record is not job approval')):
                    with self.assertRaises(runtime_errors.JobNotReady):
                        ex.preflight()
                self.assertFalse(runner.payload_mutations)

    def test_local_record_cannot_weaken_an_explicit_specialist_destination(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config(platform='emc-vnx2', target_system='generic-linux',
                           job_check='yes', allow_destructive=True)
        route = policy_rules.routing_decision(device, config)
        policy = plan_model.derive_policy(device, config)
        self.assertIn('emc-vnx2', route['routes'])
        self.assertEqual(policy.profile, 'read')
        self.assertTrue(policy.transfer_required)
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))

    def test_conflicting_manual_destinations_accumulate_without_last_record_override(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config(platform='emc-vnx2', target_system='Dell EqualLogic',
                           job_check='yes', allow_destructive=True)
        route = policy_rules.routing_decision(device, config)
        policy = plan_model.derive_policy(device, config)
        self.assertTrue({'emc-vnx2', 'dell-equallogic'} <= set(route['routes']))
        self.assertEqual(policy.profile, 'inventory')
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))


class PublicSelectionRemovalAcceptance(unittest.TestCase):
    def test_public_help_has_no_profile_context_or_workflow_picker(self):
        parser = cli_schema.argument_parser()
        names = {name for action in parser._actions for name in action.option_strings}
        self.assertFalse(names & {'--profile', '--context', '--platform', '--list-platforms'})
        self.assertIn('--job-checked', names)
        self.assertIn('--intended-system', names)
        self.assertIn('--list-systems', names)
        help_text = parser.format_help()
        self.assertNotIn('workshop/read/info', help_text)
        self.assertNotIn('technical/company', help_text)

    def test_obsolete_selectors_fail_before_any_device_access(self):
        for arguments in (['--profile', 'read'], ['--profile=inventory'],
                          ['--context', 'technical'], ['--context=company']):
            with self.subTest(arguments=arguments):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                     mock.patch.object(linux_discovery.Probe, 'discover', side_effect=AssertionError('Obsolete options must fail before discovery')), \
                     mock.patch.object(command_runner.Runner, 'run', side_effect=AssertionError('Obsolete options must not execute commands')), \
                     mock.patch.object(execution_flow, 'execute', side_effect=AssertionError('Obsolete options must not execute a procedure')):
                    try:
                        code = engine.main(arguments)
                    except SystemExit as exc:
                        code = exc.code
                self.assertEqual(code, 2, out.getvalue() + err.getvalue())
                message = out.getvalue() + err.getvalue()
                self.assertIn(arguments[0].split('=')[0], message)
                self.assertRegex(message.lower(), r'remov|no longer|one procedure|automati|omit')

    def test_context_filtered_restrictions_are_rejected_not_silently_skipped(self):
        for value in ('technical', 'company'):
            with self.subTest(context=value):
                policy = restrictive_document({'max_profile': 'inventory'}, {'context': [value]})
                with self.assertRaises(runtime_errors.CheckError):
                    policy_rules.validate_policy_document(policy)


class JobAndExecutionApprovalAcceptance(unittest.TestCase):
    def test_preflight_requires_job_confirmation_for_every_active_scope(self):
        for profile in ('auto', 'read', 'metadata'):
            for answer in ('unknown', 'no'):
                with self.subTest(profile=profile, answer=answer):
                    ui = terminal_ui.UI('never', io.StringIO())
                    runner = simulation.SimRunner('sata-hdd', ui)
                    config = models.Config(profile=profile, job_check=answer, allow_destructive=True)
                    ex = execution_flow.Execution(runner.device, config, runner, simulation.SimProbe(runner, ui), ui)
                    with mock.patch.object(runner, 'run', side_effect=AssertionError('Job confirmation must precede active commands')):
                        with self.assertRaisesRegex(runtime_errors.CheckError, r'(?i)(job|work.order|instructions)'):
                            ex.preflight()
                    self.assertFalse(runner.payload_mutations)

    def test_job_confirmation_does_not_itself_authorize_destructive_execution(self):
        ui = terminal_ui.UI('never', io.StringIO())
        config = models.Config()
        device = simulation.simulated_device('sata-ssd')
        policy = plan_model.derive_policy(device, config)
        with mock.patch('builtins.input', return_value='yes'):
            operator_review.audit_job(config, device, policy, ui)
        self.assertEqual(config.job_check, 'yes')
        self.assertFalse(config.allow_destructive)
        self.assertFalse(config.yes)

    def test_job_pending_plan_is_the_actual_ssd_plan_and_plan_only_asks_no_job_approval(self):
        with mock.patch.object(execution_flow, 'execute', side_effect=AssertionError('Plan preview cannot execute')):
            code, output, prompts, runners = invoke(
                ['--simulate', 'sata-ssd', '--interactive', '--plan-only', '--color', 'never'])
        self.assertEqual(code, 0, output)
        self.assertIn('SSD procedure - verified sample writes and full read', output)
        self.assertIn('Erases existing partitions', output)
        self.assertFalse(any(prompt.startswith('Are all these work-order') for prompt in prompts))
        self.assertFalse(runners[0].payload_mutations)

    def test_default_and_no_job_answers_stop_without_any_alternative_run(self):
        for answer in ('', 'no'):
            with self.subTest(answer=answer):
                def response(prompt, seen):
                    return answer if prompt.startswith('Are all these work-order') else ''
                with mock.patch.object(execution_flow, 'execute', side_effect=AssertionError('An unconfirmed job must stop')):
                    code, output, prompts, runners = invoke(
                        ['--simulate', 'sata-ssd', '--interactive', '--color', 'never'], response)
                self.assertIn(code, (2, 130), output)
                self.assertEqual(sum(prompt.startswith('Are all these work-order') for prompt in prompts), 1)
                self.assertFalse(any(prompt.startswith('Start this procedure') for prompt in prompts))
                self.assertFalse(runners[0].payload_mutations)
                self.assertEqual(runners[0].history, [['smartctl', '--json=o', '-x', runners[0].device.path], ['fio', '--version']],
                    'Only initial identity and read-only tool feature probes occur before work-order rejection')

    def test_yes_and_destructive_permission_without_job_confirmation_cannot_start(self):
        code, output, prompts, runners = invoke(
            ['--simulate', 'sata-hdd', '--allow-destructive', '--yes', '--color', 'never'])
        self.assertEqual(code, 2, output)
        self.assertFalse(runners[0].payload_mutations)
        self.assertNotIn('  $ parted', output)

    def test_changing_coverage_requires_a_fresh_job_confirmation_before_start(self):
        jobs, final_questions = [], []

        def response(prompt, seen):
            if prompt.startswith('Are all these work-order'):
                jobs.append(prompt)
                return 'yes' if len(jobs) == 1 else 'no'
            if prompt.startswith('Start this procedure'):
                final_questions.append(prompt)
                return 'settings' if len(final_questions) == 1 else 'no'
            if prompt.startswith('Option group'):
                return '1' if sum(item.startswith('Option group') for item in seen) == 1 else '0'
            if prompt.startswith('Setting'):
                return '2' if sum(item.startswith('Setting') for item in seen) == 1 else '0'
            if prompt.startswith('Maximum bytes per verified sample'):
                return '64MiB'
            return ''

        with mock.patch.object(execution_flow, 'execute', side_effect=AssertionError('Changed plan was not approved')):
            code, output, prompts, runners = invoke(
                ['--simulate', 'sata-ssd', '--interactive', '--color', 'never'], response)
        self.assertIn(code, (2, 130), output)
        self.assertEqual(len(jobs), 2, prompts)
        self.assertTrue(all('[No]' in prompt for prompt in jobs), prompts)
        self.assertEqual(len(final_questions), 1, prompts)
        self.assertIn('64 MiB', output)
        self.assertFalse(runners[0].payload_mutations)


if __name__ == '__main__':
    unittest.main()
