#!/usr/bin/env python3
"""Frozen Runner plus native fio 3.39; disposable regular-file I/O only.

The pause input descriptor is a local pipe substituted for a terminal. SIGINT,
Runner's installed handler, state machine, worker launch and signals are real.
The target-watcher experiment maps only one known worker FD to a synthetic
block descriptor; it never passes a real device node to fio or to the observer.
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
from types import SimpleNamespace
from unittest import mock

from reproduce_fio_worker import ROOT, REPO, FIO, dc, TargetTree, block_record
from reproduce_fio_worker import synthetic_path_stats, process_state, target_openers

sys.dont_write_bytecode = True


def argv_for(path, thread=False):
    argv = [str(FIO), '--name=runner-reader', '--filename=' + str(path),
            '--ioengine=psync', '--iodepth=1', '--numjobs=1', '--direct=0',
            '--offset=0', '--size=' + str(path.stat().st_size), '--bs=4096', '--rw=read', '--readonly',
            '--allow_file_create=0', '--eta=never', '--output-format=json',
            '--rate=1048576']
    if thread:
        argv.append('--thread=1')
    return argv


def alive(pid):
    try:
        raw = (Path('/proc') / str(pid) / 'stat').read_text()
        return raw[raw.rfind(')') + 2:].split()[0] not in ('Z', 'X')
    except (FileNotFoundError, ProcessLookupError):
        return False


def runner_setup():
    logs = {key: io.StringIO() for key in ('stdout', 'stderr', 'ui')}
    runner = dc.Runner(dc.UI('never', logs['ui']), heartbeat=.1)
    runner.tick_interval = .02
    runner.cancel_grace = .2
    runner.kill_grace = .5
    return runner, logs


def result_record(result):
    return {'returncode': result.returncode, 'elapsed': result.elapsed,
            'interrupted': result.interrupted, 'timed_out': result.timed_out,
            'pause_requested': result.pause_requested, 'pause_seconds': result.pause_seconds,
            'stdout': result.stdout, 'stderr': result.stderr}


def pause_case(thread):
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='runner-pause-') as temporary:
        path = Path(temporary) / 'ordinary.bin'
        path.write_bytes(b'x' * (6 * 1048576))
        runner, logs = runner_setup()
        runner.pause_mode = 'worker'
        runner.interactive = True
        read_input, write_input = os.pipe()
        runner._interactive_input = lambda: read_input
        observed = {'phase': 'await-worker', 'positive_signal_injections': 0}
        def tick():
            phase = observed['phase']
            if phase == 'await-worker':
                rows = target_openers(runner.active_pid, path)
                if not rows:
                    return
                assert len(rows) == 1
                observed['opener'] = rows[0]
                observed['leader_pid'] = runner.active_pid
                observed['phase'] = 'await-paused-state'
                observed['positive_signal_injections'] += 1
                os.kill(os.getpid(), signal.SIGINT)
            elif phase == 'await-paused-state' and runner.state == 'paused':
                observed['pause_started'] = time.monotonic()
                observed['pause_before'] = process_state(observed['opener']['pid'])
                observed['phase'] = 'measure-paused'
            elif phase == 'measure-paused' and time.monotonic() - observed['pause_started'] >= .35:
                observed['pause_after'] = process_state(observed['opener']['pid'])
                observed['reported_state'] = runner.state
                observed['group_states'] = dc.owned_group_states(runner.active_pid)
                observed['read_syscall_delta'] = observed['pause_after']['io']['syscr'] - observed['pause_before']['io']['syscr']
                observed['phase'] = 'await-resume'
                os.write(write_input, b'y\n')
            elif phase == 'await-resume' and runner.state == 'running':
                observed['phase'] = 'orderly-stop-requested'
                observed['positive_signal_injections'] += 1
                os.kill(os.getpid(), signal.SIGTERM)
        runner.tick_check = tick
        try:
            original_validate = dc.validate_command_contract
            def validate_candidate(arguments):
                # --thread=1 is currently rejected by the production contract.
                # Only this control removes the candidate flag for validation;
                # native fio still receives it. All other options are validated.
                original_validate([arg for arg in arguments if arg != '--thread=1'])
            candidate_gate = (mock.patch.object(dc, 'validate_command_contract', validate_candidate)
                              if thread else contextlib.nullcontext())
            with contextlib.redirect_stdout(logs['stdout']), contextlib.redirect_stderr(logs['stderr']), candidate_gate:
                result = runner.run(argv_for(path, thread), timeout=4)
            assert observed['positive_signal_injections'] == 2
            assert observed['reported_state'] == 'paused'
            assert observed['group_states'] and all(s in ('T', 't') for s in observed['group_states'])
            assert 'Worker state: paused.' in logs['ui'].getvalue()
            assert result.pause_requested and result.interrupted
            assert not alive(observed['opener']['pid'])
            if thread:
                assert observed['read_syscall_delta'] == 0
            else:
                assert observed['read_syscall_delta'] > 0
            return {'case': 'runner-pause-thread' if thread else 'runner-pause-default',
                    'candidate_validation_seam': 'strip exactly --thread=1 before unchanged validator' if thread else None,
                    'observed': observed, 'result': result_record(result),
                    'history': runner.history, 'command_seconds': runner.command_seconds,
                    'logs': {key: value.getvalue() for key, value in logs.items()}}
        finally:
            os.close(read_input)
            os.close(write_input)


def killed_leader_case():
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='runner-leader-exit-') as temporary:
        path = Path(temporary) / 'ordinary.bin'
        path.write_bytes(b'x' * (2 * 1048576))
        runner, logs = runner_setup()
        observed = {'positive_kill_injections': 0}
        timeout = .7
        def tick():
            if not observed['positive_kill_injections']:
                rows = target_openers(runner.active_pid, path)
                if not rows:
                    return
                observed.update(opener=rows[0], leader_pid=runner.active_pid,
                                killed_at=time.monotonic(), positive_kill_injections=1)
                os.killpg(runner.active_pid, signal.SIGKILL)
            elif 'after' not in observed and time.monotonic() - observed['killed_at'] >= .35:
                observed['after'] = process_state(observed['opener']['pid'])
                observed['group_states_after_leader_exit'] = dc.owned_group_states(observed['leader_pid'])
        runner.tick_check = tick
        with contextlib.redirect_stdout(logs['stdout']), contextlib.redirect_stderr(logs['stderr']):
            result = runner.run(argv_for(path), timeout=timeout)
        assert observed['positive_kill_injections'] == 1
        assert observed['group_states_after_leader_exit'] == []
        observed['read_syscall_delta_after_leader_exit'] = observed['after']['io']['syscr'] - observed['opener']['io']['syscr']
        assert observed['read_syscall_delta_after_leader_exit'] > 0
        assert result.returncode == -signal.SIGKILL
        assert result.elapsed > timeout + 1
        assert result.timed_out is False
        # Pipes keep Runner waiting until fio's child naturally exits here;
        # this test does NOT claim early ownership release by the actual Runner.
        assert not alive(observed['opener']['pid'])
        try:
            os.waitpid(observed['opener']['pid'], 0)
        except ChildProcessError:
            pass
        return {'case': 'runner-killed-leader', 'observed': observed,
                'configured_timeout': timeout, 'result': result_record(result),
                'history': runner.history, 'logs': {key: value.getvalue() for key, value in logs.items()}}


def watcher_case():
    tree = TargetTree()
    path = tree.root / 'ordinary.bin'
    path.write_bytes(b'x' * (6 * 1048576))
    runner, logs = runner_setup()
    execution = dc.Execution(tree.device,
                            dc.Config(platform='generic-linux', profile='read', job_check='yes', self_test='none'),
                            runner, SimpleNamespace(last_smart={}))
    runner.tick_interval = .02
    original_observer = dc.collect_target_state
    observed, finished = {}, []
    callback_log = tree.root / 'observer-calls.jsonl'
    original_finished = runner.command_finished
    def finish(result, provenance):
        finished.append(result.returncode)
        return original_finished(result, provenance)
    runner.command_finished = finish
    def observe(device, pins, owned_pids, owned_pgid, sensor_paths=(), **unused):
        with callback_log.open('a') as handle:
            handle.write(json.dumps({'helper_pid': os.getpid(), 'owned_pgid': owned_pgid,
                                     'owned_worker': observed['opener']}) + '\n')
        opener = observed['opener']
        process = tree.process(opener['pid'])
        descriptor = tree.put(process / 'fd' / str(opener['fd']), 'synthetic target mapping')
        with synthetic_path_stats({str(descriptor): block_record()}):
            return original_observer(device, pins, owned_pids, owned_pgid,
                                     proc_root=str(tree.proc), sys_root=str(tree.sys),
                                     sensor_paths=sensor_paths)
    def tick():
        rows = target_openers(runner.active_pid, path)
        if not rows:
            return
        observed.update(opener=rows[0], leader=process_state(runner.active_pid))
        execution.watch_target(force=True)
    runner.tick_check = tick
    error = None
    try:
        with contextlib.redirect_stdout(logs['stdout']), contextlib.redirect_stderr(logs['stderr']), \
                mock.patch.object(dc, 'collect_target_state', observe):
            try:
                runner.run(argv_for(path), timeout=3)
            except dc.CheckError as exc:
                error = str(exc)
        assert callback_log.exists(), {'error': error, 'stdout': logs['stdout'].getvalue(),
                                       'stderr': logs['stderr'].getvalue()}
        calls = [json.loads(line) for line in callback_log.read_text().splitlines()]
        assert len(calls) == 1 and observed['opener']['ppid'] == observed['leader']['pid']
        assert error and 'Command supervision failed: Another process opened the target' in error
        assert not finished and runner.command_seconds == 0.0
        assert not alive(observed['opener']['pid'])
        return {'case': 'runner-native-fio-watcher', 'observed': observed,
                'observer_calls': calls, 'error': error,
                'history': runner.history, 'finished_records': finished,
                'command_seconds': runner.command_seconds,
                'logs': {key: value.getvalue() for key, value in logs.items()}}
    finally:
        tree.close()


def main():
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_CHILD_SUBREAPER')
    result = {'runtime_sha256': hashlib.sha256((REPO / 'disktest.py').read_bytes()).hexdigest(),
              'cases': [watcher_case(), pause_case(False), pause_case(True), killed_leader_case()],
              'assertions_passed': True}
    destination = ROOT / 'runner-fio-results.json'
    destination.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'artifact': str(destination), 'assertions_passed': True,
                      'cases': [{'case': x['case'],
                                 'error': x.get('error'),
                                 'read_syscall_delta': x['observed'].get('read_syscall_delta'),
                                 'read_syscalls_after_leader_exit': x['observed'].get('read_syscall_delta_after_leader_exit'),
                                 'reported_state': x['observed'].get('reported_state'),
                                 'elapsed': x.get('result', {}).get('elapsed'),
                                 'timed_out': x.get('result', {}).get('timed_out')}
                                for x in result['cases']]}, indent=2))


if __name__ == '__main__':
    main()
