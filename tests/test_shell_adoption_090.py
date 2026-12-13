"""Actual generated Bash/Zsh hooks adopt bounded owned inventory children."""
import ctypes
import errno
import fcntl
import json
import os
from pathlib import Path
import select
import re
import shlex
import shutil
import signal
import subprocess
import sys
import termios
import time
import unittest

from test_install_090 import InstallFixture, ROOT, installer


class ShellAdoptionTests(InstallFixture):
    def setUp(self):
        super().setUp()
        self.source = self.root / 'source'
        (self.source / 'tools').mkdir(parents=True)
        (self.source / 'disktest.py').write_text("VERSION='0.9.0'\nimport sys,json\nprint('ENGINE:'+json.dumps(sys.argv[1:]),flush=True)\nsys.exit(7)\n")
        shutil.copyfile(ROOT / 'tools/disktest_launcher.py', self.source / 'tools/disktest_launcher.py')
        shutil.copyfile(ROOT / "source/disktest/inventory_custody.py", self.source / "tools/inventory_custody.py")
        self.startup = self.root / 'startup with spaces'
        self.python = str(Path(sys.executable).resolve())
        planner = installer.Planner(self.prefix)
        planner.install_disktest(self.source, self.python, inventory=True, shell_files=(('bash', self.startup),))
        with installer.Transaction(self.prefix) as transaction:
            transaction.apply(planner.actions, ['disktest'])
        self.sessions = []
        self.addCleanup(self.cleanup_sessions)

    def cleanup_sessions(self):
        for child, master in self.sessions:
            if child.poll() is None:
                # This direct owned shell is not reaped before the group kill.
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=2)
            os.close(master)

    def start(self, shell, program):
        executable = shutil.which(shell)
        if not executable:
            self.fail(shell + ' is required for shell adoption qualification')
        master, slave = os.openpty()
        def own_terminal():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        env = os.environ.copy()
        env['TMPDIR'] = str(self.root)
        env.pop('DISKTEST_LAUNCH_DEPTH', None)
        flags = ['--noprofile', '--norc'] if shell == 'bash' else ['-d', '-f']
        child = subprocess.Popen([executable] + flags + ['-i', '-c', program],
            stdin=slave, stdout=slave, stderr=slave, env=env, preexec_fn=own_terminal,
            close_fds=True)
        os.close(slave)
        self.sessions.append((child, master))
        return child, master, bytearray()

    def read_until(self, session, marker, timeout=5):
        child, master, data = session
        deadline = time.monotonic() + timeout
        while marker not in data:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.fail('Timed out waiting for %r; output=%r' % (marker, bytes(data)))
            ready, _, _ = select.select([master], [], [], min(.1, remaining))
            if ready:
                try:
                    part = os.read(master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    part = b''
                if part:
                    data.extend(part)
                elif marker not in data:
                    self.fail('Terminal closed before %r; status=%r output=%r' % (marker, child.poll(), bytes(data)))
        return bytes(data)

    def finish(self, session, expected=7, timeout=5):
        child, master, data = session
        deadline = time.monotonic() + timeout
        while child.poll() is None and time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], .05)
            if ready:
                try:
                    part = os.read(master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    part = b''
                data.extend(part)
        self.assertEqual(child.poll(), expected, bytes(data).decode('utf-8', 'replace'))
        while select.select([master], [], [], 0)[0]:
            try:
                part = os.read(master, 65536)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            if not part:
                break
            data.extend(part)
        return bytes(data).decode('utf-8', 'replace')

    def program(self, provider, action='disktest', before=''):
        return before + '\n. ' + shlex.quote(str(self.startup)) + '\n' + provider + '\n' + action + '\ncode=$?\nprintf "SHELL-STATUS:%s\\n" "$code"\nexit "$code"\n'

    def test_current_function_after_hook_load_runs_once_before_engine(self):
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                program = self.program('function lsblk { printf "CURRENT-FUNCTION\\n"; }',
                    before='function lsblk { printf "OBSOLETE-FUNCTION\\n"; }')
                result = self.finish(self.start(shell, program))
                self.assertEqual(result.count('CURRENT-FUNCTION'), 1, result)
                self.assertNotIn('OBSOLETE-FUNCTION', result)
                self.assertLess(result.index('CURRENT-FUNCTION'), result.index('ENGINE:[]'))
                self.assertFalse(list(self.root.glob('disktools-inventory.*')))

    def test_current_alias_after_hook_load_is_resolved_at_call_time(self):
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                provider = "alias lsblk='printf \"CURRENT-ALIAS\\n\"'"
                result = self.finish(self.start(shell, self.program(provider,
                    before="alias lsblk='printf \"OBSOLETE-ALIAS\\n\"'")))
                self.assertEqual(result.count('CURRENT-ALIAS'), 1, result)
                self.assertNotIn('OBSOLETE-ALIAS', result)
                self.assertLess(result.index('CURRENT-ALIAS'), result.index('ENGINE:[]'))

    def test_argument_calls_preserve_argv_without_running_shell_inventory(self):
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                result = self.finish(self.start(shell, self.program(
                    'function lsblk { printf "MUST-NOT-LIST\\n"; }',
                    action="disktest '' 'space ü' '--' '--version'")))
                self.assertNotIn('MUST-NOT-LIST', result)
                expected = json.dumps(['', 'space ü', '--', '--version'])
                self.assertIn('ENGINE:' + expected, result)

    def test_detached_provider_child_finishes_before_engine(self):
        marker = self.root / 'detached-done'
        worker = self.root / 'detached.py'
        worker.write_text("import os,time\nfrom pathlib import Path\nif os.fork():os._exit(0)\nos.setsid()\nos.close(1)\nos.close(2)\ntime.sleep(.2)\nPath(%r).touch()\n" % str(marker))
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                marker.unlink(missing_ok=True)
                provider = 'function lsblk { ' + shlex.quote(self.python) + ' ' + shlex.quote(str(worker)) + '; }'
                result = self.finish(self.start(shell, self.program(provider)))
                self.assertTrue(marker.exists(), result)
                self.assertIn('ENGINE:[]', result)

    def test_interrupt_requires_fresh_yes_and_stops_owned_provider(self):
        heartbeat = self.root / 'provider-heartbeat'
        worker = self.root / 'heartbeat.py'
        worker.write_text("import time\nfrom pathlib import Path\nprint('PROVIDER-READY',flush=True)\np=Path(%r)\nfor i in range(10000):\n p.write_text(str(i))\n time.sleep(.01)\n" % str(heartbeat))
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                provider = 'function lsblk { ' + shlex.quote(self.python) + ' ' + shlex.quote(str(worker)) + '; }'
                session = self.start(shell, self.program(provider))
                self.read_until(session, b'PROVIDER-READY')
                os.write(session[1], b'\x03y\n')  # Queued consent predates the fresh prompt.
                self.read_until(session, b'Continue to DiskTest?')
                before = heartbeat.read_bytes()
                time.sleep(.08)
                self.assertEqual(heartbeat.read_bytes(), before)
                self.assertNotIn(b'ENGINE:', session[2])
                os.write(session[1], b'\n')
                self.read_until(session, b'Quit the launcher?')
                self.assertNotIn(b'ENGINE:', session[2])
                os.write(session[1], b'n\n')
                # Fresh prompt belongs to the new input epoch.
                session[2].clear()
                self.read_until(session, b'Continue to DiskTest?')
                os.write(session[1], b'y\n')
                result = self.finish(session)
                self.assertIn('ENGINE:[]', result)
                self.assertEqual(heartbeat.read_bytes(), before)

    def test_termination_stops_owned_provider_without_starting_engine(self):
        heartbeat = self.root / 'term-heartbeat'
        worker = self.root / 'term-heartbeat.py'
        worker.write_text("import time\nfrom pathlib import Path\nprint('TERM-PROVIDER-READY',flush=True)\np=Path(%r)\nfor i in range(10000):\n p.write_text(str(i))\n time.sleep(.01)\n" % str(heartbeat))
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                provider = 'function lsblk { ' + shlex.quote(self.python) + ' ' + shlex.quote(str(worker)) + '; }'
                session = self.start(shell, self.program(provider))
                self.read_until(session, b'TERM-PROVIDER-READY')
                os.killpg(os.tcgetpgrp(session[1]), signal.SIGTERM)
                result = self.finish(session, expected=143)
                before = heartbeat.read_bytes()
                time.sleep(.08)
                self.assertEqual(heartbeat.read_bytes(), before)
                self.assertNotIn('ENGINE:', result)

    def test_launcher_failure_before_adoption_has_bounded_gated_child(self):
        manifest = installer.Planner(self.prefix).load('disktest')
        launcher_path = self.prefix / manifest['active_version_directory'] / 'launcher.py'
        launcher_path.write_text("import sys\nif '--check-inventory-custody' in sys.argv:raise SystemExit(0)\nprint('GATED-PID:'+sys.argv[sys.argv.index('--adopt-provider')+1],flush=True)\nraise SystemExit(125)\n")
        # The qualification harness adopts and reaps the deliberately orphaned
        # pre-handshake child; this is test custody, not launcher behavior.
        libc = ctypes.CDLL(None, use_errno=True)
        old = ctypes.c_int()
        self.assertEqual(libc.prctl(37, ctypes.byref(old), 0, 0, 0), 0)
        self.assertEqual(libc.prctl(36, 1, 0, 0, 0), 0)
        try:
            for shell in ('bash', 'zsh'):
                with self.subTest(shell=shell):
                    program = self.program('function lsblk { printf "UNRELEASED-PROVIDER\\n"; }')
                    started = time.monotonic()
                    session = self.start(shell, program)
                    result = self.finish(session, expected=125)
                    self.assertNotIn('UNRELEASED-PROVIDER', result)
                    child_pid = int(re.search(r'GATED-PID:(\d+)', result).group(1))
                    deadline = started + 6.5
                    ended, status = 0, None
                    while time.monotonic() < deadline:
                        ended, status = os.waitpid(child_pid, os.WNOHANG)
                        if ended:
                            break
                        time.sleep(.05)
                    self.assertEqual(ended, child_pid, result)
                    self.assertTrue(os.WIFEXITED(status))
                    self.assertEqual(os.WEXITSTATUS(status), 125)
                    self.assertFalse(list(self.root.glob('disktools-inventory.*')))
                    self.assertLess(time.monotonic() - started, 6.5)
        finally:
            libc.prctl(36, old.value, 0, 0, 0)

    def test_missing_pidfd_support_uses_no_actor_fallback_before_forking_provider(self):
        manifest = installer.Planner(self.prefix).load('disktest')
        custody_path = self.prefix / manifest['active_version_directory'] / 'inventory_custody.py'
        source = custody_path.read_text()
        self.assertIn('def pidfd_open(pid):\n', source)
        custody_path.write_text(source.replace('def pidfd_open(pid):\n',
            'def pidfd_open(pid):\n    raise OSError(errno.ENOSYS, "injected unsupported host")\n', 1))
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                result = self.finish(self.start(shell, self.program(
                    'function lsblk { printf "MUST-NOT-FORK-PROVIDER\\n"; }')))
                self.assertIn('Supervised inventory unavailable', result)
                self.assertIn('ENGINE:[]', result)
                self.assertNotIn('MUST-NOT-FORK-PROVIDER', result)
                self.assertFalse(list(self.root.glob('disktools-inventory.*')))

    def test_cancelling_custody_preflight_does_not_start_provider_or_engine(self):
        manifest = installer.Planner(self.prefix).load('disktest')
        launcher_path = self.prefix / manifest['active_version_directory'] / 'launcher.py'
        ready = self.root / 'preflight-ready.json'
        interrupted = self.root / 'preflight-interrupted'
        # The readiness witness is emitted only after the fixture owns the
        # actual foreground terminal and can receive a real VINTR. An atomic
        # record, rather than file existence alone, identifies the owned actor.
        # Keep Python's normal KeyboardInterrupt semantics and the unchanged
        # five-second shell-exit bound.
        launcher_path.write_text("""import json,os,signal,sys,termios,time
from pathlib import Path
if '--check-inventory-custody' in sys.argv:
 p=Path(%r)
 deadline=time.monotonic()+2
 group=os.getpgrp()
 while os.tcgetpgrp(0)!=group and time.monotonic()<deadline:
  time.sleep(.005)
 tty=termios.tcgetattr(0)
 if os.tcgetpgrp(0)!=group or not tty[3]&termios.ISIG or tty[6][termios.VINTR] not in (3,b'\\x03'):
  raise RuntimeError('fixture has no foreground VINTR delivery')
 if signal.SIGINT in signal.pthread_sigmask(signal.SIG_BLOCK,[]) or signal.getsignal(signal.SIGINT)!=signal.default_int_handler:
  raise RuntimeError('fixture cannot receive Python default SIGINT')
 try:
  q=p.with_suffix('.tmp')
  q.write_text(json.dumps({'pid':os.getpid(),'pgid':group,'sid':os.getsid(0)}))
  os.replace(str(q),str(p))
  time.sleep(20)
 except KeyboardInterrupt:
  Path(%r).write_text('observed KeyboardInterrupt')
  raise
else: print('UNEXPECTED-ENGINE',flush=True)
""" % (str(ready), str(interrupted)))
        for shell in ('bash', 'zsh'):
            with self.subTest(shell=shell):
                ready.unlink(missing_ok=True)
                interrupted.unlink(missing_ok=True)
                session = self.start(shell, self.program('function lsblk { printf "UNEXPECTED-PROVIDER\\n"; }'))
                deadline = time.monotonic() + 3
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists(), "preflight never reached foreground readiness")
                observed = json.loads(ready.read_text())
                self.assertEqual(observed['sid'], session[0].pid)
                self.assertEqual(os.getpgid(observed['pid']), observed['pgid'])
                self.assertEqual(os.tcgetpgrp(session[1]), observed['pgid'])
                self.assertFalse(interrupted.exists())
                os.write(session[1], b'\x03')
                result = self.finish(session, expected=130)
                self.assertEqual(interrupted.read_text(), "observed KeyboardInterrupt")
                self.assertFalse(Path('/proc', str(observed['pid'])).exists())
                self.assertNotIn('UNEXPECTED-', result)
                self.assertFalse(list(self.root.glob('disktools-inventory.*')))


if __name__ == '__main__':
    unittest.main()
