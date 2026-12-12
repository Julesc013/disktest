#!/usr/bin/env python3
"""Real PTY of RC10's independently modelled local-medium correction (no device)."""
import argparse
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests'), str(ROOT / 'tools')]
from source_metadata import runtime_binding, verify_runtime_binding
from terminal_cells_evidence import replay_viewport

INPUTS = ('tools/capture_rc10_incident_fixture.py', 'tests/test_rc10_local_remedy.py',
          'tests/test_rc10_recovery.py', 'tests/test_evidence_07.py', 'tools/terminal_cells_evidence.py',
          'tests/generate_previews_06.py', 'tests/generate_mock_buffers.py')
COLUMNS, ROWS = 100, 60
FRAMES = {'checking': 'Checking region · I001', 'correcting': 'Incident correcting · I001',
          'remediated': 'Remediated — continuing · I001'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def child(folder):
    """The existing independent synthetic kernel/native adapter, actual UI."""
    from test_rc10_local_remedy import MediumRunner, CapturedKernelExecution, LOCATION, BLOCK
    from disktest_core import capabilities, job_history, models, plan_model, simulation, terminal_ui
    print('DEVELOPMENT FIXTURE — SYNTHETIC HPE medium fault; no real drive accessed', flush=True)
    ui = terminal_ui.UI(color='never', stream=sys.stdout, output='normal', progress='plain')
    runner = MediumRunner('hpe-hdd', ui, fault='medium')
    probe = simulation.SimProbe(runner, ui)
    device = probe.discover(runner.device.path)
    cfg = models.Config(simulate='hpe-hdd', allow_destructive=True, job_check='yes', audited=True,
                        recovery_state_dir=str(folder))
    capabilities.snapshot_tool_availability(cfg, device, runner)
    cfg.command_backends['kernel'] = 'journalctl'
    policy = plan_model.derive_policy(device, cfg)
    plan_model.approve_plan(device, cfg, policy)
    engine = CapturedKernelExecution(device, cfg, runner, probe, ui)
    runner.job_history = job_history.JobHistory(device, cfg, policy, engine.plan, runner)
    outcome = None
    try:
        outcome = engine.execute()
    finally:
        runner.job_history.close(outcome)
    require(outcome.disposition == 'pass' and outcome.assessment.pass_category == 'remediated', 'Actual fixture did not establish Remediated')
    require(runner.local_writes == [(LOCATION, BLOCK)] and runner.after_write_reads.count((LOCATION, BLOCK)) >= 3,
            'Actual synthetic correction and stability differ')
    (folder / 'result.json').write_text(json.dumps({'disposition': outcome.disposition,
        'pass_category': outcome.assessment.pass_category, 'local_writes': runner.local_writes,
        'stability_reads': runner.after_write_reads, 'current_read_ranges': engine.evidence.stage_current_ranges('read', 'read'),
        'capacity': device.size, 'physical_hardware_qualified': False}, indent=2) + '\n')
    return 0


def capture(directory):
    directory.mkdir(parents=True, exist_ok=False)
    runtime = runtime_binding(ROOT)
    with tempfile.TemporaryDirectory(prefix='rc10-incident-synthetic-') as temp:
        temp = Path(temp)
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', ROWS, COLUMNS, 0, 0))
        env = dict(os.environ, TERM='xterm-256color', XDG_STATE_HOME=str(temp/'state'), NO_COLOR='1')
        process = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--child', str(temp)],
                                   stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True)
        os.close(slave)
        raw = bytearray()
        deadline = time.monotonic() + 45
        try:
            while time.monotonic() < deadline:
                if not select.select([master], [], [], .1)[0]:
                    if process.poll() is not None:
                        break
                    continue
                try:
                    data = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                if not data:
                    break
                raw += data
                require(len(raw) < 8 * 1024 * 1024, 'Synthetic PTY bound exceeded')
            require(process.wait(timeout=3) == 0, 'Actual incident fixture failed')
        finally:
            os.close(master)
            if process.poll() is None:
                process.kill(); process.wait(timeout=3)
        raw = bytes(raw)
        history, = temp.glob('*.job.jsonl')
        artifacts = {'incident.ansi.txt': raw, 'incident.job.jsonl': history.read_bytes(),
                     'incident.result.json': (temp/'result.json').read_bytes()}
        frames = []
        for role, token in FRAMES.items():
            position = raw.index(token.encode('utf-8'))
            # Include the following bounded presentation block (actual bytes).
            end = position
            for _ in range(6):
                line = raw.find(b'\n', end + 1)
                end = line if line >= 0 else len(raw)-1
            frames.append((role, min(end+1, len(raw))))
        frames.append(('conclusion', len(raw)))
        bindings = []
        for role, end in frames:
            filename = role + '.viewport.txt'
            viewport = replay_viewport(ROOT, raw, COLUMNS, ROWS, end)
            artifacts[filename] = viewport
            bindings.append({'role': role, 'file': filename, 'source_end_byte': end,
                             'source_sha256': digest(raw), 'viewport_sha256': digest(viewport)})
        for name, data in artifacts.items():
            (directory/name).write_bytes(data)
        require(runtime_binding(ROOT) == runtime, 'Runtime changed during capture')
        manifest = {**runtime, 'scope': 'Actual production Execution/UI over existing independent synthetic native/kernel adapter',
                    'physical_hardware_qualified': False, 'fixture_inputs': {name: digest((ROOT/name).read_bytes()) for name in INPUTS},
                    'columns': COLUMNS, 'rows': ROWS, 'frames': bindings,
                    'files': {name: {'bytes': len(data), 'sha256': digest(data)} for name, data in artifacts.items()}}
        (directory/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return verify(directory)


def verify(directory):
    manifest = json.loads((directory/'manifest.json').read_text())
    verify_runtime_binding(manifest, ROOT, require)
    require(manifest['fixture_inputs'] == {name: digest((ROOT/name).read_bytes()) for name in INPUTS}, 'Fixture input source changed')
    data = {}
    for name, stat in manifest['files'].items():
        require(Path(name).name == name, 'Invalid artifact path')
        raw = (directory/name).read_bytes()
        require(len(raw) == stat['bytes'] and digest(raw) == stat['sha256'], 'Actual artifact digest mismatch')
        data[name] = raw
    records = [json.loads(line) for line in data['incident.job.jsonl'].splitlines()]
    previous = '0'*64
    for index, row in enumerate(records, 1):
        member = dict(row); claimed = member.pop('sha256')
        encoded = json.dumps(member, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')
        require(member['sequence'] == index and member['previous_sha256'] == previous and digest(encoded) == claimed, 'Job hash-chain mismatch')
        previous = claimed
    require(records[0]['kind'] == 'job.open' and records[0]['payload']['simulated'] is True and records[-1]['kind'] == 'job.close', 'Actual synthetic job did not close')
    transitions = [r['payload'] for r in records if r['kind'] == 'incident.transition']
    states = [r['state'] for r in transitions]
    require('correcting' in states and states[-1] == 'remediated' and all(r['id'] == transitions[0]['id'] for r in transitions), 'Incident did not preserve one actual corrective chronology')
    auth, = [r for r in records if r['kind'] == 'incident.local-authority']
    write, = [r for r in records if r['kind'] == 'command.intent' and 'if=/dev/zero' in r['payload'].get('argv', [])]
    terminal, = [r for r in records if r['kind'] == 'command.settled' and r['payload'].get('command_id') == write['payload']['command_id']]
    proofs = [r for r in records if r['kind'] == 'coverage.accepted' and r['payload'].get('step') == 'read']
    require(auth['sequence'] < write['sequence'] < terminal['sequence'] < proofs[0]['sequence'] and
            [r['payload']['kind'] for r in proofs[:3]] == ['write','persist','compare'], 'Authority / settlement / persisted range proof order changed')
    result = json.loads(data['incident.result.json'])
    require(result['disposition'] == 'pass' and result['pass_category'] == 'remediated' and
            result['physical_hardware_qualified'] is False and result['current_read_ranges'] == [[0, result['capacity']]], 'Actual result lacks complete current read evidence')
    require(len(result['local_writes']) == 1, 'Expected one localized write')
    start, length = result['local_writes'][0]
    authority, command, settled = auth['payload'], write['payload'], terminal['payload']
    require(length == 4096 and result['stability_reads'].count([start,length]) >= 3 and
            (authority['start'], authority['length']) == (start,length) and authority['argv'] == command['argv'] and
            'count='+str(length) in command['argv'] and 'seek='+str(start) in command['argv'] and
            settled['status'] == 0 and settled['actor_state'] == 'terminated' and command['simulated'] is True and
            settled['target_epoch'] == command['target_epoch'] == authority['target_epoch'] and
            all((r['payload']['range_start'], r['payload']['range_bytes'], r['payload']['target_epoch']) ==
                (start,length,authority['target_epoch']) for r in proofs[:3]) and
            proofs[0]['payload']['id'] in proofs[1]['payload']['dependencies'],
            'Localized authority/range/stability mismatch')
    raw = data['incident.ansi.txt']
    require([frame['role'] for frame in manifest['frames']] == [*FRAMES, 'conclusion'], 'Incomplete incident frame set')
    previous_end = 0
    for frame in manifest['frames']:
        require(previous_end < frame['source_end_byte'] <= len(raw), 'Invalid frame progression')
        previous_end = frame['source_end_byte']
        viewport = data[frame['file']]
        require(frame['source_sha256'] == digest(raw) and frame['viewport_sha256'] == digest(viewport) and
                viewport == replay_viewport(ROOT, raw, COLUMNS, ROWS, frame['source_end_byte']), 'Frame not actual PTY replay')
        tokens = (FRAMES[frame['role']], 'Range:', 'Recovery:') if frame['role'] in FRAMES else ('PASS — Remediated', 'authorized local write', 'persistence and stability evidence', '4096 bytes', 'Next:')
        if frame['role'] == 'correcting':
            correcting, = [row for row in transitions if row['state'] == 'correcting']
            suspect_start, suspect_length = correcting['range_start'], correcting['range_bytes']
            tokens = (FRAMES['correcting'], 'Recovery:',
                      'Suspect range: %s–%s bytes (length %s)' % (suspect_start, suspect_start + suspect_length - 1, suspect_length),
                      'Authorized correction: %s–%s bytes (length %s)' % (start, start + length - 1, length))
        normalized = ''.join(viewport.decode().split())
        require(all(''.join(token.split()) in normalized for token in tokens), 'Missing real semantic incident viewport: ' + frame['role'])
    return {'runtime_tree_sha256': manifest['runtime_tree_sha256'], 'states': states, 'records': len(records),
            'viewports': len(manifest['frames']), 'local_range': [start,length], 'stability_reads': result['stability_reads'].count([start,length]),
            'result': 'PASS — Remediated', 'physical_hardware_qualified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--child', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        return child(args.child)
    require(bool(args.output) != bool(args.verify), 'Choose --output or --verify')
    print(json.dumps(verify(args.verify) if args.verify else capture(args.output), indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
