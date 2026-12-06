"""Observed status stays visible without claiming coverage or suspension."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from disktest_core import command_runner
from disktest_core import journal
from disktest_core import process_supervision
from disktest_core import terminal_ui
from runner_fixtures import fixture_runner
from test_runner_07 import PtySession


class NativeStatusTests(unittest.TestCase):
    def test_quiet_subprocess_retains_last_report_and_distinct_ages(self):
        with tempfile.TemporaryDirectory(prefix='disktest-status-') as temporary:
            # A closed fake dd adapter reports bytes; it never opens either
            # argument. The production supervisor parses its actual pipe.
            worker = Path(temporary) / 'dd'
            worker.write_text('#!' + sys.executable + '\nimport sys,time\n'
                "print('512 bytes copied, 0.1 s',file=sys.stderr,flush=True)\n"
                'time.sleep(.35)\n')
            worker.chmod(0o700)
            ui = terminal_ui.UI('never', io.StringIO())
            runner = fixture_runner(ui, heartbeat=.04)
            runner.stall_seconds = 0
            observed = []
            ui.events.add_sink(lambda event: observed.append(event.as_dict())
                               if event.as_dict()['kind'] == 'command.status' else None)
            with mock.patch.object(ui, 'heartbeat', wraps=ui.heartbeat) as heartbeat:
                result = runner.run([str(worker), 'if=/SYNTHETIC-ONLY', 'of=/dev/null',
                    'iflag=count_bytes', 'count=4096', 'status=progress'], timeout=2)
            self.assertEqual(result.returncode, 0)
            self.assertIsNone(runner.active)
            self.assertTrue(observed)
            snapshots = [event['payload'] for event in observed]
            self.assertTrue(all(item['reported_bytes'] == 512 and item['expected_bytes'] == 4096
                                for item in snapshots))
            self.assertTrue(all(item['coverage_validated'] is False and
                                item['hardware_quiescence_established'] is False for item in snapshots))
            self.assertGreater(snapshots[-1]['output_age_seconds'], snapshots[0]['output_age_seconds'])
            self.assertGreater(snapshots[-1]['no_increase_active_seconds'],
                               snapshots[0]['no_increase_active_seconds'])
            self.assertTrue(heartbeat.call_args_list)
            for call in heartbeat.call_args_list:
                text = call.args[0]
                self.assertTrue(text.startswith('512/4096 B reported;'), text)
                for phrase in ('no increase', 'output age', 'elapsed', 'ETA unknown'):
                    self.assertIn(phrase, text)
                self.assertNotIn('full read complete', text)

    def test_boundary_control_reports_continuing_worker_without_claiming_pause(self):
        session = PtySession(self, mode='boundary', duration=1.1, lock=True)
        self.addCleanup(session.close)
        pid = session.ready()
        session.interrupt()
        session.wait('Resume this run')
        before = int(session.counter.read_text())
        session.drain(.28)
        after = int(session.counter.read_text())
        self.assertGreater(after, before)
        plain = ' '.join(session.text.split())
        self.assertIn('Native worker: PID %s / group %s' % (pid, pid), plain)
        self.assertIn('waiting; ownership retained', plain)
        self.assertNotIn('paused; ownership retained', plain)
        self.assertNotIn('Worker state: paused', plain)
        self.assertIn('This command finishes at its safe boundary', plain)
        session.interrupt()
        session.wait('Control remains open; refreshing observed status.')
        self.assertNotIn('Still paused.', session.text)
        session.answer('yes')
        result = session.result()
        self.assertEqual(result['returncode'], 0)
        self.assertFalse(result['interrupted'])

    def test_confirmed_pause_shows_task_observation_and_repeated_ctrl_c_refreshes(self):
        session = PtySession(self, duration=1.1, lock=True)
        self.addCleanup(session.close)
        pid = session.ready()
        session.interrupt()
        session.wait('Worker state: paused')
        session.drain(.08)
        before = session.counter.read_text()
        session.interrupt()
        session.wait('Still paused.')
        session.drain(.08)
        self.assertEqual(session.counter.read_text(), before)
        plain = ' '.join(session.text.split())
        self.assertGreaterEqual(plain.count('Native worker: PID %s / group %s' % (pid, pid)), 2)
        self.assertIn('Task states: T=', plain)
        self.assertIn('Freshness:', plain)
        self.assertIn('Deadline:', plain)
        self.assertIn('Recording: none', plain)
        self.assertIn('queued I/O', plain)
        session.answer('yes')
        result = session.result()
        self.assertEqual(result['returncode'], 0)
        self.assertFalse(result['interrupted'])

    def test_kernel_blocked_snapshot_never_renders_confirmed_pause(self):
        snapshot = {'reported_bytes': 512, 'expected_bytes': 4096,
                    'no_increase_active_seconds': 4.0, 'output_age_seconds': 3.0,
                    'wall_seconds': 8.0, 'state': 'kernel-blocked',
                    'stop_pending': False, 'control_open': True}
        text = command_runner.Runner._heartbeat_text(snapshot, 'dd')
        self.assertIn('kernel-blocked; ownership retained', text)
        self.assertNotIn('paused;', text)
        snapshot.update(state='completed', reported_bytes=4096)
        text = command_runner.Runner._heartbeat_text(snapshot, 'dd')
        self.assertIn('completed; ownership retained', text)
        self.assertNotIn('paused;', text)
        snapshot.update(reported_bytes=None, expected_bytes=None)
        text = command_runner.Runner._heartbeat_text(snapshot, 'worker')
        self.assertIn('completed; ownership retained', text)
        self.assertNotIn('still active', text)

    def test_interrupt_during_new_task_observation_cannot_refresh_stale_paused_state(self):
        setup = ('from disktest_core import process_supervision\n'
                 'import os,signal\n'
                 'observed=process_supervision.owned_group_states\n'
                 'injected=[False]\n'
                 'def changed_state(pgid):\n'
                 ' states=observed(pgid)\n'
                 ' if r.state=="paused" and states and not injected[0]:\n'
                 '  injected[0]=True\n'
                 '  os.kill(os.getpid(),signal.SIGINT)\n'
                 '  return ["D"]\n'
                 ' return states\n'
                 'process_supervision.owned_group_states=changed_state')
        session = PtySession(self, duration=1.3, setup=setup)
        self.addCleanup(session.close)
        session.ready()
        session.interrupt()
        session.wait('Worker state: kernel-blocked')
        session.drain(.1)
        observed = []
        for line in session.text.splitlines():
            if 'command.status category=' in line and ' {' in line:
                value = json.loads(line[line.index(' {') + 1:])
                if value.get('observed_task_states') == {'D': 1}:
                    observed.append(value)
        self.assertTrue(observed, session.text)
        self.assertTrue(all(item['state'] == 'kernel-blocked' for item in observed))
        self.assertIn('Control remains open; refreshing observed status.', session.text)
        self.assertNotIn('Still paused.', session.text)
        session.answer('yes')
        self.assertEqual(session.result()['returncode'], 0)

    def test_buffered_recording_is_not_presented_as_an_open_file_and_no_probe_runs(self):
        log = journal.EvidenceLog()
        output = io.StringIO()
        runner = command_runner.Runner(terminal_ui.UI('never', output, log=log))
        with mock.patch.object(process_supervision, 'owned_group_states',
                               side_effect=AssertionError('Presentation must not probe')):
            runner._pause_status()
        self.assertIn('buffered before destination; no file open', ' '.join(output.getvalue().split()))
        self.assertFalse(log.active)
        self.assertIsNone(log._worker_pid)


if __name__ == '__main__':
    unittest.main()
