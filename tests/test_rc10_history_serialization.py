"""Byte-equivalent canonical history and isolated writer IPC optimization."""
import hashlib
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

from disktest import constants, events, job_history, journal, runtime_errors


class HistorySerializationTests(unittest.TestCase):
    def test_one_canonical_encoding_preserves_exact_nested_record_bytes_and_hash(self):
        history = job_history.JobHistory.__new__(job_history.JobHistory)
        history.enabled = True
        history.file = types.SimpleNamespace(active=True, bytes_written=0)
        history._pending = bytearray()
        history.sequence = 0
        history.digest = job_history.INITIAL_HASH
        canonical = job_history.canonical
        payloads = ({'z': ['日本語', 'quoted "\\\n', None], 'a': {'truth': True, 'float': 1.25}},
                    {'unicode': '∆ 😃', 'escaped': '\\u0041', 'numbers': [0, -1, 512], 'empty': {}})
        expected = []
        for index, payload in enumerate(payloads, start=1):
            body = {'schema': job_history.SCHEMA, 'sequence': index, 'kind': 'synthetic',
                    'previous_sha256': history.digest, 'payload': payload}
            digest = hashlib.sha256(canonical(body)).hexdigest()
            expected.append(canonical(dict(body, sha256=digest)) + b'\n')
            with mock.patch.object(job_history, 'canonical', wraps=canonical) as encode:
                history._append('synthetic', payload, durable=False)
            self.assertEqual(encode.call_count, 1, 'Do not serialize the identical full payload twice')
            self.assertEqual(bytes(history._pending), b''.join(expected))
            self.assertEqual(history.digest, digest)
            self.assertEqual(json.loads(expected[-1])['payload'], payload)

    def test_live_event_headers_can_filter_auxiliary_messages_without_decoding_payload(self):
        stream = events.EventStream()
        event = stream.emit('message', {'text': 'synthetic diagnostic message'}, 'debug')
        history = job_history.JobHistory.__new__(job_history.JobHistory)
        # An irrelevant event must not be decoded or start a history write.
        with mock.patch.object(events.Event, 'as_dict', side_effect=AssertionError('irrelevant payload decoded')):
            history.accept_event(event)
        # The immutable wire record and independently decoded view remain
        # exact; mutating a decoded dictionary must not alter later sinks.
        copy = event.as_dict()
        copy['kind'] = 'command.start'
        copy['payload']['text'] = 'different'
        self.assertEqual(event.as_dict()['kind'], 'message')
        self.assertEqual(event.as_dict()['payload']['text'], 'synthetic diagnostic message')

    def test_debug_journal_does_not_decode_an_already_serialized_record_for_sequence(self):
        stream = events.EventStream()
        event = stream.emit('message', {'text': 'unchanged exact raw bytes'}, 'debug')
        with tempfile.TemporaryDirectory() as temp:
            log = journal.EvidenceLog(level='debug', role='internal-debug')
            path = Path(temp) / 'raw.jsonl'
            try:
                log.open(path, lambda fd, status: True)
                with mock.patch.object(events.Event, 'as_dict', side_effect=AssertionError('raw record decoded')):
                    log.accept_event(event)
                self.assertEqual(log.last_written_sequence, event.as_dict()['sequence'])
                self.assertTrue(path.read_bytes().endswith(event.json_line.encode('utf-8')))
            finally:
                log.close()

    def test_actual_isolated_writer_retains_exact_utf8_bytes_without_text_wrapper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'audit.jsonl'
            log = job_history.HistoryFile()
            try:
                log.open(path, lambda fd, status: True)
                a = 'quoted "\\\n日本語\n'.encode()
                b = 'second line Δ 😃\n'.encode()
                with mock.patch.object(log, '_worker_request', wraps=log._worker_request) as rpc:
                    log.append(a, synchronize=False)
                    log.append(b, synchronize=True)
                self.assertEqual([(call.args[0], call.args[1]) for call in rpc.call_args_list],
                                 [('write', a), ('write-sync', b)])
                self.assertEqual(path.read_bytes(), a+b)
                self.assertEqual(log.bytes_written, len(a+b))
                self.assertTrue(log.close())
            finally:
                log.close()

    def test_compact_writer_ack_is_exact_bounded_and_rejects_malformed_status(self):
        import struct
        self.assertEqual(journal._writer_ack_decode(journal._writer_ack(True, 4096)), (True, 4096, ''))
        raw = journal._writer_ack(False, 17, 'sync failed 日本語')
        self.assertEqual(journal._writer_ack_decode(raw), (False, 17, 'sync failed 日本語'))
        long_error = journal._writer_ack(False, 0, '😃' * 5000)
        self.assertLessEqual(len(long_error), 16384)
        self.assertEqual(journal._writer_ack_decode(long_error)[0:2], (False, 0))
        for bad in (b'', b'\x01', struct.pack('!BQ', 2, 0),
                    struct.pack('!BQ', 1, 0) + b'extra',
                    struct.pack('!BQ', 0, 0) + b'\xff'):
            with self.subTest(bad=bad), self.assertRaises(runtime_errors.CheckError):
                journal._writer_ack_decode(bad)

    def test_replay_or_direct_event_headers_derive_from_actual_encoded_record(self):
        stream = events.EventStream()
        original = stream.emit('progress.boundary', {'text': 'synthetic'}, 'progress')
        record = original.as_dict()
        recreated = events.Event(original.encoded, original.blocks)
        self.assertEqual((recreated.kind, recreated.sequence, recreated.terminal_coalescing),
                         (record['kind'], record['sequence'], bool(record.get('terminal_coalescing', False))))
        record['kind'] = 'bogus'
        record['sequence'] = 999
        self.assertEqual(original.kind, 'progress.boundary')
        self.assertEqual(original.sequence, 1)
        self.assertEqual(recreated.kind, 'progress.boundary')

    def test_private_wire_roundtrip_rejects_bad_operations_controls_and_encoding(self):
        from disktest.journal import _writer_payload, _writer_decode
        raw = 'quotes " backslashes \\ and Δ\n'.encode()
        for op in ('write', 'write-sync'):
            wire = _writer_payload(op, raw)
            self.assertEqual(wire[1:], raw)
            self.assertEqual(_writer_decode(wire), (op, raw))
        for op in ('verify', 'verify-simulated', 'sync', 'directory-sync', 'close'):
            wire = _writer_payload(op)
            self.assertEqual(len(wire), 1)
            self.assertEqual(_writer_decode(wire), (op, b''))
            with self.assertRaises((ValueError, runtime_errors.CheckError)):
                _writer_decode(wire+b'x')
        for bad in (b'', b'?', _writer_payload('write', b'ok')[:1]+b'\xff'):
            with self.assertRaises((ValueError, runtime_errors.CheckError)):
                _writer_decode(bad)
        with self.assertRaises((ValueError, runtime_errors.CheckError)):
            _writer_payload('write', b'x'*(8*constants.MIB))


if __name__ == '__main__':
    unittest.main()
