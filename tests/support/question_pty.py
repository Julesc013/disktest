"""Shared question pty fixtures. Test cases own the expected outcomes."""
import fcntl
import os
import pty
import select
import signal
import struct
import sys
import termios
import time
from support.paths import ROOT


class QuestionPTY:
    """Real controlling terminal; only isolated Python UI code is executed."""
    def __init__(self, test, statements, mode='auto', term='xterm-256color', width=60):
        self.test, self.buffer, self.reaped = test, b'', False
        # A prompt deadline starts once the interpreter and the shared
        # fixtures are loaded. Keep startup observable on a separate pipe.
        reader, ready = os.pipe()
        os.set_inheritable(ready, True)
        source = '\n'.join([
            'import importlib.util,sys,termios,json,signal',
            'sys.path.insert(0,%r);sys.path.insert(0,%r);import runtime_fixture as d' % (str(ROOT),str(ROOT / 'tests')),
            'before=termios.tcgetattr(0)',
            'ui=d.UI("never",input_mode=%r)' % mode,
            'def stop(sig,frame): raise d.TerminationRequested("SIGTERM requested an orderly stop", sig)',
            'signal.signal(signal.SIGTERM,stop)',
            'import os; os.write(%d,b"R"); os.close(%d)' % (ready, ready),
            'try:',
        ] + [' '+line for line in statements.splitlines()] + [
            'except d.SessionStopped as exc: print("STOPPED",str(exc),flush=True)',
            'finally: print("RESTORED",termios.tcgetattr(0)==before,flush=True)',
        ])
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 24, width, 0, 0))
            os.execve(sys.executable, [sys.executable, '-B', '-c', source], dict(os.environ, TERM=term, NO_COLOR='1'))

        os.close(ready)
        try:
            if not select.select([reader], [], [], 30)[0] or os.read(reader, 1) != b"R":
                self.drain()
                self.close()
                test.fail("Keyboard fixture failed before UI startup. " + self.text)
        finally:
            os.close(reader)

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
