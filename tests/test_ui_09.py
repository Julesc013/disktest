"""Semantic UI and exact-command regressions; synthetic targets only."""
import io
import fcntl
import json
import os
import pty
import re
import select
import shlex
import signal
import struct
import sys
import termios
import time
import tempfile
import contextlib
import copy
import unittest
from unittest import mock

from pathlib import Path
import shutil
import subprocess
from disktest_core import command_output
from disktest_core import control_state
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import journal_setup
from disktest_core import linux_discovery
from disktest_core import log_backing
from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import reporting
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui
from test_foundation import ROOT
from test_runner_07 import PtySession
from runner_fixtures import fixture_runner


class QuestionPTY:
    """Real controlling terminal; only isolated Python UI code is executed."""
    def __init__(self, test, statements, mode='auto', term='xterm-256color', width=60):
        self.test, self.buffer, self.reaped = test, b'', False
        source = '\n'.join([
            'import importlib.util,sys,termios,json,signal',
            'sys.path.insert(0,%r);sys.path.insert(0,%r);import runtime_fixture as d' % (str(ROOT),str(ROOT / 'tests')),
            'before=termios.tcgetattr(0)',
            'ui=d.UI("never",input_mode=%r)' % mode,
            'def stop(sig,frame): raise d.TerminationRequested("SIGTERM requested an orderly stop", sig)',
            'signal.signal(signal.SIGTERM,stop)',
            'try:',
        ] + [' '+line for line in statements.splitlines()] + [
            'except d.SessionStopped as exc: print("STOPPED",str(exc),flush=True)',
            'finally: print("RESTORED",termios.tcgetattr(0)==before,flush=True)',
        ])
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 24, width, 0, 0))
            os.execve(sys.executable, [sys.executable, '-B', '-c', source], dict(os.environ, TERM=term, NO_COLOR='1'))

    @property
    def text(self):
        return self.buffer.decode('utf-8', 'replace')

    def drain(self, seconds=.12):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            ready, _, _ = select.select([self.fd], [], [], min(.03, max(0, deadline-time.monotonic())))
            if ready:
                try:
                    chunk = os.read(self.fd, 65536)
                except OSError:
                    return
                if not chunk:
                    return
                self.buffer += chunk

    def wait(self, token, count=1, seconds=5, after=0):
        deadline = time.monotonic()+seconds
        while time.monotonic() < deadline:
            if self.text[after:].count(token) >= count:
                return
            self.drain(.04)
        self.test.fail('Missing %r (%s) in real PTY:\n%s' % (token, count, self.text))

    def send(self, value):
        os.write(self.fd, value if isinstance(value, bytes) else value.encode('utf-8'))

    def close(self):
        try:
            got, _status = os.waitpid(self.pid, os.WNOHANG)
            if not got:
                os.kill(self.pid, signal.SIGKILL)
                os.waitpid(self.pid, 0)
        except ProcessLookupError:
            pass
        os.close(self.fd)


class TerminalDecoderTests(unittest.TestCase):
    def test_split_escape_sequences_are_one_navigation_event(self):
        for sequence, expected in ((b'\x1b[A', 'previous'), (b'\x1bOB', 'next'), (b'\x1b[Z', 'previous')):
            decoder = terminal_ui.TerminalInputDecoder()
            events = []
            for index, byte in enumerate(sequence):
                events.extend(decoder.feed(bytes([byte]), index * .04))
            self.assertEqual([event.kind for event in events], [expected])

    def test_lone_escape_and_incomplete_csi_expire_boundedly(self):
        for sequence, expected in ((b'\x1b', 'escape'), (b'\x1b[', 'discard')):
            decoder = terminal_ui.TerminalInputDecoder()
            self.assertEqual(decoder.feed(sequence, 0), [])
            self.assertEqual([event.kind for event in decoder.feed(b'', .3)], [expected])

    def test_fragmented_utf8_survives_and_invalid_utf8_is_not_a_choice(self):
        decoder = terminal_ui.TerminalInputDecoder()
        encoded = '界'.encode('utf-8')
        self.assertEqual(decoder.feed(encoded[:1], 0), [])
        self.assertEqual(decoder.feed(encoded[1:2], .1), [])
        self.assertEqual(decoder.feed(encoded[2:], .2), [terminal_ui.InputEvent('text', '界')])
        self.assertEqual(decoder.feed(b'\xe7', 1), [])
        self.assertEqual(decoder.feed(b'', 1.6)[0].kind, 'discard')

    def test_bracketed_paste_is_data_not_enter_events(self):
        decoder = terminal_ui.TerminalInputDecoder()
        self.assertEqual(decoder.feed(b'\x1b[200~yes\nno', 0), [])
        self.assertEqual(decoder.feed(b'\x1b[201~', .1), [terminal_ui.InputEvent('paste', 'yes\nno')])
        self.assertEqual(decoder.feed(b'\t', .2), [terminal_ui.InputEvent('next')])

    def test_unterminated_paste_is_bounded(self):
        decoder = terminal_ui.TerminalInputDecoder()
        decoder.feed(b'\x1b[200~' + b'x'*9000, 0)
        self.assertLessEqual(len(decoder.pending), 8192)
        self.assertEqual(decoder.feed(b'', 4)[0].kind, 'discard')
        self.assertFalse(decoder.pasting)


class KeyboardQuestions(unittest.TestCase):
    def start(self, statements, **kwargs):
        process = QuestionPTY(self, statements, **kwargs)
        self.addCleanup(process.close)
        return process

    def test_mnemonic_only_focuses_enter_commits_and_restores_terminal(self):
        process = self.start('value=ui.question("Start fixture", "no", ("yes","no"), escape_value="stay")\nprint("COMMITTED",value,flush=True)')
        process.wait('Arrows/Tab')
        process.send('y')
        process.wait('> Yes [y] <')
        self.assertNotIn('COMMITTED', process.text)
        process.send('\r')
        process.wait('COMMITTED yes')
        process.wait('RESTORED True')
        self.assertNotIn('\x1b[2J', process.text)
        self.assertNotIn('\x1b[?1049', process.text)

    def test_repeated_enter_and_escape_preserve_protected_review(self):
        process = self.start('value=ui.question("Start fixture", "no", ("yes","no"), quit_on_no=True, escape_value="stay")\nprint("COMMITTED",value,flush=True)')
        process.wait('Start fixture')
        process.send('\r')
        process.wait('Quit this run?')
        process.send('\r')
        process.wait('Start fixture', count=2)
        process.send(b'\x1b')
        process.wait('Review remains open')
        self.assertNotIn('COMMITTED', process.text)
        process.send(b'\x1b[D')
        process.wait('> Yes [y] <')
        process.send('\r')
        process.wait('COMMITTED yes')
        process.wait('RESTORED True')

    def test_tab_moves_focus_without_submitting(self):
        process = self.start('print("COMMITTED",ui.question("Pick fixture", "no", ("yes","no")),flush=True)')
        process.wait('Arrows/Tab')
        process.send('\t')
        process.wait('> Yes [y] <')
        self.assertNotIn('COMMITTED', process.text)
        process.send('\r')
        process.wait('COMMITTED yes')

    def test_bracketed_paste_cannot_approve(self):
        process = self.start('print("COMMITTED",ui.question("Start fixture", "no", ("yes","no")),flush=True)')
        process.wait('Arrows/Tab')
        process.send(b'\x1b[200~yes\r\x1b[201~\r')
        process.wait('Pasted text cannot select an action')
        self.assertNotIn('COMMITTED', process.text)
        process.send('yes\r')
        process.wait('COMMITTED yes')

    def test_multiple_queued_submissions_are_not_approval(self):
        process = self.start('print("COMMITTED",ui.question("Start fixture", "no", ("yes","no")),flush=True)')
        process.wait('Arrows/Tab')
        process.send('yes\ryes\r')
        process.wait('Multiple queued submissions discarded')
        self.assertNotIn('COMMITTED', process.text)
        process.send('no\r')
        process.wait('COMMITTED no')

    def test_paste_into_text_field_is_a_draft_until_a_new_enter(self):
        process = self.start('print("COMMITTED",repr(ui.question("Reference fixture")),flush=True)')
        process.wait('Reference fixture')
        process.send(b'\x1b[200~QO 123\x1b[201~\r')
        process.wait('QO 123')
        self.assertNotIn('COMMITTED', process.text)
        process.send('\r')
        process.wait("COMMITTED 'QO 123'")

    def test_explicit_line_and_unsupported_term_have_no_keyboard_controls(self):
        for mode, term in (('line', 'xterm-256color'), ('auto', 'dumb')):
            with self.subTest(mode=mode, term=term):
                process = self.start('print("COMMITTED",ui.question("Start fixture", "no", ("yes","no")),flush=True)', mode=mode, term=term)
                process.wait('Start fixture')
                self.assertNotIn('Arrows', process.text)
                self.assertNotIn('\x1b', process.text)
                process.send('no\n')
                process.wait('COMMITTED no')
                process.wait('RESTORED True')

    def test_narrow_prompt_renders_one_question_with_its_safe_default(self):
        label = 'Long fixture with required default'
        for mode, ready in (('keyboard', 'Back'), ('line', '[No]:')):
            with self.subTest(mode=mode):
                process = self.start('print("COMMITTED",ui.question(%r,"no",("yes","no")),flush=True)' % label,
                                     mode=mode, width=40)
                process.wait(ready)
                self.assertEqual(process.text.count(label), 1, process.text)
                process.send('\r' if mode == 'keyboard' else '\n')
                process.wait('COMMITTED no')
                process.wait('RESTORED True')

    def test_catchable_termination_restores_terminal_without_another_prompt(self):
        process = self.start('print("COMMITTED",ui.question("Start fixture", "no", ("yes","no")),flush=True)')
        process.wait('Arrows/Tab')
        os.kill(process.pid, signal.SIGTERM)
        process.wait('STOPPED SIGTERM requested an orderly stop')
        process.wait('RESTORED True')
        self.assertNotIn('Quit this run?', process.text)

    def test_escape_cancels_nested_draft_and_declines_quit(self):
        process = self.start('try:\n ui.question("Draft fixture", "kept")\nexcept d.Back:\n print("DRAFT_CANCELLED",flush=True)\nprint("QUIT",ui.question("Quit fixture", "no", ("yes","no"), _quit_confirmation=True),flush=True)')
        process.wait('Draft fixture')
        process.send('uncommitted')
        process.wait('uncommitted')
        process.send(b'\x1b')
        process.wait('DRAFT_CANCELLED')
        process.wait('Quit fixture')
        process.send(b'\x1b')
        process.wait('QUIT no')
        process.wait('RESTORED True')

    def test_resize_retains_history_and_keyboard_mode_without_colour(self):
        process = self.start('ui.text("KEEP_THIS_DECISION_HISTORY")\nprint("COMMITTED",ui.question("Resize fixture", "no", ("yes","no")),flush=True)', width=100)
        process.wait('Arrows/Tab')
        fcntl.ioctl(process.fd, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 60, 0, 0))
        process.wait('Resize fixture', count=2)
        process.send('\r')
        process.wait('COMMITTED no')
        process.wait('RESTORED True')
        self.assertIn('KEEP_THIS_DECISION_HISTORY', process.text)
        self.assertNotIn('\x1b[2J', process.text)
        self.assertNotIn('\x1b[1;3', process.text)

    def test_raw_eof_stops_without_a_confirmation_and_restores(self):
        process = self.start('print("COMMITTED",ui.question("Start fixture", "no", ("yes","no")),flush=True)')
        process.wait('Arrows/Tab')
        process.send(b'\x04')
        process.wait('STOPPED Input ended')
        process.wait('RESTORED True')
        self.assertNotIn('Quit this run?', process.text)

    def test_fragmented_arrow_and_utf8_work_in_a_real_pty(self):
        process = self.start('print("ACTION",ui.question("Arrow fixture", "no", ("yes","no")),flush=True)\nprint("TEXT",ui.question("UTF8 fixture"),flush=True)')
        process.wait('Arrow fixture')
        for fragment in (b'\x1b', b'[', b'D'):
            process.send(fragment)
            process.drain(.03)
        process.wait('> Yes [y] <')
        process.send('\r')
        process.wait('ACTION yes')
        process.wait('UTF8 fixture')
        for fragment in (b'\xe7', b'\x95', b'\x8c'):
            process.send(fragment)
            process.drain(.03)
        process.send('\r')
        process.wait('TEXT 界')
        process.wait('RESTORED True')

    def test_rc8_first_log_choice_escape_has_protected_quit_and_preserves_default(self):
        process = QuestionPTY(self, 'print("EXIT",d.main(["--simulate","sata-hdd","--interactive","--color","never"]),flush=True)', width=100)
        self.addCleanup(process.close)
        process.wait("Log level [Verbose]")
        process.send(b'\x1b')
        process.wait("Quit this run? [No]")
        process.send('\r')
        process.wait("Log level [Verbose]", count=2)
        process.send('none\r')
        process.wait("Device:")
        process.send(b'\x1b')
        process.wait("Log level [None]")
        process.send('\r')
        process.wait("Device:", count=2)
        process.send('q\r')
        process.wait("Quit this run?", count=2)
        process.send('yes\r')
        process.wait("EXIT 130")
        process.wait("RESTORED True")
        self.assertNotIn("Approved:", process.text)

    def test_rc8_back_from_recording_path_revisits_immediately_previous_order(self):
        home = tempfile.TemporaryDirectory(prefix="disktest-home-back-")
        self.addCleanup(home.cleanup)
        statements = ("import os; import disktest_core.journal_setup as js; "
            "js.log_operator_identity=lambda: {'home':%r,'route':'ordinary-user','uid':os.geteuid(),'gid':os.getegid()}; "
            "print('EXIT',d.main(['--simulate','sata-hdd','--interactive','--color','never']),flush=True)" % home.name)
        process = QuestionPTY(self, statements, width=110)
        self.addCleanup(process.close)
        for token, answer in (("Log level [Verbose]", "\r"), ("Device:", "1\r"),
                              ("Does this model and serial", "yes\r"), ("Brand/OEM on the physical label", "\r"),
                              ("Work order reference:", "QO123456\r")):
            process.wait(token)
            process.send(answer)
        process.wait("Log destination")
        offset = len(process.text)
        process.send(b'\x1b')
        process.wait("Work order reference [QO123456]", after=offset)
        process.send('\r')
        process.wait("Log destination", count=2)
        process.send('q\r')
        process.wait("Quit this run?")
        process.send('yes\r')
        process.wait("EXIT 130")
        self.assertEqual(process.text.count("Select the physical drive"), 1)
        self.assertNotIn("Approved:", process.text)
        self.assertEqual(list(Path(home.name).glob("*.log.txt")), [])
        self.assertEqual(list(Path(home.name).glob("*.jsonl")), [])

    def test_actual_main_root_escape_and_nested_options_do_not_start_work(self):
        process = self.start('print("EXIT",d.main(["--simulate","sata-hdd","--interactive","--no-log","--color","never"]),flush=True)')
        for token, answer in (('Device:', '1\r'), ('Does this model and serial', 'yes\r'),
                              ('Brand/OEM on the physical', '\r'), ('Are all these work-order', 'yes\r')):
            process.wait(token)
            process.send(answer)
        process.wait('Start this procedure')
        generation_start = len(process.text)
        process.send(b'\x1b')
        process.wait('Are all these work-order', after=generation_start)
        process.send('yes\r')
        process.wait('Start this procedure', after=generation_start)
        process.send('o\r')
        process.wait('Option group')
        generation_start = len(process.text)
        process.send(b'\x1b')
        process.wait('Plan unchanged')
        process.wait('Start this procedure', after=generation_start)
        process.send('q\r')
        process.wait('Quit this run?')
        process.send('yes\r')
        process.wait('EXIT 130')
        process.wait('RESTORED True')
        # Normal now shows actual read-only discovery. Leaving the review
        # still must never enter an approved stage or start firmware/workload.
        for forbidden in ('  $ parted', '  $ dd ', '  $ fio ',
                          '  $ smartctl -t', '  $ wipefs --all', 'Step 1 of'):
            self.assertNotIn(forbidden, process.text)
        plain = re.sub(r'\x1b\[[?0-9;]*[A-Za-z]', '', process.text)
        visible = ' '.join(plain.split())
        for action in ('Options [o]', 'Details [d]', 'Change drive [c]', 'Help [h]', 'Quit [q]'):
            self.assertIn(action, visible)


class ExactCommands(unittest.TestCase):
    def test_long_quoted_arguments_round_trip_at_narrow_widths(self):
        argv = ['sudo', 'python3', '/a long project/' + 'segment-' * 24 + "/DiskTest's runtime.py",
                '--device', '/dev/disk/by-id/ata-' + 'identifier' * 15, '--order-ref', 'QO 123 Ω']
        for width in (40, 60, 80, 100):
            with self.subTest(width=width):
                out = io.StringIO()
                with mock.patch.object(shutil, 'get_terminal_size', return_value=os.terminal_size((width, 24))):
                    terminal_ui.UI('never', out).command(argv, label='Exact command')
                lines = out.getvalue().splitlines()
                rendered = next(line[2:] for line in lines if line.startswith('$ '))
                self.assertEqual(shlex.split(rendered), argv)
                self.assertEqual(len([line for line in lines if line.startswith('$ ')]), 1)

    def test_command_stream_retains_one_logical_line(self):
        out = io.StringIO()
        argv = ['fio', '--filename=/tmp/' + 'verylong' * 30, '--name=test with spaces']
        ui = terminal_ui.UI('never', out)
        ui.say('$ ' + shlex.join(argv))
        self.assertEqual(shlex.split(out.getvalue().split('$ ', 1)[1]), argv)

    def test_control_bytes_are_not_claimed_to_be_copyable_commands(self):
        out = io.StringIO()
        terminal_ui.UI('never', out).command(['tool', 'unsafe\x1b[31m'])
        self.assertNotIn('\x1b', out.getvalue())
        self.assertNotIn('$ ', out.getvalue())
        self.assertIn('Contains control characters', out.getvalue())

    def test_nonroot_result_round_trips_the_actual_reinvocation(self):
        if os.geteuid() == 0:
            self.skipTest("Requires an actual unprivileged account for protected logging")
        out = io.StringIO()
        args = ["nvme7n1", "--order-ref", "QO 123", "--color", "never", "--yes",
                "--job-checked", "--allow-destructive", "--no-log"]
        # The factory supplies a synthetic runner while leaving config.simulate
        # false, so the actual non-root Start boundary is exercised.
        def fixture_factory(config, ui):
            runner = simulation.SimRunner("nvme-ssd", ui)
            return runner, simulation.SimProbe(runner)
        with contextlib.redirect_stdout(out), \
                mock.patch.object(engine, "new_target_runtime", side_effect=fixture_factory), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("No unprivileged workload")) as execute:
            code = engine.main(args)
        self.assertEqual(code, 2, out.getvalue())
        execute.assert_not_called()
        self.assertNotIn("Selected drive", out.getvalue())
        self.assertIn("Administrator access required to start", out.getvalue())
        command = next(line[2:] for line in out.getvalue().splitlines() if line.startswith("$ sudo "))
        self.assertEqual(shlex.split(command), ["sudo", "/usr/local/bin/disktest"] + args)


class EffectiveSettings(unittest.TestCase):
    def test_hpe_required_read_is_effective_and_cannot_be_disabled_by_ineffective_preference(self):
        config = models.Config(job_check='yes', allow_destructive=True, approved_plan_digest='kept')
        device = simulation.simulated_device('hpe-hdd')
        out = io.StringIO()
        ui = terminal_ui.UI('never', out)
        row = next(row for row in operator_review.settings_rows(config, device, ui)['coverage'] if row.key == 'read')
        self.assertFalse(row.editable)
        self.assertEqual(row.preference, 'additional read off')
        self.assertEqual(row.effective, 'Required by this procedure; dd')
        with mock.patch('builtins.input', side_effect=['1', '4', '0', '0']) as questions:
            operator_review.settings_menu(config, device, ui)
        self.assertFalse(any('Require an additional' in call.args[0] for call in questions.call_args_list))
        self.assertEqual(config.approved_plan_digest, 'kept')
        self.assertIn('No setting changed', out.getvalue())
        self.assertTrue(next(step for step in plan_model.operation_states(device, config) if step.key == 'read').required)

    def test_unbound_recording_choice_cannot_open_a_file(self):
        config = models.Config(log_level='debug')
        log = journal_store.EvidenceLog()
        log.discard()
        ui = terminal_ui.UI('never', io.StringIO(), log=log)
        with mock.patch.object(log, 'open') as open_log, mock.patch('builtins.input', side_effect=['3', '2', '0', '0']) as questions:
            operator_review.settings_menu(config, simulation.simulated_device('sata-ssd'), ui)
        open_log.assert_not_called()
        self.assertEqual(config.log_level, 'debug')
        self.assertFalse(any(call.args[0].startswith('Log detail') for call in questions.call_args_list))
        self.assertIn('no file was created', ' '.join(ui.stream.getvalue().split()))

    def test_rows_are_consecutive_snapshot_choices_without_an_hdd_discard_alias(self):
        device, config = simulation.simulated_device('sata-hdd'), models.Config()
        ui = terminal_ui.UI('never', io.StringIO())
        rows = operator_review.settings_rows(config, device, ui)['coverage']
        self.assertEqual([row.key for row in rows], ['self_test', 'sample_bytes', 'scratch_bytes', 'read', 'steps', 'preservation'])
        with mock.patch('builtins.input', side_effect=['1', str(len(rows) + 1), '0', '0']) as questions, \
                mock.patch.object(operator_review, 'edit_boolean_setting') as edit:
            operator_review.settings_menu(config, device, ui)
        edit.assert_not_called()
        self.assertFalse(config.discard)
        self.assertEqual(len(questions.call_args_list), 4)

    def test_parent_context_and_changed_history_return_after_a_field_edit(self):
        config, device = models.Config(job_check='yes', approved_plan_digest='old'), simulation.simulated_device('sata-hdd')
        ui = terminal_ui.UI('never', io.StringIO())
        with mock.patch('builtins.input', side_effect=['1', '2', '32MiB', '0', '0']):
            operator_review.settings_menu(config, device, ui)
        output = ui.stream.getvalue()
        change = output.index('Changed Maximum bytes per verified sample')
        self.assertIn('Options > Test coverage', output[change:])
        self.assertIn('Back to Options', output[change:])
        self.assertEqual(config.job_check, 'unknown')
        self.assertEqual(config.approved_plan_digest, '')

    def test_presentation_choices_preserve_approval_and_never_call_a_probe(self):
        config = models.Config(job_check='yes', allow_destructive=True, approved_plan_digest='kept')
        ui = terminal_ui.UI('never', io.StringIO())
        with mock.patch.object(linux_discovery.Probe, 'discover') as discover, \
                mock.patch('builtins.input', side_effect=['3', '5', 'line', '4', 'never', '0', '0']):
            operator_review.settings_menu(config, simulation.simulated_device('sata-ssd'), ui)
        discover.assert_not_called()
        self.assertEqual((config.input_mode, ui.input_mode), ('line', 'line'))
        self.assertEqual(config.approved_plan_digest, 'kept')
        self.assertTrue(config.allow_destructive)


class TargetSessions(unittest.TestCase):
    def test_internal_index_is_bound_to_visible_snapshot_and_rechecked(self):
        config = models.Config()
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner('sata-ssd', ui)
        with mock.patch('builtins.input', side_effect=['2', 'filter SIM-SATA', '1']):
            path, snapshot = operator_review.select_target(config, runner, ui)
        self.assertEqual(path, runner.device.path)
        self.assertEqual(snapshot['serial'], runner.device.serial)
        self.assertIn('row number actually shown', ui.stream.getvalue())
        self.assertEqual(runner.history, [])
        operator_review.check_target_selection(runner.device, snapshot)
        for name, changed in (('serial', 'REPLACED'), ('size', runner.device.size + 512), ('diskseq', 'different')):
            with self.subTest(name=name):
                device = copy.deepcopy(runner.device)
                selected = dict(snapshot)
                if name == 'diskseq':
                    selected['diskseq'] = '111'
                setattr(device, name, changed)
                with self.assertRaises(runtime_errors.IdentityConflict):
                    operator_review.check_target_selection(device, selected)

    def test_direct_stable_path_is_not_inferred_from_display_text(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner('sata-ssd', ui)
        with mock.patch('builtins.input', return_value='/dev/disk/by-id/explicit-operator-choice'):
            path, snapshot = operator_review.select_target(models.Config(), runner, ui)
        self.assertEqual(path, '/dev/disk/by-id/explicit-operator-choice')
        self.assertIsNone(snapshot)

    def test_change_target_resets_authority_and_uses_fresh_runtime_state(self):
        ui = terminal_ui.UI('never', io.StringIO(), log=journal_store.EvidenceLog())
        config = models.Config(simulate='sata-ssd', device='/dev/sdz', expect_serial='old', job_check='yes',
                           allow_destructive=True, approved_plan_digest='old', exceptions=[{'old': True}],
                           step_overrides={'short': 'off'}, log_level="none", input_mode='line')
        runner, probe = engine.new_target_runtime(config, ui)
        old_id, old_log = ui.target_session_id, ui.log
        fresh, fresh_probe = engine.change_target_session(config, ui, runner, probe)
        self.assertIsNot(fresh, runner)
        self.assertIsNot(fresh_probe, probe)
        self.assertIsNot(ui.log, old_log)
        self.assertFalse(old_log.active)
        self.assertNotEqual(ui.target_session_id, old_id)
        self.assertEqual((config.device, config.expect_serial, config.approved_plan_digest), ('', '', ''))
        self.assertEqual(config.job_check, 'unknown')
        self.assertFalse(config.allow_destructive)
        self.assertEqual(config.exceptions, [])
        self.assertEqual(config.step_overrides, {})
        self.assertEqual(config.input_mode, 'line')
        ui.log.close()

    def test_pending_worker_or_started_work_cannot_change_target(self):
        for pending, started in ((object(), False), (None, True)):
            ui = terminal_ui.UI('never', io.StringIO(), log=journal_store.EvidenceLog())
            config = models.Config(simulate='sata-ssd', approved_plan_digest='unchanged')
            runner, probe = engine.new_target_runtime(config, ui)
            runner.active = pending
            with self.subTest(started=started), mock.patch.object(probe, 'release') as release, \
                    self.assertRaisesRegex(runtime_errors.CheckError, 'custody is unresolved'):
                engine.change_target_session(config, ui, runner, probe, started)
            release.assert_not_called()
            self.assertEqual(config.approved_plan_digest, 'unchanged')
            ui.log.close()

    def test_failed_journal_checkpoint_blocks_new_session_and_retains_authority_boundary(self):
        ui = terminal_ui.UI('never', io.StringIO(), log=journal_store.EvidenceLog())
        config = models.Config(simulate='sata-ssd')
        runner, probe = engine.new_target_runtime(config, ui)
        old_id = ui.target_session_id
        with tempfile.TemporaryDirectory() as directory:
            ui.log.open(str(Path(directory) / 'activity.jsonl'), lambda fd, st: True)
            with mock.patch.object(ui.log, 'checkpoint', side_effect=runtime_errors.CheckError('synthetic checkpoint failure')), \
                mock.patch.object(probe, 'release') as release, \
                mock.patch.object(engine, 'new_target_runtime') as create, \
                mock.patch.object(ui, '_fallback'), self.assertRaisesRegex(runtime_errors.CheckError, 'checkpoint/location failed'):
                engine.change_target_session(config, ui, runner, probe)
            ui.log.close()
        release.assert_not_called()
        create.assert_not_called()
        self.assertEqual(ui.target_session_id, old_id)
        self.assertTrue(ui.log_failed)

    def test_late_recording_creates_only_the_selected_guarded_file_and_discloses_gap(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'later.log.txt'
            ui = terminal_ui.UI('never', io.StringIO(), log=journal_store.EvidenceLog())
            ui.log.discard()
            config = models.Config(simulate='sata-ssd', interactive=True, log_level='none', log_setup_done=True)
            runner = simulation.SimRunner('sata-ssd', ui)
            with mock.patch('builtins.input', side_effect=['debug', str(target)]), \
                    mock.patch.object(log_backing, 'log_directory_guard', return_value={'fstype': 'simulation', 'volatile': False}):
                journal_setup.enable_recording(config, runner.device, ui, runner)
            self.assertTrue(ui.log.active)
            self.assertEqual(ui.log.path, str(target))
            ui.log.close()
            text = target.read_text()
            self.assertIn('journal.capture_boundary', text)
            self.assertIn(runner.device.serial, text)
            self.assertIn('journal.close', text)


class SupervisedKeyboardControls(unittest.TestCase):
    def session(self, **kwargs):
        session = PtySession(self, **kwargs)
        self.addCleanup(session.close)
        return session

    def current_prompt(self, session, label, seconds=5):
        other = 'Quit this run?' if label == 'Resume this run' else 'Resume this run'
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if session.text.rfind(label) > session.text.rfind(other):
                return
            session.drain(.04)
        self.fail('Missing current prompt %s:\n%s' % (label, session.text))

    def test_escape_and_focus_do_not_cancel_or_resume_the_actual_worker(self):
        session = self.session(duration=1.2, lock=True)
        pid = session.ready()
        session.interrupt()
        session.wait('Worker state: paused')
        session.wait('Arrows/Tab')
        before = session.counter.read_text()
        os.write(session.fd, b'\x1b')
        session.wait('Quit this run?')
        os.write(session.fd, b'\x1b')
        self.current_prompt(session, 'Resume this run')
        os.write(session.fd, b'y')
        session.wait('> Yes [y] <')
        session.drain(.12)
        self.assertEqual(session.counter.read_text(), before)
        self.assertNotIn('Cancel requested', session.text)
        self.assertNotIn('Resuming the same worker', session.text)
        os.write(session.fd, b'\r')
        result = session.result()
        self.assertEqual(result['returncode'], 0)
        self.assertFalse(result['interrupted'])
        self.assertIn('WORKER_DONE %s' % pid, result['stdout'])

    def test_paste_cannot_resume_and_term_restores_terminal_after_settlement(self):
        setup = ('import termios\nbefore_tty=termios.tcgetattr(0)\nfinished=r.command_finished\n'
                 'def check_tty(result,provenance):\n print("TTY_RESTORED",termios.tcgetattr(0)==before_tty,flush=True)\n return finished(result,provenance)\n'
                 'r.command_finished=check_tty')
        session = self.session(duration=10, setup=setup)
        session.ready()
        session.interrupt()
        session.wait('Worker state: paused')
        os.write(session.fd, b'\x1b[200~yes\n\x1b[201~\r')
        session.wait('Pasted text cannot select an action')
        self.assertNotIn('Resuming the same worker', session.text)
        os.kill(session.pid, signal.SIGTERM)
        result = session.result()
        self.assertTrue(result['interrupted'])
        self.assertEqual(result['actor_state'], 'terminated')
        self.assertIn('TTY_RESTORED True', session.text)

    def test_signal_at_final_wait_is_forwarded_to_the_outer_boundary(self):
        runner = fixture_runner(terminal_ui.UI('never', io.StringIO()), heartbeat=0)
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        runner._interactive_input = lambda: read_fd
        original_wait = subprocess.Popen.wait
        delivered = []
        def late_signal(process, *args, **kwargs):
            code = original_wait(process, *args, **kwargs)
            if not delivered:
                delivered.append(True)
                os.kill(os.getpid(), signal.SIGINT)
            return code
        with mock.patch.object(control_state, 'CONTROL_MAILBOX', control_state.ControlMailbox()), \
                mock.patch.object(subprocess.Popen, 'wait', late_signal):
            result = runner.run([sys.executable, '-c', 'print("owned fixture completed")'])
            self.assertTrue(control_state.CONTROL_MAILBOX.pause_pending)
            self.assertTrue(result.pause_requested)
            self.assertEqual(result.actor_state, 'terminated')
        self.assertEqual(len(delivered), 1)


class ResultProjectionTests(unittest.TestCase):
    def test_guidance_uses_canonical_assessment_even_if_friendly_text_changes(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config()
        policy = plan_model.derive_policy(device, config)
        cases = (('pass', 'Required tests completed', 0),
                 ('fail-drive', 'Drive failed required checks', 2),
                 ('stopped-unsafe', 'target safety needs attention', 2),
                 ('hold-thermal', 'temperature needs attention', 3),
                 ('hold-connection', 'connection needs attention', 3),
                 ('interrupted', 'Testing interrupted', 130))
        for code, expected, status in cases:
            with self.subTest(code=code):
                out = result_model.Outcome(verdict='PASS — deliberately misleading display text',
                                 failures=['Synthetic exact cause'], required_missing=['read'])
                out.assessment = result_model.OutcomeAssessment('Changed friendly label', ('read',), (), (), code, status)
                title, reason, action = reporting.result_guidance(device, config, policy, out)
                self.assertIn(expected, title)
                self.assertEqual(result_model.outcome_exit(out), status)
                self.assertIs(out.assessment, result_model.outcome_assessment(out))
                if code != 'pass':
                    self.assertEqual(reason, 'Synthetic exact cause')

    def test_result_precedes_detail_and_ends_with_only_compact_footer(self):
        from test_workflow import execution
        exe, _, _ = execution()
        out = exe.outcome
        out.failures = ['Synthetic read interrupted at recorded offset']
        out.required_missing = ['read']
        out.partial_io_unknown = True
        out.mutation_attempted = True
        out.final_state = 'temporary metadata may remain'
        out.assessment = result_model.OutcomeAssessment('HOLD INCOMPLETE — INTERRUPTED', ('read',), (), (), 'interrupted', 130)
        out.stage_results = [{'key': 'short', 'status': 'INTERRUPTED', 'elapsed': 2.0}]
        exe.summary()
        text = exe.ui.stream.getvalue()
        detail, card = text.split("\nResult\n", 1)
        for value in ("Synthetic read interrupted", "Target:", "Changes:", "Coverage:", "Still required:", "Next:"):
            self.assertIn(value, " ".join(card.split()))
        self.assertIn("Completed work", detail)
        self.assertIn("temporary metadata may remain", card)
        self.assertIn("unconfirmed changes receive no coverage credit", card)
        self.assertEqual(text.count("\nResult\n"), 1)


    def test_readable_details_do_not_create_temperature_samples_or_more_evidence(self):
        from test_workflow import execution
        from test_display_05 import MemoryLog
        exe, _, _ = execution()
        exe.ui.output = 'concise'
        exe.ui.log = MemoryLog()
        exe.ui.log.active = False
        exe.outcome.final_health = {'temperature': 35}
        exe.outcome.temperature_samples = 2
        before = copy.deepcopy(exe.outcome)
        exe.summary()
        compact = exe.ui.stream.getvalue()
        self.assertIn('Completed work', compact)
        self.assertIn('Completed work', ''.join(value for _, value in exe.ui.log.rows))
        self.assertIn('Coverage:', compact)
        self.assertIn('Next:', compact)
        exe.ui.stream.seek(0); exe.ui.stream.truncate(0)
        exe.summary(details=True)
        self.assertIn('Completed work', exe.ui.stream.getvalue())
        self.assertEqual(exe.outcome.temperature_samples, before.temperature_samples)
        self.assertEqual(exe.outcome.coverage, before.coverage)
        self.assertEqual(exe.outcome.findings, before.findings)

    def test_sample_aggregate_progress_is_provisional_not_coverage_credit(self):
        argv = ['fio', '--rw=write', '--size=4096', '--verify=crc32c', '--do_verify=1']
        label = command_output.transfer_work_label(argv)
        self.assertEqual(label, 'Sample write + read')
        self.assertEqual(command_output.fio_progress_total(argv), 8192)
        from test_display_05 import MemoryLog
        log, stream = MemoryLog(), io.StringIO()
        ui = terminal_ui.UI('never', stream, log=log)
        captured = []
        ui.events.add_sink(captured.append)
        out = result_model.Outcome()
        ui.transfer(8192, 8192, 1, label=label, final=True)
        record = next(event.as_dict()['payload']['progress_detail'] for event in captured if event.as_dict()['category'] == 'progress')
        self.assertIn('Sample write + read: reported=8192 bytes; total=8192 bytes', record)
        self.assertIn('provisional until coverage/persistence validation', record)
        self.assertEqual((out.written_bytes, out.compared_bytes, out.persisted_bytes), (0, 0, 0))

    def test_plan_labels_are_required_conditional_optional_not_completion(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config()
        policy = plan_model.derive_policy(device, config)
        stream = io.StringIO()
        operator_review.print_plan(device, config, policy, plan_model.build_plan(device, config, policy), terminal_ui.UI('never', stream))
        text = ' '.join(stream.getvalue().split())
        self.assertIn('Required:', text)
        self.assertIn('Conditional:', text)
        self.assertIn('Only if the full host pass is incomplete.', text)
        self.assertIn('Required evidence; missing required checks prevent PASS.', text)
        self.assertNotIn('COMPLETE —', text)


if __name__ == '__main__':
    unittest.main()
