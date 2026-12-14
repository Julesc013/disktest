"""Durable state transport: actual isolated regular-file writer, no target."""
import errno
import json
import struct
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

from disktest import events, job_history, journal, log_backing, runtime_errors


class DurableTransportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-durable-transport-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.log = job_history.HistoryFile()
        self.addCleanup(self.log.close)
        self.path = self.root / "job.jsonl"

    def open(self):
        self.log.open(self.path, lambda fd, status: True)
        self.assertIsNotNone(self.log._worker_pid)

    def test_durable_append_has_one_acknowledged_write_and_sync(self):
        self.open()
        payload = b'{"intent":"bounded synthetic command"}\n'
        worker_pid = self.log._worker_pid
        with mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            self.log.append(payload, synchronize=True)
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['write-sync'])
        self.assertEqual(self.log.bytes_written, len(payload))
        self.assertEqual(self.path.read_bytes(), payload)
        self.assertTrue(self.log.close())
        self.assertIsNone(self.log._worker_pid)
        with self.assertRaises(ChildProcessError):
            os.waitpid(worker_pid, os.WNOHANG)  # actual child already reaped

    def test_small_available_request_waits_only_for_the_actual_acknowledgement(self):
        self.open()
        payload = b'{"intent":"bounded local append"}\n'
        real = journal.selectors.PollSelector()
        observed = mock.Mock(wraps=real)
        try:
            with mock.patch.object(journal.selectors, 'PollSelector', return_value=observed):
                self.log.append(payload, synchronize=True)
        finally:
            real.close()
        # The previous request has been acknowledged, the socket buffer is
        # empty, and this small frame fits immediately. No write-readiness
        # polling or interest change is needed before the independent reply.
        observed.register.assert_called_once_with(self.log._worker_socket, journal.selectors.EVENT_READ)
        observed.modify.assert_not_called()
        self.assertGreaterEqual(observed.select.call_count, 1)
        self.assertEqual(self.log.bytes_written, len(payload))
        self.assertEqual(self.path.read_bytes(), payload)
        self.assertTrue(self.log.close())

    def test_single_private_socket_does_not_require_a_new_epoll_descriptor(self):
        self.open()
        payload = b'one verified append\n'
        with mock.patch.object(journal.selectors, 'DefaultSelector',
                               side_effect=AssertionError('unnecessary multi-fd selector allocation')):
            self.log.append(payload, synchronize=True)
        self.assertEqual(self.path.read_bytes(), payload)
        self.assertEqual(self.log.bytes_written, len(payload))
        self.assertTrue(self.log.close())

    def test_impossible_success_receipt_is_rejected_before_new_durability_credit(self):
        self.open()
        real = self.log._worker_socket
        class WrongCount:
            """Change only the returned local fixture count, not actual file bytes."""
            def __init__(self, sock):
                self.sock = sock
                self.buffer = bytearray()
            def fileno(self):
                return self.sock.fileno()
            def send(self, data):
                return self.sock.send(data)
            def close(self):
                self.sock.close()
            def recv(self, count):
                part = self.sock.recv(count)
                if not part:
                    return part
                self.buffer.extend(part)
                if len(self.buffer) < 4:
                    raise BlockingIOError(errno.EAGAIN, 'fixture frame incomplete')
                length = struct.unpack('!I', self.buffer[:4])[0]
                if len(self.buffer) < 4 + length:
                    raise BlockingIOError(errno.EAGAIN, 'fixture frame incomplete')
                body = bytes(self.buffer[4:])
                self.buffer.clear()
                # Accept either historical JSON or the proposed compact
                # fixed-size status/count protocol as the fault oracle.
                if body.startswith(b'{'):
                    receipt = json.loads(body.decode('ascii'))
                    receipt['bytes_written'] += 1
                    body = json.dumps(receipt).encode('ascii')
                else:
                    flag, cumulative = struct.unpack('!BQ', body[:9])
                    body = struct.pack('!BQ', flag, cumulative + 1) + body[9:]
                return struct.pack('!I', len(body)) + body
        replacement = WrongCount(real)
        self.log._worker_socket = replacement
        payload = b'actual append, impossible acknowledgement\n'
        try:
            with self.assertRaisesRegex(runtime_errors.CheckError, 'byte accounting'):
                self.log.append(payload, synchronize=True)
            self.assertTrue(self.log.failed)
            self.assertEqual(self.log.bytes_written, 0)
            self.assertEqual(self.path.read_bytes(), payload)
            self.assertIsNone(self.log._worker_pid)
        finally:
            if self.log._worker_socket is replacement:
                self.log._worker_socket = real
            # The pre-fix red may have accepted the impossible count; settle
            # this fixture explicitly so cleanup does not obscure that red.
            if not self.log.closed and not self.log.failed:
                try:
                    self.log.close()
                except runtime_errors.CheckError:
                    pass

    def test_nonblocking_backpressure_and_partial_request_keep_exact_acknowledgement(self):
        self.open()
        real = self.log._worker_socket

        class PartialSocket:
            def __init__(self, sock):
                self.sock = sock
                self.attempts = 0

            def fileno(self):
                return self.sock.fileno()

            def send(self, data):
                self.attempts += 1
                if self.attempts == 1:
                    raise BlockingIOError(errno.EAGAIN, 'synthetic local socket backpressure')
                if self.attempts == 2:
                    return self.sock.send(data[:7])
                return self.sock.send(data)

            def recv(self, count):
                return self.sock.recv(count)

            def close(self):
                return self.sock.close()

        partial = PartialSocket(real)
        payload = b'{"intent":"one exact framed append after backpressure"}\n'
        self.log._worker_socket = partial
        try:
            self.log.append(payload, synchronize=True)
            self.assertGreaterEqual(partial.attempts, 3)
            self.assertEqual(self.log.bytes_written, len(payload))
            self.assertEqual(self.path.read_bytes(), payload)
        finally:
            if self.log._worker_socket is partial:
                self.log._worker_socket = real
        self.assertTrue(self.log.close())

    def intent_history(self):
        self.open()
        history = job_history.JobHistory.__new__(job_history.JobHistory)
        history.file, history.path = self.log, str(self.path)
        history.parent_identity = (self.root.stat().st_dev, self.root.stat().st_ino)
        history.enabled = True
        history.closed = False
        history.sequence, history.digest = 0, job_history.INITIAL_HASH
        history._pending, history._synced_sequence = bytearray(), 0
        history.commands, history.local_actors = set(), set()
        history.identity = {"uid": os.geteuid(), "home": str(self.root.parent)}
        history.device = object()
        history.runner = types.SimpleNamespace(simulated=True, blocked_reason='')
        history.boot_id = job_history._boot_id(True)
        history.ui = types.SimpleNamespace(log_failed=False, _fallback=lambda text: None)
        stream = events.EventStream()
        event = stream.emit('command.start', {'argv': ['synthetic-owned']}, command_id='C-INTENT')
        return history, event

    def inactive_capacity(self, blocks, inodes):
        history, event = self.intent_history()
        history.runner.simulated = False  # Only exercise the real pre-append capacity branch.
        history.boot_id = job_history._boot_id(False)
        space = types.SimpleNamespace(f_bavail=blocks, f_frsize=4096, f_favail=inodes, f_files=1000)
        with mock.patch.object(log_backing, "log_directory_guard", return_value={"volatile": False}), \
                mock.patch.object(os, "fstatvfs", return_value=space):
            with self.assertRaises(runtime_errors.CheckError):
                history.accept_event(event)
        self.assertFalse(history.enabled)
        self.assertEqual(history.commands, set())
        self.assertEqual(self.path.read_bytes(), b"")
        self.assertTrue(history.runner.blocked_reason)
        self.assertTrue(history.ui.log_failed)

    def test_capacity_floor_accounts_for_pending_bytes_and_existing_actors(self):
        from disktest import history_segments
        for actors in (0, 1, 16):
            needed = 777 + (8 + 3 * actors) * 4096 + 1024
            for difference in (-1, 0, 1):
                space = types.SimpleNamespace(f_bavail=needed + difference, f_frsize=1, f_favail=2, f_files=10)
                with self.subTest(actors=actors, difference=difference):
                    if difference < 0:
                        with self.assertRaises(runtime_errors.CheckError):
                            history_segments.check_capacity(space, 4096, 777, actors)
                    else:
                        history_segments.check_capacity(space, 4096, 777, actors)

    def test_changed_boot_blocks_a_new_intent_before_any_write(self):
        history, event = self.intent_history()
        with mock.patch.object(job_history, "_boot_id", return_value="other-boot"), \
                self.assertRaisesRegex(runtime_errors.CheckError, "Boot identity"):
            history.accept_event(event)
        self.assertEqual(self.path.read_bytes(), b"")
        self.assertFalse(history.enabled or history.commands)
        self.assertTrue(history.runner.blocked_reason)

    def test_two_records_cannot_cover_pending_work_post_and_decision(self):
        self.inactive_capacity(2 * job_history.RECORD_LIMIT // 4096, 1000)

    def test_inode_exhaustion_fences_work_even_when_payload_space_is_free(self):
        self.inactive_capacity(100000, 0)

    def test_one_inode_cannot_cover_a_segment_and_decision(self):
        self.inactive_capacity(100000, 1)

    def test_durable_intent_checks_directory_then_exact_write_sync_without_extra_rpc(self):
        history, event = self.intent_history()
        with mock.patch.object(log_backing, 'log_directory_guard', return_value={"volatile": False}) as guard, \
                mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            history.accept_event(event)
        guard.assert_called_once()
        # The durable append itself verifies the held file before writing
        # and again before fsync. A separate prior verify adds an IPC round
        # trip, not a distinct backing observation.
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['write-sync'])
        self.assertEqual(history.commands, {'C-INTENT'})
        self.assertEqual(history._synced_sequence, 1)
        self.assertEqual(json.loads(self.path.read_bytes())['kind'], 'command.intent')

    def test_no_append_checkpoint_still_checks_current_held_file_and_directory(self):
        history, _ = self.intent_history()
        with mock.patch.object(log_backing, 'log_directory_guard', return_value={"volatile": False}) as guard, \
                mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            history.checkpoint()
        guard.assert_called_once()
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['verify'])

    def test_native_style_directory_guard_is_supervised_before_verified_append(self):
        history, event = self.intent_history()
        history.runner.simulated = False
        history.boot_id = job_history._boot_id(False)
        observed = self.root / 'guard-ran-in-owned-helper'
        def directory_guard(*args, **kwargs):
            # The fixture supplies only backing observation; actual guard
            # execution/fork, file verification, write and sync remain real.
            observed.write_bytes(b'checked')
            return {"volatile": False}
        with mock.patch.object(log_backing, 'log_directory_guard', side_effect=directory_guard), \
                mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            history.accept_event(event)
        self.assertEqual(observed.read_bytes(), b'checked')
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['write-sync'])
        self.assertEqual(history.commands, {'C-INTENT'})
        self.assertEqual(history._synced_sequence, 1)

    def test_intent_append_revalidates_held_file_after_directory_check(self):
        history, event = self.intent_history()
        def replaced_after_guard(*args, **kwargs):
            self.path.rename(self.root / 'original')
            self.path.write_bytes(b'unrelated replacement')
            return {"volatile": False}
        with mock.patch.object(log_backing, 'log_directory_guard', side_effect=replaced_after_guard):
            with self.assertRaisesRegex(runtime_errors.CheckError, 'replaced|moved'):
                history.accept_event(event)
        self.assertEqual(self.path.read_bytes(), b'unrelated replacement')
        self.assertEqual((self.root / 'original').read_bytes(), b'')
        self.assertFalse(history.enabled)
        self.assertTrue(history.ui.log_failed)
        self.assertEqual(history.commands, set())
        self.assertEqual(history._synced_sequence, 0)
        self.assertIsNone(self.log._worker_pid)

    def test_sync_failure_after_append_never_acknowledges_durability(self):
        trigger = self.root / 'fail-sync'
        actual_sync = os.fsync
        def controlled_sync(fd):
            if trigger.exists():
                raise OSError(errno.EIO, 'synthetic durable append sync failure')
            return actual_sync(fd)
        # Patch before fork: actual isolated worker observes a real sync fault.
        with mock.patch.object(os, 'fsync', side_effect=controlled_sync):
            self.open()
        trigger.touch()
        payload = b'{"intent":"unconfirmed"}\n'
        with self.assertRaisesRegex(runtime_errors.CheckError, 'synthetic durable append sync failure'):
            self.log.append(payload, synchronize=True)
        self.assertTrue(self.log.failed)
        self.assertEqual(self.path.read_bytes(), payload)  # attempted write, not durable acknowledgment
        self.assertEqual(self.log.bytes_written, len(payload))
        self.assertFalse(self.log.close())
        self.assertIsNone(self.log._worker_pid)

    def test_plain_append_does_not_claim_synchronized_completion(self):
        self.open()
        with mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            self.log.append(b'auxiliary\n', synchronize=False)
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['write'])
        self.assertEqual(self.path.read_bytes(), b'auxiliary\n')
        self.log.checkpoint()

    def test_prompt_reaping_has_short_initial_poll_and_still_waits_for_exit(self):
        # Controlled waitpid observations, no unrelated process is signaled.
        log = journal.EvidenceLog()
        log._worker_pid = 14325
        replies = [False, False, True]
        with mock.patch.object(log, '_worker_exited', side_effect=replies) as exited, \
                mock.patch.object(os, 'kill') as kill, \
                mock.patch.object(journal.time, 'sleep') as sleep:
            log._stop_worker()
        kill.assert_called_once()
        self.assertEqual(exited.call_count, len(replies))
        waits = [item.args[0] for item in sleep.call_args_list]
        self.assertEqual(len(waits), len(replies)-1)
        self.assertLessEqual(waits[0], .005)
        self.assertTrue(all(0 < delay <= .05 for delay in waits))


if __name__ == '__main__':
    unittest.main()
