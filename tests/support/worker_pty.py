"""Shared worker pty fixtures. Test cases own the expected outcomes."""
from support.paths import ROOT
import contextlib
import fcntl
import struct
import termios
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import subprocess
import signal
import sys
import tempfile
import time
import unittest
from disktest import constants


WORKER_READY = re.compile(r'\r\n(?:  \| | {2}| {6})?WORKER_READY (\d+)')

class PtySession:
    def __init__(self, testcase, mode='worker', duration=1.1, timeout=0, setup='', worker_setup='', lock=False, point=False, native='', color='never', cli_yes=False, columns=80, rows=50, controlled_release=False):
        self.test = testcase
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.worker = self.path / 'worker.py'
        self.counter = self.path / 'counter'
        self.release_marker = self.path / 'released' if controlled_release else None
        if controlled_release and (native or point or mode != 'boundary'):
            raise ValueError('Explicit fixture release is only for the continuing Python boundary worker')
        release_setup = "release=pathlib.Path(%r)\n" % str(self.release_marker) if controlled_release else ""
        condition = "time.monotonic()<end and not release.exists()" if controlled_release else "time.monotonic()<end"
        release_check = "if not release.exists(): raise SystemExit(2)\n" if controlled_release else ""
        self.worker.write_text("import os,signal,time,pathlib\n" + worker_setup + "\n" +
            "counter=pathlib.Path(%r)\n" % str(self.counter) +
            "pending=counter.with_name('counter.pending')\n"
            "def publish_count(count):\n pending.write_text(str(count))\n os.replace(str(pending),str(counter))\n"
            # A reader must see either the previous or the new complete
            # snapshot, including when SIGSTOP lands during publication.
            "publish_count(0)\n" +
            "print('WORKER_READY %s' % os.getpid(),flush=True)\n" +
            "end=time.monotonic()+%r\n" % duration + release_setup +
            "count=0\nwhile %s:\n count+=1\n publish_count(count)\n time.sleep(.025)\n" % condition + release_check +
            "print('WORKER_DONE %s' % os.getpid(),flush=True)\n")
        runner_argv = [sys.executable,str(self.worker)]
        self.target = self.path / 'native.img'
        if native in ('dd', 'dd_direct', 'dd_read_stall'):
            dd_path = shutil.which('dd', path=constants.SAFE_PATH)
            version = subprocess.run([dd_path, '--version'], capture_output=True, text=True, timeout=5) if dd_path else None
            if version is None or version.returncode or re.match(r'dd \((?:GNU )?coreutils\) [0-9]',version.stdout) is None:
                self.temp.cleanup()
                raise unittest.SkipTest('Native GNU dd is unavailable')
            self.target.write_bytes(b'')
            if native == 'dd_direct':
                # Small blocks make actual native progress observable without
                # replacing the command, fabricating counts or accessing disks.
                runner_argv = [dd_path, 'if=/dev/zero', 'of='+str(self.target),
                              'bs=1', 'count=8388608', 'iflag=count_bytes',
                              'conv=fdatasync,nocreat', 'status=progress']
                setup += '\nimport threading,time\ndef ready():\n while r.active is None: time.sleep(.005)\n print("WORKER_READY %s" % r.active.pid,flush=True)\nthreading.Thread(target=ready,daemon=True).start()\n'
            else:
                fifo = self.path / 'slow-input'
                os.mkfifo(str(fifo))
                native_args = [dd_path, 'if='+str(fifo), 'of='+str(self.target),
                               'bs=64K', 'count=128', 'iflag=fullblock',
                               'conv=fdatasync,nocreat', 'status=progress']
                producer = "def produce():\n try:\n  with open(%r,'wb',buffering=0) as stream:\n   for _ in range(128):\n    stream.write(bytes(65536));time.sleep(.02)\n except BrokenPipeError: pass\n" % str(fifo)
                if native == 'dd_read_stall':
                    self.target.write_bytes(b'\xa5' * 8388608)
                    native_args = [dd_path, 'if='+str(fifo), 'of=/dev/null',
                                   'bs=64K', 'count=8388608', 'iflag=fullblock,count_bytes', 'status=progress']
                    self.worker = self.path / 'dd'
                    producer = "def produce():\n try:\n  with open(%r,'rb') as source,open(%r,'wb',buffering=0) as stream:\n   for index in range(128):\n    if index == 64: time.sleep(17)\n    stream.write(source.read(65536));time.sleep(.02)\n except BrokenPipeError: pass\n" % (str(self.target), str(fifo))
                self.worker.write_text('#!' + sys.executable + "\nimport os,subprocess,threading,time\n" + producer +
                    # Spawn before starting the producer thread; do not execute
                    # Python between fork and exec in a multithreaded process.
                    "child=subprocess.Popen(%r)\n" % native_args +
                    "threading.Thread(target=produce,daemon=True).start()\n" +
                    "print('WORKER_READY %s' % os.getpid(),flush=True)\nraise SystemExit(child.wait())\n")
                if native == 'dd_read_stall':
                    self.worker.chmod(0o700)
                    runner_argv = [str(self.worker)] + native_args[1:]
        elif native in ('fio', 'fio_stream'):
            toolroot = Path(os.environ.get('DISKTEST_NATIVE_TOOL_ROOT', str(ROOT.parent / 'tooling/native_tools')))
            private = toolroot / 'usr/bin/fio'
            tool = str(private) if private.exists() else shutil.which('fio', path=constants.SAFE_PATH)
            env = dict(PATH=constants.SAFE_PATH, LC_ALL='C')
            if private.exists():
                env['LD_LIBRARY_PATH'] = str(toolroot/'usr/lib/x86_64-linux-gnu')+':'+str(toolroot/'usr/lib/x86_64-linux-gnu/ceph')
            version = subprocess.run([tool,'--version'],capture_output=True,text=True,env=env,timeout=5) if tool else None
            help_result = subprocess.run([tool,'--help'],capture_output=True,text=True,env=env,timeout=5) if version is not None and not version.returncode and version.stdout.startswith('fio-') else None
            if help_result is None or help_result.returncode or '--status-interval' not in help_result.stdout:
                self.temp.cleanup()
                raise unittest.SkipTest('Native Flexible I/O Tester with status-interval is unavailable')
            self.target.write_bytes(b'\xa5' * (8 * 1024 * 1024))
            args = [str(tool),'--name=disktest-pty-read','--filename='+str(self.target),
                    '--rw=read','--readonly','--thread=1','--ioengine=psync','--iodepth=1',
                    '--size=8388608','--bs=64K','--rate=2M','--direct=0','--output-format=json',
                    '--status-interval=1','--eta=never']
            self.worker.write_text('import os\nprint("WORKER_READY %%s" %% os.getpid(),flush=True)\nos.execve(%r,%r,%r)\n' % (str(tool),args,env))
            if native == 'fio_stream':
                self.worker = self.path / 'fio'
                self.worker.write_text('#!'+sys.executable+'\nimport os\nos.execve(%r,%r,%r)\n' % (str(tool),args,env))
                self.worker.chmod(0o700)
                runner_argv = [str(self.worker)] + args[1:]
                setup = 'import threading,time\ndef ready():\n while r.active is None: time.sleep(.005)\n print("WORKER_READY %s" % r.active.pid,flush=True)\nthreading.Thread(target=ready,daemon=True).start()\nr.capture_limit=16384\n'+setup

        code = "\n".join([
            'import sys,importlib.util,dataclasses,json,contextlib',
            'sys.path.insert(0,%r);sys.path.insert(0,%r);import runtime_fixture as d' % (str(ROOT),str(ROOT / 'tests')),
            'r=d.Runner(d.UI(%r,output="verbose"),heartbeat=.2)' % color,
            'r.process_model=lambda argv: d.command_process_model(argv) if d.Path(argv[0]).name in d.NATIVE_PROCESS_MODELS else "same-session"',
            'r.ui.output="verbose";r.interactive=True;r.pause_mode=%r;r.operation_label="Disposable test worker";r.target_label="REGULAR-FILE-FIXTURE"' % mode,
            'r.cancel_grace=.25;r.kill_grace=.6',
            'r.resume_check=lambda: print("RESUME_CHECK_OK",flush=True)',
            setup,
            'lock=d.Ownership("fixture", %r, require_root=False) if %r else contextlib.nullcontext()' % (str(self.path / 'locks'), lock),
            'with lock:',
            ' if %r: r.pass_fds=[lock.fd]' % lock,
            (' result=r.pause_point("Autonomous firmware wait",autonomous=True)\n print("POINT_RESULT",result,flush=True)' if point else
             ' try:\n  result=r.run(%r,timeout=%r)\n except d.CheckError as exc:\n  result=getattr(exc,"command_result",None)\n  if result is None: raise\n  print("CONTROL_STOP "+str(exc),flush=True)\n print("FINAL_RESULT "+json.dumps(dataclasses.asdict(result)),flush=True)' % (runner_argv, timeout)),
        ])
        if cli_yes:
            # Exercise actual argument parsing/main setup/Execution configuration
            # through a TTY, replacing only hardware work with a disposable child.
            code = code[:code.index('with lock:')] + '\n'.join([
                'def controlled_execute(device,config,sim,probe,ui):',
                ' assert not config.interactive, "--yes unexpectedly opened wizard"',
                ' assert sim.interactive, "main disabled interrupt UI with --yes"',
                ' r.simulated=True',
                ' d.Execution(device,config,r,probe,ui)',
                ' assert r.interactive, "Execution disabled interrupt UI with --yes"',
                ' r.pause_mode="worker";r.tick_check=None;r.resume_check=lambda: print("RESUME_CHECK_OK",flush=True)',
                ' result=r.run(%r,timeout=%r)' % (runner_argv,timeout),
                ' print("FINAL_RESULT "+json.dumps(dataclasses.asdict(result)),flush=True)',
                ' return d.Outcome(verdict="INCOMPLETE")',
                'from disktest import execution_flow; execution_flow.execute=controlled_execute',
                'raise SystemExit(d.main(["--simulate","sata-hdd","--yes","--job-checked","--allow-destructive","--no-log","--output","verbose","--color","never"]))',
            ])
        pid, fd = pty.fork()
        if pid == 0:
            fcntl.ioctl(0,termios.TIOCSWINSZ,struct.pack("HHHH",rows,columns,0,0))
            os.execve(sys.executable,[sys.executable,'-c',code],dict(os.environ,TERM='xterm-256color',PYTHONPATH=''))
        self.pid, self.fd, self.buffer, self.reaped = pid, fd, b'', False
        self.worker_pid = None

    def drain(self, deadline=.1):
        end=time.monotonic()+deadline
        while time.monotonic()<end:
            ready,_,_=select.select([self.fd],[],[],min(.05,max(0,end-time.monotonic())))
            if not ready: continue
            try: chunk=os.read(self.fd,65536)
            except OSError: return
            if not chunk: return
            self.buffer+=chunk

    def wait_for_counter_advance(self, deadline=3):
        """Require real progress while the continuing fixture is still held."""
        end = time.monotonic() + deadline
        first = int(self.counter.read_text())
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                self.test.fail('No continuing worker progress beyond %d before deadline' % first)
            self.drain(min(.05, remaining))
            current = int(self.counter.read_text())
            self.test.assertGreaterEqual(current, first, 'Continuing worker counter went backwards')
            if current > first and time.monotonic() <= end:
                self.test.assertNotIn('FINAL_RESULT ', self.text, 'Worker finished before progress check')
                return first, current

    def wait(self, token, deadline=8, after=None):
        # Later input generations deliberately discard queued answers. Wait for
        # the new prompt after an observed refresh, not a previous prompt or
        # the message announcing a refresh before its reset has completed.
        end=time.monotonic()+deadline
        while time.monotonic()<end:
            output = self.text
            marker = output.rfind(after) if after is not None else 0
            if marker >= 0 and token in output[marker+(len(after) if after is not None else 0):]:
                return
            self.drain(.05)
        self.test.fail('Missing %r in PTY output:\n%s' % (token,self.text))

    @property
    def text(self): return self.buffer.decode('utf-8','replace')

    def ready(self):
        deadline = time.monotonic() + 8
        match = None
        while time.monotonic() < deadline:
            # Terminal mode restoration is a nonprinting CSI sequence; it
            # must not hide the independently printed worker PID marker.
            plain = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', self.text)
            match = WORKER_READY.search(plain)
            if match:
                break
            self.drain(.05)
        self.test.assertIsNotNone(match, self.text)
        self.worker_pid=int(match.group(1))
        return self.worker_pid

    def interrupt(self): os.write(self.fd,b'\x03')
    def answer(self,text): os.write(self.fd,text.encode()+b'\n')

    def result(self):
        self.wait('FINAL_RESULT ')
        self.drain(.05)
        match=re.search(r'(?:^|\r?\n)FINAL_RESULT (\{[^\r\n]*\})',self.text)
        self.test.assertIsNotNone(match,self.text)
        return json.loads(match.group(1))

    def close(self):
        if self.worker_pid:
            with contextlib.suppress(ProcessLookupError): os.killpg(self.worker_pid,signal.SIGKILL)
        if not self.reaped:
            found,status=os.waitpid(self.pid,os.WNOHANG)
            if not found:
                with contextlib.suppress(ProcessLookupError): os.kill(self.pid,signal.SIGTERM)
                end=time.monotonic()+2
                while time.monotonic()<end:
                    found,status=os.waitpid(self.pid,os.WNOHANG)
                    if found: break
                    self.drain(.05)
                if not found:
                    with contextlib.suppress(ProcessLookupError): os.kill(self.pid,signal.SIGKILL)
                    os.waitpid(self.pid,0)
            self.reaped=True
        os.close(self.fd)
        self.temp.cleanup()
