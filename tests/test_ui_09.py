"""Semantic UI and exact-command regressions; synthetic targets only."""
import io
import os
import shlex
import unittest
from unittest import mock

from test_foundation import dc


class ExactCommands(unittest.TestCase):
    def test_long_quoted_arguments_round_trip_at_narrow_widths(self):
        argv = ['sudo', 'python3', '/a long project/' + 'segment-' * 24 + "/DiskTest's runtime.py",
                '--device', '/dev/disk/by-id/ata-' + 'identifier' * 15, '--order-ref', 'QO 123 Ω']
        for width in (40, 60, 80, 100):
            with self.subTest(width=width):
                out = io.StringIO()
                with mock.patch.object(dc.shutil, 'get_terminal_size', return_value=os.terminal_size((width, 24))):
                    dc.UI('never', out).command(argv, label='Exact command')
                lines = out.getvalue().splitlines()
                rendered = next(line[2:] for line in lines if line.startswith('$ '))
                self.assertEqual(shlex.split(rendered), argv)
                self.assertEqual(len([line for line in lines if line.startswith('$ ')]), 1)

    def test_command_stream_retains_one_logical_line(self):
        out = io.StringIO()
        argv = ['fio', '--filename=/tmp/' + 'verylong' * 30, '--name=test with spaces']
        ui = dc.UI('never', out)
        ui.say('$ ' + shlex.join(argv))
        self.assertEqual(shlex.split(out.getvalue().split('$ ', 1)[1]), argv)

    def test_control_bytes_are_not_claimed_to_be_copyable_commands(self):
        out = io.StringIO()
        dc.UI('never', out).command(['tool', 'unsafe\x1b[31m'])
        self.assertNotIn('\x1b', out.getvalue())
        self.assertNotIn('$ ', out.getvalue())
        self.assertIn('Contains control characters', out.getvalue())

    def test_nonroot_result_round_trips_the_actual_reinvocation(self):
        out = io.StringIO()
        args = ['nvme0n1', '--order-ref', 'QO 123', '--color', 'never']
        with mock.patch.object(dc.os, 'geteuid', return_value=1000), \
                mock.patch.object(dc.sys, 'stdout', out), mock.patch('builtins.input') as question:
            code = dc.main(args)
        self.assertEqual(code, 2)
        question.assert_not_called()
        command = next(line[2:] for line in out.getvalue().splitlines() if line.startswith('$ '))
        self.assertEqual(shlex.split(command), ['sudo', 'python3', str(dc.Path(dc.__file__).resolve())] + args)


if __name__ == '__main__':
    unittest.main()
