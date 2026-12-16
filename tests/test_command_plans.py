"""Shared command preview/execution and explicit NVMe capability regressions.

No real device or storage executable is used. A development candidate can be
selected explicitly through DISKTEST_COMMAND_TEST_SOURCE; default tests delivered
source. Synthetic command traces are compared against the shared preview rows.
"""
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

if os.environ.get('DISKTEST_COMMAND_TEST_SOURCE'):
    spec = importlib.util.spec_from_file_location('disktest_command_candidate', os.environ['DISKTEST_COMMAND_TEST_SOURCE'])
    dc = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = dc
    spec.loader.exec_module(dc)
else:
    import runtime_fixture as dc


def synthetic_config(profile='auto', **kwargs):
    return dc.Config(profile=profile, platform='generic-linux', allow_destructive=True,
                     job_check='yes', self_test='both', recovery='stop', **kwargs)


def workload(argv):
    return (argv[0] in ('dd', 'fio', 'parted', 'wipefs', 'blockdev', 'sg_sync', 'partprobe',
                        'udevadm', 'mkfs.ext4', 'e2fsck', 'blkdiscard', 'sg_start', 'lsblk')
            or argv[0] == 'nvme' and argv[1] in ('flush', 'device-self-test')
            or argv[0] == 'smartctl' and '-t' in argv
            or argv[0] == 'hdparm' and '-F' in argv)


class CommandPlans(unittest.TestCase):
    def test_exact_read_and_zero_bytes_flags_are_retained(self):
        target = '/proc/self/fd/123'
        length = 3 * dc.MIB + 4096
        self.assertEqual(dc.read_command(target, length), ['dd', 'if=' + target, 'of=/dev/null', 'bs=4M',
            'iflag=direct,fullblock,count_bytes', 'count=' + str(length), 'status=progress'])
        self.assertEqual(dc.zero_command(target, length), ['dd', 'if=/dev/zero', 'of=' + target, 'bs=4M',
            'iflag=fullblock,count_bytes', 'count=' + str(length), 'conv=fdatasync,nocreat', 'status=progress'])

    def test_flush_targets_child_buffers_and_correct_physical_command_scope(self):
        ata = dc.Device('/dev/FAKE', protocol='ata')
        self.assertEqual(dc.flush_commands(ata, '/proc/self/fd/11', '/proc/self/fd/10'),
            [['blockdev', '--flushbufs', '/proc/self/fd/11'], ['hdparm', '-F', '/proc/self/fd/10']])
        scsi = dc.Device('/dev/FAKE', protocol='scsi', sg='/dev/FAKE-SG')
        self.assertEqual(dc.flush_commands(scsi, 'PART')[-1], ['sg_sync', '/dev/FAKE-SG'])
        nvme = dc.Device('/dev/FAKE', protocol='nvme', controller='/dev/FAKE-CTRL', nsid=7)
        self.assertEqual(dc.flush_commands(nvme, 'PART')[-1], ['nvme', 'flush', '/dev/FAKE-CTRL', '-n', '7'])

    def test_fio_jobs_include_sector_tail_and_no_implicit_file_or_state_creation(self):
        dev = dc.Device('/SYNTHETIC', logical=4096, size=2 * dc.MIB)
        jobs = dc.fio_commands(dev, '/proc/self/fd/7', 8192, dc.MIB + 4096, 'sample')
        self.assertEqual([length for _, length in jobs], [dc.MIB, 4096])
        self.assertIn('--offset=8192', jobs[0][0])
        self.assertIn('--offset=' + str(8192 + dc.MIB), jobs[1][0])
        self.assertIn('--bs=4096', jobs[1][0])
        for argv, _ in jobs:
            for flag in ('--verify=crc32c', '--do_verify=1', '--end_fsync=1', '--allow_file_create=0',
                         '--verify_state_save=0', '--verify_dump=0', '--direct=1', '--rw=write'):
                self.assertIn(flag, argv)
        compare = dc.fio_commands(dev, '/SYNTHETIC', 0, 4096, 'compare')[0][0]
        self.assertIn('--readonly', compare)
        self.assertIn('--verify_pattern=0x00', compare)
        self.assertNotIn('--do_verify=1', compare)

    def test_selftest_commands_preserve_protocol_mapping(self):
        sata = dc.Device('/dev/FAKE', protocol='ata', smart_type='sat,12')
        self.assertEqual(dc.selftest_command(sata, 'long'), ['smartctl', '-t', 'long', '-d', 'sat,12', '/dev/FAKE'])
        nvme = dc.Device('/dev/FAKE', protocol='nvme', controller='/dev/FAKE-CTRL', nsid=3)
        self.assertEqual(dc.selftest_command(nvme, 'short'), ['nvme', 'device-self-test', '/dev/FAKE-CTRL', '-n', '3', '-s', '1'])
        with self.assertRaises(dc.CheckError):
            dc.selftest_command(nvme, 'abort')

    def test_preview_workload_order_and_actual_execution_are_identical(self):
        cases = [('sata-hdd', 'hdd'), ('sas-hdd', 'hdd'), ('sata-ssd', 'ssd'),
                 ('nvme-4kn', 'ssd'), ('hpe-hdd', 'hdd'), ('sata-hdd', 'read')]
        for scenario, profile in cases:
            with self.subTest(scenario=scenario, profile=profile):
                ui = dc.UI('never', io.StringIO())
                runner = dc.SimRunner(scenario, ui)
                probe = dc.SimProbe(runner, ui)
                dev = probe.discover(runner.device.path, verbose=False)
                config = synthetic_config(profile)
                policy = dc.derive_policy(dev, config)
                preview = dc.command_plan(dev, config, policy)
                # These fixtures complete the entire write. Verify that
                # no conditional sample leaks into their successful branch.
                conditional = [row for stage in preview for row in stage.rows
                               if row.condition and row.condition.startswith("Only after deliberate shortening")]
                if profile == "hdd" and scenario in ("sata-hdd", "sas-hdd"):
                    self.assertTrue(any(row.argv and row.argv[0] == "fio" for row in conditional))
                    self.assertTrue(all("before any zero write" in row.condition for row in conditional))
                else:
                    self.assertFalse(conditional)
                # Healthy synthetic cleanup converges before notification.
                refresh = [row for stage in preview if stage.key == "teardown" for row in stage.rows
                           if row.condition.startswith("Only if the exact reviewed child remains")]
                self.assertEqual(len(refresh), int(any(stage.key == "teardown" for stage in preview)))
                planned = [row.argv for stage in preview for row in stage.rows
                           if row.argv and workload(row.argv) and row not in conditional + refresh]
                part = dev.path + ('p1' if dev.protocol == 'nvme' else '1')
                planned = [[arg.replace(dc.PLAN_SCRATCH_TARGET, part) for arg in argv] for argv in planned]
                runner.history.clear()
                result = dc.Execution(dev, config, runner, probe, ui).execute()
                self.assertTrue(result.verdict.startswith(('PASS', 'LIMITED')), result.failures)
                actual = [argv for argv in runner.history if workload(argv)]
                self.assertEqual(planned, actual)

    def test_current_child_is_wiped_and_flushed_before_parent_replacement(self):
        dev = dc.simulated_device('sas-hdd')
        dev.children = [dc.Child('/dev/FAKE1', '8:241', dc.MIB, 128 * dc.MIB)]
        config = synthetic_config('hdd')
        argv = [row.argv for row in dc.step_command_rows(dev, config, 'prepare') if row.argv]
        self.assertEqual(argv[:3], [['wipefs', '--all', '/dev/FAKE1'],
                                    ['blockdev', '--flushbufs', '/dev/FAKE1'], ['sg_sync', dev.sg]])
        self.assertEqual(argv[3], ['parted', '--script', dev.path, 'mklabel', 'gpt'])
        cleanup = [row.argv for row in dc.step_command_rows(dev, config, 'teardown') if row.argv]
        self.assertLess(cleanup.index(['wipefs', '--all', dc.PLAN_SCRATCH_TARGET]), cleanup.index(['wipefs', '--all', dev.path]))

    def test_inventory_plan_has_no_mutating_workload_and_preview_is_pure(self):
        dev = dc.simulated_device('emc-520')
        config = synthetic_config('hdd')
        with mock.patch.object(dc.os, 'open', side_effect=AssertionError('preview opened something')), \
             mock.patch.object(dc.subprocess, 'Popen', side_effect=AssertionError('preview launched something')):
            stages = dc.command_plan(dev, config, dc.derive_policy(dev, config))
        self.assertEqual([stage.key for stage in stages], ['preflight', 'baseline', 'post'])
        self.assertFalse(any(row.argv and workload(row.argv) for stage in stages for row in stage.rows))
        self.assertIn('/proc/self/fd/N', dc.PLAN_BINDING_NOTE)
        self.assertIn('not runnable commands', dc.PLAN_BINDING_NOTE)

    def test_cancellation_fixture_interrupts_the_automatic_procedure(self):
        ui = dc.UI('never', io.StringIO())
        runner = dc.SimRunner('cancel', ui)
        probe = dc.SimProbe(runner, ui)
        device = probe.discover(runner.device.path, verbose=False)
        result = dc.Execution(device, synthetic_config(), runner, probe, ui).execute()
        self.assertIn('INTERRUPTED', result.verdict)
        self.assertIn('post', result.completed)
        self.assertEqual(result.final_observation['state'], 'current')
        self.assertNotIn('long', result.completed)
        self.assertLess(result.read_bytes, device.size)
        self.assertFalse(runner.full_read)
        self.assertTrue(result.partial_io_unknown)
        self.assertFalse(any(argv[:3] == ['smartctl', '-t', 'long'] for argv in runner.history))

    def test_optional_detach_is_shown_after_flush_with_explicit_internal_action(self):
        dev = dc.simulated_device('sas-hdd')
        config = synthetic_config('hdd', remove='scsi', hotplug_confirmed=True, slot='MOCK-1')
        rows = dc.step_command_rows(dev, config, 'remove')
        self.assertEqual([r.argv for r in rows if r.argv],
                         [['blockdev', '--flushbufs', dev.path], ['sg_sync', dev.sg],
                          ['sg_start', '--readonly', '--stop', dev.sg]])
        self.assertTrue(any(r.argv is None and dc.detach_path(dev) in r.description for r in rows))
        self.assertIn("'1\\n'", rows[-1].description)


class NvmeCapability(unittest.TestCase):
    def device(self):
        return dc.Device('/dev/FAKE-NAMESPACE', protocol='nvme', controller='/dev/FAKE-CTRL',
                         serial='SERIAL', model='MODEL', firmware='REV', logical=512, physical=512,
                         size=2 * dc.GIB, media='ssd', rpm=0, diskseq='1', wwn='FAKE-ID')

    def identify(self, value=6):
        return {'sn': 'SERIAL              ', 'mn': 'MODEL', 'fr': 'REV ', 'oacs': value}

    def test_bit_four_is_explicit_support_not_nvme_version_or_brand(self):
        dev = self.device()
        self.assertIs(dc.nvme_selftest_capability(self.identify(6), dev), False)
        self.assertIs(dc.nvme_selftest_capability(self.identify(0), dev), False)
        self.assertIs(dc.nvme_selftest_capability(self.identify(0x16), dev), True)
        self.assertIs(dc.nvme_selftest_capability(self.identify(65535), dev), True)

    def test_unknown_or_malformed_oacs_is_not_unsupported(self):
        for value in (None, False, True, -1, 65536, 6.0, '6', '0x0006', [], {}):
            with self.subTest(value=value), self.assertRaises(dc.CheckError):
                dc.nvme_selftest_capability(self.identify(value), self.device())
        data = self.identify(); del data['oacs']
        with self.assertRaises(dc.CheckError):
            dc.nvme_selftest_capability(data, self.device())

    def test_mismatched_or_missing_controller_identity_cannot_change_capability(self):
        for key, value in (('sn', ''), ('sn', 'OTHER'), ('sn', None), ('mn', 'OTHER'), ('fr', 'OTHER')):
            data = self.identify(); data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(dc.CheckError):
                dc.nvme_selftest_capability(data, self.device())

    def probe(self, payload=None, code=0, interrupted=False):
        runner = mock.Mock(spec=['ui', 'available', 'run', 'audit_output'])
        runner.ui = dc.UI('never', io.StringIO())
        runner.ui.output = 'concise'
        runner.available.return_value = True
        runner.run.return_value = dc.CommandResult(['nvme', 'id-ctrl'], code,
            json.dumps(self.identify() if payload is None else payload), interrupted=interrupted)
        return dc.Probe(runner), runner

    def test_successful_native_query_records_identity_matched_oacs_evidence(self):
        probe, runner = self.probe()
        dev = self.device()
        probe.nvme_selftest_support(dev)
        self.assertIs(dev.selftest_supported, False)
        self.assertIn('OACS=0x0006', dev.selftest_source)
        self.assertEqual(runner.run.call_args.args[0], ['nvme', 'id-ctrl', '/dev/FAKE-CTRL', '--output-format=json'])

    def test_failure_or_invalid_payload_keeps_required_selftests_open(self):
        for payload, code in ((self.identify(), 1), ({}, 0), (self.identify('6'), 0)):
            with self.subTest(payload=payload, code=code):
                probe, _ = self.probe(payload, code)
                dev = self.device()
                probe.nvme_selftest_support(dev)
                self.assertIsNone(dev.selftest_supported)
                self.assertTrue(any(item.code == 'H-SELFTEST-CAPABILITY' and
                                    set(item.operations) == {'short', 'long'} and not item.hard
                                    for item in dc.admission_findings(dev)))
                config = synthetic_config()
                policy = dc.derive_policy(dev, config)
                selected = {step.key for step in dc.build_plan(dev, config, policy)}
                self.assertEqual(policy.profile, 'ssd')
                self.assertTrue({'short', 'long'} <= dc.plan_requirements(dev, config, policy))
                self.assertFalse({'short', 'long'} & selected)
                self.assertIn('read', selected)

    def test_native_identify_identity_conflict_is_hard_and_not_capability_absence(self):
        for field in ('sn', 'mn', 'fr'):
            payload = self.identify(); payload[field] = 'OTHER'
            probe, _runner = self.probe(payload)
            dev = self.device()
            with self.subTest(field=field):
                probe.nvme_selftest_support(dev)
                self.assertIsNone(dev.selftest_supported)
                policy = dc.derive_policy(dev, synthetic_config())
                self.assertEqual(policy.profile, 'inventory')
                self.assertTrue(any(item.code == 'H-CONTROLLER-IDENTITY' and item.hard
                                    for item in dc.admission_findings(dev)))
                self.assertFalse(set(dc.ACTIVE_OPERATIONS) &
                                 {step.key for step in dc.build_plan(dev, synthetic_config(), policy)})

    def test_interrupted_query_cannot_supply_unsupported_evidence(self):
        probe, _ = self.probe(interrupted=True)
        dev = self.device()
        with self.assertRaises(dc.Cancelled):
            probe.nvme_selftest_support(dev)
        self.assertIsNone(dev.selftest_supported)

    def test_structured_capability_missing_enrichment_uses_native_fallback(self):
        dev = self.device()
        probe, runner = self.probe()
        telemetry = {'device': {'protocol': 'NVMe', 'type': 'nvme'}, 'smart_status': {'passed': True},
                     'model_name': dev.model, 'serial_number': dev.serial, 'firmware_version': dev.firmware,
                     'nvme_smart_health_information_log': {'critical_warning': 0, 'media_errors': 0}}
        probe.smart = mock.Mock(return_value=(telemetry, []))
        probe._enrich(dev, False)
        self.assertIs(dev.selftest_supported, False)
        self.assertFalse(dev.reasons)
        self.assertEqual(runner.run.call_count, 1)

    def test_changed_selftest_capability_requires_a_new_plan(self):
        expected = self.device()
        expected.selftest_supported = False
        current = copy.deepcopy(expected)
        current.selftest_supported = True
        probe, runner = self.probe()
        probe.discover = mock.Mock(return_value=current)
        with self.assertRaisesRegex(dc.CheckError, "selftest_supported changed"):
            probe.revalidate(expected)
        runner.run.assert_not_called()

    def test_proven_unsupported_does_not_issue_test_start_or_log_command(self):
        ui = dc.UI('never', io.StringIO())
        runner = dc.SimRunner('nvme-ssd', ui)
        runner.device.selftest_supported = False
        runner.device.selftest_source = 'Synthetic identity-matched OACS=0x0006'
        probe = dc.SimProbe(runner, ui)
        dev = probe.discover(runner.device.path, False)
        result = dc.Execution(dev, synthetic_config(), runner, probe, ui).execute()
        self.assertEqual(result.disposition, 'error-incomplete')
        self.assertTrue({'short', 'long'} <= set(result.required_missing))
        self.assertEqual(result.read_bytes, dev.size)
        self.assertFalse(any(argv[:2] in (['nvme', 'device-self-test'], ['nvme', 'self-test-log']) for argv in runner.history))
        plan = dc.command_plan(dev, synthetic_config(), dc.derive_policy(dev, synthetic_config()))
        self.assertFalse(any(row.argv and row.argv[:2] in (['nvme', 'device-self-test'], ['nvme', 'self-test-log'])
                             for stage in plan for row in stage.rows))


if __name__ == '__main__':
    unittest.main()
