"""Local-I/O isolation and transfer watchdogs; disposable files/processes only."""
import contextlib
import errno
import fcntl
import io
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from runner_fixtures import fixture_runner
from unittest import mock

import threading
import runtime_fixture
from disktest import constants
from disktest import control_state
from disktest import journal as journal_store
from disktest import process_supervision
from disktest import runtime_errors
from disktest import terminal_ui



def allowed_directory(_fd, status):
    return stat.S_ISDIR(status.st_mode)


class LocalIOSupervision071(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='disktest-io071-')
        self.root = Path(self.temp.name)
        self.notices = []
        self.pause = control_state.CONTROL_MAILBOX
        control_state.CONTROL_MAILBOX = control_state.ControlMailbox()
        self.handlers = {sig: signal.getsignal(sig) for sig in
                         (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

    def tearDown(self):
        self.assertEqual(self.handlers, {sig: signal.getsignal(sig) for sig in self.handlers})
        control_state.CONTROL_MAILBOX = self.pause
        self.temp.cleanup()

    def run_io(self, callback, **kwargs):
        options = dict(timeout=2.0, heartbeat=0.05, notice=self.notices.append)
        options.update(kwargs)
        return process_supervision.supervised_io('Disposable observation', callback, **options)

    def assert_gone(self, pid):
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_json_exactness_and_child_memory_isolation(self):
        values = {'unicode': '\u03a9', 'integer': 2 ** 63 - 1,
                  'other': [True, None, 0, -9, 0.5]}
        mutable = []
        def observe():
            mutable.append('child-only')
            return dict(values, pid=os.getpid())
        found = self.run_io(observe)
        self.assertEqual(values, {key: found[key] for key in values})
        self.assertNotEqual(found['pid'], os.getpid())
        self.assertEqual(mutable, [])
        self.assert_gone(found['pid'])

    def test_errno_and_operation_detail_survive_isolation(self):
        def fail():
            error = OSError(errno.ENODEV, 'fixture target disappeared')
            error.local_io_details = {'generation': 4, 'failed': True}
            raise error
        with self.assertRaises(OSError) as caught:
            self.run_io(fail)
        self.assertEqual(caught.exception.errno, errno.ENODEV)
        self.assertEqual(caught.exception.local_io_details, {'generation': 4, 'failed': True})

    def test_nonserializable_and_nonfinite_values_cannot_be_results(self):
        for value in (float('nan'), float('inf'), set([1])):
            with self.subTest(value=value), self.assertRaises(runtime_errors.CheckError):
                self.run_io(lambda: value)

    def test_oversized_result_is_rejected_without_descriptor_leak(self):
        before = len(list(Path('/proc/self/fd').iterdir()))
        with self.assertRaisesRegex(runtime_errors.CheckError, 'bounded message'):
            self.run_io(lambda: 'x' * (3 * constants.MIB))
        self.assertEqual(before, len(list(Path('/proc/self/fd').iterdir())))

    def test_uncaught_exit_never_becomes_a_successful_observation(self):
        for status in (0, 17):
            with self.subTest(status=status), self.assertRaises(runtime_errors.CheckError):
                self.run_io(lambda: os._exit(status))

    def test_systemexit_is_reported_without_exiting_controller(self):
        def fail():
            raise SystemExit('fixture failed')
        with self.assertRaisesRegex(runtime_errors.CheckError, 'fixture failed'):
            self.run_io(fail)

    def test_operation_cancellation_keeps_its_control_flow_type(self):
        for error_type in (runtime_errors.Cancelled, runtime_errors.SessionStopped):
            def cancel():
                raise error_type('fixture operation was cancelled')
            with self.subTest(error=error_type), self.assertRaisesRegex(error_type, 'operation was cancelled') as caught:
                self.run_io(cancel)
            self.assertIs(type(caught.exception), error_type)

    def test_descriptor_pass_preserves_opened_identity_and_cloexec(self):
        source = self.root / 'original'
        source.write_bytes(b'original bytes')
        def opened():
            fd = os.open(str(source), os.O_RDONLY)
            return {'inode': os.fstat(fd).st_ino}, (fd,)
        metadata, descriptors = self.run_io(opened, descriptor_count=1)
        fd = descriptors[0]
        try:
            self.assertFalse(os.get_inheritable(fd))
            self.assertEqual(os.fstat(fd).st_ino, metadata['inode'])
            source.rename(self.root / 'moved')
            source.write_bytes(b'replacement')
            self.assertEqual(os.read(fd, 100), b'original bytes')
        finally:
            os.close(fd)

    def test_wrong_descriptor_count_and_invalid_descriptors_fail_closed(self):
        for values in ((), (-1,), (True,), (1234567,), (1, 2)):
            with self.subTest(values=values), self.assertRaises((runtime_errors.CheckError, OSError)):
                self.run_io(lambda: ({'ok': True}, values), descriptor_count=1)

    def test_explicit_inheritance_and_closing_unrelated_descriptors(self):
        keep_path, drop_path = self.root / 'keep', self.root / 'drop'
        keep_path.touch()
        drop_path.touch()
        keep_fd = os.open(str(keep_path), os.O_RDONLY)
        drop_fd = os.open(str(drop_path), os.O_RDONLY)
        def observe():
            files = []
            for path in Path('/proc/self/fd').iterdir():
                try:
                    files.append(os.readlink(str(path)))
                except OSError:
                    pass
            return {'kept': os.fstat(keep_fd).st_ino, 'files': files}
        try:
            result = self.run_io(observe, pass_fds=(keep_fd, keep_fd))
            self.assertEqual(result['kept'], keep_path.stat().st_ino)
            self.assertIn(str(keep_path), result['files'])
            self.assertNotIn(str(drop_path), result['files'])
        finally:
            os.close(keep_fd)
            os.close(drop_fd)

    def test_blocked_fifo_open_deadline_has_heartbeat_and_reaps_worker(self):
        fifo, marker = self.root / 'fifo', self.root / 'pid'
        os.mkfifo(str(fifo))
        def blocked():
            marker.write_text(str(os.getpid()))
            return {}, (os.open(str(fifo), os.O_RDONLY),)
        started = time.monotonic()
        with self.assertRaisesRegex(runtime_errors.CheckError, 'no result/completion'):
            self.run_io(blocked, timeout=0.18, heartbeat=0.03, descriptor_count=1)
        self.assertLess(time.monotonic() - started, 3)
        self.assert_gone(int(marker.read_text()))
        self.assertTrue(any('still active' in line for line in self.notices))

    def test_ignored_termination_escalates_and_reaps(self):
        marker = self.root / 'pid'
        def blocked():
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            marker.write_text(str(os.getpid()))
            time.sleep(15)
        started = time.monotonic()
        with self.assertRaisesRegex(runtime_errors.CheckError, 'exceeded'):
            self.run_io(blocked, timeout=0.12, heartbeat=0.08)
        self.assertLess(time.monotonic() - started, 4)
        self.assert_gone(int(marker.read_text()))
        self.assertTrue(any('ownership retained' in line for line in self.notices))

    def test_noninteractive_signals_cancel_without_accepting_result(self):
        parent = os.getpid()
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            marker = self.root / str(signum)
            def signal_parent():
                marker.write_text(str(os.getpid()))
                os.kill(parent, signum)
                time.sleep(3)
                return 'must not be accepted'
            with self.subTest(signum=signum), mock.patch.object(sys.stdin, 'isatty', return_value=False):
                with self.assertRaisesRegex(runtime_errors.SessionStopped, signal.Signals(signum).name):
                    self.run_io(signal_parent)
            self.assert_gone(int(marker.read_text()))

    def test_interactive_interrupt_preserves_boundary_and_sets_pause_request(self):
        parent = os.getpid()
        def signal_parent():
            os.kill(parent, signal.SIGINT)
            time.sleep(0.08)
            return {'completed': True}
        with mock.patch.object(sys.stdin, 'isatty', return_value=True):
            result = self.run_io(signal_parent)
        self.assertEqual(result, {'completed': True})
        self.assertTrue(control_state.CONTROL_MAILBOX.pause_pending)
        self.assertTrue(any('pause requested' in line for line in self.notices))

    def test_broken_notice_callback_still_reaps_blocked_worker(self):
        marker = self.root / 'pid'
        def blocked():
            temporary = marker.with_suffix('.tmp')
            temporary.write_text(str(os.getpid()))
            os.replace(str(temporary), str(marker))
            time.sleep(15)
        def broken(_message):
            # Exercise loss of output after the worker is demonstrably active,
            # not a scheduler race where it is killed before publishing its PID.
            if marker.exists():
                raise OSError(errno.EPIPE, 'fixture output disappeared')
        with self.assertRaises(OSError):
            self.run_io(blocked, notice=broken, heartbeat=0.03)
        self.assert_gone(int(marker.read_text()))

    def test_descendant_with_closed_ipc_delays_quiescent_return(self):
        marker = self.root / 'descendant-done'
        def observed():
            pid = os.fork()
            if pid == 0:
                os.closerange(0, int(os.sysconf('SC_OPEN_MAX')))
                time.sleep(0.18)
                marker.touch()
                os._exit(0)
            return {'descendant': pid}
        result = self.run_io(observed)
        self.assertTrue(marker.exists())
        self.assertEqual(process_supervision.owned_group_states(result['descendant']), [])

    def test_no_result_accepted_while_owned_descendant_remains_active(self):
        marker = self.root / 'group'
        def observed():
            group = os.getpid()
            pid = os.fork()
            if pid == 0:
                os.closerange(0, int(os.sysconf('SC_OPEN_MAX')))
                time.sleep(10)
                os._exit(0)
            marker.write_text(str(group))
            return 'leader finished but child continues'
        with self.assertRaises(runtime_errors.CheckError):
            self.run_io(observed, timeout=0.15)
        self.assertEqual(process_supervision.owned_group_states(int(marker.read_text())), [])

    def test_invalid_contracts_rejected_before_fork(self):
        cases = [dict(timeout=0), dict(timeout=float('nan')), dict(timeout=True),
                 dict(heartbeat=0), dict(descriptor_count=True), dict(descriptor_count=9),
                 dict(pass_fds=(0, 'bad')), dict(pass_fds=(-1,))]
        for options in cases:
            with self.subTest(options=options), mock.patch.object(os, 'fork') as forked:
                with self.assertRaises(runtime_errors.CheckError):
                    self.run_io(lambda: 'unused', **options)
                forked.assert_not_called()

    def test_multithreaded_fork_is_refused_before_launch(self):
        with mock.patch.object(threading, 'active_count', return_value=2), mock.patch.object(os, 'fork') as forked:
            with self.assertRaisesRegex(runtime_errors.CheckError, 'single-threaded'):
                self.run_io(lambda: 'unused')
            forked.assert_not_called()

    def test_runner_observation_preserves_active_native_record(self):
        runner = fixture_runner(terminal_ui.UI('never', io.StringIO()))
        token = object()
        runner.active = token
        # This synthetic active record has no process. Production run() binds
        # its real control callback before allowing an active observation.
        runner._active_observer_control = lambda event: None
        runner.state = 'running'
        with self.assertRaisesRegex(runtime_errors.CheckError, 'Nested local I/O'):
            runner.local_io('not an observation', lambda: 1)
        self.assertEqual(runner.local_io('Read-only observation', lambda: 7, allow_active=True), 7)
        self.assertIs(runner.active, token)
        self.assertEqual(runner.state, 'running')

    def test_worker_retains_ownership_after_controller_is_killed(self):
        lock_path, marker = self.root / 'ownership', self.root / 'worker-pid'
        code = '\n'.join([
            'import importlib.util,sys,os,fcntl,time,pathlib',
            'sys.path.insert(0,%r);sys.path.insert(0,%r);import runtime_fixture as d' % (str(Path(runtime_fixture.__file__).resolve().parents[1]),str(Path(runtime_fixture.__file__).resolve().parent)),
            'fd=os.open(%r,os.O_RDWR|os.O_CREAT,0o600)' % str(lock_path),
            'fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)',
            'def callback():',
            ' temporary=pathlib.Path(%r)' % str(marker.with_suffix('.tmp')),
            ' temporary.write_text(str(os.getpid()))',
            ' os.replace(str(temporary),%r)' % str(marker),
            ' time.sleep(20)',
            ' return True',
            'd.supervised_io("ownership fixture",callback,timeout=25,pass_fds=(fd,),notice=lambda _message:None)',
        ])
        parent = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        child = None
        competitor = None
        try:
            deadline = time.monotonic() + 3
            while not marker.exists() and time.monotonic() < deadline and parent.poll() is None:
                time.sleep(0.01)
            self.assertTrue(marker.exists(), 'Disposable helper did not become ready')
            child = int(marker.read_text())
            parent.kill()
            parent.wait(timeout=3)
            competitor = os.open(str(lock_path), os.O_RDWR)
            with self.assertRaises(BlockingIOError):
                fcntl.flock(competitor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.kill(child, signal.SIGTERM)
            deadline = time.monotonic() + 3
            while process_supervision.owned_group_states(child) and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(process_supervision.owned_group_states(child), [])
            fcntl.flock(competitor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            if child:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child, signal.SIGKILL)
            if parent.poll() is None:
                parent.kill()
                parent.wait(timeout=3)
            if parent.stderr is not None:
                parent.stderr.close()
            if competitor is not None:
                os.close(competitor)


class SecureLogOpen071(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='disktest-logopen071-')
        self.root = Path(self.temp.name)
        self.log = journal_store.EvidenceLog()
        self.log.io_timeout = 0.2
        self.log.io_heartbeat = 0.03
        self.notices = []
        self.log._io_notice = self.notices.append

    def tearDown(self):
        with contextlib.suppress(runtime_errors.CheckError, OSError):
            self.log.close()
        self.temp.cleanup()

    def test_guard_refusal_creates_nothing_and_allows_new_destination(self):
        forbidden = self.root / 'forbidden.txt'
        with self.assertRaisesRegex(runtime_errors.CheckError, 'No log file was created'):
            self.log.open(forbidden, lambda _fd, _status: False)
        self.assertFalse(forbidden.exists())
        self.assertFalse(self.log.failed)
        self.log.open(self.root / 'valid.txt', allowed_directory)
        self.assertTrue(self.log.active)

    def test_mount_observation_returns_from_child_for_parent_display(self):
        self.log.open(self.root / 'volatile.txt', lambda _fd, _status:
                      {'fstype': 'tmpfs', 'volatile': True, 'backing': []})
        self.assertEqual(self.log.directory_observation,
                         {'fstype': 'tmpfs', 'volatile': True, 'backing': []})

    def test_writer_startup_termination_cannot_leak_untracked_writer(self):
        self.log.isolated = False
        self.log.open(self.root / 'audit.txt', allowed_directory)
        self.log.isolated = True
        actual_fork = os.fork
        children = []
        def interrupt_after_fork():
            pid = actual_fork()
            if pid:
                children.append(pid)
                os.kill(os.getpid(), signal.SIGTERM)
            return pid
        handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        with mock.patch.object(os, 'fork', interrupt_after_fork):
            with self.assertRaisesRegex(runtime_errors.SessionStopped, 'SIGTERM'):
                self.log._start_worker()
        self.assertEqual(handlers, {sig: signal.getsignal(sig) for sig in handlers})
        self.assertEqual(len(children), 1)
        self.assertIsNone(self.log._worker_pid)
        self.assertTrue(self.log.failed)
        with self.assertRaises(ProcessLookupError):
            os.kill(children[0], 0)

    def test_stalled_guard_before_creation_isolated_and_incomplete(self):
        destination = self.root / 'blocked.txt'
        marker = self.root / 'pid'
        def guard(_fd, _status):
            marker.write_text(str(os.getpid()))
            time.sleep(10)
            return True
        with self.assertRaisesRegex(runtime_errors.CheckError, 'exceeded'):
            self.log.open(destination, guard)
        self.assertFalse(destination.exists())
        self.assertFalse(self.log.active)
        self.assertTrue(self.log.failed)
        self.assertTrue(self.notices)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)

    def test_initial_sync_stall_keeps_partial_file_uncredited(self):
        destination = self.root / 'partial.txt'
        def blocked_sync(_fd):
            time.sleep(10)
        with mock.patch.object(os, 'fsync', blocked_sync):
            with self.assertRaisesRegex(runtime_errors.CheckError, 'exceeded'):
                self.log.open(destination, allowed_directory)
        self.assertTrue(destination.exists())
        self.assertTrue(self.log.failed)
        self.assertFalse(self.log.active)
        self.assertIsNone(self.log.fd)
        self.assertNotIn(b'LOG CLOSED', destination.read_bytes())

    def test_backing_validation_stall_blocks_further_logging(self):
        # A slow successful initial sync and a subsequent stuck location
        # check have different outcomes. Only the latter may fail this log.
        sync = os.fsync

        def delayed_sync(fd):
            time.sleep(.25)
            sync(fd)

        with mock.patch.object(self.log, 'io_timeout', 3.0), mock.patch.object(os, 'fsync', delayed_sync):
            self.log.open(self.root / 'audit.txt', allowed_directory)
        self.assertTrue(self.log.active)
        self.assertFalse(self.log.failed)
        with self.assertRaisesRegex(runtime_errors.CheckError, r'Verify evidence destination exceeded 0\.2s'):
            self.log.validate_location(lambda _fd, _status: time.sleep(10))
        self.assertTrue(self.log.failed)
        with self.assertRaises(runtime_errors.CheckError):
            self.log.write('must remain uncredited')


class TransferStall071(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='disktest-stall071-')
        self.root = Path(self.temp.name)
        self.stream = io.StringIO()
        self.runner = fixture_runner(terminal_ui.UI('never', self.stream), heartbeat=0.04)
        self.runner.stall_seconds = 0.16
        self.runner.cancel_grace = 0.04
        self.runner.kill_grace = 0.12

    def tearDown(self):
        self.temp.cleanup()

    def worker(self, name, body):
        path = self.root / name
        path.write_text('#!' + sys.executable + '\nimport os,signal,time,json\n' + body + '\n')
        path.chmod(0o700)
        return str(path)

    def test_repeated_dd_count_cannot_keep_stalled_transfer_alive(self):
        worker = self.worker('dd', "for _ in range(100):\n print('512 bytes copied, 0.1 s',file=__import__('sys').stderr,flush=True)\n time.sleep(.025)")
        result = self.runner.run([worker, 'if=/SYNTHETIC-ONLY', 'of=/dev/null', 'iflag=count_bytes', 'count=4096', 'status=progress'], timeout=3)
        self.assertTrue(result.stalled)
        self.assertTrue(result.timed_out)
        self.assertTrue(result.interrupted)
        self.assertIn('512 of 4096', result.stall_reason)
        self.assertLess(result.elapsed, 3)
        self.assertIsNone(self.runner.active)
        self.assertIn('not proof of a defective drive', ' '.join(self.stream.getvalue().split()))

    def test_silent_owned_worker_has_periodic_task_observations(self):
        worker = self.worker('parted', 'time.sleep(.45)')
        with mock.patch.object(self.runner.ui, 'event', wraps=self.runner.ui.event) as observed:
            result = self.runner.run([worker, '--version'], timeout=3)
        self.assertEqual(result.returncode, 0)
        samples = [args[1] for args, _ in observed.call_args_list if args[0] == 'command.status']
        self.assertTrue(samples)
        self.assertTrue(any(row['observed_task_states'] and 'S' in row['observed_task_states'] for row in samples))
        self.assertFalse(any(row['coverage_validated'] or row['hardware_quiescence_established'] for row in samples))

    def test_quiet_initial_open_uses_deadline_not_byte_watchdog(self):
        worker = self.worker('dd', 'time.sleep(.32)')
        result = self.runner.run([worker, 'if=/SYNTHETIC-ONLY', 'of=/dev/null', 'iflag=count_bytes', 'count=4096', 'status=progress'], timeout=2)
        self.assertFalse(result.stalled)
        self.assertFalse(result.timed_out)
        self.assertEqual(result.returncode, 0)
        self.assertIn('waiting for native result', ' '.join(self.stream.getvalue().split()))

    def test_all_bytes_reported_waits_for_completion_not_byte_watchdog(self):
        worker = self.worker('dd', "print('4096 bytes copied, 0.1 s',file=__import__('sys').stderr,flush=True)\ntime.sleep(.32)")
        with mock.patch.object(self.runner.ui, 'heartbeat', wraps=self.runner.ui.heartbeat) as beat:
            result = self.runner.run([worker, 'if=/SYNTHETIC-ONLY', 'of=/dev/null', 'iflag=count_bytes', 'count=4096', 'status=progress'], timeout=2)
        self.assertFalse(result.stalled)
        self.assertFalse(result.timed_out)
        self.assertTrue(any('required persistence' in str(call) for call in beat.call_args_list))

    def test_strictly_increasing_counts_reset_watchdog(self):
        worker = self.worker('dd', "for count in (512,1024,2048,4096):\n print('%s bytes copied, 0.1 s'%count,file=__import__('sys').stderr,flush=True)\n time.sleep(.09)")
        result = self.runner.run([worker, 'if=/SYNTHETIC-ONLY', 'of=/dev/null', 'iflag=count_bytes', 'count=4096', 'status=progress'], timeout=2)
        self.assertFalse(result.stalled)
        self.assertEqual(result.returncode, 0)

    def test_firmware_or_other_quiet_command_is_not_a_transfer_stall(self):
        worker = self.worker('smartctl', 'time.sleep(.3)')
        result = self.runner.run([worker, '--json', '-x', '/SYNTHETIC-ONLY'], timeout=2)
        self.assertFalse(result.stalled)
        self.assertFalse(result.interrupted)

    def test_fio_without_periodic_status_has_no_invented_progress_watchdog(self):
        frame = {'jobs': [{'error': 0, 'read': {'io_bytes': 512}, 'write': {'io_bytes': 0}}]}
        worker = self.worker('fio', 'print(json.dumps(%r),flush=True)\ntime.sleep(.3)' % frame)
        result = self.runner.run([worker, '--readonly', '--thread=1', '--filename=/SYNTHETIC-ONLY', '--name=fixture', '--size=4096', '--rw=read',
                                  '--output-format=json'], timeout=2)
        self.assertFalse(result.stalled)
        self.assertEqual(result.returncode, 0)

    def test_command_timing_accumulates_without_second_result_history(self):
        worker = self.worker('worker', 'time.sleep(.08)')
        results = [self.runner.run([worker]) for _ in range(2)]
        self.assertAlmostEqual(self.runner.command_seconds,
                               sum(result.elapsed - result.pause_seconds for result in results))
        self.assertEqual(self.runner.paused_seconds, 0)
        self.assertEqual(self.runner.history, [[worker], [worker]])

    def test_fio_repeated_verified_json_progress_stalls(self):
        frame = {'jobs': [{'error': 0, 'read': {'io_bytes': 512}, 'write': {'io_bytes': 0}}]}
        worker = self.worker('fio', "for _ in range(100):\n print(json.dumps(%r),flush=True)\n time.sleep(.025)" % frame)
        result = self.runner.run([worker, '--readonly', '--thread=1', '--filename=/SYNTHETIC-ONLY', '--name=fixture', '--size=4096', '--numjobs=1', '--rw=read',
                                  '--output-format=json', '--status-interval=1'], timeout=3)
        self.assertTrue(result.stalled)
        self.assertLess(result.elapsed, 3)


if __name__ == '__main__':
    unittest.main()
