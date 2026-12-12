"""Observed status stays visible without claiming coverage or suspension."""
import io
import json
import os
from pathlib import Path
import sys
import termios
import tempfile
import time
import unittest
from unittest import mock

from disktest_core import command_runner
from disktest_core import journal
from disktest_core import ownership_locks
from disktest_core import process_supervision
from disktest_core import runtime_errors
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

    def test_live_status_preserves_eta_state_and_stall_without_clipping_tokens(self):
        snapshot = {'state': 'running', 'stop_pending': False, 'control_open': False,
                    'reported_bytes': 2142476, 'expected_bytes': 8388608,
                    'no_increase_active_seconds': 17.2, 'output_age_seconds': 17.4,
                    'wall_seconds': 20.0}
        for width in (79, 99):
            with self.subTest(width=width):
                row = command_runner.Runner._heartbeat_display(snapshot, 'dd', width)
                self.assertLessEqual(len(row), width)
                self.assertIn('2142476/8388608 B reported', row)
                self.assertIn('no increase 17.2s', row)
                self.assertIn('ETA unknown', row)
        for state in ('paused', 'kernel-blocked', 'waiting'):
            snapshot.update(state=state, control_open=True)
            row = command_runner.Runner._heartbeat_display(snapshot, 'dd', 79)
            self.assertIn(state, row)
            self.assertIn('ETA unknown', row)
            self.assertLessEqual(len(row), 79)
        # The exact 64-bit count remains available in command.status and the
        # plain/full log; even a 31-column live row never clips a status token.
        snapshot.update(state='running', stop_pending=True, reported_bytes=2**62, expected_bytes=2**63)
        row = command_runner.Runner._heartbeat_display(snapshot, 'dd', 31)
        self.assertIn('stop pending', row)
        self.assertLessEqual(len(row), 31)
        self.assertNotIn('PASS', row)

    def test_boundary_control_reports_continuing_worker_without_claiming_pause(self):
        session = PtySession(self, mode='boundary', duration=2, lock=True)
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
        session.wait('Resume this run', after='Control remains open; refreshing observed status.')
        self.assertNotIn('Still paused.', session.text)
        session.answer('yes')
        result = session.result()
        self.assertEqual(result['returncode'], 0)
        self.assertFalse(result['interrupted'])
        self.assertEqual(result['pause_seconds'], 0)
        plain = ' '.join(session.text.split())
        self.assertIn('Continuing the same attempt; reported progress is retained.', plain)
        self.assertNotIn('Resuming the same worker', plain)
        self.assertNotIn('completed progress is retained', plain)
        self.assertIn('Attempt: ' + result['provenance']['command_id'], plain)
        self.assertIn('Log destination: none', plain)

    def test_confirmed_pause_shows_task_observation_and_repeated_ctrl_c_refreshes(self):
        session = PtySession(self, duration=1.1, lock=True)
        self.addCleanup(session.close)
        pid = session.ready()
        session.interrupt()
        session.wait('Worker state: paused')
        session.drain(.08)
        before = session.counter.read_text()
        session.interrupt()
        session.wait('Resume this run', after='Still paused.')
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
        self.assertGreater(result['pause_seconds'], 0)
        plain = ' '.join(session.text.split())
        self.assertIn('Resuming the same worker after observed suspension; reported progress is retained.', plain)
        self.assertNotIn('Continuing the same attempt', plain)
        self.assertNotIn('completed progress is retained', plain)
        self.assertIn('Attempt: ' + result['provenance']['command_id'], plain)

    def test_completed_leader_keeps_custody_and_reports_known_attempt_and_log_path(self):
        temporary = tempfile.TemporaryDirectory(prefix='disktest-status-log-')
        self.addCleanup(temporary.cleanup)
        log_path = Path(temporary.name) / 'actual-debug.jsonl'
        setup = ('import stat\n'
                 'status_log=d.EvidenceLog(level="debug")\n'
                 'r.ui.log=status_log\n'
                 'status_log.open(%r,lambda fd,info:stat.S_ISDIR(info.st_mode))\n' % str(log_path) +
                 'run_with_status=r.run\n'
                 'def run_and_close(argv,**kwargs):\n'
                 ' try: return run_with_status(argv,**kwargs)\n'
                 ' finally: status_log.close()\n'
                 'r.run=run_and_close\n')
        # The worker remains live until the test releases it, with a
        # finite failure deadline rather than a guessed scheduling window.
        session = PtySession(self, mode='boundary', duration=20, setup=setup, lock=True,
                             release_on_resume=True)
        self.addCleanup(session.close)
        pid = session.ready()
        # Consume actual native output while emulating a finite scheduling
        # delay in the PTY observer. Readiness must describe a live command
        # at the subsequent Ctrl+C, not merely a historical output marker.
        session.drain(.55)
        self.assertNotIn('WORKER_DONE', session.text,
                         'Worker marker was already stale before the input-delivery boundary')
        self.assertNotIn('FINAL_RESULT ', session.text)
        self.assertEqual(os.getpgid(pid), pid)
        self.assertEqual(os.tcgetpgrp(session.fd), session.pid)
        tty = termios.tcgetattr(session.fd)
        self.assertTrue(tty[3] & termios.ISIG)
        self.assertIn(tty[6][termios.VINTR], (3, b'\x03'))
        session.interrupt()
        session.wait('Resume this run')
        self.assertIn('This command finishes at its safe boundary', session.text)
        self.assertNotIn('WORKER_DONE', session.text)
        before = int(session.counter.read_text())
        deadline = time.monotonic() + 5
        while int(session.counter.read_text()) <= before and time.monotonic() < deadline:
            session.drain(.05)
        self.assertGreater(int(session.counter.read_text()), before)
        # Permit actual native leader exit only after the real foreground
        # Ctrl+C opened active boundary controls; no artificial exit state.
        session.release_marker.touch(mode=0o600, exist_ok=False)
        session.wait('Worker state: completed')
        # The leader's exit can be observed before its final stdout buffer
        # drains; wait for both independent observations with the menu open.
        session.wait('WORKER_DONE %s' % pid)
        self.assertNotIn('FINAL_RESULT ', session.text)
        # The leader is waitable but unreaped until the control decision.
        leader_state = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(') ', 1)[1].split()[0]
        self.assertIn(leader_state, ('Z', 'X'))
        with self.assertRaises(runtime_errors.CheckError):
            ownership_locks.Ownership('fixture', str(session.path / 'locks'), require_root=False).acquire()
        plain = ' '.join(session.text.split())
        self.assertIn('Native worker exit observed; output/result settlement may still be pending.', plain)
        self.assertNotIn('Command finished; its result is retained.', plain)
        self.assertIn('Log destination: ' + str(log_path), plain)
        self.assertIn('Recording: debug; writer PID', plain)
        session.answer('yes')
        result = session.result()
        self.assertEqual(result['returncode'], 0)
        self.assertEqual(result['actor_state'], 'terminated')
        self.assertTrue(result['pause_requested'])
        self.assertEqual(result['pause_seconds'], 0)
        self.assertFalse(result['interrupted'])
        self.assertFalse(result['cleanup_causes'])
        plain = ' '.join(session.text.split())
        self.assertIn('Native worker leader has exited; waiting for owned activity and output to settle. '
                      'Reported progress is retained.', plain)
        self.assertNotIn('Resuming the same worker', plain)
        self.assertNotIn('completed progress is retained', plain)
        self.assertIn('Attempt: ' + result['provenance']['command_id'], plain)
        events = [json.loads(line) for line in log_path.read_text().splitlines()]
        observed_ids = {event['payload']['command_id'] for event in events if event['kind'] == 'command.status'}
        self.assertEqual(observed_ids, {result['provenance']['command_id']})
        self.assertEqual(events[-1]['kind'], 'journal.close')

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
        temporary = tempfile.TemporaryDirectory(prefix="disktest-status-jsonl-")
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / 'actor.jsonl'
        # The exact actor-state evidence belongs to Debug, not the human
        # Verbose transcript. Keep the same real supervised worker and
        # require its canonical actor-state observation.
        setup += ('\nrecord=d.EvidenceLog(level="debug",isolated=False)\n'
                  'r.ui.log=record\nrecord.open(%r,lambda fd,info: True)\n' % str(path) +
                  'actual_run=r.run\n'
                  'def run_and_close(argv,**kwargs):\n'
                  ' try: return actual_run(argv,**kwargs)\n'
                  ' finally: record.close()\n'
                  'r.run=run_and_close\n')
        session = PtySession(self, duration=1.3, setup=setup)
        self.addCleanup(session.close)
        session.ready()
        session.interrupt()
        session.wait('Worker state: kernel-blocked')
        session.drain(.1)
        observed = []
        for line in path.read_text().splitlines():
            event = json.loads(line)
            if event['kind'] == 'command.status' and event['payload'].get('observed_task_states') == {'D': 1}:
                observed.append(event['payload'])
        self.assertTrue(observed, session.text)
        self.assertTrue(all(item['state'] == 'kernel-blocked' for item in observed))
        self.assertIn('Control remains open; refreshing observed status.', session.text)
        self.assertNotIn('Still paused.', session.text)
        session.answer('yes')
        self.assertEqual(session.result()['returncode'], 0)

    def test_buffered_recording_is_not_presented_as_an_open_file_and_no_probe_runs(self):
        log = journal.EvidenceLog()
        plain = self.render_recording_without_probes(log)
        self.assertIn('buffered before destination; no file open', plain)
        self.assertIn('Log destination: not selected; no file open', plain)
        self.assertIn('Attempt: none at this control boundary', plain)
        self.assertFalse(log.active)
        self.assertIsNone(log._worker_pid)
        self.assertEqual(log.path, '')

    def test_none_and_discarded_recording_do_not_present_a_stale_path(self):
        none = journal.EvidenceLog(level='none')
        none.path = '/stale-recording-must-not-appear'
        discarded = journal.EvidenceLog()
        discarded.discard()
        discarded.path = '/stale-recording-must-not-appear'
        for log in (None, none, discarded):
            with self.subTest(log=log):
                plain = self.render_recording_without_probes(log)
                self.assertIn('Recording: none', plain)
                self.assertIn('Log destination: none', plain)
                self.assertNotIn('/stale-recording-must-not-appear', plain)

    def render_recording_without_probes(self, log):
        output = io.StringIO()
        runner = command_runner.Runner(terminal_ui.UI('never', output, log=log))
        with mock.patch.object(process_supervision, 'owned_group_states',
                               side_effect=AssertionError('Presentation must not probe')), \
                mock.patch('builtins.open', side_effect=AssertionError('Presentation must not open files')), \
                mock.patch.object(journal.os, 'open', side_effect=AssertionError('Presentation must not open files')), \
                mock.patch.object(journal.os, 'stat', side_effect=AssertionError('Presentation must not stat paths')), \
                mock.patch.object(Path, 'resolve', side_effect=AssertionError('Presentation must not resolve paths')):
            runner._pause_status()
        return ' '.join(output.getvalue().split())


if __name__ == '__main__':
    unittest.main()
