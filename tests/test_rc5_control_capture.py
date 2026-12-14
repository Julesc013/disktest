"""The supplementary gallery must reject false custody and partial evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('control_capture_rc5', ROOT / 'tools/capture_control_rc5.py')
capture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


class ControlCaptureEvidenceTests(unittest.TestCase):
    def record(self, **changes):
        payload = {'state': 'paused', 'observed_task_states': {'T': 2},
                   'coverage_validated': False, 'hardware_quiescence_established': False,
                   'reported_bytes': 512, 'expected_bytes': capture.CAPACITY,
                   'no_increase_active_seconds': 16.0, 'control_open': True}
        payload.update(changes)
        return {'kind': 'command.status', 'sequence': 1, 'payload': payload}

    def test_complete_observation_is_accepted_but_false_paused_census_is_rejected(self):
        self.assertEqual(len(capture.require_status_evidence([self.record()], 'dd_direct')), 1)
        for states in (None, {}, {'D': 1}, {'T': 1, '?': 1}, {'T': 0}, {'T': True}):
            with self.subTest(states=states), self.assertRaisesRegex(RuntimeError, 'all-stopped'):
                capture.require_status_evidence([self.record(observed_task_states=states)], 'dd_direct')

    def test_status_cannot_be_promoted_to_coverage_or_hardware_settlement(self):
        for field in ('coverage_validated', 'hardware_quiescence_established'):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, 'Provisional status'):
                capture.require_status_evidence([self.record(**{field: True})], 'dd_direct')

    def test_stall_requires_an_observed_interval_and_partial_native_count(self):
        self.assertTrue(capture.require_status_evidence([self.record()], 'dd_read_stall'))
        for changes in ({'no_increase_active_seconds': 1}, {'reported_bytes': None},
                        {'reported_bytes': capture.CAPACITY}, {'expected_bytes': 4096}):
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                capture.require_status_evidence([self.record(**changes)], 'dd_read_stall')

    def test_boundary_example_requires_continuing_not_stopped_worker_evidence(self):
        with self.assertRaisesRegex(RuntimeError, 'continuing worker'):
            capture.require_status_evidence([self.record()], 'boundary')
        self.assertTrue(capture.require_status_evidence([
            self.record(state='waiting', observed_task_states={'S': 1})], 'boundary'))

    def test_live_partial_tail_is_not_accepted_as_completed_or_missing_sequence(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'actual.jsonl'
            record = self.record()
            raw = json.dumps(record) + '\n'
            path.write_text(raw + '{"sequence":', encoding='utf-8')
            self.assertEqual(capture.read_events(path), [record])
            with self.assertRaisesRegex(RuntimeError, 'partial event'):
                capture.read_events(path, complete=True)
            later = copy.deepcopy(record)
            later['sequence'] = 3
            path.write_text(raw + json.dumps(later) + '\n', encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'lost or duplicated'):
                capture.read_events(path, complete=True)

    def test_actual_slow_success_can_finish_after_the_generic_eight_second_wait(self):
        session = capture.PtySession(self, mode='boundary', duration=9,
                                     timeout=capture.COMMAND_TIMEOUT)
        try:
            result = capture.wait_for_result(session)
            self.assertEqual(result['returncode'], 0)
            self.assertEqual(result['actor_state'], 'terminated')
            self.assertFalse(result['timed_out'])
            self.assertFalse(result['cleanup_causes'])
            self.assertGreaterEqual(result['elapsed'], 9)
        finally:
            session.close()

    def test_actual_boundary_capture_survives_delayed_harness_after_live_status(self):
        # Reproduce a busy qualification host: the actual live status was
        # observed, but this observer was not scheduled for >1.6 seconds.
        # This must not turn into a false or missing continuing-worker frame.
        real_wait = capture.wait_for_status
        calls = 0
        def delayed(*args, **kwargs):
            nonlocal calls
            observed = real_wait(*args, **kwargs)
            calls += 1
            if calls == 1:
                time.sleep(2.0)
            return observed
        with tempfile.TemporaryDirectory() as temporary, mock.patch.object(capture, 'wait_for_status', side_effect=delayed):
            prior = capture.renderer.TEXT_ONLY
            capture.renderer.TEXT_ONLY = True
            try:
                result = capture.capture_case(('continuing-boundary-100x40', 'boundary', 100, 40), Path(temporary))
            finally:
                capture.renderer.TEXT_ONLY = prior
            self.assertEqual(result['returncode'], 0)
            self.assertEqual(result['actor_state'], 'terminated')
            self.assertEqual(len(result['images']), 2)
            self.assertGreaterEqual(calls, 2)
            self.assertFalse(result['interrupted'])

    def test_continuing_capture_rechecks_an_unchanged_counter_before_release(self):
        # The 3.14 observer saw 96 twice. Hold the first real snapshot for
        # one more read, then require a newer value from the running child.
        session_type = capture.PtySession
        seen = []

        class DelayedSnapshot(session_type):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                source = self.counter

                def read():
                    self.test.assertFalse(self.release_marker.exists())
                    value = seen[0] if len(seen) == 1 else source.read_text()
                    seen.append(value)
                    return value
                self.counter = mock.Mock(read_text=read)

        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(capture, 'PtySession', DelayedSnapshot), \
                mock.patch.object(capture.renderer, 'TEXT_ONLY', True):
            result = capture.capture_case(('continuing-boundary-80x40', 'boundary', 80, 40), Path(temporary))
        self.assertEqual(seen[0], seen[1])
        self.assertGreater(int(seen[-1]), int(seen[0]))
        self.assertEqual(result['returncode'], 0)
        self.assertEqual(result['actor_state'], 'terminated')

    def test_progress_check_rejects_a_stall_regression_or_completed_worker(self):
        for values, text, observed_at, reason in (
                (['96', '96'], '', 3.1, 'No continuing worker progress'),
                (['96', '95'], '', .2, 'went backwards'),
                (['96', '97'], 'FINAL_RESULT {}', .2, 'finished before progress'),
                (['96', '97'], '', 3.1, 'No continuing worker progress')):
            with self.subTest(values=values, text=text):
                session = mock.Mock(test=self, text=text)
                session.counter.read_text.side_effect = values
                # At 3.1 s even a new value cannot satisfy a 3 s deadline.
                with mock.patch('support.worker_pty.time.monotonic', side_effect=[0., .1, observed_at, 3.2]), \
                        self.assertRaisesRegex(AssertionError, reason):
                    capture.PtySession.wait_for_counter_advance(session)

    def test_boundary_fixture_release_deadline_cannot_claim_success(self):
        session = capture.PtySession(self, mode='boundary', duration=.3,
                                     timeout=capture.COMMAND_TIMEOUT, controlled_release=True)
        try:
            result = capture.wait_for_result(session)
            self.assertEqual(result['returncode'], 2)
            self.assertEqual(result['actor_state'], 'terminated')
            self.assertNotIn('WORKER_DONE', result['stdout'])
            self.assertFalse(result['timed_out'])
        finally:
            session.close()

    def test_missing_final_result_fails_at_the_bounded_capture_deadline(self):
        session = mock.Mock()
        session.wait.side_effect = AssertionError('Missing FINAL_RESULT')
        with self.assertRaisesRegex(AssertionError, 'Missing FINAL_RESULT'):
            capture.wait_for_result(session)
        session.wait.assert_called_once_with('FINAL_RESULT ', deadline=40)
        session.result.assert_not_called()


if __name__ == '__main__':
    unittest.main()
