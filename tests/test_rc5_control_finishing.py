"""Final RC5 control/JSONL routes: actual PTYs, synthetic devices and owned files.

The CLI cases run the authored entry directly. The native-worker case uses a
closed test-only execution adapter and a private file; no block device is opened.
"""
import base64
import contextlib
import copy
import hashlib
import fcntl
import io
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import sys
import tempfile
import termios
import time
import unittest
from unittest import mock

from disktest import runtime_errors, terminal_ui

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import verify_control_rc5 as verifier

BASE = ('--simulate', 'sata-ssd', '--yes', '--allow-destructive', '--job-checked',
        '--no-log', '--inventory', 'none', '--output', 'debug', '--input-mode', 'line', '--color', 'never')


def strip_ansi(raw):
    return re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', raw.decode('utf-8', 'replace'))


class ControlPTY:
    # Full CLI startup includes isolated evidence writers and identity checks.
    # Short-lived worker fixtures have a separate, more restrictive contract.
    prompt_timeout = 120

    def __init__(self, args, redirected=True, fixture_source=None, columns=80, rows=40):
        self.temporary = tempfile.TemporaryDirectory(prefix='disktest-rc5-control-')
        self.base = Path(self.temporary.name)
        self.machine = self.base / 'machine.jsonl'
        self.journal = self.base / 'surviving.jsonl'
        args = tuple(str(self.journal) if item == '__FIXTURE_JOURNAL__' else item for item in args)
        self.buffer = b''
        self.status = None
        self.eof = False
        entry = [sys.executable, '-I', '-S', '-B', str(ROOT / 'run.py')]
        if fixture_source is not None:
            self.prompt_timeout = 12
            entry = [sys.executable, '-I', '-S', '-B', '-c', fixture_source]
        with self.machine.open('wb') as output:
            pid, fd = pty.fork()
            if pid == 0:
                if redirected:
                    os.dup2(output.fileno(), 1)
                fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', rows, columns, 0, 0))
                env = dict(os.environ, HOME=str(self.base), XDG_STATE_HOME=str(self.base / 'state'),
                           XDG_CONFIG_HOME=str(self.base / 'config'), TERM='xterm-256color')
                os.chdir(self.base)
                os.execve(sys.executable, entry + list(args), env)
        self.pid, self.fd = pid, fd

    def drain(self, seconds=.05):
        deadline = time.monotonic() + seconds
        while not self.eof and time.monotonic() < deadline:
            if select.select([self.fd], [], [], min(.02, max(0, deadline - time.monotonic())))[0]:
                try:
                    chunk = os.read(self.fd, 65536)
                except OSError:
                    chunk = b''
                if not chunk:
                    self.eof = True
                self.buffer += chunk
        if self.status is None:
            child, status = os.waitpid(self.pid, os.WNOHANG)
            if child:
                self.status = status

    def wait(self, token, after=0, timeout=None):
        start = time.monotonic()
        deadline = start + (self.prompt_timeout if timeout is None else timeout)
        warned = False
        while True:
            now = time.monotonic()
            if now - start >= 12 and not warned and now < deadline:
                print("Slow PTY prompt after %.1f s, awaiting %r" % (now - start, token), file=sys.stderr)
                warned = True
            index = self.buffer.find(token.encode(), after)
            if index >= 0:
                return index + len(token.encode())
            if self.eof or now >= deadline:
                break
            self.drain(min(.04, deadline - now))
        raise AssertionError('Missing %r after byte %s: %s' % (token, after, strip_ansi(self.buffer[-7000:])))

    def answer(self, text):
        os.write(self.fd, text.encode() + b'\n')

    def interrupt(self):
        os.write(self.fd, b'\x03')

    def finish(self, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and (not self.eof or self.status is None):
            self.drain(.05)
        if self.status is None or not os.WIFEXITED(self.status):
            raise AssertionError('No orderly CLI exit: ' + strip_ansi(self.buffer[-7000:]))
        return os.WEXITSTATUS(self.status)

    def events(self, redirected=True):
        raw = self.machine.read_bytes() if redirected else self.buffer.replace(b'\r\n', b'\n')
        records = [json.loads(line) for line in raw.splitlines()]
        if not records or not raw.endswith(b'\n') or [r['sequence'] for r in records] != list(range(1, len(records) + 1)):
            raise AssertionError('Expected complete contiguous strict JSONL')
        return records

    def close(self):
        try:
            if self.status is None:
                child, status = os.waitpid(self.pid, os.WNOHANG)
                if child:
                    self.status = status
                else:
                    os.kill(self.pid, signal.SIGTERM)
                    deadline = time.monotonic() + 2
                    while self.status is None and time.monotonic() < deadline:
                        self.drain(.05)
                    if self.status is None:
                        with contextlib.suppress(ProcessLookupError):
                            os.kill(self.pid, signal.SIGKILL)
                        _, self.status = os.waitpid(self.pid, 0)
        finally:
            os.close(self.fd)
            self.temporary.cleanup()


def worker_source(variant="quit"):
    # The actual entry parses and binds its machine/control routes. Only the
    # qualification operation is replaced, using a test-owned same-session
    # subprocess. Its raw stream includes binary and UTF-8 fragments; no target
    # argument is ever opened by this worker or its supervisor.
    return '''import sys, dataclasses, signal, time, os
sys.path.insert(0, %r)
sys.path.insert(0, %r)
from disktest import engine, execution_flow, result_model, process_supervision
from runner_fixtures import fixture_runner
from disktest.runtime_errors import CheckError, Cancelled
variant = %r

def work(device, config, sim, probe, ui):
    runner = fixture_runner(ui, heartbeat=.1)
    runner.interactive = sim.interactive
    runner.pause_mode = "worker"
    runner.cancel_grace = .2
    runner.kill_grace = .5
    runner.operation_label = "Synthetic control fixture process"
    runner.target_label = "NO DEVICE ACCESS"
    ui.event("fixture.control-bound", {"interactive": runner.interactive,
        "separate_control": ui.control_stream is not None}, "debug")
    if variant == "firmware":
        # Only observation is modelled: no firmware command ever runs.
        runner.set_firmware_actor("Modelled autonomous self-test", "observed running (synthetic fixture)",
                                  "Host pause is not firmware suspension")
        try:
            runner.pause_point("Synthetic firmware wait", autonomous=True)
        except Cancelled as exc:
            ui.event("fixture.autonomous-hold", {"reason": str(exc), "modelled_only": True,
                "firmware_still_recorded": runner.firmware_actor is not None, "later_command_count": len(runner.history)}, "debug")
            return result_model.Outcome(verdict="DISKTEST ERROR — INTERRUPTED", disposition="interrupted", session_interrupted=True)
        raise AssertionError("Expected protected quit from firmware hold fixture")
    if variant == "kernel":
        previous = process_supervision.owned_group_states
        def model_blocked(pgid):
            observed = previous(pgid)
            return ["D"] if observed else []
        process_supervision.owned_group_states = model_blocked
        runner.operation_label = "Modelled kernel-blocked observation; actual disposable worker"
    code = "import os,time;os.write(1,bytes([79,85,84,0,255,10]));os.write(2,bytes([69,82,82,1,254,10]));time.sleep(15)"
    if variant == "sink":
        # Exercise the actual OS EPIPE from a disposable pipe with no reader,
        # only on the second observed native output event after real launch.
        assert ui.log is not None and ui.log.active
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        broken = os.fdopen(write_fd,"w",encoding="utf-8")
        original_write = ui._write_stream
        observed_chunks = [0]
        def fail_active_output(stream, text):
            if stream is ui.machine_stream and '"kind":"command.output"' in text:
                observed_chunks[0] += 1
                if observed_chunks[0] == 2:
                    return original_write(broken, text)
            return original_write(stream, text)
        ui._write_stream = fail_active_output
        try:
            runner.run([sys.executable,"-c",code], timeout=20)
        except CheckError as exc:
            result = getattr(exc,"command_result",None)
            assert result is not None and runner.active is None and ui.output_failed
            ui.event("fixture.result",dataclasses.asdict(result),"debug")
            try:
                runner.run([sys.executable,"-c","print('FORBIDDEN LATER COMMAND')"])
            except CheckError as later:
                ui.event("fixture.later-held",{"reason":str(later)},"debug")
            raise
        finally:
            broken.close()
        raise AssertionError("Expected actual EPIPE while the worker was active")
    result = runner.run([sys.executable,"-c",code], timeout=1.2 if variant == "timeout" else 20)
    ui.event("fixture.result", dataclasses.asdict(result), "debug")
    if variant in ("quit", "eof", "kernel"):
        try:
            runner.run([sys.executable,"-c","print('FORBIDDEN LATER COMMAND')"])
        except CheckError as exc:
            ui.event("fixture.later-held", {"reason": str(exc)}, "debug")
    if variant in ("skip", "timeout"):
        return result_model.Outcome(verdict="DISKTEST ERROR — INCOMPLETE", disposition="error-incomplete")
    return result_model.Outcome(verdict="DISKTEST ERROR — INTERRUPTED", disposition="interrupted", session_interrupted=True)
execution_flow.execute = work
raise SystemExit(engine.main(sys.argv[1:]))
''' % (str(ROOT / 'source'), str(ROOT / 'tests'), variant)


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
        at = session.wait('Resume this run [No]:', after=at)
        session.answer('')
        at = session.wait('Quit this run? [No]:', after=at)
        session.answer('')
        at = session.wait('Resume this run [No]:', after=at)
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
                    next(r['payload'] for r in changed if r['kind']=='dialogue.presented' and r['payload'].get('owner')=='runner-control')['default']='yes'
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
        at = session.wait('Resume this run [No]:')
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
