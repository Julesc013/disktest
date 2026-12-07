"""Event/attempt finalization regressions; no target commands are issued."""
import io
import unittest
from unittest import mock

from disktest_core import command_runner, events, models, runtime_errors, terminal_ui


class CommandLifecycle(unittest.TestCase):
    def test_publication_sequence_is_not_consumed_by_rejected_serialization(self):
        recorded = []
        stream = events.EventStream(recorded.append)
        first = stream.emit('fixture', {'valid': True})
        with self.assertRaises(ValueError):
            stream.emit('fixture', {'invalid': float('nan')})
        with self.assertRaises(ValueError):
            stream.emit('fixture', {'invalid': True}, 'not-a-category')
        last = stream.emit('fixture', {'valid': True})
        self.assertEqual((first.as_dict()['sequence'], last.as_dict()['sequence']), (1, 2))
        self.assertEqual(stream.sequence, 2)

    def test_stream_closure_is_not_a_terminal_and_runner_identity_cannot_be_reused(self):
        recorded = []
        stream = events.EventStream(recorded.append)
        identity = 'C0123456789abcdef-000001'
        stream.start_command(identity, ['fixture'])
        stream.close_stream(identity, 'stdout')
        stream.close_stream(identity, 'stderr')
        with self.assertRaises(ValueError):
            stream.start_command(identity, ['fixture'])
        self.assertTrue(stream.has_open_command(identity))
        stream.finish_command(identity, {'status': 0})
        with self.assertRaises(ValueError):
            stream.finish_command(identity, {'status': 0})
        with self.assertRaises(ValueError):
            stream.start_command(identity, ['fixture'])
        self.assertFalse(stream.has_open_command(identity))
        self.assertEqual([event.as_dict()['kind'] for event in recorded],
            ['command.start', 'command.stream_close', 'command.stream_close', 'command.terminal'])

    def test_failed_stream_close_does_not_hide_other_close_or_terminal(self):
        recorded = []
        stream = events.EventStream(recorded.append)
        def fail_one(event):
            row = event.as_dict()
            if row['kind'] == 'command.stream_close' and row['payload']['stream'] == 'stdout':
                raise OSError('fixture sink refused stdout close')
        stream.add_sink(fail_one)
        stream.start_command('owned-fixture', ['fixture'])
        stream.native_bytes('owned-fixture', 'stdout', b'abc')
        stream.native_bytes('owned-fixture', 'stderr', b'def')
        with self.assertRaisesRegex(OSError, 'fixture sink refused'):
            stream.finish_command('owned-fixture', {'status': 7})
        records = [event.as_dict() for event in recorded]
        self.assertEqual([r['payload']['stream'] for r in records if r['kind'] == 'command.stream_close'], ['stdout', 'stderr'])
        self.assertEqual([r['payload']['status'] for r in records if r['kind'] == 'command.terminal'], [7])
        self.assertFalse(stream.has_open_command('owned-fixture'))

    def test_failed_start_has_no_worker_and_surviving_sink_observes_terminal(self):
        recorded = []
        stream = events.EventStream(recorded.append)
        def fail_start(event):
            if event.as_dict()['kind'] == 'command.start':
                raise OSError('fixture start sink unavailable')
        stream.add_sink(fail_start)
        with self.assertRaisesRegex(OSError, 'start sink unavailable'):
            stream.start_command('owned-fixture', ['fixture'])
        terminal = [r.as_dict()['payload'] for r in recorded if r.as_dict()['kind'] == 'command.terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['actor_state'], 'not-launched')
        self.assertTrue(terminal[0]['skipped'])
        self.assertFalse(stream.has_open_command('owned-fixture'))

    def test_prelaunch_validation_refusal_has_one_terminal_no_process(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = command_runner.Runner(ui)
        records = []
        ui.events.add_sink(lambda event: records.append(event.as_dict()))
        with mock.patch.object(runner, 'validate_tool_binding', side_effect=runtime_errors.CheckError('fixture capability changed')), \
                mock.patch.object(command_runner.subprocess, 'Popen') as launch, \
                self.assertRaisesRegex(runtime_errors.CheckError, 'fixture capability changed'):
            runner.run(['dd', '--version'], timeout=2, announce=False)
        launch.assert_not_called()
        starts = [r for r in records if r['kind'] == 'command.start']
        terminals = [r for r in records if r['kind'] == 'command.terminal']
        self.assertEqual(len(starts), 1)
        self.assertEqual(len(terminals), 1)
        self.assertEqual(starts[0]['command_id'], terminals[0]['command_id'])
        self.assertEqual(terminals[0]['payload']['actor_state'], 'not-launched')
        self.assertFalse(terminals[0]['payload']['stop_details']['launch_attempted'])
        self.assertTrue(terminals[0]['payload']['skipped'])
        self.assertFalse(ui.events.has_open_command(starts[0]['command_id']))

    def test_spawn_failure_is_not_reported_as_a_native_exit_or_coverage(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = command_runner.Runner(ui)
        records = []
        ui.events.add_sink(lambda event: records.append(event.as_dict()))
        with mock.patch.object(command_runner.subprocess, 'Popen', side_effect=OSError('fixture launch unavailable')), \
                self.assertRaises((runtime_errors.CheckError, OSError)):
            runner.run(['dd', '--version'], timeout=2, announce=False)
        terminal = [r['payload'] for r in records if r['kind'] == 'command.terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['actor_state'], 'unobserved')
        self.assertTrue(terminal[0]['stop_details']['launch_attempted'])
        self.assertTrue(terminal[0]['skipped'])

    def test_observation_failure_cannot_suppress_terminal_record(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = command_runner.Runner(ui)
        runner.simulated = True
        records = []
        ui.events.add_sink(lambda event: records.append(event.as_dict()))
        provenance = runner.command_started(['fixture'])
        with mock.patch.object(runner, 'record_observation', side_effect=OSError('fixture observation error')), \
                self.assertRaisesRegex(OSError, 'fixture observation error'):
            runner.command_finished(models.CommandResult(['fixture'], 7, stdout='synthetic body'), provenance)
        terminal = [r['payload'] for r in records if r['kind'] == 'command.terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['status'], 7)
        self.assertEqual(terminal[0]['evidence_finalization_error'], 'OSError')
        self.assertFalse(ui.events.has_open_command(provenance.command_id))


if __name__ == '__main__':
    unittest.main()
