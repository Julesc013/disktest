"""Native control while a mandatory local observation is still settling.

All target data and witness files are disposable ordinary files. The observer
deliberately delays its own exit; this models the control boundary without
claiming a physical uninterruptible-I/O experiment.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest import mock

from disktest_core import command_builders
from disktest_core import command_runner
from disktest_core import models
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import terminal_ui

from test_native_runtime_090 import required_engine, reads, direct_target_open
from runner_fixtures import fixture_runner


class ActiveObservation090Tests(unittest.TestCase):
    def test_native_escalation_clock_does_not_restart_after_helper_returns(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'ready'
            runner = fixture_runner(terminal_ui.UI('never', io.StringIO()), heartbeat=.1)
            runner.tick_interval = .02
            runner.cancel_grace, runner.kill_grace = .1, .5
            requests, worker = [], []
            killpg = os.killpg
            def signal_owned(pid, signum):
                if worker and pid == worker[0] and signum in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
                    requests.append((signum, time.monotonic()))
                return killpg(pid, signum)
            def observe():
                if marker.exists():
                    worker.append(runner.active_pid)
                    def delayed():
                        signal.signal(signal.SIGTERM, signal.SIG_IGN)
                        time.sleep(.45)
                        return True
                    runner.local_io('Delayed observer', delayed, timeout=.05, allow_active=True)
            runner.tick_check = observe
            code = ('import signal,time,pathlib; signal.signal(signal.SIGINT,signal.SIG_IGN); '
                    'signal.signal(signal.SIGTERM,signal.SIG_IGN); pathlib.Path(%r).write_text("ready"); time.sleep(20)' % str(marker))
            with mock.patch.object(os, 'killpg', side_effect=signal_owned), \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                    runner.run([sys.executable, '-c', code], timeout=3)
            self.assertEqual(len(worker), 1)
            first = next(at for signum, at in requests if signum == signal.SIGINT)
            killed = next(at for signum, at in requests if signum == signal.SIGKILL)
            self.assertLess(killed - first, .8, 'observer settlement must not restart the original 0.5s escalation clock')
            self.assertEqual(caught.exception.command_result.returncode, -signal.SIGKILL)
            self.assertEqual(caught.exception.stop_kind, 'observer-unavailable')

    def exercise(self, event):
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=.1)
        fio = required_engine(runner, 'libaio')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target, witness = root / 'ordinary.bin', root / 'observer.json'
            target.write_bytes(bytes(512 * 1024))
            descriptor = os.open(str(target), os.O_RDONLY)
            input_read, input_write = os.pipe()
            try:
                runner.pass_fds = [descriptor]
                runner.tick_interval = .02
                runner.cancel_grace, runner.kill_grace = .05, .15
                runner.interactive = event != 'interrupt-unattended'
                runner.pause_mode = 'worker'
                runner._interactive_input = lambda: None if event == 'interrupt-unattended' else input_read
                device = models.Device(path='/SYNTHETIC', size=512 * 1024, logical=4096,
                                   physical=4096, media='ssd', protocol='nvme')
                config = models.Config(tool_features={'fio_engines': ['psync', 'libaio']})
                argv, _length = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor,
                                                0, device.size, 'read', config)[0]
                argv[0] = fio
                argv.append('--rate=65536')
                target_identity = (target.stat().st_dev, target.stat().st_ino)
                observed = {'phase': 'opening'}
                controller = os.getpid()
                def watch():
                    phase = observed['phase']
                    if phase == 'opening' and direct_target_open(runner.active_pid, target_identity):
                        observed.update(phase='submitting', before=reads(runner.active_pid))
                    elif phase == 'submitting' and reads(runner.active_pid) > observed['before']:
                        observed.update(phase='observing', native_pid=runner.active_pid)
                        native_pid = runner.active_pid
                        def observer():
                            # A delayed observer ignores its graceful stop but
                            # exits on its own. The native control request must
                            # not wait for this helper to finish.
                            signal.signal(signal.SIGTERM, signal.SIG_IGN)
                            before = reads(native_pid)
                            if event in ('pause', 'interrupt-unattended'):
                                os.kill(controller, signal.SIGINT)
                            elif event == 'terminate':
                                os.kill(controller, signal.SIGTERM)
                            time.sleep(.35)
                            try:
                                after = reads(native_pid)
                            except OSError:
                                after = None  # Reaped/exited task I/O may be unreadable.
                            witness.write_text(json.dumps({'native_states': process_supervision.owned_group_states(native_pid),
                                'observer_pid': os.getpid(), 'event': event, 'observer_still_active': True,
                                'read_calls_before': before, 'read_calls_after': after}))
                            time.sleep(.3)
                            return {'observation': 'finished after the control request'}
                        runner.local_io('Mandatory delayed observation', observer,
                                        timeout=.1 if event == 'timeout' else 2,
                                        allow_active=True)
                        observed['phase'] = 'awaiting-controls'
                    elif phase == 'awaiting-controls' and runner.state == 'paused':
                        observed['phase'] = 'ending-paused-test'
                        os.kill(controller, signal.SIGTERM)
                runner.tick_check = watch
                with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
                        contextlib.redirect_stderr(io.StringIO()):
                    if event == 'pause':
                        result = runner.run(argv, timeout=5)
                        caught = None
                    else:
                        with self.assertRaises(runtime_errors.CheckError) as error:
                            runner.run(argv, timeout=5)
                        caught = error.exception
                        result = caught.command_result
                self.assertTrue(witness.exists(), 'the delayed observer branch must positively execute')
                proof = json.loads(witness.read_text())
                self.assertTrue(proof['observer_still_active'])
                self.assertIn(observed['phase'], ('observing', 'ending-paused-test'))
                if event == 'pause':
                    self.assertTrue(proof['native_states'])
                    self.assertTrue(all(state in ('T', 't') for state in proof['native_states']), proof)
                    self.assertEqual(observed['phase'], 'ending-paused-test')
                else:
                    self.assertEqual(proof['native_states'], [],
                                     'native work must stop before delayed observer settlement: %r' % proof)
                    self.assertEqual(result.stop_kind, 'observer-unavailable' if event == 'timeout' else 'operator-interruption')
                    if event in ('terminate', 'interrupt-unattended'):
                        self.assertIsInstance(caught, runtime_errors.SessionStopped)
                self.assertTrue(result.interrupted)
                self.assertEqual(result.actor_state, 'terminated')
                self.assertIsNone(runner.active)
                self.assertFalse(process_supervision.owned_group_states(observed['native_pid']))
            finally:
                runner.pass_fds = []
                for fd in (descriptor, input_read, input_write):
                    os.close(fd)

    def test_observer_timeout_stops_native_before_helper_settlement(self):
        self.exercise('timeout')

    def test_termination_stops_native_before_helper_settlement(self):
        self.exercise('terminate')

    def test_pause_reaches_native_before_observer_returns(self):
        self.exercise('pause')

    def test_sigint_without_active_input_stops_native_even_on_a_tty(self):
        self.exercise('interrupt-unattended')


if __name__ == '__main__':
    unittest.main()
