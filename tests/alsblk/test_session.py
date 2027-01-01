"""Black-box PTY checks. The fake inventory never touches a block device."""
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest

SOURCE = Path(__file__).resolve().parents[2] / 'source/alsblk'
PROGRAM = Path(os.getenv('ALSBLK_TEST_TARGET', SOURCE / 'alsblk.py'))
ENTER, LEAVE = b'\033[?1049h', b'\033[?1049l'
BACKEND = '''#!/usr/bin/env python3
import os, sys, time, json
from pathlib import Path
root = Path(os.environ['HOME'])
spec = json.loads((root / 'input').read_text())
with (root / 'calls').open('a') as f:
    print(os.getpid(), sys.argv[1:], file=f)
if spec.get('delay'):
    time.sleep(spec['delay'])
if spec.get('fail'):
    sys.exit(32)
print(json.dumps({'blockdevices':spec['rows']}))
'''


def disks(n):
    return [dict(name='disk%02d' % i, type='disk', size='10G',
                 **{'disk-seq': i + 1, 'maj:min': '8:%d' % i}) for i in range(n)]


class LiveSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        backend = self.root / 'backend'
        backend.write_text(BACKEND)
        backend.chmod(0o755)
        self.env = dict(HOME=tmp.name, PATH=os.environ['PATH'], LC_ALL='C.UTF-8',
                        TERM='xterm-256color', LSBLK_AUTO_REAL=str(backend))
        self.master, self.slave = pty.openpty()
        self.addCleanup(os.close, self.master)
        self.addCleanup(os.close, self.slave)
        self.original = termios.tcgetattr(self.slave)
        self.raw = b''
        self.resize(6, 80)
        self.update(18)

    def update(self, count, **extra):
        path = self.root / 'input.tmp'
        path.write_text(json.dumps(dict(rows=disks(count), **extra)))
        path.replace(self.root / 'input')

    def resize(self, rows, cols):
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))

    def start(self, *options, stderr=None):
        def control():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        self.proc = subprocess.Popen([sys.executable, str(PROGRAM), '--live', *options],
                                     stdin=self.slave, stdout=self.slave,
                                     stderr=self.slave if stderr is None else stderr,
                                     env=self.env, preexec_fn=control)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=3)

    def read(self, until=None, timeout=2):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if until and until():
                return
            if select.select([self.master], [], [], .015)[0]:
                self.raw += os.read(self.master, 65536)
            elif self.proc.poll() is not None:
                break
        if until:
            self.assertTrue(until(), repr(self.raw[-320:]))

    def interrupt(self):
        os.write(self.master, b'\x03')
        self.read(timeout=3)
        self.assertEqual(self.proc.wait(timeout=1), 130)
        self.assertEqual(termios.tcgetattr(self.slave), self.original)

    def test_redirect_and_snapshot_control(self):
        cmd = [sys.executable, str(PROGRAM)]
        r = subprocess.run(cmd + ['--live'], env=self.env, capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(r.stdout)
        out = subprocess.check_output(cmd, env=self.env)
        self.assertEqual(out.count(b'disk17'), 1)
        self.assertNotIn(b'\x1b', out)

    def check_live_budget(self, limit, margin, width, budget):
        config = self.root / 'budget.conf'
        config.write_text(f'MARGIN {margin}\nNAME 1000 0 0 none left yes\n')
        report = self.root / 'report'
        with report.open('wb') as log:
            self.start('--config', str(config), '--interval', '15', '--width', str(limit),
                       '--explain', stderr=log)
            self.read(lambda: b'disk00' in self.raw and b'Data query' in report.read_bytes())
            self.interrupt()
        text = report.read_text()
        self.assertEqual(text.count('Terminal width'), 1)
        self.assertIn(f'Terminal width : {width}\n', text)
        self.assertIn(f'Margin/budget  : {margin}/{budget}\n', text)
        self.assertNotIn(b'Terminal width', self.raw)

    def test_live_explain_caps_oversized_request(self):
        self.check_live_budget(160, 1, 80, 79)

    def test_live_explain_reserves_physical_last_column(self):
        self.check_live_budget(80, 0, 80, 79)

    def test_live_explain_allows_narrower_limit_with_no_margin(self):
        self.check_live_budget(48, 0, 48, 48)

    def test_tall_resize_and_final_fresh_snapshot(self):
        self.start('--interval', '15')
        self.read(lambda: b'disk00' in self.raw)
        self.assertIn(ENTER, self.raw[:70])
        self.assertNotIn(b'disk05', self.raw)
        self.resize(10, 64)
        self.read(lambda: b'disk07' in self.raw, .8)
        self.assertEqual(len((self.root / 'calls').read_text().splitlines()), 1)
        self.update(23)
        self.interrupt()
        self.assertEqual(self.raw.count(ENTER), 1)
        self.assertEqual(self.raw.count(LEAVE), 1)
        primary = self.raw.split(LEAVE)[1]
        self.assertEqual(primary.count(b'NAME'), 1)
        self.assertEqual(primary.count(b'disk22'), 1)
        self.assertNotIn(b'^C', primary)
        self.assertNotIn(b'\n', self.raw.split(LEAVE)[0])
        self.assertEqual(len((self.root / 'calls').read_text().splitlines()), 2)

    def test_final_matches_plain_snapshot_with_long_interval(self):
        self.start('--plain', '--interval', '20')
        self.read(lambda: b'disk04' in self.raw)
        self.update(42)
        self.interrupt()
        primary = self.raw.split(LEAVE)[1]
        # xterm's rmcup restores the saved title after leaving the alternate screen.
        final = primary.replace(b'\x1b[23;0;0t', b'', 1)
        control = subprocess.check_output([sys.executable, str(PROGRAM), '--auto', '--width', '80'],
                                          env=self.env)
        self.assertEqual(final, control.replace(b'\n', b'\r\n'))
        self.assertEqual(final.count(b'disk41'), 1)
        self.assertNotIn(b'\033[1m', self.raw)

    def test_stalled_final_is_bounded_and_labelled(self):
        self.start('--interval', '20')
        self.read(lambda: b'disk00' in self.raw)
        self.update(23, delay=10)
        started = time.monotonic()
        self.interrupt()
        self.assertLess(time.monotonic() - started, 2)
        final = self.raw.split(LEAVE)[1]
        self.assertIn(b'last successful inventory', final)
        self.assertEqual(final.count(b'NAME'), 1)
        self.assertIn(b'disk17', final)
        self.assertNotIn(b'disk22', final)
        for line in (self.root / 'calls').read_text().splitlines():
            with self.assertRaises(ProcessLookupError):
                os.kill(int(line.split()[0]), 0)

    def test_tiny_terminal_and_resize_during_collection(self):
        self.resize(1, 1)
        self.start('--width', '160', '--interval', '0.15')
        self.read(lambda: ENTER in self.raw and (self.root / 'calls').exists())
        self.update(18, delay=4)
        self.read(lambda: len((self.root / 'calls').read_text().splitlines()) >= 2)
        self.assertNotIn(b'disk00', self.raw)
        self.resize(1, 24)
        self.read(lambda: b'NAME' in self.raw)
        self.assertNotIn(b'disk00', self.raw)
        self.resize(3, 40)
        self.read(lambda: b'disk01' in self.raw)
        self.assertNotIn(b'disk02', self.raw)
        self.assertNotIn(b'\n', self.raw)
        self.assertEqual(len((self.root / 'calls').read_text().splitlines()), 2)
        self.update(21)
        self.interrupt()
        self.assertEqual(self.raw.split(LEAVE)[1].count(b'disk20'), 1)

    def test_arrival_three_pulses_without_extra_collections(self):
        self.update(1)
        self.start('--interval', '0.45')
        self.read(lambda: b'disk00' in self.raw)
        self.assertNotIn(b'\x1b[7m', self.raw)
        self.update(2)
        self.read(lambda: b'disk01' in self.raw)
        self.update(2, delay=8)
        self.read(timeout=3.25)
        self.assertEqual(self.raw.count(b'disk01'), 6)
        self.assertEqual(self.raw.count(b'\x1b[7m\x1b[1mdisk01'), 3)
        self.assertEqual(self.raw.count(b'disk00'), 1)
        self.assertEqual(self.raw.count(b'NAME'), 1)
        self.assertEqual(len((self.root / 'calls').read_text().splitlines()), 3)
        self.update(3)
        self.interrupt()
        dat = self.raw.split(LEAVE)[1]
        self.assertNotIn(b'\x1b[7m', dat)
        self.assertIn(b'disk02', dat)

    def test_failed_active_query_leaves_terminal_intact(self):
        self.update(5, fail=True)
        self.start()
        self.read()
        self.assertEqual(self.proc.wait(timeout=2), 1)
        self.assertEqual(termios.tcgetattr(self.slave), self.original)
        self.assertEqual(self.raw.count(LEAVE), 1)
        self.assertIn(b'query failed', self.raw.split(LEAVE)[1])
