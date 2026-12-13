"""Shared control pty fixtures. Test cases own the expected outcomes."""
from support.paths import ROOT
import contextlib
import fcntl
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
