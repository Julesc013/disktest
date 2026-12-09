"""RC3 output contracts, with independent semantic and counted-work controls."""
import json
import random
import textwrap
import unittest
from unittest import mock

import unicodedata
from disktest_core import command_output
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import terminal_ui
from disktest_core import text_formatting
from disktest_core import value_parsing



class IncrementalFramingRC3Tests(unittest.TestCase):
    def test_partition_invariance_and_exact_unicode_byte_limit(self):
        expected = {'jobs': [{'name': 'wide 界 and escaped \\" } [', 'read': {'io_bytes': 4096}}]}
        document = json.dumps(expected, ensure_ascii=False)
        raw_size = len(document.encode('utf-8'))
        rng = random.Random(903)
        for trial in range(60):
            parser = command_output.FioJSONStream(limit=raw_size)
            at = 0
            while at < len(document):
                end = min(len(document), at + rng.randrange(1, 15))
                parser.feed(document[at:end])
                at = end
            self.assertEqual(parser.finish(), expected)
            self.assertEqual(parser.frames, 1)
        parser = command_output.FioJSONStream(limit=raw_size - 1)
        parser.feed(document)
        with self.assertRaises(runtime_errors.CheckError):
            parser.finish()

    def test_framing_and_depth_work_is_linear_for_small_fragments(self):
        document = json.dumps({'jobs': [{'padding': 'x' * (64 * 1024)}]})
        original = value_parsing.bounded_json_text
        scanned = []
        def counted(text):
            scanned.append(len(text))
            return original(text)
        for width in (1, 17, 1024, len(document)):
            with self.subTest(width=width), mock.patch.object(value_parsing, 'bounded_json_text', counted):
                scanned.clear()
                parser = command_output.FioJSONStream()
                for at in range(0, len(document), width):
                    parser.feed(document[at:at + width])
                self.assertEqual(parser.finish(), json.loads(document))
                work = sum(scanned) + getattr(parser, 'framing_character_visits', 0)
                self.assertLessEqual(work, 4 * len(document))

    def test_failure_is_sticky_and_terminal_partial_is_not_progress(self):
        valid = '{"jobs":[{"error":0}]}'
        invalid = ('{"jobs":[{"a":1,"a":2}]}', '{"jobs":[{"a":NaN}]}',
                   '{"jobs":[' + '[' * 128, '{"jobs":["' + 'x' * 300)
        for document in invalid:
            parser = command_output.FioJSONStream(limit=256)
            parser.feed(document)
            parser.feed(valid)
            with self.subTest(document=document), self.assertRaises(runtime_errors.CheckError):
                parser.finish()
        parser = command_output.FioJSONStream()
        parser.feed(valid + '{"jobs":[')
        self.assertEqual(parser.frames, 1)
        with self.assertRaises(runtime_errors.CheckError):
            parser.finish()


class LinearWrappingRC3Tests(unittest.TestCase):
    def test_ascii_matches_independent_normalized_prose_oracle(self):
        text = '  one  two\t\n and three four five six end '
        normalized = ' '.join(text.split())
        for width in (5, 9, 18, 40, 80, 160):
            with self.subTest(width=width):
                expected = textwrap.wrap(normalized, width=width, break_on_hyphens=False)
                self.assertEqual(text_formatting.wrap_cells(text, width), expected)

    def test_ascii_cell_fast_path_keeps_exact_width_clip_and_indent_semantics(self):
        all_ascii = "".join(chr(n) for n in range(128))
        self.assertEqual(text_formatting.display_cells(all_ascii), sum(
            0 if unicodedata.combining(c) else
            2 if unicodedata.east_asian_width(c) in ("W","F") else 1 for c in all_ascii))
        with mock.patch.object(unicodedata, "combining", side_effect=AssertionError("ASCII Unicode lookup")):
            self.assertEqual(text_formatting.display_cells(all_ascii), 128)
            for width in (0,1,2,7,40,128,150):
                self.assertEqual(text_formatting.clip_cells(all_ascii,width), all_ascii[:width])
            self.assertEqual(text_formatting.wrap_cells("alpha verylongword beta",8,"> ","  "),
                ["> alpha","  verylo","  ngword","  beta"])
            self.assertEqual(text_formatting.wrap_cells("abc",1,"> ","  "),["> a","  b","  c"])

    def test_long_token_character_work_is_linear(self):
        original = unicodedata.combining
        for width in (1, 20, 80, 160):
            token = 'x' * (64 * 1024)
            calls = [0]
            def counted(char):
                calls[0] += 1
                return original(char)
            with mock.patch.object(unicodedata, 'combining', counted):
                rows = text_formatting.wrap_cells(token, width)
            self.assertEqual(''.join(rows), token)
            self.assertTrue(all(len(row) <= width for row in rows))
            self.assertLessEqual(calls[0], 2 * len(token) + 64)

    def test_combining_wide_and_narrow_rows_preserve_order(self):
        token = ('界e\u0301Ω' * 30)
        for width in (1, 2, 3, 8, 40):
            rows = text_formatting.wrap_cells(token, width)
            self.assertEqual(''.join(rows), token)
            self.assertTrue(all(text_formatting.display_cells(row) <= max(2, width) for row in rows))
        rows = text_formatting.wrap_cells('abcd' * 30, 10, '> ', '  ')
        self.assertEqual(rows[0][:2], '> ')
        self.assertTrue(all(row.startswith('  ') for row in rows[1:]))
        self.assertEqual(''.join(row[2:] for row in rows), 'abcd' * 30)


if __name__ == '__main__':
    unittest.main()


class EventProjectionRC3Tests(unittest.TestCase):
    def test_event_payload_is_immutable_and_projection_scope_is_explicit(self):
        import base64
        from disktest_core.events import EventStream, render_event
        retained = []
        stream = EventStream(retained.append, session_id='synthetic')
        original = {'answer': ['yes']}
        event = stream.emit('decision', original)
        original['answer'].append('changed')
        copied = event.as_dict()
        copied['payload']['answer'].append('also changed')
        self.assertEqual(event.as_dict()['payload'], {'answer': ['yes']})
        stream.start_command('C1', ['tool', 'literal;argument'])
        raw = b'line\r\n\x00\xff\\xff'
        stream.native_bytes('C1', 'stdout', raw)
        output = retained[-1]
        self.assertEqual(base64.b64decode(output.as_dict()['payload']['data']), raw)
        self.assertEqual(render_event(output, 'concise'), '')
        self.assertEqual(render_event(output, 'normal'), '')
        self.assertEqual(render_event(output, 'verbose'), '')  # assemble native chunks before human rendering
        self.assertEqual(json.loads(render_event(output, 'debug')), output.as_dict())
        stream.close_stream('C1', 'stdout')
        self.assertEqual(retained[-1].as_dict()['payload']['bytes'], len(raw))
        terminal = stream.finish_command('C1', {'status': 0})
        self.assertIn(repr(raw), render_event(terminal, 'verbose'))

    def test_debug_ui_and_file_are_jsonl_and_summary_has_no_hidden_raw(self):
        import io
        import tempfile
        from pathlib import Path
        for level in ('concise', 'normal', 'verbose', 'debug'):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'selected.log'
                log = journal_store.EvidenceLog(level=level, isolated=False)
                output = io.StringIO()
                ui = terminal_ui.UI('never', output, output='debug', log=log)
                ui.text('startup')
                log.open(path, lambda fd, status: {'fstype': 'synthetic', 'volatile': False})
                ui.events.start_command('C1', ['tool'])
                ui.events.native_bytes('C1', 'stdout', b'private-native-body')
                ui.events.finish_command('C1', {'status': 0})
                ui.text('Result remains separate from file projection')
                log.close()
                machine = [json.loads(line) for line in output.getvalue().splitlines()]
                self.assertTrue(any(event['kind'] == 'command.output' for event in machine))
                self.assertEqual(len(list(Path(directory).iterdir())), 1)
                retained = path.read_text()
                if level in ('concise', 'normal'):
                    self.assertNotIn('private-native-body', retained)
                    self.assertEqual(retained, 'startup\nResult remains separate from file projection\n')
                elif level == 'verbose':
                    self.assertIn('private-native-body', retained)
                else:
                    records = [json.loads(line) for line in retained.splitlines()]
                    self.assertEqual(records[-1]['kind'], 'journal.close')
                    self.assertEqual([x['sequence'] for x in records], sorted(x['sequence'] for x in records))

    def test_real_native_bytes_survive_decode_failure_and_exceptional_drain(self):
        import base64
        import hashlib
        import io
        import sys
        from runner_fixtures import fixture_runner
        output = io.StringIO()
        ui = terminal_ui.UI('never', output, output='debug', progress='plain')
        runner = fixture_runner(ui, heartbeat=0)
        argv = [sys.executable, '-c', "import os; os.write(1,b'A\\x00\\xff' * 30000); os.write(2,b'error\\r\\n')"]
        original = command_output.CommandOutputCapture.feed
        called = [False]
        def fail_once(capture, stream, data):
            # Fail the execution capture, not the independent human view
            # that observes canonical bytes before the execution decoder.
            human = any(view.capture is capture for view in runner.ui.events._projection.active.values())
            if not human and not called[0]:
                called[0] = True
                raise ValueError('synthetic decoder failure')
            return original(capture, stream, data)
        with mock.patch.object(command_output.CommandOutputCapture, 'feed', fail_once), self.assertRaises(runtime_errors.CheckError):
            runner.run(argv)
        self.assertIsNone(runner.active)
        records = [json.loads(line) for line in output.getvalue().splitlines()]
        chunks = [x['payload'] for x in records if x['kind'] == 'command.output' and x['payload']['stream'] == 'stdout']
        observed = b''.join(base64.b64decode(x['data']) for x in chunks)
        self.assertTrue(observed)
        self.assertTrue((b'A\x00\xff' * 30000).startswith(observed))
        position = 0
        for chunk in chunks:
            self.assertEqual(chunk['offset'], position)
            position += chunk['bytes']
        closes = [x['payload'] for x in records if x['kind'] == 'command.stream_close' and x['payload']['stream'] == 'stdout']
        self.assertEqual(len(closes), 1)
        self.assertEqual(closes[0]['bytes'], len(observed))
        self.assertEqual(closes[0]['sha256'], hashlib.sha256(observed).hexdigest())

    def test_pipe_backpressure_has_a_bounded_failure_and_restores_flags(self):
        import fcntl
        import io
        import os
        import time
        read_fd, write_fd = os.pipe()
        try:
            previous = fcntl.fcntl(write_fd, fcntl.F_GETFL)
            ui = terminal_ui.UI('never', io.StringIO())
            ui.sink_timeout = 0.05
            with os.fdopen(os.dup(write_fd), 'w', buffering=1) as stream:
                started = time.monotonic()
                with self.assertRaises(OSError):
                    ui._write_stream(stream, 'x' * (1024 * 1024))
                self.assertLess(time.monotonic() - started, 1.0)
            self.assertEqual(fcntl.fcntl(write_fd, fcntl.F_GETFL), previous)
        finally:
            os.close(write_fd)
            os.close(read_fd)
