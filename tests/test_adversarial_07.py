"""Independent 0.7 evidence regressions; pure data/fake devices, no host disks.

Inputs are synthetic counterexamples, not observed hardware qualification.
Tests target required outcomes rather than the proposed internal class design.
"""
import copy
import io
import json
import unittest
from unittest import mock

from disktest import health_observation
from disktest import command_contracts
from disktest import simulation
from disktest import command_builders
from disktest import command_output
from disktest import disk_health
from disktest import models
from disktest import plan_model
from disktest import runtime_errors

from support.host_model import disk, execution


class AbsoluteHealth07(unittest.TestCase):
    def require_attention(self, health):
        failures, warnings = disk_health.compare_health(copy.deepcopy(health), copy.deepcopy(health))
        self.assertTrue(failures or warnings, 'Unchanged unacceptable/historical condition was silently healthy: %r' % health)

    def test_unchanged_pending_sectors_never_silent(self):
        self.require_attention({'passed': True, 'attributes': {'197': 12}})

    def test_unchanged_offline_uncorrectable_never_silent(self):
        self.require_attention({'passed': True, 'attributes': {'198': 3}})

    def test_unchanged_reallocated_history_requires_explicit_disposition(self):
        self.require_attention({'passed': True, 'attributes': {'5': 20}})

    def test_unchanged_scsi_uncorrected_history_never_silent(self):
        for kind in ('read', 'write', 'verify'):
            with self.subTest(kind=kind):
                self.require_attention({'passed': True, 'scsi_uncorrected_' + kind: 8})

    def test_unchanged_scsi_grown_defects_never_silent(self):
        self.require_attention({'passed': True, 'scsi_grown_defect_list': 10})

    def test_unchanged_nvme_media_error_history_never_silent(self):
        self.require_attention({'passed': True, 'critical_warning': 0, 'media_errors': 3})

    def test_nvme_endurance_used_above_estimate_never_silent(self):
        self.require_attention({'passed': True, 'critical_warning': 0, 'percentage_used': 120})

    def test_spare_below_reported_threshold_never_silent(self):
        obj = {'smart_status': {'passed': True}, 'nvme_smart_health_information_log':
               {'critical_warning': 0, 'available_spare': 2, 'available_spare_threshold': 10}}
        self.require_attention(health_observation.decode_health(obj))

    def test_current_normalized_attribute_failure_beats_overall_pass(self):
        obj = {'smart_status': {'passed': True}, 'ata_smart_attributes': {'table': [
            {'id': 5, 'name': 'Reallocated_Sector_Ct', 'value': 1, 'worst': 1, 'thresh': 10,
             'when_failed': 'FAILING_NOW', 'raw': {'value': 0}}]}}
        self.require_attention(health_observation.decode_health(obj))

    def test_clean_comparable_health_does_not_require_intervention(self):
        health = {'passed': True, 'attributes': {'5': 0, '197': 0, '198': 0, '199': 0},
                  'critical_warning': 0, 'percentage_used': 5, 'available_spare': 100,
                  'available_spare_threshold': 10, 'media_errors': 0}
        self.assertEqual(disk_health.compare_health(health, copy.deepcopy(health)), ([], []))

    def test_decreasing_cumulative_counter_is_uncertain_not_repaired(self):
        for key in ('media_errors', 'scsi_grown_defect_list', 'scsi_uncorrected_read', 'num_err_log_entries'):
            with self.subTest(key=key):
                failures, warnings = disk_health.compare_health({'passed': True, key: 17}, {'passed': True, key: 0})
                self.assertTrue(warnings)

    def test_new_interface_crc_is_not_claimed_as_media_fault(self):
        before = {'passed': True, 'attributes': {'199': 3}}
        after = {'passed': True, 'attributes': {'199': 4}}
        failures, warnings = disk_health.compare_health(before, after)
        self.assertTrue(warnings)
        self.assertFalse(any('199' in item for item in failures))

    def test_temperature_only_nvme_critical_warning_is_not_proven_drive_failure(self):
        # libnvme NVME_SMART_CRIT_TEMPERATURE is bit 1. The aggregate SMART
        # status may fail solely because the temperature is outside limits.
        for overall in (True, False):
            health = {'passed': overall, 'critical_warning': 2, 'temperature': 85,
                      'media_errors': 0, 'available_spare': 100, 'available_spare_threshold': 10}
            with self.subTest(overall=overall):
                failures, warnings = disk_health.compare_health(health, copy.deepcopy(health))
                self.assertEqual(failures, [], 'A thermal condition alone is not a demonstrated media/device defect')
                self.assertTrue(any('temperature' in item.lower() or 'thermal' in item.lower() for item in warnings))

    def test_temperature_bit_does_not_mask_independent_nvme_failure_bits(self):
        for warning in (3, 6, 10, 18, 34):
            health = {'passed': False, 'critical_warning': warning}
            with self.subTest(warning=warning):
                failures, _ = disk_health.compare_health(health, copy.deepcopy(health))
                self.assertTrue(failures)

    def test_vendor_specific_raw_delta_does_not_invent_sector_failures(self):
        for key in ('5', '187', '197', '198'):
            before = {'passed': True, 'attributes': {key: 0},
                      'attribute_details': {key: {'name': 'Vendor_Event_Count'}}}
            after = copy.deepcopy(before)
            after['attributes'][key] = 1
            with self.subTest(attribute=key):
                failures, warnings = disk_health.compare_health(before, after)
                self.assertEqual(failures, [], 'Vendor raw counts require their actual model definition')
                self.assertTrue(warnings)

    def test_existing_temperature_critical_warning_still_blocks_new_workload_when_enabled(self):
        ex, _, _ = execution(profile='read', max_temperature=None)
        # A different sensor/low-temperature alarm need not exceed the
        # composite high-temperature limit. The reported critical bit matters.
        health = {'passed': False, 'critical_warning': 2, 'temperature': 30}
        ex.baseline = copy.deepcopy(health)
        with self.assertRaises(runtime_errors.CheckError):
            ex.check_health_delta(health)
        self.assertFalse(ex.outcome.media_failed)
        self.assertEqual(ex.conclude(), 'DISKTEST ERROR — THERMAL')

    def test_vendor_specific_attribute_199_is_not_assumed_to_be_link_crc(self):
        ex, _, _ = execution(profile='read')
        ex.baseline = {'passed': True, 'attributes': {'199': 0},
                       'attribute_details': {'199': {'name': 'Vendor_Event_Count'}}}
        current = copy.deepcopy(ex.baseline)
        current['attributes']['199'] = 1
        with self.assertRaises(runtime_errors.CheckError):
            ex.check_health_delta(current)
        self.assertFalse(ex.outcome.path_fault)
        self.assertFalse(ex.outcome.media_failed)
        self.assertTrue(ex.outcome.warnings)


class CompletionEvidence07(unittest.TestCase):
    def test_fio_exact_bytes_do_not_override_nonzero_job_error(self):
        for error in (1, 5, 84, 110):
            obj = {'jobs': [{'error': error, 'read': {'io_bytes': 4096}, 'write': {'io_bytes': 0}}]}
            with self.subTest(error=error), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_coverage(obj, 4096, 'read')

    def test_read_evidence_rejects_any_write_bytes(self):
        for value in (1, 512, 4096, 1 << 60):
            obj = {'jobs': [{'error': 0, 'read': {'io_bytes': 4096}, 'write': {'io_bytes': value}}]}
            with self.subTest(value=value), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_coverage(obj, 4096, 'read')

    def test_boolean_float_string_and_missing_byte_counters_are_not_exact_evidence(self):
        for value in (True, False, 4096.0, '4096', None, -1, 4095, 4097):
            obj = {'jobs': [{'error': 0, 'read': {'io_bytes': value}, 'write': {'io_bytes': 0}}]}
            with self.subTest(value=value), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_coverage(obj, 4096, 'read')

    def test_duplicate_jobs_do_not_double_count_a_range(self):
        job = {'error': 0, 'read': {'io_bytes': 4096}, 'write': {'io_bytes': 0}}
        with self.assertRaises(runtime_errors.CheckError):
            command_builders.fio_coverage({'jobs': [job, copy.deepcopy(job)]}, 8192, 'read')

    def test_truncated_successful_json_is_never_evidence(self):
        result = models.CommandResult(['fio'], 0, stdout='{"jobs": []}', truncated=True)
        with self.assertRaises(runtime_errors.CheckError):
            command_output.parse_json(result)

    def test_interrupted_zero_exit_is_not_complete_required_command(self):
        ex, runner, _ = execution(profile='read')
        runner.run = mock.Mock(return_value=models.CommandResult(['dd'], 0, interrupted=True))
        with self.assertRaises(runtime_errors.Cancelled):
            ex.required(['dd', 'if=/SYNTHETIC', 'of=/dev/null', 'count=4096'])

    def test_deadline_zero_exit_is_not_complete_required_command(self):
        ex, runner, _ = execution(profile='read')
        runner.run = mock.Mock(return_value=models.CommandResult(['dd'], 0, timed_out=True))
        with self.assertRaises(runtime_errors.CheckError) as caught:
            ex.required(['dd', 'if=/SYNTHETIC', 'of=/dev/null', 'count=4096'])
        self.assertNotIsInstance(caught.exception, runtime_errors.Cancelled)
        self.assertTrue(caught.exception.command_result.timed_out)
        self.assertEqual(ex.outcome.findings[-1]["category"], "timeout")


class SafetyIsolation07(unittest.TestCase):
    def test_policy_prohibited_oem_never_acquires_write_steps(self):
        for brand in ('EMC', 'Dell EMC', 'DGC', 'SUN', 'Sun Microsystems'):
            dev = disk(vendor=brand)
            cfg = models.Config(brand='Generic', allow_destructive=True, yes=True)
            with self.subTest(brand=brand):
                steps = plan_model.build_plan(dev, cfg, plan_model.derive_policy(dev, cfg))
                self.assertFalse(any(s.mutation for s in steps))

    def test_hp_read_default_survives_media_and_read_backend_changes(self):
        for media in ('ssd', 'hdd'):
            for backend in ('dd', 'fio'):
                dev = disk(vendor='HPE', media=media)
                cfg = models.Config(brand='SEAGATE', command_backends={'read': backend}, allow_destructive=True)
                with self.subTest(media=media, backend=backend):
                    keys = {s.key for s in plan_model.build_plan(dev, cfg, plan_model.derive_policy(dev, cfg))}
                    self.assertTrue({'front', 'tail', 'read'} <= keys)
                    self.assertFalse(keys & {'zero', 'discard'})

    def test_unknown_formats_do_not_become_payload_writable_after_operator_confirmation(self):
        for logical in (520, 528, 4104, 4112, 4160):
            dev = disk(logical=logical, physical=logical, size=logical * 100000)
            cfg = models.Config(allow_destructive=True, yes=True, audited=True)
            with self.subTest(logical=logical):
                steps = plan_model.build_plan(dev, cfg, plan_model.derive_policy(dev, cfg))
                self.assertFalse(any(s.mutation for s in steps))

    def test_shared_nvme_controller_namespaces_cannot_obtain_independent_ownership(self):
        first = disk(protocol='nvme', transport='pcie', media='ssd', nsid=1)
        second = copy.deepcopy(first)
        second.path = '/dev/FAKE-OTHER-NAMESPACE'
        second.nsid = 2
        second.major_minor = '240:2'
        self.assertEqual(first.lock_key(), second.lock_key())

    def test_protection_type_or_metadata_length_change_invalidates_identity(self):
        first = disk(logical=4096, physical=4096,
                     protection={'type': 2, 'bytes_per_logical_block': 8})
        for key, value in (('type', 1), ('bytes_per_logical_block', 0)):
            second = copy.deepcopy(first)
            second.protection[key] = value
            with self.subTest(key=key):
                self.assertNotEqual(first.identity(), second.identity())


class InterruptedMutation07(unittest.TestCase):
    def test_skipped_sample_gets_both_persistence_barriers_before_later_mutation(self):
        from support.workflow import session

        class SkipFront(simulation.SimRunner):
            def run(self, argv, *args, **kwargs):
                result = super().run(argv, *args, **kwargs)
                if argv[0] == 'fio' and '--rw=write' in argv:
                    result.skipped = True
                return result

        outcome, runner, _, _ = session(runner_class=SkipFront)
        skipped = next(i for i, argv in enumerate(runner.history)
                       if argv[0] == 'fio' and '--rw=write' in argv)
        subsequent = runner.history[skipped + 1:]
        next_write = next(i for i, argv in enumerate(subsequent)
                          if command_contracts.command_effect(argv) in ('metadata', 'payload-write', 'deallocate'))
        barriers = subsequent[:next_write]
        sample_target = next(x.split('=', 1)[1] for x in runner.history[skipped] if x.startswith('--filename='))
        # This SATA simulation exposes a bound SCSI-generic endpoint for
        # the device cache barrier, in addition to Linux buffer writeback.
        hardware_barrier = ['sg_sync', runner.device.sg]
        self.assertIn(['blockdev', '--flushbufs', sample_target], barriers)
        self.assertIn(hardware_barrier, barriers)
        self.assertLess(barriers.index(['blockdev', '--flushbufs', sample_target]),
                        barriers.index(hardware_barrier))
        self.assertIn('front', outcome.required_missing)
        self.assertNotIn('front', outcome.completed)
        self.assertEqual(outcome.verdict, 'DISKTEST ERROR — INCOMPLETE')

    def test_failed_persistence_after_skip_prevents_all_later_mutations(self):
        from support.workflow import session

        class SkipThenFlushFails(simulation.SimRunner):
            skipped_front = False

            def run(self, argv, *args, **kwargs):
                result = super().run(argv, *args, **kwargs)
                if argv[0] == 'fio' and '--rw=write' in argv:
                    self.skipped_front = True
                    result.skipped = True
                elif self.skipped_front and argv[:2] == ['blockdev', '--flushbufs']:
                    result.returncode = 5
                    result.stderr = 'Synthetic skipped-write persistence error: Input/output error'
                return result

        outcome, runner, _, _ = session(runner_class=SkipThenFlushFails)
        skipped = next(i for i, argv in enumerate(runner.history)
                       if argv[0] == 'fio' and '--rw=write' in argv)
        self.assertFalse(any(command_contracts.command_effect(argv) in ('metadata', 'payload-write', 'deallocate')
                             for argv in runner.history[skipped + 1:]))
        self.assertEqual(outcome.verdict, 'DISKTEST ERROR — CONNECTION')
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertEqual(outcome.persisted_bytes, 0)
        self.assertIn('front', outcome.required_missing)

    def test_skipping_layout_creation_does_not_start_further_layout_or_payload_work(self):
        from support.workflow import session

        class SkipLayout(simulation.SimRunner):
            def run(self, argv, *args, **kwargs):
                result = super().run(argv, *args, **kwargs)
                if argv[0] == 'parted' and 'mklabel' in argv:
                    result.skipped = True
                return result

        outcome, runner, _, _ = session(runner_class=SkipLayout)
        skipped = next(i for i, argv in enumerate(runner.history)
                       if argv[0] == 'parted' and 'mklabel' in argv)
        self.assertFalse(any(command_contracts.command_effect(argv) in ('metadata', 'payload-write', 'deallocate')
                             for argv in runner.history[skipped + 1:]))
        self.assertIn('INTERRUPTED', outcome.verdict)
        self.assertIn('prepare', outcome.required_missing)
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertEqual(outcome.read_bytes, 0)


if __name__ == '__main__':
    unittest.main()
