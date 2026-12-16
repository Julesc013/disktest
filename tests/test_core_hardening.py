"""Malformed synthetic results and ordinary child processes; never physical I/O."""
import concurrent.futures
import contextlib
import errno
import io
import json
import os
import signal
import subprocess
import sys
import unittest
from unittest import mock
from runner_fixtures import fixture_runner
from support.host_model import comparison_execution
import selectors
from disktest import command_output
from disktest import constants
from disktest import disk_health
from disktest import execution_flow
from disktest import linux_discovery
from disktest import models
from disktest import ownership_locks
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui



class StrictEvidenceTests(unittest.TestCase):
    def parse(self, text):
        return command_output.parse_json(models.CommandResult(['fixture'], 0, text))

    def test_duplicate_keys_rejected_at_every_depth(self):
        for text in ('{"logical":520,"logical":512}', '{"jobs":[{"error":1,"error":0}]}',
                     '{"outer":{"a":1,"a":1}}'):
            with self.subTest(text=text), self.assertRaises(runtime_errors.CheckError):
                self.parse(text)

    def test_nonfinite_constants_and_overflowed_floats_rejected(self):
        for text in ('{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}',
                     '{"nested":[1e9999]}', '{"x":-1e9999}'):
            with self.subTest(text=text), self.assertRaises(runtime_errors.CheckError):
                self.parse(text)
        self.assertEqual(self.parse('{"x":9007199254740993}')['x'], 9007199254740993)

    def test_excessive_nesting_has_structured_failure(self):
        with self.assertRaises(runtime_errors.CheckError):
            self.parse('{"nested":' + '[' * 10000 + '0' + ']' * 10000 + '}')

    def test_explicit_nesting_boundary_is_independent_of_python_parser(self):
        for depth in (1, 127, 128, 129):
            with self.subTest(depth=depth):
                text = '{"nested":' + '[' * (depth - 1) + '0' + ']' * (depth - 1) + '}'
                if depth > 128:
                    with self.assertRaises(runtime_errors.CheckError):
                        self.parse(text)
                else:
                    value = self.parse(text)['nested']
                    for _ in range(depth - 1):
                        value = value[0]
                    self.assertEqual(value, 0)

    def test_string_delimiters_and_escaped_quotes_do_not_count_as_nesting(self):
        value = ('[{]}\\\"' * 256) + '\\'
        self.assertEqual(self.parse(json.dumps({'text': value})), {'text': value})
        text = '{"text":' + json.dumps(value) + ',"nested":' + '[' * 128 + '0' + ']' * 128 + '}'
        with self.assertRaises(runtime_errors.CheckError):
            self.parse(text)

    def test_nesting_guard_preserves_supported_json_byte_encodings(self):
        good = '{"text":"Ω","nested":' + '[' * 127 + '0' + ']' * 127 + '}'
        deep = '{"nested":' + '[' * 128 + '0' + ']' * 128 + '}'
        for encoding in ('utf-8', 'utf-8-sig', 'utf-16', 'utf-16-le', 'utf-16-be',
                         'utf-32', 'utf-32-le', 'utf-32-be'):
            for byte_type in (bytes, bytearray):
                with self.subTest(encoding=encoding, byte_type=byte_type):
                    self.assertEqual(self.parse(byte_type(good.encode(encoding)))['text'], 'Ω')
                    with self.assertRaises(runtime_errors.CheckError):
                        self.parse(byte_type(deep.encode(encoding)))

    def test_deep_partial_or_final_fio_frame_cannot_reuse_valid_progress(self):
        good = '{"jobs":[{"error":0}]}'
        for complete in (False, True):
            with self.subTest(complete=complete):
                parser = command_output.FioJSONStream()
                parser.feed(good)
                self.assertEqual(parser.frames, 1)
                deep = '{"jobs":' + '[' * 128
                if complete:
                    deep += '0' + ']' * 128 + '}'
                parser.feed(deep)
                self.assertIn('maximum nesting depth', parser.error)
                parser.feed(good)
                with self.assertRaises(runtime_errors.CheckError):
                    parser.finish()
                capture = command_output.CommandOutputCapture(128, fio_json=True)
                capture.feed('stdout', (good + deep).encode('utf-8'))
                stdout, stderr, truncated, frames = capture.materialize()
                self.assertTrue(truncated)
                self.assertEqual(frames, 0)
                with self.assertRaises(runtime_errors.CheckError):
                    command_output.parse_fio_result(models.CommandResult(['fio'], 0, stdout, stderr, truncated=truncated))

    def test_cumulative_counter_decreases_preserve_uncertainty(self):
        for key in ('media_errors', 'scsi_uncorrected_read', 'scsi_uncorrected_write',
                    'num_err_log_entries', 'scsi_grown_defect_list'):
            with self.subTest(key=key):
                failures, warnings = disk_health.compare_health({'passed': True, key: 10}, {'passed': True, key: 0})
                self.assertFalse(failures)
                self.assertTrue(any(key in warning and 'decreased/reset' in warning for warning in warnings))

    def test_pending_reassessment_differs_from_cumulative_reset(self):
        for key in ('197', '198'):
            with self.subTest(key=key):
                self.assertEqual(disk_health.compare_health({'passed': True, 'attributes': {key: 10}},
                                                  {'passed': True, 'attributes': {key: 0}}), ([], []))
        for key in ('5', '187', '199'):
            with self.subTest(key=key):
                failures, warnings = disk_health.compare_health({'passed': True, 'attributes': {key: 10}},
                                                       {'passed': True, 'attributes': {key: 0}})
                self.assertFalse(failures)
                self.assertTrue(any(key in warning and 'decreased/reset' in warning for warning in warnings))

    def execution(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner('sata-hdd', ui)
        ex = execution_flow.Execution(runner.device, models.Config(platform="generic-linux", profile='metadata', job_check='yes'), runner, simulation.SimProbe(runner, ui), ui)
        ex.gate = lambda: runner.device
        return ex

    def test_fio_invalid_structures_never_count_compared_bytes(self):
        samples = (None, [], 'job', 0, {'error': 0, 'read': [], 'write': {'io_bytes': 0}},
                   {'error': 0, 'read': {'io_bytes': constants.MIB}, 'write': None},
                   {'error': 0, 'read': {'io_bytes': constants.MIB}},
                   {'error': 0, 'read': {'io_bytes': constants.MIB}, 'write': {'io_bytes': False}})
        for sample in samples:
            with self.subTest(sample=sample):
                ex, runner = comparison_execution(constants.MIB)
                finish = runner.command_finished
                issued = []

                def inject(result, *args, **kwargs):
                    if result.argv[0] == 'fio':
                        issued.append(result.argv)
                        result.stdout = json.dumps({'jobs': [sample]})
                    return finish(result, *args, **kwargs)

                with mock.patch.object(runner, "command_finished", side_effect=inject), \
                        self.assertRaises(runtime_errors.CheckError):
                    ex.fio(ex.device.path, 0, constants.MIB, 'compare')
                self.assertEqual(len(issued), 1)
                self.assertIn('--readonly', issued[0])
                self.assertEqual(ex.outcome.compared_bytes, 0)
                self.assertEqual(ex.outcome.written_bytes, constants.MIB)
                self.assertFalse(ex.evidence.stage_current_ranges("compare", "write"))

    def cleanup_execution(self, payload):
        ex = self.execution()
        ex.partition = models.Child('/SYNTHETIC-PART', '8:241', constants.MIB, constants.MIB)
        ex.part_target = lambda: '/SYNTHETIC-PART'
        ex.target = lambda: '/SYNTHETIC-PARENT'
        ex.flush = lambda *args: None
        ex.pending_parent_state = lambda: models.Device('/SYNTHETIC-PARENT', children=[])
        t = ex.evidence.target
        view = {"blockdevices": [{"name": t.path, "maj:min": t.major_minor, "type": "disk",
                                 "size": t.size, "log-sec": t.logical, "phy-sec": t.physical}]}
        ex.required = lambda argv, **kwargs: models.CommandResult(argv, 0,
            json.dumps(view if argv[0] == "lsblk" else payload))
        return ex

    def test_cleanup_requires_explicit_empty_signature_list(self):
        for payload in ({}, {'signatures': None}, {'signatures': False}, {'signatures': 0},
                        {'signatures': ''}, {'signatures': {}}, {'signatures': [{'type': 'gpt'}]}):
            with self.subTest(payload=payload):
                ex = self.cleanup_execution(payload)
                with self.assertRaises(runtime_errors.CheckError):
                    ex.teardown()
                self.assertNotIn('no recognized signatures', ex.outcome.final_state)
                self.assertIsNotNone(ex.partition)
        ex = self.cleanup_execution({'signatures': []})
        ex.teardown()
        # The handler proposes proof; only an accepted stage may publish it.
        self.assertEqual(ex._stage_proof["details"]["signatures"], [])
        self.assertTrue(ex._topology_pending)
        self.assertIsNotNone(ex.partition)
        self.assertNotIn('no recognized signatures', ex.outcome.final_state)

    def test_malformed_smartctl_metadata_cannot_crash_or_establish_health(self):
        for metadata in ([], None, {'output': []}, {'output': None}, {'output': {}}, {'output': [None]}):
            if metadata == {'output': []}:
                continue
            with self.subTest(metadata=metadata):
                runner = mock.Mock(spec=['ui', 'available', 'run', 'audit_output'])
                runner.ui = terminal_ui.UI('never', io.StringIO())
                runner.ui.output = 'concise'
                runner.available.return_value = True
                runner.run.return_value = models.CommandResult(['smartctl'], 0, json.dumps(
                    {'smartctl': metadata, 'smart_status': {'passed': True}}))
                obj, issues = linux_discovery.Probe(runner).smart(models.Device('/SYNTHETIC-ONLY'))
                self.assertEqual(obj, {})
                self.assertTrue(issues)


class AuditOutputTests(unittest.TestCase):
    def test_native_output_cannot_inject_escape_or_overwrite_controls(self):
        output = io.StringIO()
        terminal_ui.UI('never', output, output='verbose').raw('Model Ω\n\tSN\x1b[2J\r\x00\u202eEND')
        self.assertEqual(output.getvalue(), 'Model Ω\n\tSN\\x1b[2J\\x0d\\x00\\u202eEND')

    def test_split_utf8_decoded_incrementally(self):
        output = io.StringIO()
        runner = fixture_runner(terminal_ui.UI('never', output, output='verbose'), heartbeat=0)
        runner.ui.output = 'verbose'
        captured = []
        runner.ui.events.add_sink(captured.append)
        code = "import os,time; os.write(1,b'\\xce'); time.sleep(.08); os.write(1,b'\\xa9\\n')"
        result = runner.run([sys.executable, '-c', code], announce=False)
        self.assertEqual(result.stdout, 'Ω\n')
        self.assertEqual(output.getvalue().count('Ω\n'), 1)
        self.assertNotIn('command.output', output.getvalue())
        import base64
        rows = [event.as_dict() for event in captured]
        self.assertEqual(b''.join(base64.b64decode(row['payload']['data']) for row in rows
                                  if row['kind'] == 'command.output' and row['payload']['stream'] == 'stdout'), 'Ω\n'.encode('utf-8'))

    def test_invalid_utf8_is_visible_and_invalid_as_json(self):
        output = io.StringIO()
        runner = fixture_runner(terminal_ui.UI('never', output, output='verbose'), heartbeat=0)
        runner.ui.output = 'verbose'
        result = runner.run([sys.executable, '-c', "import os; os.write(1,b'{\"serial\":\"\\xff\"}')"], announce=False)
        self.assertIn('\\xff', output.getvalue())
        with self.assertRaises(runtime_errors.CheckError):
            command_output.parse_json(result)

    def test_failed_stream_latches_and_uses_best_effort_stderr(self):
        class ClosedStream(io.StringIO):
            def write(self, text):
                raise BrokenPipeError('synthetic terminal closed')
        ui = terminal_ui.UI('never', ClosedStream(), output='verbose')
        fallback = io.StringIO()
        with mock.patch('sys.stderr', fallback):
            with self.assertRaises(runtime_errors.CheckError):
                ui.raw('evidence')
            self.assertTrue(ui.output_failed)
            ui.say('FINAL CONCLUSION — INCOMPLETE', 'WARN')
        self.assertIn('AUDIT OUTPUT FAILED', fallback.getvalue())
        self.assertIn('INCOMPLETE', fallback.getvalue())
        with mock.patch.object(subprocess, 'Popen') as launch:
            with self.assertRaises(runtime_errors.CheckError):
                fixture_runner(ui).run([sys.executable, '-c', 'pass'])
            launch.assert_not_called()


class ChildSupervisionTests(unittest.TestCase):
    def record_children(self):
        original = subprocess.Popen
        children = []
        def record(*args, **kwargs):
            child = original(*args, **kwargs)
            children.append(child)
            return child
        return children, record

    def cleanup(self, children):
        for child in children:
            if child.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGTERM)
            child.wait(timeout=5)
            for pipe in (child.stdout, child.stderr):
                if pipe and not pipe.closed:
                    pipe.close()

    def test_output_exception_reaps_child_and_blocks_future_commands(self):
        class BrokenStream(io.StringIO):
            def write(self, text):
                if 'command.output' in text:
                    raise BrokenPipeError('synthetic closed terminal')
                return super().write(text)
        runner = fixture_runner(terminal_ui.UI('never', BrokenStream(), output='debug'), heartbeat=0)
        children, record = self.record_children()
        old_int, old_term = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)
        try:
            with mock.patch.object(subprocess, 'Popen', side_effect=record), mock.patch('sys.stderr', io.StringIO()):
                with self.assertRaises(runtime_errors.CheckError):
                    runner.run([sys.executable, '-c', "import time; print('fixture',flush=True); time.sleep(30)"])
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].poll(), 'Runner abandoned a live child')
                self.assertIsNone(runner.active)
                with self.assertRaises(runtime_errors.CheckError):
                    runner.run([sys.executable, '-c', 'pass'])
                self.assertEqual(len(children), 1, 'Command launched after audit failure')
            self.assertIs(signal.getsignal(signal.SIGINT), old_int)
            self.assertIs(signal.getsignal(signal.SIGTERM), old_term)
        finally:
            self.cleanup(children)

    def test_selector_resource_failure_reaps_without_new_selector(self):
        runner = fixture_runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
        children, record = self.record_children()
        try:
            with mock.patch.object(subprocess, 'Popen', side_effect=record), \
                 mock.patch.object(selectors, 'DefaultSelector', side_effect=OSError(errno.EMFILE, 'synthetic FD exhaustion')) as selector, \
                 mock.patch('sys.stderr', io.StringIO()):
                with self.assertRaises(runtime_errors.CheckError):
                    runner.run([sys.executable, '-c', 'import time; time.sleep(30)'])
                self.assertEqual(selector.call_count, 1)
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].poll())
                self.assertIsNone(runner.active)
        finally:
            self.cleanup(children)

    def test_threaded_caller_cannot_spawn_before_signal_setup_fails(self):
        runner = fixture_runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
        with mock.patch.object(subprocess, 'Popen') as launch:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(runner.run, [sys.executable, '-c', 'pass'])
                with self.assertRaises(ValueError):
                    result.result(timeout=5)
            launch.assert_not_called()

    def test_legacy_lock_namespace_and_keys_unchanged(self):
        self.assertEqual(ownership_locks.Ownership('physical:fixture').directory, '/run/drivecheck')
        self.assertEqual(models.Device('/SYNTHETIC-A', wwn='wwn-fixture').lock_key(), 'physical:wwn-fixture')
        self.assertEqual(models.Device('/SYNTHETIC-NVME', protocol='nvme', serial='S', model='M').lock_key(), 'nvme-physical:S|M')


if __name__ == '__main__':
    unittest.main()
