"""0.9 native process contracts and typed terminal evidence.

Every target is a disposable regular file or the existing synthetic proc/sys
fixture. No physical block device or external process is accessed for I/O.
"""
import contextlib
import io
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import selectors
from disktest_core import command_builders
from disktest_core import command_contracts
from disktest_core import command_output
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import models
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import terminal_ui

from test_enterprise_071 import TargetTree, synthetic_path_stats, block_record


def fixture_runner():
    """Explicitly qualify only this test's known same-session Python worker.

    This instance override does not relax the production contract registry and
    is never used by a test of a declared native storage backend.
    """
    runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=.05)
    runner.process_model = lambda argv: 'same-session'
    runner.cancel_grace = .1
    runner.kill_grace = .3
    runner.tick_interval = .02
    return runner


def fio_tool():
    root = os.environ.get('DISKTEST_NATIVE_TOOL_ROOT', '')
    private = Path(root) / 'usr/bin/fio' if root else None
    value = str(private) if private and private.exists() else shutil.which('fio', path=constants.SAFE_PATH)
    if not value:
        raise unittest.SkipTest('Native Flexible I/O Tester is unavailable')
    version = subprocess.run([value, '--version'], capture_output=True, text=True, timeout=5)
    if version.returncode or not version.stdout.startswith('fio-'):
        raise unittest.SkipTest('The executable named fio is not Flexible I/O Tester')
    return value


class ProcessContract090Tests(unittest.TestCase):
    def test_every_fio_workload_requests_one_thread_job(self):
        device = models.Device(path='/SYNTHETIC', size=8 * constants.MIB, logical=4096,
                           physical=4096, media='ssd', protocol='nvme')
        config = models.Config(tool_features={'fio_engines': ['psync', 'libaio', 'io_uring']})
        for mode in ('sample', 'compare', 'read'):
            for argv, _length in command_builders.fio_commands(device, '/proc/self/fd/7', 0,
                                                  constants.MIB + 4096, mode, config):
                with self.subTest(mode=mode, argv=argv):
                    self.assertIn('--thread=1', argv)
                    self.assertEqual(argv.count('--thread=1'), 1)
                    command_contracts.validate_command_contract(argv)

    def test_fio_workload_without_explicit_thread_contract_is_rejected(self):
        argv = ['fio', '--name=fixture', '--filename=/SYNTHETIC', '--rw=read',
                '--readonly', '--size=4096', '--numjobs=1', '--ioengine=psync']
        with self.assertRaisesRegex(runtime_errors.CheckError, 'thread|process'):
            command_contracts.validate_command_contract(argv)

    def test_unproven_thread_capability_disables_fio_before_plan_selection(self):
        device = models.Device(path='/SYNTHETIC', size=constants.MIB, logical=4096,
                           physical=4096, media='ssd', protocol='nvme')
        valid = 'thread: Use threads instead of processes\n type: empty or boolean value ([0|1])\n'
        for output, flags, expected in ((valid, {}, True), ('unknown option', {}, False),
                                        (valid, {'truncated': True}, False),
                                        (valid, {'interrupted': True}, False)):
            with self.subTest(output=output, flags=flags):
                runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()))
                queries = []
                def run(argv, **_kwargs):
                    queries.append(tuple(argv))
                    self.assertEqual(argv, ['fio', '--cmdhelp=thread'])
                    return models.CommandResult(argv, 0, output, **flags)
                config = models.Config(tool_features={'fio_version': 'fio-3.39',
                                                   'fio_engines': ['psync']})
                with mock.patch.object(runner, 'available', side_effect=lambda name: name == 'fio'), \
                        mock.patch.object(runner, 'run', side_effect=run):
                    capabilities.snapshot_tool_availability(config, device, runner)
                self.assertEqual(queries, [('fio', '--cmdhelp=thread')])
                self.assertIs(config.tool_features['fio_thread'], expected)
                self.assertIs(config.tool_snapshot['fio'], expected)

    def test_unqualified_interpreter_is_rejected_before_any_child_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'must-not-exist'
            runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()))
            with self.assertRaisesRegex(runtime_errors.CheckError, 'process|backend|qualified'):
                runner.run([sys.executable, '-c',
                            'from pathlib import Path; Path(%r).write_text("launched")' % str(marker)])
            self.assertFalse(marker.exists())
            self.assertIsNone(runner.active)

    def test_mounted_target_keeps_typed_cause_across_local_observer(self):
        tree = TargetTree()
        self.addCleanup(tree.close)
        tree.process(41001, tree.mount(tree.device.major_minor))
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()))
        with self.assertRaises(runtime_errors.CheckError) as caught:
            runner.local_io('Synthetic target observation', tree.observe, timeout=2)
        self.assertEqual(getattr(caught.exception, 'stop_kind', ''), 'target-mounted')
        self.assertIn('mounted', str(caught.exception))

    def test_callback_failure_records_actual_terminal_result_and_time_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'worker-started'
            runner = fixture_runner()
            finished = []
            previous = runner.command_finished
            def terminal(result, provenance):
                finished.append(result)
                return previous(result, provenance)
            runner.command_finished = terminal
            calls = []
            def callback():
                if marker.exists():
                    calls.append(runner.active_pid)
                    raise RuntimeError('synthetic callback defect')
            runner.tick_check = callback
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(runtime_errors.CheckError) as caught:
                    runner.run([sys.executable, '-c',
                        'from pathlib import Path; import time; Path(%r).write_text("ready"); time.sleep(20)' % str(marker)], timeout=2)
            self.assertEqual(len(calls), 1, 'fault branch must execute after native launch')
            self.assertEqual(len(finished), 1)
            result = finished[0]
            self.assertIs(getattr(caught.exception, 'command_result', None), result)
            self.assertIs(getattr(runner, 'last_result', None), result)
            self.assertEqual(getattr(result, 'stop_kind', ''), 'supervisor-error')
            self.assertEqual(getattr(result, 'actor_state', ''), 'terminated')
            self.assertTrue(result.interrupted)
            self.assertGreater(runner.command_seconds, 0)
            self.assertTrue(result.provenance.finished_utc)
            self.assertIsNone(runner.active)
            with self.assertRaises(ProcessLookupError):
                os.kill(calls[0], 0)


class TerminalEvidence090Tests(unittest.TestCase):
    def test_terminal_callback_failure_before_or_after_capture_keeps_one_owned_record(self):
        for captured in (False, True):
            with self.subTest(captured=captured):
                runner = fixture_runner()
                calls = []
                original = runner.command_finished
                def terminal(result, provenance):
                    calls.append(result)
                    if captured:
                        original(result, provenance)
                    raise RuntimeError('synthetic terminal callback failed')
                runner.command_finished = terminal
                with self.assertRaisesRegex(runtime_errors.SupervisionError, 'terminal callback failed') as caught:
                    runner.run([sys.executable, '-c', 'import sys; print("retained-body"); sys.exit(7)'])
                self.assertEqual(len(calls), 1)
                result = caught.exception.command_result
                self.assertIs(result, calls[0])
                self.assertEqual(result.returncode, 7)
                self.assertEqual(result.stdout, 'retained-body\n')
                self.assertEqual(result.actor_state, 'terminated')
                self.assertEqual(result.stop_kind, 'supervisor-error')
                self.assertTrue(result.interrupted)
                self.assertEqual(len(runner.observations), 1)
                self.assertEqual(len(runner._terminal_observations), 1)
                self.assertEqual(runner.terminal_observation(result)['stop_kind'], 'supervisor-error')
                self.assertGreaterEqual(result.provenance.finished_monotonic, result.provenance.started_monotonic)
                with self.assertRaises(runtime_errors.CheckError):
                    runner.terminal_observation(result, successful=True)
                self.assertIsNone(runner.active)

    def test_capture_finalization_failure_still_accounts_for_actual_terminal_status(self):
        runner = fixture_runner()
        finished = []
        original = runner.command_finished
        def terminal(result, provenance):
            finished.append(result)
            return original(result, provenance)
        runner.command_finished = terminal
        with mock.patch.object(command_output.CommandOutputCapture, 'materialize', side_effect=ValueError('synthetic parser defect')):
            with self.assertRaises(runtime_errors.SupervisionError) as caught:
                runner.run([sys.executable, '-c', 'import sys; print("bounded-body"); sys.exit(7)'])
        self.assertEqual(len(finished), 1)
        result = caught.exception.command_result
        self.assertIs(result, runner.last_result)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout, 'bounded-body\n')
        self.assertTrue(result.truncated)
        self.assertEqual(result.stop_kind, 'supervisor-error')
        self.assertEqual(result.actor_state, 'terminated')
        self.assertTrue(result.provenance.finished_utc)
        self.assertEqual(runner.command_seconds, result.elapsed - result.pause_seconds)

    def test_target_causes_survive_local_worker_without_word_inference(self):
        fixtures = (
            ('identity-changed', lambda t: t.put(t.node / 'diskseq', 'replacement')),
            ('geometry-changed', lambda t: t.put(t.node / 'size', '1')),
            ('device-unavailable', lambda t: (t.node / 'dev').unlink()),
            ('target-holder', lambda t: t.put(t.sys / 'dev/block/240:0/holders/fixture', '')),
            ('observer-unavailable', lambda t: t.put(t.proc / 'swaps', 'incomplete')),
            ('target-mounted', lambda t: t.process(mounts=t.mount('240:0'))),
        )
        for expected, setup in fixtures:
            with self.subTest(expected=expected):
                tree = TargetTree()
                try:
                    setup(tree)
                    runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()))
                    with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                        runner.local_io('Synthetic target observation', tree.observe, timeout=2)
                    self.assertEqual(caught.exception.stop_kind, expected)
                finally:
                    tree.close()

    def test_foreign_actor_details_keep_missing_identity_explicit(self):
        tree = TargetTree()
        self.addCleanup(tree.close)
        process = tree.process()
        descriptor = tree.put(process / 'fd/7', 'synthetic descriptor')
        with synthetic_path_stats({str(descriptor): block_record()}):
            with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                tree.observe()
        evidence = caught.exception.stop_details
        self.assertEqual(caught.exception.stop_kind, 'consumer-conflict')
        self.assertEqual(evidence['pid'], 41001)
        self.assertFalse(evidence['identity_stable'])
        self.assertIn('process-stat', evidence['unreadable'])
        self.assertIn('fd-flags', evidence['unreadable'])
        self.assertNotIn('start_ticks', evidence)

    def test_unexpected_local_callback_remains_an_internal_failure(self):
        def callback():
            raise RuntimeError('synthetic defect, not a target condition')
        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()))
        with self.assertRaises(runtime_errors.SupervisionError) as caught:
            runner.local_io('Synthetic callback', callback, timeout=2)
        self.assertEqual(caught.exception.stop_kind, 'supervisor-error')
        self.assertEqual(caught.exception.stop_details['exception_type'], 'RuntimeError')

    def test_expected_stop_keeps_primary_cause_when_selector_cleanup_also_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'launched'
            runner = fixture_runner()
            calls = []
            def guard():
                if marker.exists():
                    calls.append(runner.active_pid)
                    raise runtime_errors.TargetStateStop('consumer-conflict', 'Synthetic actor conflict', {'pid': 41001})
            runner.tick_check = guard
            selector = selectors.DefaultSelector()
            close = selector.close
            try:
                with mock.patch.object(selectors, 'DefaultSelector', return_value=selector), \
                        mock.patch.object(selector, 'close', side_effect=OSError('synthetic close failure')), \
                        contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                        runner.run([sys.executable, '-c',
                            'from pathlib import Path; import time; Path(%r).write_text("ready"); time.sleep(20)' % str(marker)])
                self.assertEqual(len(calls), 1)
                result = caught.exception.command_result
                self.assertEqual(result.stop_kind, 'consumer-conflict')
                self.assertEqual(result.stop_details['pid'], 41001)
                self.assertEqual(result.cleanup_causes[0]['phase'], 'close-selector')
                self.assertEqual(result.actor_state, 'terminated')
                self.assertEqual(runner.command_seconds, result.elapsed - result.pause_seconds)
                self.assertNotIn('supervision failed', str(caught.exception).lower())
            finally:
                close()

    def test_output_failure_after_launch_retains_raw_bytes_and_actual_exit(self):
        class Output(io.StringIO):
            def write(self, text):
                if 'NATIVE-FAILURE-TRIGGER' in text:
                    raise BrokenPipeError('synthetic terminal closed')
                return super().write(text)
        runner = fixture_runner()
        runner.ui = terminal_ui.UI('never', Output(), output='verbose')
        runner.ui.output = 'verbose'
        finished = []
        original = runner.command_finished
        def terminal(result, provenance):
            finished.append(result)
            return original(result, provenance)
        runner.command_finished = terminal
        with contextlib.redirect_stderr(io.StringIO()) as fallback:
            with self.assertRaises(runtime_errors.CheckError) as caught:
                runner.run([sys.executable, '-c',
                            'import time; print("NATIVE-"+"FAILURE-TRIGGER",flush=True); time.sleep(20)'])
        self.assertEqual(len(finished), 1)
        result = caught.exception.command_result
        self.assertEqual(result.stop_kind, 'output-failure')
        self.assertIn('NATIVE-FAILURE-TRIGGER', result.stdout)
        self.assertEqual(result.actor_state, 'terminated')
        self.assertIsInstance(result.returncode, int)
        self.assertTrue(result.provenance.finished_utc)
        self.assertIsNone(runner.active)
        self.assertIn('\nDISKTEST:', fallback.getvalue())

    def test_final_display_failure_cannot_erase_a_successfully_reaped_result(self):
        class Output(io.StringIO):
            def write(self, text):
                if 'Command ended:' in text:
                    raise BrokenPipeError('synthetic late terminal failure')
                return super().write(text)
        runner = fixture_runner()
        runner.ui = terminal_ui.UI('never', Output(), output='verbose')
        finished = []
        original = runner.command_finished
        def terminal(result, provenance):
            finished.append(result)
            return original(result, provenance)
        runner.command_finished = terminal
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(runtime_errors.CheckError) as caught:
                runner.run([sys.executable, '-c', 'print("completed-output")'])
        self.assertEqual(len(finished), 1)
        result = caught.exception.command_result
        self.assertIs(result, finished[0])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, 'completed-output\n')
        self.assertEqual(result.stop_kind, 'output-failure')
        self.assertTrue(result.interrupted)
        self.assertEqual(result.actor_state, 'terminated')
        self.assertGreater(result.elapsed, 0)

    def test_zombie_leader_does_not_hide_live_thread_or_release_next_command(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'thread-active'
            runner = fixture_runner()
            observed = []
            def watch():
                if not marker.exists():
                    return
                raw = Path('/proc/%s/stat' % runner.active_pid).read_text()
                if raw[raw.rfind(')') + 2:].split()[0] == 'Z':
                    states = process_supervision.owned_group_states(runner.active_pid)
                    observed.append(states)
                    self.assertTrue(states, 'a living thread must prevent quiescent custody')
                    self.assertTrue(any(state not in ('T', 't') for state in states))
                    with self.assertRaisesRegex(runtime_errors.CheckError, 'Nested'):
                        runner.run([sys.executable, '-c', 'pass'])
                    os.kill(os.getpid(), signal.SIGTERM)
            runner.tick_check = watch
            code = ('import ctypes,threading,time,pathlib\n'
                    'def work():\n pathlib.Path(%r).write_text("active");time.sleep(20)\n' % str(marker) +
                    'threading.Thread(target=work).start()\nctypes.CDLL(None).pthread_exit(None)\n')
            result = runner.run([sys.executable, '-c', code], timeout=3)
            self.assertTrue(observed, 'the actual zombie leader/live task condition must occur')
            self.assertTrue(result.interrupted)
            self.assertEqual(result.actor_state, 'terminated')
            self.assertIsNone(runner.active)


class NativeProcessContract090Tests(unittest.TestCase):
    def test_production_pinned_fio_modes_keep_exact_main_and_tail_coverage(self):
        fio = fio_tool()
        size = constants.MIB + 4096
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'ordinary.bin'
            for mode in ('read', 'compare', 'sample'):
                with self.subTest(mode=mode):
                    path.write_bytes(bytes(size))
                    descriptor = os.open(str(path), os.O_RDWR if mode == 'sample' else os.O_RDONLY)
                    try:
                        runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
                        runner.pass_fds = [descriptor]
                        device = models.Device(path='/SYNTHETIC', size=size, logical=4096,
                                           physical=4096, media='hdd', protocol='ata')
                        jobs = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor,
                                               0, size, mode, models.Config())
                        self.assertEqual([length for _argv, length in jobs], [constants.MIB, 4096])
                        read_total = write_total = 0
                        for argv, length in jobs:
                            argv[0] = fio
                            result = runner.run(argv, timeout=15)
                            self.assertEqual(result.returncode, 0, result.stderr)
                            self.assertEqual(result.process_model, 'threaded-session')
                            reads, writes = command_builders.fio_coverage(command_output.parse_fio_result(result), length, mode)
                            read_total += reads
                            write_total += writes
                        self.assertEqual(read_total, size)
                        self.assertEqual(write_total, size if mode == 'sample' else 0)
                    finally:
                        os.close(descriptor)

    def test_production_pinned_fio_pause_stops_actual_submissions(self):
        fio = fio_tool()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'ordinary.bin'
            size = 512 * 1024
            path.write_bytes(b'x' * size)
            descriptor = os.open(str(path), os.O_RDONLY)
            input_read, input_write = os.pipe()
            self.addCleanup(os.close, descriptor)
            self.addCleanup(os.close, input_read)
            self.addCleanup(os.close, input_write)
            device = models.Device(path='/SYNTHETIC', size=size, logical=4096,
                               physical=4096, media='hdd', protocol='ata')
            argv, length = command_builders.fio_commands(device, '/proc/self/fd/%s' % descriptor,
                                           0, size, 'read', models.Config())[0]
            self.assertIn('--thread=1', argv)
            argv[0] = fio
            argv.append('--rate=131072')
            runner = command_runner.Runner(terminal_ui.UI('never', io.StringIO()), heartbeat=.05)
            runner.pass_fds = [descriptor]
            runner.interactive = True
            runner.pause_mode = 'worker'
            runner._interactive_input = lambda: input_read
            runner.tick_interval = .02
            runner.cancel_grace, runner.kill_grace = .1, .3
            observed = {'phase': 'start'}
            def reads():
                values = dict(line.split(':', 1) for line in
                              Path('/proc/%s/io' % runner.active_pid).read_text().splitlines())
                return int(values['syscr'])
            def callback():
                phase = observed['phase']
                if phase == 'start':
                    observed.update(phase='confirm-activity', reads=reads(), at=time.monotonic())
                elif phase == 'confirm-activity' and time.monotonic() - observed['at'] >= .25:
                    now = reads()
                    if now <= observed['reads']:
                        return
                    observed.update(phase='pause-requested', active_delta=now-observed['reads'])
                    os.kill(os.getpid(), signal.SIGINT)
                elif phase == 'pause-requested' and runner.state == 'paused':
                    observed.update(phase='measure-pause', before=reads(), at=time.monotonic())
                elif phase == 'measure-pause' and time.monotonic() - observed['at'] >= .3:
                    observed.update(phase='resume-requested', pause_delta=reads()-observed['before'])
                    os.write(input_write, b'yes\n')
                elif phase == 'resume-requested' and runner.state == 'running':
                    observed.update(phase='measure-resume', before=reads(), at=time.monotonic())
                elif phase == 'measure-resume' and time.monotonic() - observed['at'] >= .25:
                    observed.update(phase='stop-requested', resume_delta=reads()-observed['before'])
                    os.kill(os.getpid(), signal.SIGTERM)
            runner.tick_check = callback
            result = runner.run(argv, timeout=6)
            self.assertEqual(length, size)
            self.assertEqual(observed['phase'], 'stop-requested')
            self.assertGreater(observed['active_delta'], 0)
            self.assertEqual(observed['pause_delta'], 0)
            self.assertGreater(observed['resume_delta'], 0)
            self.assertTrue(result.interrupted)
            self.assertIsNone(runner.active)


if __name__ == '__main__':
    unittest.main()
