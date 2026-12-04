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
import tempfile
import time
import unittest
from unittest import mock

from test_foundation import dc
from test_native_runtime_090 import required_engine, reads, direct_target_open


class ActiveObservation090Tests(unittest.TestCase):
    def exercise(self, event):
        runner = dc.Runner(dc.UI('never', io.StringIO()), heartbeat=.1)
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
                runner.interactive = True
                runner.pause_mode = 'worker'
                runner._interactive_input = lambda: input_read
                device = dc.Device(path='/SYNTHETIC', size=512 * 1024, logical=4096,
                                   physical=4096, media='ssd', protocol='nvme')
                config = dc.Config(tool_features={'fio_engines': ['psync', 'libaio']})
                argv, _length = dc.fio_commands(device, '/proc/self/fd/%s' % descriptor,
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
                            if event == 'pause':
                                os.kill(controller, signal.SIGINT)
                            elif event == 'terminate':
                                os.kill(controller, signal.SIGTERM)
                            time.sleep(.35)
                            try:
                                after = reads(native_pid)
                            except OSError:
                                after = None  # Reaped/exited task I/O may be unreadable.
                            witness.write_text(json.dumps({'native_states': dc.owned_group_states(native_pid),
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
                with mock.patch.object(dc.sys.stdin, 'isatty', return_value=True), \
                        contextlib.redirect_stderr(io.StringIO()):
                    if event == 'pause':
                        result = runner.run(argv, timeout=5)
                        caught = None
                    else:
                        with self.assertRaises(dc.CheckError) as error:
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
                    if event == 'terminate':
                        self.assertIsInstance(caught, dc.SessionStopped)
                self.assertTrue(result.interrupted)
                self.assertEqual(result.actor_state, 'terminated')
                self.assertIsNone(runner.active)
                self.assertFalse(dc.owned_group_states(observed['native_pid']))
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


if __name__ == '__main__':
    unittest.main()
