"""Independent one-procedure UX audit; synthetic backends only, never device I/O."""
import contextlib
import copy
import io
import json
from pathlib import Path
import unittest
from unittest import mock

from disktest import command_runner
from disktest import constants
from disktest import disk_health
from disktest import engine
from disktest import execution_flow
from disktest import linux_discovery
from disktest import models
from disktest import operator_review
from disktest import plan_model
from disktest import simulation
from disktest import terminal_ui



class ChoiceUI(terminal_ui.UI):
    """Review facts without accepting a hidden workflow or scope chooser."""
    def __init__(self, brand='Dell'):
        super().__init__('never', io.StringIO())
        self.option_sets = []
        self.brand = brand

    def question(self, label, default='', choices=None, hint='', validator=None, help_text='', show_choices=True, quit_on_no=False, **kwargs):
        options = tuple(choices or ())
        self.option_sets.append(options)
        if options == ('yes', 'no'):
            return 'yes'
        if options == ('short', 'long', 'both', 'none'):
            return 'none'
        if not options:
            return validator(self.brand) if validator else self.brand
        raise AssertionError('Unexpected decision options: ' + repr(options))


class WizardIntentAudit(unittest.TestCase):
    def device(self, scenario='sata-ssd'):
        return simulation.SimRunner(scenario, terminal_ui.UI('never', io.StringIO())).device

    def test_audit_automatically_derives_workload_without_a_scope_or_work_choice(self):
        for scenario, expected in (('sata-hdd', 'hdd'), ('sata-ssd', 'ssd'), ('hpe-hdd', 'hdd')):
            with self.subTest(scenario=scenario):
                config = models.Config()
                device = self.device(scenario)
                ui = ChoiceUI()
                probe = mock.Mock()
                probe.discover.side_effect = AssertionError('Fact review must not rediscover the drive')
                operator_review.audit_settings(config, device, probe, ui)
                self.assertEqual(plan_model.derive_policy(device, config).profile, expected)
                self.assertNotIn(('workshop', 'read', 'info'), ui.option_sets)
                self.assertNotIn(('technical', 'company'), ui.option_sets)
                self.assertFalse(config.allow_destructive)

    def test_new_measured_media_replaces_previous_automatic_sequence(self):
        config = models.Config()
        ui = ChoiceUI()
        for scenario, expected in (('sata-ssd', 'ssd'), ('sata-hdd', 'hdd')):
            device = self.device(scenario)
            operator_review.audit_settings(config, device, mock.Mock(), ui)
            self.assertEqual(plan_model.derive_policy(device, config).profile, expected)
            self.assertFalse(config.allow_destructive)

    def test_repeated_audit_invalidates_approval_only_when_the_bound_drive_changes(self):
        for change_identity in (False, True):
            with self.subTest(change_identity=change_identity):
                config = models.Config(brand='Dell')
                device = self.device('sata-ssd')
                ui = ChoiceUI(brand='Dell')
                operator_review.audit_settings(config, device, mock.Mock(), ui)
                config.job_check = 'yes'
                config.allow_destructive = True
                reviewed = copy.deepcopy(device)
                if change_identity:
                    reviewed.serial += '-DIFFERENT-DRIVE'
                    reviewed.wwn += '2'
                operator_review.audit_settings(config, reviewed, mock.Mock(), ui)
                self.assertEqual(config.job_check, 'unknown' if change_identity else 'yes')
                self.assertEqual(config.allow_destructive, not change_identity)
                self.assertEqual(config.expect_serial, reviewed.serial)
                self.assertTrue(config.audited)

    def test_oem_declaration_does_not_overwrite_or_reprobe_reported_identity(self):
        config = models.Config()
        device = self.device('nvme-ssd')
        device.vendor = ''
        before = device.identity()
        ui = ChoiceUI(brand='Dell')
        probe = mock.Mock()
        probe.discover.side_effect = AssertionError('No duplicate probe for label brand')
        operator_review.audit_settings(config, device, probe, ui)
        self.assertEqual(device.vendor, '')
        self.assertEqual(device.identity(), before)
        self.assertEqual(config.brand, 'Dell')
        self.assertEqual(config.expect_vendor, '')
        self.assertNotIn('emc', disk_health.brand_flags(device, config.brand))
        self.assertFalse(config.allow_destructive)
        probe.discover.assert_not_called()

    def test_identity_review_is_not_itself_job_or_destructive_authorization(self):
        config = models.Config()
        device = self.device()
        operator_review.audit_settings(config, device, mock.Mock(), ChoiceUI())
        self.assertTrue(config.audited)
        self.assertEqual(plan_model.derive_policy(device, config).profile, 'ssd')
        self.assertEqual(config.job_check, 'unknown')
        self.assertFalse(config.allow_destructive)

    def test_change_drive_to_other_media_rebuilds_plan_without_old_profile_loop(self):
        devices = [self.device('sata-ssd'), self.device('sata-hdd')]
        plans = []
        jobs = []
        approval_count = []
        captured = io.StringIO()
        original_plan = operator_review.print_plan

        def capture_plan(device, config, policy, *args, **kwargs):
            plans.append(policy.profile)
            return original_plan(device, config, policy, *args, **kwargs)

        def question(instance, label, default='', choices=None, hint='', validator=None, help_text='', show_choices=True, quit_on_no=False, **kwargs):
            options = tuple(choices or ())
            if label.startswith('Are all these work-order'):
                jobs.append(default)
                return 'yes'
            if options == ('yes', 'no'):
                return 'yes'
            if options == ('short', 'long', 'both', 'none'):
                return 'none'
            if 'commands' in options and 'settings' in options:
                approval_count.append(True)
                if len(approval_count) == 1:
                    return 'change'
                return 'no'
            if options == ('retry', 'stop'):
                return 'stop'
            if not options:
                answer = default or devices[0].path
                return validator(answer) if validator else answer
            raise AssertionError('Unexpected decision options: ' + repr(options))

        with contextlib.redirect_stdout(captured), \
             mock.patch.object(terminal_ui.UI, 'question', question), \
             mock.patch.object(simulation.SimProbe, 'discover', side_effect=[copy.deepcopy(item) for item in devices + devices[1:]]), \
             mock.patch.object(operator_review, 'print_plan', side_effect=capture_plan), \
             mock.patch.object(execution_flow, 'execute', side_effect=AssertionError('Declined plans cannot execute')):
            result = engine.main(['--simulate', 'sata-ssd', '--interactive', '--no-log', '--color', 'never'])
        self.assertEqual(result, 130, captured.getvalue())
        self.assertEqual(plans[0], 'ssd', captured.getvalue())
        self.assertEqual(plans[-1], 'hdd', captured.getvalue())
        self.assertEqual(jobs, ['no', 'no'], captured.getvalue())
        self.assertEqual(len(approval_count), 2, captured.getvalue())

    def test_unrecognized_prose_cannot_become_yes(self):
        ui = terminal_ui.UI('never', io.StringIO())
        with mock.patch('builtins.input', side_effect=['yeah do whatever', 'read or ssd?', 'no']):
            answer = ui.question('Approval', 'no', ('yes', 'no', 'commands', 'settings', 'back'))
        self.assertEqual(answer, 'no')

    def test_command_help_request_is_non_authorizing(self):
        ui = terminal_ui.UI('never', io.StringIO())
        with mock.patch('builtins.input', return_value='what commands and arguments will run?'):
            answer = ui.question('Approval', 'no', ('yes', 'no', 'commands', 'settings', 'back'))
        self.assertEqual(answer, 'commands')


class QuietFailureEvidenceAudit(unittest.TestCase):
    def test_native_stderr_survives_a_quiet_smart_failure_in_blocked_summary(self):
        output = io.StringIO()
        ui = terminal_ui.UI('never', output)

        class FailedQuery(command_runner.Runner):
            def available(self, name):
                return True
            def run(self, argv, **kwargs):
                result = models.CommandResult(argv, 2, '', 'SYNTHETIC native error: Permission denied reading device admin command\n')
                self.history.append(list(argv))
                self.ui.say('$ ' + ' '.join(argv))
                self.report_suppressed_error(result, False)
                return result

        runner = FailedQuery(ui)
        probe = linux_discovery.Probe(runner, ui)
        device = simulation.simulated_device('sata-hdd')
        probe._enrich(device, verbose=True)
        config = models.Config(profile='read')
        policy = plan_model.derive_policy(device, config)
        operator_review.show_blocked(device, config, policy, ui, probe)
        self.assertEqual(policy.profile, 'inventory')
        self.assertIn('Permission denied', output.getvalue())
        self.assertIn('smartctl', output.getvalue())


class FrozenWorkloadAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parent / 'fixtures' / 'workload_0_2_0.json'
        cls.fixture = json.loads(source.read_text(encoding='utf-8'))
        if cls.fixture['source_sha256'] != '8025cab4ad0020900706ca4c85c74356771524226fed252ebd3742522bef2a09':
            raise AssertionError('Compatibility oracle must retain the independently reviewed frozen source provenance')

    def run_synthetic(self, scenario, settings):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner(scenario, ui)
        probe = simulation.SimProbe(runner, ui)
        config = models.Config(job_check='yes', **settings)
        # The reviewed target must carry the same measured kernel classification
        # as later gates. Keep the frozen commands and coverage oracle unchanged.
        observed = probe.discover(runner.device.path, verbose=False)
        result = execution_flow.execute(observed, config, runner, probe, ui)
        return result, runner.history

    def test_frozen_workloads_change_only_for_reviewed_contract_deltas(self):
        self.assertEqual(len(self.fixture['cases']), 8)
        for case in self.fixture['cases']:
            with self.subTest(scenario=case['scenario'], settings=case['settings']), \
                 mock.patch('subprocess.Popen', side_effect=AssertionError('All audit workloads must remain synthetic')):
                after, after_commands = self.run_synthetic(case['scenario'], case['settings'])
                before = case['expected']
                if case['scenario'] == 'hpe-hdd':
                    # 0.8.5 removes the mistaken HPE payload prohibition. Its
                    # reviewed default now uses the same sample/read sequence
                    # as the independently frozen ATA SSD oracle, with the same
                    # 512-byte geometry, capacity, path and barrier command.
                    before = next(item['expected'] for item in self.fixture['cases']
                        if item['scenario'] == 'sata-ssd' and not item['settings']['discard'])
                # Keep the independently frozen 0.2 source oracle. 0.7 reviewed
                # changes: no redundant scratch read, no default HDD compare,
                # direct zero writes, persistence after verified sample jobs,
                # and explicit discard range. The 0.9 reviewed fio process
                # contract adds exactly one thread=1 after numjobs=1; original
                # oracle bytes remain unchanged. Discovery-query frequency is no
                # longer a workload contract; all payload/metadata/barrier argv
                # remain exact after only the transformations declared below.
                device = simulation.simulated_device(case['scenario'])
                guard = disk_health.scsi_sense_command(device)
                guards = [argv for argv in after_commands if argv == guard]
                def workload(argv):
                    return (argv[0] in ('dd', 'fio', 'parted', 'wipefs', 'blockdev', 'sg_sync',
                        'partprobe', 'udevadm', 'mkfs.ext4', 'mke2fs', 'e2fsck', 'blkdiscard', 'sg_start')
                        or argv[0] == 'nvme' and argv[1] in ('flush', 'device-self-test')
                        or argv[0] == 'smartctl' and '-t' in argv
                        or argv[0] == 'hdparm' and '-F' in argv)
                barrier = next((argv for argv in before['commands'] if argv[0] == 'sg_sync'
                    or argv[:2] == ['nvme', 'flush'] or argv[:2] == ['hdparm', '-F']), None)
                expected = []
                refresh = 0
                omitted = []
                for original in before['commands']:
                    if not workload(original):
                        continue
                    argv = original[:]
                    # RC13 removes only the unconditional teardown notice
                    # and its global settle after the original ordered wipes
                    # and barriers. Healthy fixture topology is already empty.
                    if argv == ['partprobe', device.path]:
                        refresh += 1
                        if refresh == 2:
                            self.assertIn(['wipefs', '--all', device.path], expected[-4:])
                            omitted.append(argv)
                            continue
                    if refresh == 2 and argv == ['udevadm', 'settle', '--timeout=20'] and len(omitted) == 1:
                        omitted.append(argv)
                        continue
                    if argv[0] == 'dd' and 'of=/dev/null' in argv and 'if=' + device.path not in argv:
                        continue
                    if argv[0] == 'fio' and '--verify_pattern=0x00' in argv:
                        continue
                    if argv[0] == 'fio' and argv[1:] != ['--version']:
                        self.assertIn('--numjobs=1', argv)
                        self.assertFalse(any(arg.startswith('--thread') for arg in argv),
                                         'Frozen source must not acquire a later process setting')
                        argv.insert(argv.index('--numjobs=1') + 1, '--thread=1')
                    if argv[0] == 'dd' and 'if=/dev/zero' in argv:
                        argv.append('oflag=direct')
                    if argv[0] == 'blkdiscard':
                        argv = ['blkdiscard', '--verbose', '--offset', '0', '--length', str(device.size), device.path]
                    expected.append(argv)
                    if argv[0] == 'fio' and '--rw=write' in argv:
                        target = next(arg.split('=', 1)[1] for arg in argv if arg.startswith('--filename='))
                        expected += [['blockdev', '--flushbufs', target], barrier]
                self.assertEqual(omitted, [['partprobe', device.path], ['udevadm', 'settle', '--timeout=20']]
                                 if refresh == 2 else [])
                self.assertLessEqual(refresh, 2)
                self.assertEqual([argv for argv in after_commands if workload(argv)], expected)
                self.assertEqual(bool(guards), device.protocol == 'scsi')
                self.assertTrue(after.verdict.startswith('PASS'), after)
                profile = plan_model.derive_policy(device, models.Config(**case['settings'])).profile
                # 0.7 counts union coverage, not aggregate bytes transferred.
                # These frozen fixtures have 1GiB front/tail samples: on their
                # small disks they overlap; the overlap must not be counted twice.
                if profile == 'hdd' and case['scenario'] != 'hpe-hdd':
                    self.assertEqual(after.full_written_bytes, device.size)
                    self.assertEqual(after.written_bytes, device.size)
                    self.assertEqual(after.full_compared_bytes, 0)
                    self.assertEqual(after.read_bytes, constants.GIB)
                    self.assertEqual(after.compared_bytes, constants.GIB)
                elif profile == 'ssd' or case['scenario'] == 'hpe-hdd':
                    self.assertEqual(after.read_bytes, device.size)
                    self.assertEqual(after.written_bytes, device.size - constants.MIB)
                    self.assertEqual(after.compared_bytes, device.size - constants.MIB)
                else:
                    self.assertEqual(after.read_bytes, device.size)
                    self.assertEqual(after.written_bytes, 0)
                    self.assertEqual(after.compared_bytes, 0)


if __name__ == '__main__':
    unittest.main()
