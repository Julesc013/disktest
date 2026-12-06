"""Independent policy/trust/cancellation audit. Synthetic devices and temp files only."""
import contextlib
import copy
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import signal
import stat
import tempfile
import unittest
from unittest import mock

from disktest_core import command_output
from disktest_core import command_runner
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import plan_model
from disktest_core import policy_rules
from disktest_core import runtime_errors
from disktest_core import settings as settings_module
from disktest_core import simulation
from disktest_core import terminal_ui



def document(effects=(), platform=False):
    return {
        'schema_version': 1,
        'policy_id': 'independent-audit',
        'sources': [],
        'platforms': ([{'id': 'site-audit-station', 'title': 'Synthetic specialist station',
                       'station_hint': 'Manual review only; no host connection',
                       'requirements': ['Re-audit physical identity and station suitability'],
                       'sources': ['project']}] if platform else []),
        'rules': [{'id': 'audit-rule-' + str(i), 'match': {}, 'effect': effect,
                   'reason': 'Synthetic audit restriction', 'sources': ['project']}
                  for i, effect in enumerate(effects)],
    }


def configuration(profile='auto', effects=(), **settings):
    values = dict(platform='generic-linux', profile=profile, job_check='yes',
                  policy_data=policy_rules.validate_policy_document(document(effects)))
    values.update(settings)
    return models.Config(**values)


class PolicyMonotonicityAudit(unittest.TestCase):
    def device(self, scenario='sata-hdd'):
        return simulation.simulated_device(scenario)

    def test_read_request_is_never_promoted_to_metadata_writes(self):
        config = configuration('read', [{'max_profile': 'metadata'}])
        policy = plan_model.derive_policy(self.device(), config)
        self.assertEqual(policy.profile, 'read')
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(self.device(), config, policy)))

    def test_every_cap_permutation_selects_same_most_restrictive_profile(self):
        for count in (1, 2, 3):
            for caps in itertools.combinations(('inventory', 'read', 'metadata'), count):
                expected = next(cap for cap in ('inventory', 'read', 'metadata') if cap in caps)
                for order in itertools.permutations(caps):
                    with self.subTest(caps=order):
                        config = configuration(effects=[{'max_profile': cap} for cap in order])
                        self.assertEqual(plan_model.derive_policy(self.device(), config).profile, expected)

    def test_existing_hardware_floor_cannot_be_lifted_by_a_site_cap(self):
        for scenario in ('hpe-hdd', 'emc-520', 'sun-disk'):
            for cap in ('inventory', 'read', 'metadata'):
                with self.subTest(scenario=scenario, cap=cap):
                    device = self.device(scenario)
                    config = configuration(effects=[{'max_profile': cap}])
                    effective = plan_model.derive_policy(device, config).profile
                    self.assertNotIn(effective, ('hdd', 'ssd'))
                    if scenario != 'hpe-hdd':
                        self.assertEqual(effective, 'read' if scenario == 'sun-disk' and cap != 'inventory' else 'inventory')

    def test_discard_cannot_survive_a_read_or_metadata_cap(self):
        for cap in ('read', 'metadata', 'inventory'):
            with self.subTest(cap=cap):
                device = self.device('sata-ssd')
                config = configuration('ssd', [{'max_profile': cap}], discard=True)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, cap)
                self.assertNotIn('discard', [step.key for step in plan_model.build_plan(device, config, policy)])
                if cap != 'inventory':
                    self.assertIn('discard', plan_model.plan_requirements(device, config, policy))

    def test_forbidden_remove_and_discard_hold_their_operation_only(self):
        cases = (({'forbid_remove': True}, {'remove': 'scsi'}),
                 ({'forbid_discard': True}, {'discard': True}))
        for effect, settings in cases:
            with self.subTest(effect=effect):
                device = self.device('sata-ssd')
                config = configuration('ssd', [effect], **settings)
                policy = plan_model.derive_policy(device, config)
                key = 'remove' if 'forbid_remove' in effect else 'discard'
                self.assertEqual(policy.profile, 'ssd')
                self.assertIn(key, policy.blocked)
                self.assertIn(key, plan_model.plan_requirements(device, config, policy))
                selected = {step.key for step in plan_model.build_plan(device, config, policy)}
                self.assertNotIn(key, selected)
                self.assertIn('read', selected)

    def test_full_write_requirement_never_promotes_incompatible_profiles(self):
        for scenario, profile, expected in (('sata-hdd', 'read', 'read'), ('sata-hdd', 'metadata', 'metadata'),
                                  ('sata-ssd', 'ssd', 'ssd'), ('hpe-hdd', 'read', 'read'),
                                  ('sun-disk', 'hdd', 'read'), ('emc-520', 'hdd', 'inventory')):
            with self.subTest(scenario=scenario, profile=profile):
                config = configuration(profile, [{'require_full_write': True}])
                device = self.device(scenario)
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, expected)
                self.assertTrue({'zero', 'compare'} <= plan_model.plan_requirements(device, config, policy))
                selected = {step.key for step in plan_model.build_plan(device, config, policy)}
                self.assertNotIn('zero', selected)
                self.assertNotIn('compare', selected)
                if expected != 'inventory':
                    self.assertIn('read', selected)
                    self.assertTrue(policy.acceptance_gaps)
        config = configuration('hdd', [{'require_full_write': True}])
        self.assertEqual(plan_model.derive_policy(self.device(), config).profile, 'hdd')
        config = configuration('hdd', [{'require_full_write': True}, {'max_profile': 'read'}])
        policy = plan_model.derive_policy(self.device(), config)
        self.assertEqual(policy.profile, 'read')
        self.assertTrue({'zero', 'compare'} <= plan_model.plan_requirements(self.device(), config, policy))
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(self.device(), config, policy)))

    def test_manual_route_really_executes_inventory_only(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner('sata-hdd', ui)
        config = configuration('hdd', [{'route_to': 'sun-fc'}], allow_destructive=True,
                               yes=True, self_test='both', remove='scsi', hotplug_confirmed=True, slot='SYNTHETIC')
        policy = plan_model.derive_policy(runner.device, config)
        self.assertEqual(policy.profile, 'inventory')
        self.assertEqual([step.key for step in plan_model.build_plan(runner.device, config, policy)], ['inventory', 'post'])
        result = execution_flow.execute(runner.device, config, runner, simulation.SimProbe(runner, ui), ui)
        self.assertEqual(result.verdict, 'TRANSFER — DIAGNOSTICS ONLY')
        forbidden = {'dd', 'fio', 'mkfs.ext4', 'parted', 'blkdiscard', 'sg_start', 'ssh'}
        self.assertFalse(any(Path(argv[0]).name in forbidden for argv in runner.history))
        self.assertEqual(runner.payload_mutations, 0)

    def test_unknown_system_and_independent_job_mismatch_hold(self):
        device = self.device()
        self.assertEqual(plan_model.derive_policy(device, models.Config(platform='unknown')).profile, 'inventory')
        config = configuration(job_check='unknown')
        self.assertEqual(plan_model.derive_policy(device, config).profile, 'hdd')
        config.job_check = 'yes'
        self.assertEqual(plan_model.derive_policy(device, config).profile, 'hdd')
        config.part_match = 'no'
        self.assertEqual(plan_model.derive_policy(device, config).profile, 'inventory')

    def test_rule_fields_are_and_and_values_are_or_with_exact_prefixes(self):
        device = self.device()
        config = configuration('read')
        rule = {'match': {'vendor': ['UNMATCHED', device.vendor],
                          'model_prefix': ['UNMATCHED', device.model[:4]],
                          'platform': ['generic-linux']}}
        self.assertTrue(policy_rules.rule_matches(rule, device, config))
        rule['match']['serial'] = ['UNMATCHED']
        self.assertFalse(policy_rules.rule_matches(rule, device, config))

    def test_server_acceptance_remains_open_while_dedicated_routes_stay_manual(self):
        device = self.device()
        for platform in policy_rules.PLATFORMS:
            if platform == 'generic-linux':
                continue
            with self.subTest(platform=platform):
                config = configuration(platform=platform)
                policy = plan_model.derive_policy(device, config)
                if platform in ('dell-poweredge', 'hp-proliant', 'ibm-system-x'):
                    self.assertEqual(policy.profile, 'hdd')
                    self.assertTrue(policy.acceptance_gaps)
                elif policy_rules.preservation_platform(platform):
                    self.assertEqual(policy.profile, 'read')
                    self.assertTrue(policy.transfer_required)
                else:
                    self.assertEqual(policy.profile, 'inventory')
        config = configuration(effects=[{'route_to': 'sun-fc'}, {'route_to': 'emc-vnx2'}])
        self.assertEqual(set(policy_rules.routing_decision(device, config)['routes']), {'sun-fc', 'emc-vnx2'})
        self.assertEqual(plan_model.derive_policy(device, config).profile, 'inventory')


class PolicySchemaAudit(unittest.TestCase):
    def test_unrecognized_or_permission_expanding_fields_are_rejected(self):
        for effect in ({'command': ['dd']}, {'max_profile': 'hdd'}, {'max_profile': 'ssd'},
                       {'route_to': 'generic-linux'}, {'forbid_discard': False},
                       {'forbid_remove': 1}, {'require_full_write': 'yes'}, {},
                       {'allow_destructive': True}, {'expect_serial': 'SPOOFED'},
                       {'python': 'raise RuntimeError()'}):
            with self.subTest(effect=effect), self.assertRaises(runtime_errors.CheckError):
                policy_rules.validate_policy_document(document([effect]))
        candidate = document()
        candidate['commands'] = []
        with self.assertRaises(runtime_errors.CheckError):
            policy_rules.validate_policy_document(candidate)

    def test_schema_types_ids_sources_and_builtins_are_strict(self):
        candidates = []
        wrong = document(); wrong['schema_version'] = True; candidates.append(wrong)
        wrong = document(); wrong['schema_version'] = 2; candidates.append(wrong)
        wrong = document([{'max_profile': 'read'}]); wrong['rules'][0]['sources'] = ['unknown-source']; candidates.append(wrong)
        wrong = document([{'max_profile': 'read'}]); wrong['rules'].append(copy.deepcopy(wrong['rules'][0])); candidates.append(wrong)
        wrong = document(platform=True); wrong['platforms'][0]['id'] = 'generic-linux'; candidates.append(wrong)
        wrong = document(platform=True); wrong['platforms'][0]['title'] = '\x1b[2J'; candidates.append(wrong)
        wrong = document([{'max_profile': 'read'}]); wrong['rules'][0]['match'] = {'unknown_geometry': ['512']}; candidates.append(wrong)
        for candidate in candidates:
            with self.subTest(candidate=candidate), self.assertRaises(runtime_errors.CheckError):
                policy_rules.validate_policy_document(candidate)


class PolicyFileAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='disktest-policy-audit-')
        self.root = Path(self.temp.name)
        self.path = self.root / 'policy.json'
        self.write(document([{'max_profile': 'read'}]))

    def tearDown(self):
        self.temp.cleanup()

    def write(self, value):
        raw = json.dumps(value).encode('utf-8')
        self.path.write_bytes(raw)
        self.path.chmod(0o600)
        return raw

    def test_trusted_file_hash_and_loaded_snapshot_are_stable_after_file_edit(self):
        initial = self.path.read_bytes()
        loaded, digest, path = policy_rules.read_policy_file(str(self.path))
        self.assertEqual(digest, hashlib.sha256(initial).hexdigest())
        self.assertEqual(path, str(self.path))
        self.write(document([{'max_profile': 'inventory'}]))
        config = configuration(policy_data=loaded, policy_digest=digest, policy_file=path)
        self.assertEqual(plan_model.derive_policy(simulation.simulated_device('sata-hdd'), config).profile, 'read')
        replacement, replacement_hash, _ = policy_rules.read_policy_file(path)
        self.assertNotEqual(replacement_hash, digest)
        self.assertEqual(replacement['rules'][0]['effect']['max_profile'], 'inventory')

    def test_symlink_leaf_and_ancestor_are_rejected(self):
        leaf = self.root / 'alias.json'; leaf.symlink_to(self.path)
        alias = self.root / 'alias-directory'; alias.symlink_to(self.root, target_is_directory=True)
        for candidate in (leaf, alias / 'policy.json'):
            with self.subTest(candidate=str(candidate)), self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(candidate))

    def test_untrusted_write_permissions_on_file_or_nonsticky_parent_are_rejected(self):
        self.path.chmod(0o666)
        with self.assertRaises(runtime_errors.CheckError):
            policy_rules.read_policy_file(str(self.path))
        self.path.chmod(0o600)
        self.root.chmod(0o777)
        try:
            with self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(self.path))
        finally:
            self.root.chmod(0o700)

    def test_untrusted_regular_file_owner_is_rejected(self):
        original = os.fstat
        def changed_owner(fd):
            result = original(fd)
            if stat.S_ISREG(result.st_mode):
                fields = list(result); fields[4] = os.geteuid() + 10001
                return os.stat_result(fields)
            return result
        with mock.patch.object(os, 'fstat', changed_owner), self.assertRaises(runtime_errors.CheckError):
            policy_rules.read_policy_file(str(self.path))

    def test_nonregular_oversized_malformed_and_ambiguous_files_rejected(self):
        with self.assertRaises(runtime_errors.CheckError):
            policy_rules.read_policy_file(str(self.root))
        fifo = self.root / 'fifo'; os.mkfifo(str(fifo), 0o600)
        with self.assertRaises(runtime_errors.CheckError):
            policy_rules.read_policy_file(str(fifo))
        for raw in (b' ' * (policy_rules.POLICY_MAX_BYTES + 1), b'\xff',
                    b'{"schema_version":1,"schema_version":1}',
                    b'{"schema_version":NaN}', b'{"x":' + b'[' * 2000 + b'0' + b']' * 2000 + b'}'):
            self.path.write_bytes(raw)
            with self.subTest(length=len(raw)), self.assertRaises(runtime_errors.CheckError):
                policy_rules.read_policy_file(str(self.path))

    def test_policy_changed_during_read_is_rejected(self):
        original_read = os.read
        changed = []
        def change_during_read(fd, amount):
            data = original_read(fd, amount)
            if data and not changed:
                changed.append(True)
                with self.path.open('ab') as writer:
                    writer.write(b' ')
            return data
        with mock.patch.object(os, 'read', change_during_read), self.assertRaises(runtime_errors.CheckError):
            policy_rules.read_policy_file(str(self.path))

    def test_invalid_policy_stops_before_any_device_command(self):
        self.path.write_text('{"schema_version":NaN}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(command_runner.Runner, 'run', side_effect=AssertionError('Device command forbidden')):
            status = engine.main(['--device', '/SYNTHETIC-NOT-A-DEVICE', '--policy-file', str(self.path), '--yes'])
        self.assertEqual(status, 2)
        rendered = ' '.join(output.getvalue().split())
        self.assertIn('Not started — configuration needs attention', rendered)
        self.assertIn('Why: Missing/malformed JSON from policy-file', rendered)
        self.assertIn('Next: Correct the reported setting or file', rendered)
        self.assertIn('No device command was issued', rendered)

    def test_check_policy_never_discovers_or_runs_a_device(self):
        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(command_runner.Runner, 'run', side_effect=AssertionError('Device command forbidden')), \
             mock.patch.object(linux_discovery.Probe, 'discover', side_effect=AssertionError('Device discovery forbidden')):
            status = engine.main(['--policy-file', str(self.path), '--check-policy', '--no-log'])
        self.assertEqual(status, 0)


class WholeProgramSignalAudit(unittest.TestCase):
    def send_term(self, *args, **kwargs):
        os.kill(os.getpid(), signal.SIGTERM)
        raise AssertionError('SIGTERM did not interrupt')

    def test_sigterm_during_configuration_is_interrupted_not_configuration_failure(self):
        previous = signal.getsignal(signal.SIGTERM)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(settings_module, 'validate_config', self.send_term), \
             mock.patch.object(command_runner.Runner, 'run', side_effect=AssertionError('Device command forbidden')):
            result = engine.main(['--device', '/SYNTHETIC-NOT-A-DEVICE', '--yes'])
        self.assertEqual(result, 130)
        self.assertIn('SIGTERM', output.getvalue())
        self.assertIn('Session interrupted', output.getvalue())
        self.assertIn('Why:', output.getvalue())
        self.assertIn('Next:', output.getvalue())
        self.assertNotIn('configuration needs attention', output.getvalue())
        self.assertEqual(signal.getsignal(signal.SIGTERM), previous)

    def test_sigterm_is_not_swallowed_by_smart_json_recovery_handler(self):
        runner = mock.Mock(spec=['ui', 'available', 'run', 'audit_output'])
        runner.ui = terminal_ui.UI('never', io.StringIO()); runner.ui.output = 'concise'
        runner.available.return_value = True
        runner.run.return_value = models.CommandResult(['smartctl'], 0, '{}')
        def invoke_probe(argv):
            linux_discovery.Probe(runner).smart(models.Device('/SYNTHETIC-NOT-A-DEVICE'))
            return 99
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(engine, '_main', invoke_probe), \
             mock.patch.object(command_output, 'parse_json', self.send_term):
            result = engine.main([])
        self.assertEqual(result, 130)
        self.assertIn('SIGTERM', output.getvalue())

    def test_sigterm_during_prompt_preserves_signal_in_conclusion(self):
        output = io.StringIO()
        inventory = ['lsblk', '--bytes', '--json', '--paths', '--output',
                     'NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,MOUNTPOINTS,WWN']
        def listing_only(argv, *args, **kwargs):
            self.assertEqual(argv, inventory, 'No target or workload command is allowed before selection')
            return models.CommandResult(argv, 0, json.dumps({'blockdevices': []}))
        with contextlib.redirect_stdout(output), mock.patch('builtins.input', self.send_term), \
             mock.patch.object(os, 'geteuid', return_value=0), \
             mock.patch.object(command_runner.Runner, 'run', side_effect=listing_only) as run:
            result = engine.main([])
        run.assert_not_called()  # The log choice precedes target inventory.
        self.assertEqual(result, 130)
        self.assertIn('SIGTERM', output.getvalue())


if __name__ == '__main__':
    unittest.main()
