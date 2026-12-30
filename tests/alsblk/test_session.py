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

    def start(self, *options):
        def control():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        self.proc = subprocess.Popen([sys.executable, str(PROGRAM), '--live', *options],
                                     stdin=self.slave, stdout=self.slave, stderr=self.slave,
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
