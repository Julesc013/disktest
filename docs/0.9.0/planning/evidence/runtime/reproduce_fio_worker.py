#!/usr/bin/env python3
"""Native fio 3.39 process-boundary experiments against one disposable file.

No device nodes are opened. Real process IDs, sessions, counters and ordinary
file descriptors are observed. Only collect_target_state's descriptor type is
synthetically mapped to the existing fake target fixture, explicitly below.
Run with Python -B to avoid writing bytecode into the frozen repository.
"""
import contextlib
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
REPO = Path(os.environ.get('DISKTEST_REPO', str(ROOT.parents[2] / 'disktest'))).resolve()
tempfile.tempdir = str(ROOT)
sys.path.insert(0, str(REPO / "tests"))
from test_enterprise_071 import TargetTree, block_record, synthetic_path_stats
from test_foundation import dc

FIO = Path(os.environ.get('DISKTEST_FIO', str(ROOT / 'fio-fio-3.39/fio'))).resolve()


def process_state(pid):
    raw = (Path('/proc') / str(pid) / 'stat').read_text()
    fields = raw[raw.rfind(')') + 2:].split()
    values = {}
    for line in (Path('/proc') / str(pid) / 'io').read_text().splitlines():
        key, value = line.split(':', 1)
        values[key] = int(value.strip())
    return {'pid': pid, 'state': fields[0], 'ppid': int(fields[1]),
            'pgrp': int(fields[2]), 'session': int(fields[3]),
            'start_ticks': int(fields[19]), 'io': values}


def owned_members(leader):
    # This executor does not implement /proc/PID/task/TID/children; use observed
    # PPIDs for the experiment, never as a proposed production trust policy.
    parent_ids = {}
    for entry in Path('/proc').iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            raw = (entry / 'stat').read_text()
            fields = raw[raw.rfind(')') + 2:].split()
            parent_ids[int(entry.name)] = int(fields[1])
        except (FileNotFoundError, ProcessLookupError):
            continue
    members = [leader]
    for _ in range(8):
        found = [pid for pid, parent in parent_ids.items() if parent in members and pid not in members]
        if not found:
            break
        members.extend(found)
    return members


def target_openers(leader, path):
    found = []
    for pid in owned_members(leader):
        try:
            descriptors = list((Path('/proc') / str(pid) / 'fd').iterdir())
        except FileNotFoundError:
            continue
        for descriptor in descriptors:
            try:
                link = os.readlink(descriptor)
            except FileNotFoundError:
                continue
            if link == str(path):
                item = process_state(pid)
                item.update(fd=int(descriptor.name), target=link)
                found.append(item)
    return found


def wait_for_openers(proc, path):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        found = target_openers(proc.pid, path)
        if found:
            return found
        if proc.poll() is not None:
            raise AssertionError('fio exited before opening the regular fixture')
        time.sleep(.025)
    raise AssertionError('fio did not open the regular fixture within 8 seconds')


def observer_result(leader, opener):
    tree = TargetTree()
    try:
        process = tree.process(opener['pid'])
        descriptor = tree.put(process / 'fd' / str(opener['fd']),
                              'explicitly synthetic block-device stat record')
        with synthetic_path_stats({str(descriptor): block_record(tree.device.major_minor)}):
            try:
                state = tree.observe(owned_pids=(os.getpid(),), owned_pgid=leader)
                return {'accepted': True, 'snapshot': state,
                        'mapped_descriptor_count': 1}
            except dc.CheckError as exc:
                return {'accepted': False, 'error': str(exc),
                        'mapped_descriptor_count': 1}
    finally:
        tree.close()


def terminate_owned(proc, known):
    # Each PID was a direct verified descendant created by this experiment.
    for item in known:
        try:
            current = process_state(item['pid'])
            if current['start_ticks'] == item['start_ticks']:
                os.kill(item['pid'], signal.SIGCONT)
                os.kill(item['pid'], signal.SIGTERM)
        except ProcessLookupError:
            pass
        except FileNotFoundError:
            pass
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGCONT)
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        stdout, stderr = proc.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        for item in known:
            try:
                current = process_state(item['pid'])
                if current['start_ticks'] == item['start_ticks']:
                    os.kill(item['pid'], signal.SIGKILL)
            except (ProcessLookupError, FileNotFoundError):
                pass
        if proc.poll() is None:
            proc.kill()
        stdout, stderr = proc.communicate(timeout=3)
    for item in known:
        if item['pid'] != proc.pid:
            try:
                os.waitpid(item['pid'], 0)
            except ChildProcessError:
                pass
    return {'leader_exit': proc.returncode, 'stdout': stdout, 'stderr': stderr}


def native_case(thread, forced_leader_exit=False):
    with tempfile.TemporaryDirectory(prefix='fio-native-') as temporary:
        path = Path(temporary) / 'ordinary-file.bin'
        path.write_bytes(b'\x9d' * (1024 * 1024))
        argv = [str(FIO), '--name=owned-reader', '--filename=' + str(path),
                '--ioengine=psync', '--iodepth=1', '--numjobs=1', '--direct=0',
                '--offset=0', '--size=1048576', '--bs=4096', '--rw=read',
                '--allow_file_create=0', '--eta=never', '--output-format=json',
                '--time_based=1', '--runtime=15', '--rate=1048576']
        if thread:
            argv.append('--thread=1')
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, start_new_session=True)
        known = []
        result = {'thread_explicit': thread, 'forced_leader_exit': forced_leader_exit,
                  'argv': argv, 'target_kind': 'ordinary disposable regular file',
                  'synthetic_boundary': 'only fd stat mode/rdev for observer fixture'}
        try:
            known = wait_for_openers(proc, path)
            assert len(known) == 1, known
            opener = known[0]
            result['leader_before'] = process_state(proc.pid)
            result['opener_before'] = opener
            result['observer'] = observer_result(proc.pid, opener)
            assert result['observer']['mapped_descriptor_count'] == 1
            if thread:
                assert opener['pid'] == proc.pid
                assert result['observer']['accepted'] is True
            else:
                assert opener['ppid'] == proc.pid
                assert opener['pgrp'] == opener['pid']
                assert opener['session'] == opener['pid']
                assert opener['pgrp'] != proc.pid
                assert result['observer']['accepted'] is False
                assert 'Another process opened the target' in result['observer']['error']
            if forced_leader_exit:
                assert not thread
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=3)
                before = process_state(opener['pid'])
                time.sleep(.35)
                after = process_state(opener['pid'])
                result['leader_group_after_kill'] = dc.owned_group_states(proc.pid)
                result['child_after_kill_before'] = before
                result['child_after_kill_after'] = after
                result['read_syscalls_after_leader_death'] = after['io']['syscr'] - before['io']['syscr']
                assert result['leader_group_after_kill'] == []
                assert result['read_syscalls_after_leader_death'] > 0
            else:
                os.killpg(proc.pid, signal.SIGSTOP)
                deadline = time.monotonic() + 1
                while time.monotonic() < deadline and process_state(proc.pid)['state'] not in ('T', 't'):
                    time.sleep(.01)
                before = process_state(opener['pid'])
                time.sleep(.35)
                after = process_state(opener['pid'])
                result['leader_while_stopped'] = process_state(proc.pid)
                result['opener_pause_before'] = before
                result['opener_pause_after'] = after
                result['disktest_owned_group_states'] = dc.owned_group_states(proc.pid)
                result['read_syscalls_while_parent_group_stopped'] = after['io']['syscr'] - before['io']['syscr']
                assert result['disktest_owned_group_states']
                assert all(state in ('T', 't') for state in result['disktest_owned_group_states'])
                if thread:
                    assert result['read_syscalls_while_parent_group_stopped'] == 0
                else:
                    assert result['read_syscalls_while_parent_group_stopped'] > 0
                os.killpg(proc.pid, signal.SIGCONT)
        finally:
            result['cleanup'] = terminate_owned(proc, known)
        return result


def main():
    # Become subreaper for our own experimental children; prevents orphan zombies.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_CHILD_SUBREAPER')
    results = {'runtime_sha256': hashlib.sha256((REPO / 'disktest.py').read_bytes()).hexdigest(),
               'fio_version': subprocess.check_output([str(FIO), '--version'], text=True).strip(),
               'fio_binary_sha256': hashlib.sha256(FIO.read_bytes()).hexdigest(),
               'cases': [native_case(False), native_case(True), native_case(False, True)],
               'assertions_passed': True}
    destination = ROOT / 'native-fio-worker-results.json'
    destination.write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps({'artifact': str(destination), 'assertions_passed': True,
                      'cases': [{'thread': x['thread_explicit'],
                                 'forced_leader_exit': x['forced_leader_exit'],
                                 'observer_accepted': x['observer']['accepted'],
                                 'continued_reads': x.get('read_syscalls_after_leader_death',
                                                     x.get('read_syscalls_while_parent_group_stopped'))}
                                for x in results['cases']]}, indent=2))


if __name__ == '__main__':
    main()
