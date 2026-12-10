"""Transcript-driven UX checks; all disk data are synthetic, no block I/O."""
import contextlib
import copy
import io
import os
from pathlib import Path
import subprocess
import sys
import shlex
import unittest
from journal_fixtures import events, messages, stream_bytes
from unittest import mock

import shutil
from disktest_core import command_output
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import operator_review
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui
from test_foundation import ROOT


def invoke(args, choose=None):
    out, prompts, runners = io.StringIO(), [], []
    real_runner = simulation.SimRunner
    def factory(*a, **kw):
        result = real_runner(*a, **kw)
        runners.append(result)
        return result
    def answer(prompt):
        prompts.append(prompt)
        if len(prompts) > 30:
            raise AssertionError('Unbounded prompt loop: ' + repr(prompts))
        if prompt.startswith('Does this model'):
            return 'yes'
        if prompt.startswith('Quit this run?'):
            return 'yes'  # These transcript cases deliberately finish their selected stop.
        value = choose(prompt, prompts) if choose else ''
        return '1' if prompt.startswith('Device') and not value else value
    with contextlib.redirect_stdout(out), mock.patch('builtins.input', side_effect=answer), \
            mock.patch.object(simulation, 'SimRunner', side_effect=factory):
        code = engine.main(args)
    return code, out.getvalue(), prompts, runners


class TranscriptUX(unittest.TestCase):
    def test_nonroot_stops_before_questions_or_probe_and_gives_quoted_invocation(self):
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


    def test_permission_denial_offers_diagnostic_plan_without_starting_workload(self):
        with mock.patch.object(execution_flow, 'execute') as execute:
            code, output, prompts, runners = invoke(['--simulate', 'nvme-permission-denied', '--interactive', '--color', 'never'],
                lambda prompt, seen: 'no' if prompt.startswith('Save diagnostic evidence') else '')
        self.assertEqual(code, 130, output)
        execute.assert_not_called()
        self.assertTrue(prompts[0].startswith('Log level'))
        self.assertTrue(prompts[-2].startswith('Collect these diagnostics'))
        self.assertTrue(prompts[-1].startswith('Quit this run?'))
        self.assertIn('Permission denied', ' '.join(output.split()))
        self.assertIn('Available diagnostics and testing restrictions', output)
        self.assertIn('Not started', output)
        self.assertIn('Why:', output)
        self.assertIn('Procedure for this drive', output)
        self.assertNotIn('Start this procedure', ''.join(prompts))
        self.assertEqual(sum(a[0] == 'smartctl' for a in runners[0].history), 1)
        self.assertFalse(runners[0].payload_mutations)
        self.assertNotIn('"json_format_version"', output)
        self.assertLess(len(output.splitlines()), 125)

    def test_blank_reported_vendor_accepts_dell_without_rediscovery(self):
        def response(prompt, seen):
            return 'Dell' if prompt.startswith('Brand/OEM') else ''
        code, output, prompts, runners = invoke(['--simulate', 'nvme-legacy-dell', '--interactive', '--plan-only', '--color', 'never'], response)
        self.assertEqual(code, 0, output)
        self.assertEqual(sum(a[0] == 'smartctl' for a in runners[0].history), 1)
        self.assertEqual(sum(p.startswith('Brand/OEM') for p in prompts), 1)
        self.assertEqual(runners[0].device.vendor, '')
        self.assertIn('SSD procedure - verified sample writes and full read', output)
        self.assertNotIn('Conflict:', output)
        self.assertNotIn('Workshop OEM restriction: emc', output)
        self.assertNotIn('self-test-log ', output)
        self.assertNotIn('device-self-test ', output)
        self.assertFalse(runners[0].payload_mutations)

    def test_normal_wizard_has_one_job_confirmation_and_no_workflow_or_tuning_interrogation(self):
        code, output, prompts, runners = invoke(['--simulate', 'sata-ssd', '--interactive', '--color', 'never'],
            lambda prompt, seen: 'yes' if prompt.startswith('Are all these work-order') else '')
        self.assertEqual(code, 130)
        # Default-on logging adds the work-order identifier and path selection.
        # A wrapped default path may put its label in the printed view, not
        # the final input() fragment; assert that actual context as well.
        self.assertEqual(len(prompts), 9, prompts)
        self.assertTrue(prompts[0].startswith('Log level [Verbose]'))
        self.assertIn('Log destination', output + ''.join(prompts))
        self.assertEqual(sum(prompt.startswith("Work order reference") for prompt in prompts), 1)
        self.assertEqual(sum(prompt.startswith('Log level') for prompt in prompts), 1)
        self.assertEqual(sum(prompt.startswith('Device') for prompt in prompts), 1)
        self.assertEqual(sum(prompt.startswith('Start this procedure') for prompt in prompts), 1)
        self.assertEqual(sum(prompt.startswith('Are all these work-order') for prompt in prompts), 1)
        forbidden = ('policy', 'context', 'platform', 'part number', 'rpm', 'deadline', 'heartbeat', 'discard', 'temperature', 'test to run')
        for prompt in prompts:
            self.assertFalse(any(token in prompt.lower() for token in forbidden), prompt)
        self.assertIn('Erases existing partitions', output)
        self.assertIn('One full logical read', output)
        self.assertFalse(runners[0].payload_mutations)

    def test_confused_prose_gets_help_without_approval_or_new_probe(self):
        def response(prompt, seen):
            if prompt.startswith('Are all these work-order'):
                return 'what am I confirming?' if sum(p.startswith('Are all these work-order') for p in seen) == 1 else 'yes'
            if prompt.startswith('Start this procedure'):
                return 'what steps will actually run and what commands and arguments will be used?????????' if sum(p.startswith('Start this procedure') for p in seen) == 1 else 'no'
            return ''
        code, output, prompts, runners = invoke(['--simulate', 'nvme-ssd', '--interactive', '--color', 'never'], response)
        self.assertEqual(code, 130, output)
        self.assertGreaterEqual(sum(p.startswith('Are all these work-order') for p in prompts), 2)
        self.assertIn('QO', output)
        self.assertIn('Command detail - review before starting', output)
        self.assertIn('--allow_file_create=0', output)
        self.assertFalse(runners[0].payload_mutations)
        self.assertEqual(sum(a[0] == 'smartctl' for a in runners[0].history), 1)

    def test_commands_preview_is_pure_and_contains_workload_order(self):
        def response(prompt, seen):
            if prompt.startswith('Are all these work-order'):
                return 'yes'
            if prompt.startswith('Start this procedure'):
                return 'commands' if sum(p.startswith('Start this procedure') for p in seen) == 1 else 'no'
            return ''
        code, output, prompts, runners = invoke(['--simulate', 'sata-hdd', '--interactive', '--color', 'never'], response)
        self.assertEqual(code, 130)
        self.assertLess(output.index('mklabel gpt'), output.index('nodiscard,lazy_itable'))
        self.assertLess(output.index('nodiscard,lazy_itable'), output.index('if=/dev/zero'))
        self.assertIn('<verified-scratch-partition>', output)
        # Tool version metadata is allowed in preview; no storage workload is.
        self.assertEqual(runners[0].history, [
            ['smartctl', '--json=o', '-x', runners[0].device.path], ['fio', '--version']])
        self.assertFalse(runners[0].payload_mutations)

    def test_declined_job_stops_without_starting_an_alternative_procedure(self):
        def response(prompt, seen):
            return 'no' if prompt.startswith('Are all these work-order') else ''
        with mock.patch.object(execution_flow, 'execute', side_effect=AssertionError('A rejected job cannot execute another workload')):
            code, output, prompts, runners = invoke(['--simulate', 'nvme-ssd', '--interactive', '--color', 'never'], response)
        self.assertIn(code, (2, 130), output)
        self.assertIn('SSD procedure - verified sample writes and full read', output)
        self.assertFalse(any(p.startswith('Start this procedure') for p in prompts))
        self.assertFalse(runners[0].payload_mutations)
        self.assertEqual(runners[0].device.children, [])

    def test_readable_hides_machine_bodies_but_preserves_exact_fio_command(self):
        # Keep readable/short explicit. The 0.7 ordinary default is short;
        # normal output and independent logging have separate coverage.
        code, output, prompts, runners = invoke(['--simulate', 'nvme-4kn', '--job-checked', '--allow-destructive', '--yes', '--output', 'readable', '--self-test', 'short', '--color', 'never'])
        self.assertEqual(code, 0, output)
        self.assertNotIn('--output-format=json', output)
        self.assertTrue(any('--output-format=json' in argv and '--verify=crc32c' in argv for argv in runners[0].history))
        self.assertNotIn('"jobs":', output)
        self.assertNotIn('"nvme_smart_health_information_log":', output)
        self.assertNotIn('Revalidating identity, geometry', output)
        self.assertNotIn('Audited completion record: {', output)
        self.assertIn('PASS', output)
        self.assertIn('Coverage:', output)
        self.assertTrue(runners[0].full_read)
        # Additional persistence barriers and interpreted findings remain
        # visible; still bound an entire ordinary synthetic run to <300 lines.
        self.assertLess(len(output.splitlines()), 300)

    def test_debug_explicitly_restores_raw_machine_bodies(self):
        for args in (['--output', 'debug'], ['--audit-output', 'full']):
            with self.subTest(args=args):
                code, output, prompts, runners = invoke(['--simulate', 'nvme-ssd', '--job-checked', '--allow-destructive', '--yes', '--color', 'never'] + args)
                self.assertEqual(code, 0, output[-2000:])
                self.assertIn(b'"nvme_smart_health_information_log":', stream_bytes(output))
                self.assertTrue(any(row['kind'] == 'target.context' for row in events(output)))
                self.assertTrue(any(row['kind'] == 'command.terminal' for row in events(output)))

    def test_legacy_compact_alias_is_readable_before_first_probe(self):
        code, output, prompts, runners = invoke(['--simulate', 'nvme-ssd', '--plan-only', '--audit-output', 'compact', '--color', 'never'])
        self.assertEqual(code, 0)
        self.assertEqual(runners[0].ui.output, 'concise')
        self.assertNotIn('"smartctl":', output)

    def test_plain_readable_output_has_no_terminal_control_or_overlong_prose(self):
        with mock.patch.object(shutil, 'get_terminal_size', return_value=os.terminal_size((80, 24))):
            code, output, prompts, runners = invoke(['--simulate', 'sata-ssd', '--job-checked', '--allow-destructive', '--yes', '--output', 'readable', '--color', 'never'])
        self.assertEqual(code, 0)
        self.assertFalse(any(ord(c) < 32 and c not in '\n\t' for c in output))
        self.assertEqual(output.count('\nResult\n'), 1)
        self.assertFalse(any('  $ ' in line for line in output.splitlines()))

    def test_help_about_discard_never_counts_as_yes(self):
        out = io.StringIO()
        ui = terminal_ui.UI('never', out)
        config = models.Config()
        dev = simulation.simulated_device('sata-ssd')
        with mock.patch('builtins.input', side_effect=['1', '5', 'what does this do???', '', '0', '0']):
            operator_review.settings_menu(config, dev, ui)
        self.assertFalse(config.discard)
        self.assertIn('not a verification test or secure erase', ' '.join(out.getvalue().split()))

    def test_settings_reprompts_invalid_size_without_changing_other_choices(self):
        out = io.StringIO()
        ui = terminal_ui.UI('never', out)
        config = models.Config()
        with mock.patch('builtins.input', side_effect=['1', '3', '1MiB', '64MiB', '0', '0']):
            operator_review.settings_menu(config, simulation.simulated_device('sata-ssd'), ui)
        self.assertEqual(config.scratch_bytes, 64 * constants.MIB)
        self.assertFalse(config.discard)
        self.assertIn('at least 32MiB', out.getvalue())

    def test_hdd_settings_cannot_enable_ssd_discard(self):
        out = io.StringIO()
        ui = terminal_ui.UI('never', out)
        config = models.Config()
        with mock.patch('builtins.input', side_effect=['1', '7', '0', '0']):
            operator_review.settings_menu(config, simulation.simulated_device('hpe-hdd'), ui)
        self.assertFalse(config.discard)
        self.assertIn('Choose a displayed option; ? for help.', ' '.join(out.getvalue().split()))

    def test_explicitly_unsupported_optional_selftest_never_runs_or_fails_the_drive(self):
        for request, expected in (([], 0), (['--self-test', 'both'], 3)):
            with self.subTest(request=request):
                code, output, prompts, runners = invoke(['--simulate', 'nvme-legacy-dell', '--job-checked', '--brand', 'Dell', '--allow-destructive', '--yes', '--color', 'never'] + request)
                self.assertEqual(code, expected, output)
                if request:
                    self.assertIn('Still required:', output)
                    self.assertIn('Extended internal self-test', output)
                    self.assertIn('Short internal self-test', output)
                    self.assertNotIn('Required tests completed', output)
                else:
                    self.assertIn('Required tests completed', output)
                self.assertIn('explicitly unsupported', output)
                self.assertNotIn('FAIL MEDIA', output)
                self.assertFalse(any(a[0] == 'nvme' and a[1] in ('device-self-test', 'self-test-log') for a in runners[0].history))
                self.assertTrue(runners[0].full_read)
                self.assertTrue(runners[0].payload_mutations)

    def test_native_warning_with_zero_status_is_visible_and_stops_work(self):
        output = io.StringIO()
        ui = terminal_ui.UI('never', output)
        runner = simulation.SimRunner('sata-hdd', ui)
        ex = execution_flow.Execution(runner.device, models.Config(profile='hdd'), runner, simulation.SimProbe(runner, ui), ui)
        result = models.CommandResult(['sg_inq', '/SYNTHETIC'], 0, 'WARNING: synthetic transport evidence is incomplete\n')
        runner.report_suppressed_error(result, False)
        with mock.patch.object(runner, 'run', return_value=result):
            with self.assertRaises(runtime_errors.ReviewRequired):
                ex.optional(result.argv)
        self.assertIn('WARNING:', output.getvalue())
        self.assertFalse(runner.payload_mutations)

    def test_diagnostic_counter_headings_are_not_invented_warnings(self):
        result = models.CommandResult(['fixture'], 0, 'Critical Warning: 0x00\nError Information Log Entries: 0\nCompleted without error\n')
        self.assertEqual(command_output.native_warning_lines(result), [])

    def test_selftest_start_warning_holds_even_with_status_zero(self):
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner('sata-hdd', ui)
        ex = execution_flow.Execution(runner.device, models.Config(profile='hdd'), runner, simulation.SimProbe(runner, ui), ui)
        ex.gate = lambda: runner.device
        original = runner.run
        def start_warning(argv, **kwargs):
            if argv[0] == 'smartctl' and '-t' in argv:
                runner.selftest_active = True
                return models.CommandResult(argv, 0, 'WARNING: synthetic start outcome needs review\n')
            return original(argv, **kwargs)
        with mock.patch.object(runner, 'run', side_effect=start_warning):
            with self.assertRaisesRegex(runtime_errors.ReviewRequired, 'may already be active'):
                ex.run_selftest('short')
        self.assertTrue(runner.selftest_active)
        self.assertFalse(runner.payload_mutations)

    def test_nvme_identify_warning_does_not_establish_unsupported(self):
        import json
        ui = terminal_ui.UI('never', io.StringIO())
        runner = simulation.SimRunner('nvme-ssd', ui)
        probe = linux_discovery.Probe(runner, ui)
        dev = runner.device
        data = {'sn': dev.serial, 'mn': dev.model, 'fr': dev.firmware, 'oacs': 6}
        with mock.patch.object(runner, 'run', return_value=models.CommandResult(['nvme', 'id-ctrl'], 0, json.dumps(data), 'WARNING: synthetic incomplete controller query\n')):
            probe.nvme_selftest_support(dev)
        self.assertIsNone(dev.selftest_supported)
        self.assertTrue(any(f.code == 'H-SELFTEST-CAPABILITY' and 'warning' in f.message for f in dev.admission_findings))


if __name__ == '__main__':
    unittest.main()
