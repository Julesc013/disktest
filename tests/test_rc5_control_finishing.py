"""Final RC5 control/JSONL routes: actual PTYs, synthetic devices and owned files.

The CLI cases run the authored entry directly. The native-worker case uses a
closed test-only execution adapter and a private file; no block device is opened.
"""
import base64
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest import mock

from disktest import runtime_errors, terminal_ui

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import verify_control_rc5 as verifier

from support.control_pty import BASE, strip_ansi, ControlPTY, worker_source


class PromptSupervisionTests(unittest.TestCase):
    def controlled(self, ready):
        clock = [0.0]
        session = ControlPTY.__new__(ControlPTY)
        session.eof = False
        session.buffer = b""
        def drain(interval):
            clock[0] += 1.0
            session.buffer += b"waiting\n"
            if clock[0] == ready:
                session.buffer += b"Next action [Continue]:"
        session.drain = drain
        return session, clock

    def test_slow_answerable_stage_warns_once_and_remains_observable(self):
        session, clock = self.controlled(19)
        with mock.patch.object(time, "monotonic", side_effect=lambda: clock[0]), \
                mock.patch.object(sys, "stderr", io.StringIO()) as messages:
            self.assertEqual(session.wait("Next action [Continue]:"), len(session.buffer))
            self.assertEqual(messages.getvalue().count("Slow PTY prompt"), 1)
        self.assertEqual(clock[0], 19)

    def test_background_output_never_renews_an_explicit_hard_deadline(self):
        session, clock = self.controlled(30)
        with mock.patch.object(time, "monotonic", side_effect=lambda: clock[0]):
            with self.assertRaises(AssertionError):
                session.wait("Next action [Continue]:", timeout=7)
        self.assertEqual(clock[0], 7)


class DebugControlFinishing(unittest.TestCase):
    def session(self, args, **options):
        result = ControlPTY(args, **options)
        self.addCleanup(result.close)
        return result

    def test_unbound_debug_step_is_refused_before_any_command(self):
        session = self.session(BASE + ('--step',))
        self.assertEqual(session.finish(timeout=3), 2)
        records = session.events()
        self.assertIn('requires --control-terminal', json.dumps(records))
        self.assertFalse(any(r['kind'] in ('command.start', 'dialogue.presented') for r in records))

    def test_debug_yes_explicit_control_requires_redirect_even_without_wizard(self):
        session = self.session(BASE + ('--control-terminal',), redirected=False)
        self.assertEqual(session.finish(), 2)
        records = session.events(redirected=False)
        self.assertIn('Redirect debug stdout', json.dumps(records))
        self.assertFalse(any(r['kind'] == 'command.start' for r in records))
        verifier.verify_extra_events(session.buffer.replace(b'\r\n', b'\n'), 'cli-reject')

    def test_failed_human_control_cleanup_still_closes_owned_generation_in_surviving_sink(self):
        ui = terminal_ui.UI('never', stream=io.StringIO())
        observed = []
        ui.events.add_sink(lambda event: observed.append(event.as_dict()))
        rd, wr = os.pipe()
        try:
            control = terminal_ui.ControlInput(ui, ui.panel('Resume this run', ('yes','no','skip'), 'no', 'no'),
                                               rd, False, trace_owner='runner-control')
            with mock.patch.object(ui,'_emit',side_effect=OSError('fixture display closed')):
                with self.assertRaisesRegex(OSError,'fixture display closed'):
                    control.close()
            self.assertIsNone(ui._control)
            self.assertTrue(control.closed)
            presented = [r['payload'] for r in observed if r['kind']=='dialogue.presented']
            resolved = [r['payload'] for r in observed if r['kind']=='dialogue.resolved']
            self.assertEqual(len(presented),1)
            self.assertEqual(len(resolved),1)
            self.assertEqual(resolved[0]['input_generation'],presented[0]['input_generation'])
            self.assertEqual(resolved[0]['disposition'],'control-closed')
            self.assertIsNone(resolved[0]['canonical'])
        finally:
            os.close(rd)
            os.close(wr)

    def test_machine_question_without_control_cannot_open_prompt_or_write_prose(self):
        channel = io.StringIO()
        ui = terminal_ui.UI('never', stream=channel, output='debug')
        with mock.patch('builtins.input') as entered, self.assertRaisesRegex(runtime_errors.CheckError, 'cannot prompt'):
            ui.question('Synthetic decision', 'no', ('yes', 'no'))
        entered.assert_not_called()
        self.assertEqual(channel.getvalue(), '')

    def test_actual_step_back_quit_default_no_and_resume_without_fresh_approval(self):
        session = self.session(BASE + ('--control-terminal', '--step'))
        at = session.wait('Next action [Continue]:')
        session.answer('b')
        at = session.wait('existing plan only.', after=at)
        at = session.wait('Next action [Continue]:', after=at)
        session.answer('q')
        at = session.wait('Quit this run? [No]:', after=at)
        session.answer('')
        at = session.wait('Next action [Continue]:', after=at)
        session.answer('')
        at = session.wait('Next action [Continue]:', after=at)
        session.answer('q')
        at = session.wait('Quit this run? [No]:', after=at)
        session.answer('yes')
        self.assertEqual(session.finish(), 130)
        records = session.events()
        labels = [r['payload']['label'] for r in records if r['kind'] == 'dialogue.presented']
        self.assertNotIn('Start this procedure', labels)
        self.assertGreaterEqual(labels.count('Next action'), 4)
        self.assertEqual(labels.count('Quit this run?'), 2)
        self.assertEqual(sum('Approved plan SHA256:' in r['payload'].get('text', '') for r in records), 1)
        self.assertIn('Completed evidence is retained', json.dumps(records))
        self.assertNotIn('"schema":1', strip_ansi(session.buffer))
        verifier.verify_extra_events(session.machine.read_bytes(), 'cli-step')

    def wait_worker_bytes(self, session):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            raw = session.machine.read_bytes()
            if b'fixture.control-bound' in raw and b'T1VUAP8K' in raw and b'RVJSAf4K' in raw:
                return
            if session.eof:
                break
            session.drain(.04)
        self.fail(session.machine.read_text()[-3000:])

    def assert_cancelled_worker(self, records, binding):
        self.assertEqual(next(r['payload'] for r in records if r['kind'] == 'fixture.control-bound'), binding)
        result = next(r['payload'] for r in records if r['kind'] == 'fixture.result')
        self.assertTrue(result['interrupted'])
        self.assertEqual(result['actor_state'], 'terminated')
        self.assertTrue(any(r['kind'] == 'fixture.later-held' for r in records))
        self.assertNotIn('FORBIDDEN LATER COMMAND', json.dumps(records))
        command_id = result['provenance']['command_id']
        command = [r for r in records if r['command_id'] == command_id]
        self.assertEqual(sum(r['kind'] == 'command.start' for r in command), 1)
        self.assertEqual(sum(r['kind'] == 'command.terminal' for r in command), 1)
        for name, expected in (('stdout', b'OUT\x00\xff\n'), ('stderr', b'ERR\x01\xfe\n')):
            actual = bytearray()
            for row in command:
                payload = row['payload']
                if payload.get('stream') == name and row['kind'] == 'command.output':
                    chunk = base64.b64decode(payload['data'], validate=True)
                    self.assertEqual(payload['offset'], len(actual))
                    self.assertEqual(payload['bytes'], len(chunk))
                    actual.extend(chunk)
            self.assertTrue(actual.startswith(expected), actual)
            closed = [r['payload'] for r in command if r['kind'] == 'command.stream_close' and r['payload']['stream'] == name]
            self.assertEqual(len(closed), 1)
            self.assertTrue(closed[0]['observed_eof'])
            self.assertEqual(closed[0]['bytes'], len(actual))
            self.assertEqual(closed[0]['sha256'], hashlib.sha256(actual).hexdigest())
        self.assertEqual(command[-1]['kind'], 'command.terminal')
        self.assertTrue(command[-1]['payload']['interrupted'])
        self.assertEqual(command[-1]['payload']['actor_state'], 'terminated')
        return command

    def test_explicit_control_active_pause_quit_default_no_and_terminate_retains_streams(self):
        session = self.session(BASE + ('--control-terminal',), fixture_source=worker_source())
        self.wait_worker_bytes(session)
        session.interrupt()
        at = session.wait('Worker state: paused.')
        at = session.wait('Resume this run [Yes]:', after=at)
        session.answer('no')
        at = session.wait('Quit this run? [No]:', after=at)
        session.answer('')
        at = session.wait('Resume this run [Yes]:', after=at)
        session.answer('no')
        at = session.wait('Quit this run? [No]:', after=at)
        session.answer('yes')
        self.assertEqual(session.finish(), 130)
        records = session.events()
        command = self.assert_cancelled_worker(records, {'interactive': True, 'separate_control': True})
        states = [r['payload'] for r in command if r['kind'] == 'command.status' and r['payload']['state'] == 'paused']
        self.assertTrue(states)
        self.assertTrue(all(s['observed_task_states'] and set(s['observed_task_states']) <= {'T', 't'} and
                            not s['coverage_validated'] and not s['hardware_quiescence_established'] for s in states))
        self.assertNotIn('"schema":1', strip_ansi(session.buffer))
        verifier.verify_extra_events(session.machine.read_bytes(), 'worker-quit')
        # Retained evidence must independently reject plausible, reserialized
        # counterexamples, not rely solely on a file digest.
        for defect in ('false-progress', 'false-paused', 'wrong-hash', 'wrong-cause', 'lost-terminal', 'unsafe-default', 'stale-generation'):
            with self.subTest(defect=defect):
                changed = copy.deepcopy(records)
                if defect in ('false-progress','false-paused'):
                    row = next(r for r in changed if r['kind']=='command.status' and r['payload']['state']=='paused')
                    row['payload'].update(coverage_validated=True) if defect=='false-progress' else row['payload'].update(observed_task_states={'D':1})
                elif defect == 'wrong-hash':
                    row = next(r for r in changed if r['kind']=='command.stream_close' and r['command_id']==command[0]['command_id'])
                    row['payload']['sha256'] = '0'*64
                elif defect == 'wrong-cause':
                    next(r['payload'] for r in changed if r['kind']=='fixture.later-held')['reason'] = 'unknown'
                elif defect == 'unsafe-default':
                    next(r['payload'] for r in changed if r['kind']=='dialogue.presented' and r['payload'].get('owner')=='runner-control')['default']='no'
                elif defect == 'stale-generation':
                    next(r['payload'] for r in changed if r['kind']=='dialogue.resolved' and r['payload'].get('owner')=='runner-control')['input_generation']=0
                else:
                    row = next(r for r in changed if r['kind']=='command.terminal' and r['command_id']==command[0]['command_id'])
                    row['kind'] = 'fixture.invalid-terminal'
                invalid = b''.join((json.dumps(row)+'\n').encode() for row in changed)
                with self.assertRaises(verifier.ControlCaptureError):
                    verifier.verify_extra_events(invalid, 'worker-quit')

    def test_actual_firmware_model_is_visible_on_separate_human_control(self):
        session = self.session(BASE + ('--control-terminal',), fixture_source=worker_source('firmware'))
        at = session.wait('Resume this run [Yes]:')
        self.assertIn('Modelled autonomous self-test', strip_ansi(session.buffer))
        self.assertIn('Firmware activity continues.', strip_ansi(session.buffer))
        session.answer('no')
        session.wait('Quit this run? [No]:', after=at)
        session.answer('yes')
        self.assertEqual(session.finish(), 130)
        verifier.verify_extra_events(session.machine.read_bytes(), 'worker-firmware')

    def test_actual_active_output_pipe_failure_preserves_surviving_journal_and_blocks_later_work(self):
        args = tuple(item for item in BASE if item != '--no-log') + ('--control-terminal', '--log', '__FIXTURE_JOURNAL__', '--log-level', 'debug')
        session = self.session(args, fixture_source=worker_source('sink'))
        self.assertEqual(session.finish(), 2)
        self.assertIn('AUDIT OUTPUT FAILED', strip_ansi(session.buffer))
        self.assertIn('Evidence incomplete', strip_ansi(session.buffer))
        raw = session.journal.read_bytes()
        records = [json.loads(line) for line in raw.splitlines()]
        result = next(r['payload'] for r in records if r['kind']=='fixture.result')
        self.assertEqual(result['actor_state'],'terminated')
        self.assertEqual(result['stop_kind'],'output-failure')
        self.assertTrue(result['interrupted'])
        self.assertTrue(any(r['kind']=='fixture.later-held' for r in records))
        self.assertNotIn('FORBIDDEN LATER COMMAND',json.dumps(records))
        self.assertTrue(raw.startswith(session.machine.read_bytes()))
        self.assertEqual(records[-1]['kind'],'journal.close')
        verifier.verify_extra_events(raw,'worker-sink')

    def test_native_fixture_machine_only_interrupt_settles_and_never_opens_hidden_menu(self):
        session = self.session(BASE, fixture_source=worker_source())
        self.wait_worker_bytes(session)
        session.interrupt()
        self.assertEqual(session.finish(), 130)
        records = session.events()
        self.assertNotIn('Resume this run', strip_ansi(session.buffer))
        self.assert_cancelled_worker(records, {'interactive': False, 'separate_control': False})


if __name__ == '__main__':
    unittest.main()
