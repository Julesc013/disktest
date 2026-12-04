#!/usr/bin/env python3
"""Exercise the frozen Runner with real children and synthetic target checks.

Targets, sysfs and proc inventory are disposable fixtures. Native commands are
only Python sleeping/writing an ordinary file. Positive branch markers and
actual command completion callbacks are retained independently of display.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
REPO = Path(os.environ.get('DISKTEST_REPO', str(ROOT.parents[2] / 'disktest'))).resolve()
tempfile.tempdir = str(ROOT)
sys.path.insert(0, str(REPO / 'tests'))
from test_enterprise_071 import TargetTree, block_record, synthetic_path_stats
from test_foundation import dc


def run_case(kind):
    tree = TargetTree()
    stdout, stderr, audit_log = io.StringIO(), io.StringIO(), io.StringIO()
    ui = dc.UI('never', audit_log)
    runner = dc.Runner(ui, heartbeat=.1)
    runner.cancel_grace = .1
    runner.kill_grace = .2
    runner.tick_interval = .05
    config = dc.Config(platform='generic-linux', profile='read', job_check='yes', self_test='none')
    execution = dc.Execution(tree.device, config, runner, SimpleNamespace(last_smart={}))
    runner.tick_interval = .05
    runner.interactive = False
    worker_file = tree.root / 'worker-started.txt'
    callback_file = tree.root / 'callback.jsonl'
    original_observe = dc.collect_target_state
    completed = []
    started = []
    ticks = []
    foreign = None
    result, error = None, None
    source = "from pathlib import Path; import time; Path(%r).write_text('native child entered'); print('native child entered', flush=True); time.sleep(.4 if %r else 20)" % (str(worker_file), kind == 'owned-control')
    argv = [sys.executable, '-B', '-c', source]
    previous_finished = runner.command_finished
    previous_started = runner.command_started
    def finish(command_result, provenance):
        completed.append({'status': command_result.returncode, 'argv': command_result.argv})
        return previous_finished(command_result, provenance)
    def begin(arguments, executable=''):
        started.append({'argv': list(arguments), 'executable': executable})
        return previous_started(arguments, executable)
    runner.command_finished = finish
    runner.command_started = begin
    def observe(device, pins, owned_pids, owned_pgid, sensor_paths=(), **unused):
        with callback_file.open('a') as log:
            log.write(json.dumps({'kind': kind, 'helper': os.getpid(),
                                  'owned_pids': list(owned_pids), 'active_pgid': owned_pgid}) + '\n')
        if kind == 'foreign-opener':
            pid = foreign.pid
            process = tree.process(pid)
            descriptor = tree.put(process / 'fd/7', 'synthetic target descriptor')
            records = {str(descriptor): block_record()}
        elif kind == 'owned-control':
            pid = owned_pgid
            process_path = tree.proc / str(pid)
            if not process_path.exists():
                process_path = tree.process(pid)
            descriptor = tree.put(process_path / 'fd/7', 'synthetic owned descriptor')
            records = {str(descriptor): block_record()}
        elif kind == 'mount-conflict':
            tree.process(os.getpid(), tree.mount(tree.device.major_minor))
            records = {}
        elif kind == 'identity-change':
            tree.put(tree.node / 'diskseq', int(tree.device.diskseq) + 1)
            records = {}
        elif kind == 'observer-permission-denied':
            process = tree.process(os.getpid())
            records = {str(process / 'ns/mnt'): PermissionError('injected namespace unreadable')}
        else:
            raise AssertionError('unexpected observation case')
        with synthetic_path_stats(records):
            return original_observe(device, pins, owned_pids, owned_pgid,
                                    proc_root=str(tree.proc), sys_root=str(tree.sys),
                                    sensor_paths=sensor_paths)
    def tick():
        if not worker_file.exists():
            return
        ticks.append({'pid': runner.active_pid, 'pgid': runner.active_pgid,
                      'marker': worker_file.read_text()})
        if kind == 'internal-callback-error':
            with callback_file.open('a') as log:
                log.write(json.dumps({'kind': kind, 'injected': 'RuntimeError'}) + '\n')
            raise RuntimeError('injected software callback error')
        execution.watch_target(force=True)
    runner.tick_check = tick
    try:
        if kind == 'foreign-opener':
            foreign = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(30)'],
                                       start_new_session=True, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                mock.patch.object(dc, 'collect_target_state', observe):
            t0 = time.monotonic()
            try:
                result = runner.run(argv, timeout=2)
            except BaseException as exc:
                error = {'type': type(exc).__name__, 'text': str(exc),
                         'cause_type': type(exc.__cause__).__name__ if exc.__cause__ else None,
                         'cause_text': str(exc.__cause__) if exc.__cause__ else None}
            wall = time.monotonic() - t0
        callbacks = [json.loads(line) for line in callback_file.read_text().splitlines()]
        assert callbacks, 'the fault/observer branch must actually execute'
        assert ticks and all(t['marker'] == 'native child entered' for t in ticks)
        assert len(started) == len(runner.history) == 1
        assert runner.active is None
        for pid in {entry['pid'] for entry in ticks}:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                pass
            else:
                raise AssertionError('the ordinary native child remains alive')
        if kind == 'owned-control':
            assert result is not None and result.returncode == 0
            assert error is None and len(completed) == 1
            assert runner.command_seconds > 0
        else:
            assert len(callbacks) == 1, 'the fault was injected exactly once'
            assert error and error['text'].startswith('Command supervision failed: ')
            assert len(completed) == 0 and result is None
            assert runner.command_seconds == 0.0
        return {'case': kind, 'synthetic': True,
                'target_open_count': 0, 'native_target': 'ordinary marker file only',
                'actual_command_started': started, 'actual_command_finished': completed,
                'observer_calls': callbacks, 'tick_callbacks': ticks,
                'error': error, 'blocked_reason': getattr(runner, 'blocked_reason', ''),
                'command_seconds': runner.command_seconds, 'measured_wall_seconds': wall,
                'native_output_in_ui_log': 'native child entered' in audit_log.getvalue(),
                'final_runner_state': runner.state, 'execution_last_result': getattr(execution, 'last_result', None),
                'execution_coverage': execution.outcome.coverage,
                'stdout': stdout.getvalue(), 'stderr': stderr.getvalue(),
                'ui_transcript': audit_log.getvalue()}
    finally:
        if foreign is not None:
            foreign.terminate()
            foreign.wait(timeout=3)
        tree.close()


def main():
    cases = ['owned-control', 'foreign-opener', 'mount-conflict', 'identity-change',
             'observer-permission-denied', 'internal-callback-error']
    results = {'runtime_sha256': hashlib.sha256((REPO / 'disktest.py').read_bytes()).hexdigest(),
               'cases': [run_case(kind) for kind in cases], 'assertions_passed': True}
    destination = ROOT / 'supervision-classification-results.json'
    destination.write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps({'artifact': str(destination), 'assertions_passed': True,
                      'cases': [{'case': x['case'], 'observer_calls': len(x['observer_calls']),
                                 'error': x['error'], 'completion_records': len(x['actual_command_finished']),
                                 'command_seconds': x['command_seconds']} for x in results['cases']]}, indent=2))


if __name__ == '__main__':
    main()
