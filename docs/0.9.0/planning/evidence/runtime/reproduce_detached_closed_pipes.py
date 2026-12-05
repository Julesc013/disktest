#!/usr/bin/env python3
"""Exercise unchanged Runner containment using only disposable regular files.

This is a deliberately constructed process topology, not a claim that fio closes
its output pipes in this manner. The same-group control and detached case both
close stdout/stderr in the child. Only the detached case calls setsid().
"""
import contextlib
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
REPO = Path(os.environ['DISKTEST_REPO']).resolve()
sys.path.insert(0, str(REPO / 'tests'))
from test_foundation import dc


def state(pid):
    try:
        text = (Path('/proc') / str(pid) / 'stat').read_text()
    except FileNotFoundError:
        return None
    fields = text[text.rfind(')') + 2:].split()
    return dict(pid=pid, state=fields[0], ppid=int(fields[1]),
                pgid=int(fields[2]), sid=int(fields[3]), start_ticks=int(fields[19]))


def alive(record):
    return record is not None and record['state'] not in ('Z', 'X')


def run_case(detach):
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='closed-pipes-') as temporary:
        folder = Path(temporary)
        fixture = folder / 'ordinary.bin'
        fixture.write_bytes(b'x' * 4096)
        record_path = folder / 'child.json'
        heartbeat = folder / 'reads.txt'
        source = '''import json, os, time
from pathlib import Path
pid = os.fork()
if pid:
    end = time.monotonic() + 2
    while not Path(%r).exists() and time.monotonic() < end:
        time.sleep(.005)
    if not Path(%r).exists():
        os._exit(12)
    print('leader completed', flush=True)
    os._exit(0)
if %r:
    os.setsid()
os.close(1)
os.close(2)
raw = Path('/proc/self/stat').read_text()
fields = raw[raw.rfind(')') + 2:].split()
Path(%r).write_text(json.dumps({'pid':os.getpid(), 'ppid':os.getppid(),
    'pgid':os.getpgrp(), 'sid':os.getsid(0), 'start_ticks':int(fields[19])}))
fd = os.open(%r, os.O_RDONLY)
out = os.open(%r, os.O_CREAT|os.O_WRONLY|os.O_APPEND, 0o600)
end = time.monotonic() + 1.2
while time.monotonic() < end:
    os.pread(fd, 4096, 0)
    os.write(out, b'x')
    time.sleep(.02)
os.close(out)
os.close(fd)
os._exit(0)
''' % (str(record_path), str(record_path), detach, str(record_path), str(fixture), str(heartbeat))
        logs = {key: io.StringIO() for key in ('stdout', 'stderr', 'ui')}
        runner = dc.Runner(dc.UI('never', logs['ui']), heartbeat=.1)
        runner.cancel_grace = .1
        runner.kill_grace = .2
        child = None
        try:
            with contextlib.redirect_stdout(logs['stdout']), contextlib.redirect_stderr(logs['stderr']):
                result = runner.run([sys.executable, '-B', '-c', source], timeout=3)
                child = json.loads(record_path.read_text())
                observed = state(child['pid'])
                runner_state = runner.state
                before = heartbeat.stat().st_size
                # A second supported launch is accepted after alleged quiescence.
                next_result = runner.run([sys.executable, '-B', '-c', 'import time; time.sleep(.2); print("second command completed")'], timeout=2)
                after = heartbeat.stat().st_size
            assert result.returncode == 0 and not result.timed_out and not result.interrupted
            assert next_result.returncode == 0
            assert runner.active is None
            if detach:
                assert alive(observed), observed
                assert runner_state == 'quiescent'
                assert after > before, (before, after)
                assert child['pgid'] == child['sid'] == child['pid']
            else:
                assert not alive(observed), observed
                assert after == before
            return dict(case='detached-closed-output-pipes' if detach else 'same-group-control',
                        native_target='disposable regular file only',
                        deliberate_topology_fixture=True, real_fio=False,
                        result={key:getattr(result,key) for key in ('returncode','elapsed','interrupted','timed_out')},
                        child_start=child, child_after_runner_return=observed,
                        runner_reported_state=runner_state,
                        read_calls_before_second_command=before,
                        read_calls_after_second_command=after,
                        read_calls_during_second_command=after-before,
                        second_command_status=next_result.returncode,
                        transcript={k:v.getvalue() for k,v in logs.items()})
        finally:
            if child is None and record_path.exists():
                child = json.loads(record_path.read_text())
            if child is not None:
                current = state(child['pid'])
                if alive(current) and current['start_ticks'] == child['start_ticks']:
                    os.kill(child['pid'], signal.SIGKILL)
                try:
                    os.waitpid(child['pid'], 0)
                except ChildProcessError:
                    pass


def main():
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_CHILD_SUBREAPER')
    result = dict(runtime_sha256=hashlib.sha256((REPO/'disktest.py').read_bytes()).hexdigest(),
                  assertions_passed=True, cases=[run_case(False), run_case(True)])
    destination = ROOT/'detached-closed-pipes-results.json'
    destination.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(artifact=str(destination), assertions_passed=True,
        cases=[{key:c[key] for key in ('case','result','runner_reported_state','child_after_runner_return','read_calls_during_second_command','second_command_status')} for c in result['cases']]),indent=2))


if __name__ == '__main__':
    main()
