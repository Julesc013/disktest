"""Actual isolated audit-writer processes, disposable regular log files only."""
import errno
import os
from pathlib import Path
import signal
import stat
import tempfile
import time
import unittest
from unittest import mock

from journal_fixtures import events, messages, stream_bytes
import sys
from disktest import constants
from disktest import control_state
from disktest import journal as journal_store
from disktest import process_supervision
from disktest import runtime_errors



def allowed_directory(fd, status):
    return stat.S_ISDIR(status.st_mode)


class FaultLog(journal_store.EvidenceLog):
    def __init__(self, trigger, failure='disk-full', **kwargs):
        super().__init__(**kwargs)
        self.trigger = str(trigger)
        self.failure = failure

    def _write_bytes_direct(self, data):
        if Path(self.trigger).exists():
            if self.failure in ('signal-wait', 'ignore-term'):
                if self.failure == 'ignore-term':
                    signal.signal(signal.SIGTERM, signal.SIG_IGN)
                Path(self.trigger + '.active').touch()
                time.sleep(0.3 if self.failure == 'signal-wait' else 10)
            elif self.failure == 'slow':
                time.sleep(10)
            elif self.failure == 'partial':
                self._verify_file_direct()
                count = os.write(self.fd, data[:4])
                self.bytes_written += count
                raise OSError(errno.ENOSPC, 'injected partial log write')
            elif self.failure == 'exit':
                os._exit(0)
            else:
                raise OSError(errno.ENOSPC, 'injected full audit filesystem')
        return super()._write_bytes_direct(data)


class IsolatedLog07(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='disktest-log-worker-')
        self.root = Path(self.temp.name)
        self.logs = []
        self.old_pause = control_state.CONTROL_MAILBOX
        control_state.CONTROL_MAILBOX = control_state.ControlMailbox()

    def tearDown(self):
        for log in self.logs:
            try:
                log.close()
            except (runtime_errors.CheckError, OSError):
                pass
        self.temp.cleanup()
        control_state.CONTROL_MAILBOX = self.old_pause

    def opened(self, fault=None):
        trigger = self.root / ('trigger-%s' % len(self.logs))
        log = FaultLog(trigger, fault) if fault else journal_store.EvidenceLog()
        self.logs.append(log)
        log.open(self.root / ('audit-%s.txt' % len(self.logs)), allowed_directory)
        self.assertIsNotNone(log._worker_pid)
        self.assertNotEqual(log._worker_pid, os.getpid())
        return log, trigger

    def test_one_worker_preserves_order_utf8_and_byte_accounting(self):
        log, _ = self.opened()
        pid = log._worker_pid
        for text in ('first ', 'second\n', 'Unicode Ω\n', '\x1b[31m\r\0\n'):
            log.write(text)
            self.assertEqual(log._worker_pid, pid)
            self.assertEqual(log.bytes_written, Path(log.path).stat().st_size)
        log.checkpoint()
        self.assertTrue(log.close())
        content = Path(log.path).read_bytes()
        self.assertIn('first second\nUnicode Ω\n\\x1b[31m\\x0d\\x00\n'.encode(), messages(Path(log.path)).encode())
        self.assertEqual(events(Path(log.path))[-1]['kind'], 'journal.close')
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_worker_detects_external_log_replacement(self):
        log, _ = self.opened()
        path = Path(log.path)
        path.rename(self.root / 'old.txt')
        path.write_text('replacement must remain untouched')
        with self.assertRaises(runtime_errors.CheckError):
            log.write('forbidden append')
        self.assertTrue(log.failed)
        self.assertEqual(path.read_text(), 'replacement must remain untouched')
        self.assertFalse(log.close())

    def test_worker_detects_external_append(self):
        log, _ = self.opened()
        with open(log.path, 'a') as handle:
            handle.write('external append')
        with self.assertRaises(runtime_errors.CheckError):
            log.checkpoint()
        self.assertTrue(log.failed)

    def test_native_enospc_response_blocks_later_writes(self):
        log, trigger = self.opened('disk-full')
        before = Path(log.path).read_bytes()
        trigger.touch()
        with self.assertRaisesRegex(runtime_errors.CheckError, 'partial record'):
            log.write('must fail')
        self.assertTrue(log.failed)
        self.assertIsNone(log._worker_pid)
        with self.assertRaises(runtime_errors.CheckError):
            log.write('must never be written')
        self.assertEqual(Path(log.path).read_bytes(), before)

    def test_partial_write_acknowledges_only_transferred_bytes_and_never_clean_close(self):
        log, trigger = self.opened('partial')
        before = log.bytes_written
        trigger.touch()
        with self.assertRaises(runtime_errors.CheckError):
            log.write('abcdefghijk')
        self.assertEqual(log.bytes_written, before + 4)
        self.assertEqual(Path(log.path).read_bytes()[before:], b'{"ca')
        self.assertFalse(log.close())
        self.assertFalse(log.closed_cleanly)

    def test_worker_exit_without_acknowledgement_is_never_success(self):
        log, trigger = self.opened('exit')
        trigger.touch()
        with self.assertRaises(runtime_errors.CheckError):
            log.write('unacknowledged')
        self.assertTrue(log.failed)
        self.assertIsNone(log._worker_pid)

    def test_stalled_writer_deadline_reports_progress_and_stops_before_continuation(self):
        log, trigger = self.opened('slow')
        log.io_timeout = 0.18
        log.io_heartbeat = 0.03
        trigger.touch()
        started = time.monotonic()
        notices = []
        with mock.patch.object(log, '_io_notice', side_effect=notices.append):
            with self.assertRaisesRegex(runtime_errors.CheckError, 'unconfirmed'):
                log.write('unconfirmed slow write')
        self.assertLess(time.monotonic() - started, 3.0)
        self.assertTrue(log.failed)
        self.assertIsNone(log._worker_pid)
        self.assertTrue(any('still active' in line for line in notices))
        self.assertFalse(log.close())

    def test_worker_fsync_failure_is_reported_in_parent(self):
        trigger = self.root / 'fail-sync'
        actual_sync = os.fsync
        def controlled_sync(fd):
            if trigger.exists():
                raise OSError(errno.EIO, 'injected checkpoint failure')
            return actual_sync(fd)
        with mock.patch.object(os, 'fsync', controlled_sync):
            log, _ = self.opened()
        trigger.touch()
        with self.assertRaisesRegex(runtime_errors.CheckError, 'injected checkpoint failure'):
            log.checkpoint()
        self.assertTrue(log.failed)
        self.assertFalse(log.closed_cleanly)

    def test_worker_directory_fsync_failure_prevents_ready_state(self):
        actual_sync = os.fsync
        def controlled_sync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError(errno.EIO, 'injected directory failure')
            return actual_sync(fd)
        log = journal_store.EvidenceLog()
        self.logs.append(log)
        with mock.patch.object(os, 'fsync', controlled_sync):
            with self.assertRaisesRegex(runtime_errors.CheckError, 'directory entry'):
                log.open(self.root / 'directory-error.txt', allowed_directory)
        self.assertTrue(log.failed)
        self.assertIsNone(log._worker_pid)

    def test_rpc_restores_signal_handlers_after_failure(self):
        log, trigger = self.opened('exit')
        handlers = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        trigger.touch()
        with self.assertRaises(runtime_errors.CheckError):
            log.write('failure')
        self.assertEqual(handlers, {number: signal.getsignal(number) for number in handlers})

    def test_writer_does_not_retain_unrelated_ownership_descriptors(self):
        lock_path = self.root / 'ownership.lock'
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            log, _ = self.opened()
            proc = Path('/proc/%s/fd' % log._worker_pid)
            destinations = []
            for link in proc.iterdir():
                try:
                    destinations.append(os.readlink(str(link)))
                except OSError:
                    pass
            self.assertNotIn(str(lock_path), destinations)
            self.assertIn(log.path, destinations)
        finally:
            os.close(fd)

    def signal_when_worker_ready(self, trigger, numbers):
        parent = os.getpid()
        pid = os.fork()
        if pid == 0:
            deadline = time.monotonic() + 3
            while not Path(str(trigger) + '.active').exists():
                if time.monotonic() >= deadline:
                    os._exit(2)
                time.sleep(0.005)
            for number in numbers:
                os.kill(parent, number)
            os._exit(0)
        return pid

    def signal_at_ack(self, log, numbers, *, during_close=False):
        """Inject into the parent only, after the real private writer replied."""
        selector = journal_store.selectors.PollSelector()
        observed = mock.Mock(wraps=selector)
        calls = []
        decode = journal_store._writer_ack_decode

        def deliver():
            calls.append(True)
            for number in numbers:
                os.kill(os.getpid(), number)

        def complete(data):
            answer = decode(data)
            if not during_close:
                deliver()
            return answer

        def close():
            selector.close()
            if during_close:
                deliver()

        observed.close.side_effect = close
        try:
            with mock.patch.object(journal_store.selectors, "PollSelector", return_value=observed), \
                    mock.patch.object(journal_store, "_writer_ack_decode", side_effect=complete):
                log._worker_request("verify")
        finally:
            selector.close()
            self.assertEqual(calls, [True])

    def test_ctrl_c_at_ack_or_selector_close_reaches_the_next_control_boundary(self):
        for close in (False, True):
            with self.subTest(close=close), mock.patch.object(sys.stdin, "isatty", return_value=True):
                log, _ = self.opened()
                before = log.bytes_written
                self.signal_at_ack(log, [signal.SIGINT], during_close=close)
                self.assertTrue(control_state.CONTROL_MAILBOX.consume_pause())
                self.assertFalse(control_state.CONTROL_MAILBOX.consume_pause())
                self.assertEqual(log.bytes_written, before)
                self.assertFalse(log.failed)
                self.assertTrue(log.close())

    def test_stop_at_ack_dominates_pause_and_settles_the_writer(self):
        for stop in (signal.SIGTERM, signal.SIGHUP):
            for close in (False, True):
                with self.subTest(stop=stop, close=close), mock.patch.object(sys.stdin, "isatty", return_value=True):
                    control_state.CONTROL_MAILBOX = control_state.ControlMailbox()
                    log, _ = self.opened()
                    with self.assertRaisesRegex(runtime_errors.SessionStopped, signal.Signals(stop).name):
                        self.signal_at_ack(log, [signal.SIGINT, stop, signal.SIGINT], during_close=close)
                    self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)
                    self.assertTrue(log.failed)
                    self.assertIsNone(log._worker_pid)
                    self.assertFalse(log.closed_cleanly)

    def test_noninteractive_interrupt_at_ack_cannot_become_an_unserviceable_pause(self):
        log, _ = self.opened()
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            with self.assertRaisesRegex(runtime_errors.SessionStopped, "SIGINT"):
                self.signal_at_ack(log, [signal.SIGINT])
        self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)
        self.assertIsNone(log._worker_pid)

    def test_machine_only_terminal_cannot_defer_ack_interrupt_as_a_pause(self):
        log, _ = self.opened()
        control_state.CONTROL_MAILBOX.pause_allowed = False
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            with self.assertRaisesRegex(runtime_errors.SessionStopped, "SIGINT"):
                self.signal_at_ack(log, [signal.SIGINT])
        self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)
        self.assertIsNone(log._worker_pid)

    def test_interrupt_during_startup_handoff_reaches_the_original_mailbox(self):
        log = journal_store.EvidenceLog()
        self.logs.append(log)
        restore = signal.signal
        previous = signal.getsignal(signal.SIGINT)
        delivered = []
        parent = os.getpid()

        def inject(signum, handler):
            if (os.getpid() == parent and signum == signal.SIGINT and handler is previous
                    and log._worker_pid is not None and not delivered):
                delivered.append(True)
                os.kill(parent, signal.SIGINT)
            return restore(signum, handler)

        with mock.patch.object(sys.stdin, "isatty", return_value=True), \
                mock.patch.object(signal, "signal", side_effect=inject):
            log.open(self.root / "handoff.txt", allowed_directory)
        self.assertEqual(delivered, [True])
        self.assertIs(signal.getsignal(signal.SIGINT), previous)
        self.assertTrue(control_state.CONTROL_MAILBOX.consume_pause())
        self.assertTrue(log.close())

    def test_ctrl_c_waits_for_log_acknowledgement_then_requests_boundary_pause(self):
        log, trigger = self.opened('signal-wait')
        trigger.touch()
        sender = self.signal_when_worker_ready(trigger, [signal.SIGINT])
        try:
            with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
                    mock.patch.object(log, '_io_notice'):
                log.write('complete acknowledged evidence\n')
            self.assertTrue(control_state.CONTROL_MAILBOX.pause_pending)
            self.assertFalse(log.failed)
            self.assertEqual(events(Path(log.path))[-1]['payload']['text'], 'complete acknowledged evidence\n')
        finally:
            self.assertEqual(os.waitpid(sender, 0)[1], 0)

    def test_termination_dominates_pause_request_and_never_claims_durability(self):
        log, trigger = self.opened('signal-wait')
        trigger.touch()
        sender = self.signal_when_worker_ready(trigger, [signal.SIGTERM, signal.SIGINT])
        try:
            with mock.patch.object(sys.stdin, 'isatty', return_value=True), \
                    mock.patch.object(log, '_io_notice'):
                with self.assertRaisesRegex(runtime_errors.SessionStopped, 'SIGTERM'):
                    log.write('unconfirmed termination evidence\n')
            self.assertTrue(log.failed)
            self.assertIsNone(log._worker_pid)
            self.assertFalse(log.closed_cleanly)
        finally:
            self.assertEqual(os.waitpid(sender, 0)[1], 0)

    def test_writer_ignoring_term_is_reaped_before_returning(self):
        log, trigger = self.opened('ignore-term')
        log.io_timeout = 0.1
        trigger.touch()
        pid = log._worker_pid
        with mock.patch.object(log, '_io_notice'):
            with self.assertRaises(runtime_errors.CheckError):
                log.write('never complete')
        self.assertIsNone(log._worker_pid)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_large_debug_record_is_bounded_and_no_clean_result_is_claimed(self):
        log, _ = self.opened()
        value = "Ω" * (2 * constants.MIB)
        log.write(value)
        self.assertTrue(log.close())
        rows = [row["payload"]["text"] for row in events(Path(log.path)) if row["kind"] == "message"]
        self.assertEqual("".join(rows), value)
        self.assertTrue(all(len(row) <= 65536 for row in rows))

if __name__ == '__main__':
    unittest.main()
