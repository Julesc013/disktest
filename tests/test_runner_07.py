"""Real PTY/process supervision checks; disposable workers, never disk devices."""
import contextlib
import dataclasses
import fcntl
import struct
import termios
import importlib.util
import io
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
from runner_fixtures import fixture_runner
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from disktest_core import command_builders
from disktest_core import command_output
from disktest_core import constants
from disktest_core import models
from disktest_core import ownership_locks
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import terminal_ui

# One live worker marker, whether emitted by the independent fixture or
# the earlier/current human native projection.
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
                'from disktest_core import execution_flow; execution_flow.execute=controlled_execute',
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


class InterruptPTYTests(unittest.TestCase):
    def session(self,**kw):
        s=PtySession(self,**kw);self.addCleanup(s.close);return s

    def test_counter_publishes_complete_monotonic_snapshots(self):
        s = self.session(mode='boundary', duration=1)
        s.ready()
        previous = int(s.counter.read_text())
        initial = previous
        attempts = 0
        end = time.monotonic() + .65
        while time.monotonic() < end:
            count = s.counter.read_text()
            self.assertRegex(count, r'^[0-9]+$')
            current = int(count)
            self.assertGreaterEqual(current, previous)
            previous = current
            attempts += 1
            s.drain(.003)
        self.assertGreater(attempts, 1)
        self.assertGreater(previous, initial)
        result = s.result()
        self.assertEqual(result['returncode'], 0)
        self.assertFalse(result['interrupted'])

    def test_resume_keeps_same_pid_progress_and_ownership(self):
        s=self.session(duration=1.3,lock=True)
        pid=s.ready();s.interrupt();s.wait('Worker state: paused')
        count=s.counter.read_text();s.drain(.2)
        self.assertEqual(s.counter.read_text(),count,'Worker progressed while confirmed stopped')
        with self.assertRaises(runtime_errors.CheckError):
            ownership_locks.Ownership('fixture',str(s.path/'locks'),require_root=False).acquire()
        s.answer('r');result=s.result()
        self.assertEqual(result['returncode'],0)
        self.assertFalse(result['interrupted'])
        self.assertFalse(result['skipped'])
        self.assertTrue(result['pause_requested'])
        self.assertGreaterEqual(result['pause_seconds'],.15)
        self.assertIn('WORKER_DONE %s' % pid,result['stdout'])
        self.assertIn('RESUME_CHECK_OK',s.text)
        self.assertEqual(len(WORKER_READY.findall(s.text)),1)

    def test_skip_waits_for_exit_and_cannot_be_a_success(self):
        s=self.session(duration=15);pid=s.ready();s.interrupt();s.wait('Worker state: paused');s.answer('s')
        result=s.result();self.assertTrue(result['skipped']);self.assertTrue(result['interrupted'])
        self.assertFalse(process_supervision.owned_group_states(pid))
        self.assertNotIn('WORKER_DONE',result['stdout'])

    def test_native_dd_regular_file_pause_resume_and_persistence(self):
        s=self.session(native='dd',timeout=12);s.ready()
        # Wait for actual data transfer before interrupting the supervisor.
        end=time.monotonic()+3
        while s.target.stat().st_size < 65536 and time.monotonic()<end: s.drain(.03)
        self.assertGreaterEqual(s.target.stat().st_size,65536)
        s.interrupt();s.wait('Worker state: paused');s.drain(.15);s.answer('r')
        result=s.result();self.assertEqual(result['returncode'],0)
        self.assertFalse(result['interrupted']);self.assertGreater(result['pause_seconds'],.1)
        self.assertEqual(s.target.stat().st_size,8*1024*1024)
        self.assertEqual(s.target.read_bytes(),bytes(8*1024*1024))
        self.assertIn('8388608 bytes',result['stderr'])

    def test_native_fio_read_pause_resume_exact_coverage(self):
        s=self.session(native='fio',timeout=15);s.ready();s.wait('"jobs"')
        s.interrupt();s.wait('Worker state: paused');s.drain(.15);s.answer('r')
        result=s.result();self.assertEqual(result['returncode'],0)
        self.assertFalse(result['interrupted'])
        decoder=json.JSONDecoder();text=result['stdout'];documents=[]
        for match in re.finditer(r'(?m)^\{',text):
            try: obj,_=decoder.raw_decode(text[match.start():])
            except ValueError: continue
            if isinstance(obj,dict) and 'jobs' in obj: documents.append(obj)
        self.assertGreaterEqual(len(documents),2)
        final=documents[-1]['jobs'][0]
        self.assertEqual(final['error'],0)
        self.assertEqual(final['read']['io_bytes'],8*1024*1024)
        self.assertEqual(final['write']['io_bytes'],0)
        self.assertEqual(s.target.read_bytes(),b'\xa5'*(8*1024*1024))

    def test_native_fio_stream_live_progress_and_bounded_final_document(self):
        s=self.session(native='fio_stream',timeout=15);s.ready();s.wait('ETA')
        s.interrupt();s.wait('Worker state: paused');s.drain(.15);s.answer('r')
        result=s.result();self.assertEqual(result['returncode'],0)
        self.assertFalse(result['truncated']);self.assertFalse(result['interrupted'])
        self.assertGreaterEqual(result['progress_frames_omitted'],1)
        self.assertLess(len(result['stdout']),16384)
        final=command_output.parse_fio_result(models.CommandResult(**result))
        self.assertEqual(command_builders.fio_coverage(final,8388608,'read'),(8388608,0))
        self.assertEqual(s.target.read_bytes(),b'\xa5'*8388608)

    def test_cancel_stopped_worker_is_continued_only_to_terminate(self):
        s=self.session(duration=15);pid=s.ready();s.interrupt();s.wait('Worker state: paused');s.answer('c')
        s.wait('Quit this run?');s.answer('yes')
        result=s.result();self.assertTrue(result['interrupted']);self.assertFalse(result['skipped'])
        self.assertFalse(process_supervision.owned_group_states(pid))

    def test_repeated_ctrl_c_keeps_menu_and_worker(self):
        s=self.session(duration=1);s.ready();s.interrupt();s.wait('Worker state: paused');s.interrupt();s.wait('Resume this run', after='Still paused.')
        self.assertNotIn('Cancel requested',s.text)
        s.answer('yes');self.assertFalse(s.result()['interrupted'])

    def test_quiet_probe_pause_menu_remains_visible(self):
        s=self.session(mode='boundary',duration=.5,setup='r.ui.quiet_depth=1')
        # Quiet probing suppresses normal native output; startup argv already
        # identifies the fixture. Trigger only after the worker has started.
        end=time.monotonic()+3
        while not s.counter.exists() and time.monotonic()<end: s.drain(.02)
        self.assertTrue(s.counter.exists())
        s.interrupt();s.wait('Resume this run');s.wait('> No [n] <');s.answer('r');result=s.result()
        self.assertFalse(result['interrupted'])

    def test_metadata_pause_allows_command_to_finish_then_holds_result(self):
        s=self.session(mode='boundary',duration=.5);s.ready();s.interrupt();s.wait('Pause requested');s.wait('Worker state: completed')
        self.assertNotIn('FINAL_RESULT',s.text)
        self.assertNotIn('Worker state: paused',s.text)
        s.answer('r');result=s.result();self.assertEqual(result['returncode'],0);self.assertFalse(result['interrupted'])

    def test_actual_cli_yes_still_pauses_in_attached_terminal(self):
        s=self.session(cli_yes=True,duration=.9);s.ready();s.interrupt();s.wait('Worker state: paused');s.answer('r')
        result=s.result();self.assertFalse(result['interrupted'])
        self.assertTrue(result['pause_requested']);self.assertIn('RESUME_CHECK_OK',s.text)

    def test_queued_log_pause_before_launch_preserves_deadline(self):
        s=self.session(duration=.3,timeout=.6,setup='d.CONTROL_MAILBOX.request_pause()')
        s.wait('Before command launch');s.drain(.8);s.answer('r');s.ready();result=s.result()
        self.assertFalse(result['timed_out']);self.assertGreater(result['pause_seconds'],.7)

    def test_deadline_excludes_confirmed_pause_time(self):
        s=self.session(duration=.75,timeout=1.4);s.ready();s.interrupt();s.wait('Worker state: paused');s.drain(1)
        s.answer('r');result=s.result();self.assertFalse(result['timed_out']);self.assertGreater(result['pause_seconds'],.8)

    def test_resume_identity_failure_cancels_instead_of_resume(self):
        setup='def reject(): raise d.TargetStateStop("identity-changed","target instance changed")\nr.resume_check=reject'
        s=self.session(duration=15,setup=setup);s.ready();s.interrupt();s.wait('Worker state: paused');s.answer('r')
        result=s.result();self.assertTrue(result['interrupted']);self.assertIn('target instance changed',s.text)
        self.assertEqual(result['stop_kind'],'identity-changed')
        self.assertNotIn('Resuming the same worker',s.text)

    def test_sigterm_in_menu_cancels_without_an_answer(self):
        s=self.session(duration=15);s.ready();s.interrupt();s.wait('Worker state: paused');os.kill(s.pid,signal.SIGTERM)
        self.assertTrue(s.result()['interrupted'])

    def test_eof_in_menu_cancels(self):
        s=self.session(duration=15);s.ready();s.interrupt();s.wait('Worker state: paused');os.write(s.fd,b'\x04')
        self.assertTrue(s.result()['interrupted'])

    def test_invalid_choice_reprompts_without_restarting(self):
        s=self.session(duration=.8);s.ready();s.interrupt();s.wait('Worker state: paused');s.answer('nonsense')
        s.wait('Resume this run', after='Choose a displayed action.');s.answer('r');self.assertEqual(s.result()['returncode'],0)
        self.assertEqual(len(WORKER_READY.findall(s.text)),1)

    def test_sigterm_outside_menu_cancels_no_prompt(self):
        s=self.session(duration=15);s.ready();os.kill(s.pid,signal.SIGTERM)
        result=s.result();self.assertTrue(result['interrupted']);self.assertNotIn('Resume this run',s.text)

    def test_firmware_boundary_explicitly_does_not_claim_pause(self):
        s=self.session(point=True);s.wait('Firmware activity continues.');s.wait('Resume this run');s.interrupt();s.wait('Resume this run', after='Control remains open; refreshing observed status.');s.answer('r');s.wait('POINT_RESULT')
        self.assertIn('RESUME_CHECK_OK',s.text)

    def test_kernel_blocked_observation_never_claims_paused(self):
        setup='from disktest_core import process_supervision\noriginal_states=process_supervision.owned_group_states\ndef blocked(pgid):\n states=original_states(pgid)\n return ["D"] if states else []\nprocess_supervision.owned_group_states=blocked'
        s=self.session(duration=15,setup=setup);s.ready();s.interrupt();s.wait('Worker state: kernel-blocked')
        self.assertNotIn('Worker state: paused',s.text)
        s.answer('c');s.wait('Quit this run?');s.answer('yes');self.assertTrue(s.result()['interrupted'])

    def test_output_is_drained_while_boundary_menu_is_open(self):
        setup='print("DRAIN_EVIDENCE " + "x"*200000,flush=True)'
        s=self.session(mode='boundary',duration=.3,worker_setup=setup)
        s.ready();s.interrupt();s.wait('Worker state: completed')
        s.answer('r');result=s.result()
        self.assertEqual(result['returncode'],0)
        self.assertIn('DRAIN_EVIDENCE ',result['stdout'])
        self.assertGreater(len(result['stdout']),200000)

    def test_owned_term_ignoring_worker_escalates_and_is_reaped(self):
        s=self.session(duration=15,worker_setup='signal.signal(signal.SIGINT,signal.SIG_IGN)\nsignal.signal(signal.SIGTERM,signal.SIG_IGN)')
        pid=s.ready();os.kill(s.pid,signal.SIGTERM);result=s.result()
        self.assertEqual(result['returncode'],-signal.SIGKILL)
        self.assertFalse(process_supervision.owned_group_states(pid));self.assertIn('SIGKILL requested',s.text)


class RunnerSafetyTests(unittest.TestCase):
    def test_command_result_defaults_remain_compatible(self):
        r=models.CommandResult(['fixture'],0)
        self.assertFalse(r.skipped);self.assertFalse(r.pause_requested);self.assertEqual(r.pause_seconds,0)

    def test_noninteractive_sigint_cancels_without_prompt(self):
        ui=terminal_ui.UI('never',io.StringIO(),output='verbose');runner=fixture_runner(ui,heartbeat=0)
        code='import os,signal,time; print("ready",flush=True); os.kill(os.getppid(),signal.SIGINT); time.sleep(5)'
        result=runner.run([sys.executable,'-c',code])
        self.assertTrue(result.interrupted);self.assertNotIn('Resume this run',ui.stream.getvalue())

    def test_callback_failure_stops_worker_and_latches(self):
        runner=fixture_runner(terminal_ui.UI('never',io.StringIO(),output='verbose'),heartbeat=0)
        def fail(): raise runtime_errors.CheckError('synthetic temperature limit')
        runner.tick_interval=.1;runner.tick_check=fail
        with self.assertRaises(runtime_errors.CheckError): runner.run([sys.executable,'-c','import time; time.sleep(10)'])
        self.assertIsNone(runner.active)
        with self.assertRaises(runtime_errors.CheckError): runner.run([sys.executable,'-c','pass'])

    def test_nested_command_is_refused(self):
        runner=fixture_runner(terminal_ui.UI('never',io.StringIO()))
        runner.active=mock.Mock(pid=123)
        with self.assertRaises(runtime_errors.CheckError): runner.run([sys.executable,'-c','pass'])

    def test_live_descendant_with_closed_output_remains_supervised(self):
        runner=fixture_runner(terminal_ui.UI('never',io.StringIO()),heartbeat=0)
        # The leader exits immediately. The descendant closes both output pipes,
        # so EOF alone must not release ownership while that process is live.
        code='import os,time; child=os.fork(); (os.close(1),os.close(2),time.sleep(.35),os._exit(0)) if child==0 else os._exit(0)'
        started=time.monotonic();result=runner.run([sys.executable,'-c',code])
        self.assertEqual(result.returncode,0)
        self.assertGreaterEqual(time.monotonic()-started,.3)

    def test_pause_point_rejects_noninteractive_without_wait(self):
        runner=fixture_runner(terminal_ui.UI('never',io.StringIO()))
        with self.assertRaises(runtime_errors.Cancelled): runner.pause_point('synthetic')

    def test_zero_terminal_dimensions_fall_back_to_readable_width(self):
        stream=mock.Mock();stream.isatty.return_value=True;stream.fileno.return_value=1
        with mock.patch.object(os,'get_terminal_size',return_value=os.terminal_size((0,0))):
            ui=terminal_ui.UI('never',stream)
        self.assertEqual(ui.width,80);self.assertEqual(ui.height,24)

    def test_environment_injection_is_not_inherited(self):
        runner=fixture_runner(terminal_ui.UI('never',io.StringIO()),heartbeat=0)
        with mock.patch.dict(os.environ,{'PYTHONPATH':'/SYNTHETIC-UNTRUSTED','LD_PRELOAD':'/does/not/exist','BASH_ENV':'/does/not/exist'}):
            result=runner.run([sys.executable,'-c','import os;print([k for k in ("PYTHONPATH","LD_PRELOAD","BASH_ENV") if k in os.environ])'])
        self.assertEqual(result.returncode,0);self.assertEqual(result.stdout.strip(),'[]')


class FioFramesTests(unittest.TestCase):
    @staticmethod
    def frame(n=4096):
        return json.dumps({'jobs':[{'error':0,'read':{'io_bytes':n},'write':{'io_bytes':0}}]})

    def test_every_small_chunk_boundary_preserves_final_document(self):
        data=self.frame(1)+'\n'+self.frame(4096)+'\n'
        for width in range(1,32):
            parser=command_output.FioJSONStream()
            for i in range(0,len(data),width):parser.feed(data[i:i+width])
            self.assertEqual(parser.finish()['jobs'][0]['read']['io_bytes'],4096)
            self.assertEqual(parser.frames,2)

    def test_nonempty_trailing_partial_cannot_be_a_terminal_result(self):
        parser=command_output.FioJSONStream();parser.feed(self.frame()+'\n{"jobs":[')
        with self.assertRaises(runtime_errors.CheckError):parser.finish()

    def test_interrupt_timeout_nonzero_skip_and_truncation_reject_full_snapshot(self):
        for changes in ({'interrupted':True},{'timed_out':True},{'returncode':1},{'skipped':True},{'truncated':True}):
            result=models.CommandResult(['fio'],0,self.frame())
            for key,value in changes.items():setattr(result,key,value)
            with self.subTest(changes=changes),self.assertRaises(runtime_errors.CheckError):command_output.parse_fio_result(result)

    def test_zero_exit_with_short_last_snapshot_fails_coverage(self):
        obj=command_output.parse_fio_result(models.CommandResult(['fio'],0,self.frame(1024)))
        with self.assertRaises(runtime_errors.CheckError):command_builders.fio_coverage(obj,4096,'read')

    def test_valid_frames_are_not_summed_as_coverage(self):
        obj=command_output.parse_fio_result(models.CommandResult(['fio'],0,self.frame(2048)+'\n'+self.frame(2048)))
        with self.assertRaises(runtime_errors.CheckError):command_builders.fio_coverage(obj,4096,'read')

    def test_ambiguous_or_nonjson_document_is_rejected(self):
        for value in ('noise'+self.frame(),'{"jobs":[],"jobs":[{}]}','{"jobs":[{"value":NaN}]}','{"jobs":[{"value":1e999}]}'):
            with self.subTest(value=value):
                parser=command_output.FioJSONStream();parser.feed(value)
                with self.assertRaises(runtime_errors.CheckError):parser.finish()

    def test_empty_intermediate_jobs_can_precede_complete_final(self):
        parser=command_output.FioJSONStream();parser.feed('{"jobs":[]}'+self.frame())
        self.assertEqual(parser.finish()['jobs'][0]['read']['io_bytes'],4096)
        with self.assertRaises(runtime_errors.CheckError):command_output.parse_fio_result(models.CommandResult(['fio'],0,'{"jobs":[]}'))

    def test_quotes_braces_and_unicode_in_json_are_not_frame_boundaries(self):
        data=json.loads(self.frame());data['jobname']='quoted } \" { Ω'
        parser=command_output.FioJSONStream();parser.feed(json.dumps(data));self.assertEqual(parser.finish(),data)

    def test_partial_oversized_document_has_bounded_buffer(self):
        parser=command_output.FioJSONStream(limit=128);parser.feed('{"jobs":["'+'x'*10000)
        self.assertLessEqual(len(parser.buffer),128)
        with self.assertRaises(runtime_errors.CheckError):parser.finish()

    def test_long_whitespace_stream_does_not_accumulate(self):
        parser=command_output.FioJSONStream()
        for _ in range(100):parser.feed(' '*4096)
        self.assertEqual(parser.buffer,'')

    def test_streaming_runner_retains_final_without_false_truncation(self):
        with tempfile.TemporaryDirectory() as directory:
            executable=Path(directory)/'fio'
            executable.write_text('#!'+sys.executable+'\nimport json\nfor i in range(100): print(json.dumps({"jobs":[{"error":0,"read":{"io_bytes":4096 if i==99 else i},"write":{"io_bytes":0}}]}),flush=True)\n')
            executable.chmod(0o700)
            runner=fixture_runner(terminal_ui.UI('never',io.StringIO()),heartbeat=0)
            runner.capture_limit=256
            result=runner.run([str(executable),'--output-format=json','--rw=read','--size=4096','--readonly','--thread=1','--filename=/SYNTHETIC-ONLY'])
            self.assertEqual(result.returncode,0)
            self.assertFalse(result.truncated)
            self.assertEqual(result.progress_frames_omitted,99)
            self.assertLess(len(result.stdout),256)
            self.assertEqual(command_builders.fio_coverage(command_output.parse_fio_result(result),4096,'read'),(4096,0))

    def test_streaming_runner_keeps_malformed_tail_and_stderr_truncation_invalid(self):
        for payload in ('print(\'{"jobs":[\')','import sys;print("E"*4096,file=sys.stderr)'):
            with self.subTest(payload=payload),tempfile.TemporaryDirectory() as directory:
                executable=Path(directory)/'fio'
                executable.write_text('#!'+sys.executable+'\nprint('+repr(self.frame())+')\n'+payload+'\n')
                executable.chmod(0o700)
                runner=fixture_runner(terminal_ui.UI('never',io.StringIO()),heartbeat=0);runner.capture_limit=256
                result=runner.run([str(executable),'--output-format=json','--rw=read','--size=4096','--readonly','--thread=1','--filename=/SYNTHETIC-ONLY'])
                with self.assertRaises(runtime_errors.CheckError):command_output.parse_fio_result(result)


if __name__=='__main__': unittest.main()
