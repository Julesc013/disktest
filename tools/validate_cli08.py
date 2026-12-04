#!/usr/bin/env python3
"""Execute every built-in synthetic scenario through the delivered CLI.

Four isolated processes run concurrently. Every invocation explicitly includes
--simulate; this harness accepts no device and never authorizes real hardware.
"""
import argparse
import ast
import concurrent.futures
import hashlib
import json
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
EXPECTED = {
    'sata-hdd': (0, 'PASS'), 'sas-hdd': (0, 'PASS'), 'sata-ssd': (0, 'PASS'),
    'nvme-ssd': (0, 'PASS'), 'nvme-4kn': (0, 'PASS'), 'nvme-legacy-dell': (0, 'PASS'),
    'nvme-permission-denied': (3, 'HOLD'), 'hpe-hdd': (0, 'PASS'),
    'hpe-ssd': (0, 'PASS'), 'missing-host-tools': (3, 'HOLD INCOMPLETE'),
    'read-backend-unavailable': (3, 'HOLD INCOMPLETE'),
    'emc-520': (4, 'TRANSFER'), 'sun-disk': (4, 'TRANSFER'), 'usb-limited': (3, 'HOLD'),
    'medium-error': (2, 'FAIL DRIVE'), 'crc-error': (3, 'HOLD CONNECTION'),
    'unsupported-selftest': (0, 'PASS'), 'identity-change': (2, 'STOPPED UNSAFE'),
    'discard-error': (3, 'HOLD INCOMPLETE'), 'cancel': (130, 'HOLD INCOMPLETE — INTERRUPTED'),
    'sata-hdd-1k': (0, 'PASS'), 'sata-hdd-2k': (0, 'PASS'),
    'sata-8k-physical': (0, 'PASS'),
    'nvme-8k': (3, 'HOLD INCOMPLETE'), 'sas-4kn-pi2': (0, 'PASS'),
    'scsi-8k-native': (4, 'TRANSFER'), 'ata-pending': (2, 'FAIL DRIVE'),
    'nvme-worn': (3, 'HOLD INCOMPLETE'), 'scsi-history': (3, 'HOLD INCOMPLETE'),
    'async-fallback': (0, 'PASS'), 'flush-error': (3, 'HOLD CONNECTION'),
    'unknown-media': (0, 'PASS'), 'encrypted-layout': (3, 'HOLD INCOMPLETE'),
    'inactive-member': (3, 'HOLD INCOMPLETE'), 'sed-locked': (3, 'HOLD'),
    'missing-metadata-tools': (3, 'HOLD INCOMPLETE'),
    'hpe-unknown-defects': (3, 'HOLD INCOMPLETE'), 'other-disk-events': (0, 'PASS'),
    'hot-hdd': (0, 'PASS'), 'hot-ssd': (0, 'PASS'),
    'nvme-temperature': (3, 'HOLD INCOMPLETE — THERMAL'),
    'diagnostic-gap': (3, 'HOLD INCOMPLETE'),
    'diagnostic-command-gap': (3, 'HOLD INCOMPLETE'),
}
RESULT_LABELS = {
    'PASS': 'Required tests completed',
    'FAIL DRIVE': 'Drive failed required checks',
    'STOPPED UNSAFE': 'Testing stopped: target safety needs attention',
    'TRANSFER': 'Testing needs a compatible system',
    'HOLD': 'Diagnostics collected; testing is still required',
    'HOLD CONNECTION': 'Testing incomplete: connection needs attention',
    'HOLD INCOMPLETE': 'Not qualified for release',
    'HOLD INCOMPLETE — INTERRUPTED': 'Testing interrupted; coverage is incomplete',
    'HOLD INCOMPLETE — THERMAL': 'Testing incomplete: temperature needs attention',
}


def emitted_synthetic_commands(buffer):
    """Rejoin wrapped command continuations before checking forbidden effects."""
    commands, current = [], None
    for line in buffer.splitlines():
        match = re.search(r'CMD \[SYNTHETIC\]\s+(.*)', line)
        if match:
            current = match[1]
            commands.append(current)
        elif current is not None and re.match(r'^\s{2,}\S', line):
            commands[-1] += ' ' + line.strip()
        else:
            current = None
    return commands


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_metadata(script):
    """Read literal version/fixture declarations without running the program."""
    values = {}
    for item in ast.parse(script.read_text()).body:
        if isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Name) and target.id in ('VERSION', 'SCENARIOS'):
                    if target.id in values:
                        raise RuntimeError('Ambiguous runtime declaration: ' + target.id)
                    if target.id == 'SCENARIOS' and isinstance(item.value, ast.Dict):
                        keys = [ast.literal_eval(key) if key is not None else None
                                for key in item.value.keys]
                        if (any(not isinstance(key, str) or not key for key in keys)
                                or len(set(keys)) != len(keys)):
                            raise RuntimeError('Scenario dictionary contains duplicate or invalid literal keys')
                    values[target.id] = ast.literal_eval(item.value)
    version, scenarios = values.get('VERSION'), values.get('SCENARIOS')
    if (not isinstance(version, str) or not version or
            not isinstance(scenarios, (dict, tuple, list)) or not scenarios or
            any(not isinstance(value, str) or not value for value in scenarios) or
            len(set(scenarios)) != len(scenarios)):
        raise RuntimeError('Runtime version and unique synthetic scenario registry are required')
    if set(scenarios) != set(EXPECTED):
        raise RuntimeError('Every built-in case needs a deliberately reviewed expected result')
    return version, tuple(scenarios)


def check_cli_result(name, returncode, buffer):
    """Evaluate recorded bytes against code-owned expected outcomes.

    Shared by execution and release assembly so receipt-owned labels cannot
    redefine a fault scenario as a successful procedure.
    """
    if name not in EXPECTED or type(returncode) is not int or not isinstance(buffer, str):
        return False
    expected_code, expected_text = EXPECTED[name]
    card = re.split(r'\nResult\n-+\n', buffer)[-1]
    compact_card = re.sub(r'\s+', ' ', card)
    ok = (returncode == expected_code and card != buffer
          and RESULT_LABELS[expected_text] in compact_card and 'Why:' in card and 'Next:' in card
          and 'Traceback' not in buffer and 'SYNTHETIC' in buffer)
    if name in ('unknown-media', 'encrypted-layout', 'inactive-member', 'diagnostic-gap',
                'diagnostic-command-gap'):
        emitted = emitted_synthetic_commands(buffer)
        ok = ok and not any('parted ' in line or 'wipefs --all' in line or '--rw=write' in line
                            or 'dd if=/dev/zero' in line or 'blkdiscard ' in line for line in emitted)
        if name == 'diagnostic-gap':
            compact = re.sub(r'\s+', ' ', buffer)
            ok = ok and 'Full readback: full logical read complete' in compact
        if name in ('diagnostic-gap', 'diagnostic-command-gap'):
            ok = ok and not any('smartctl -t ' in line or 'device-self-test' in line for line in emitted)
        if name == 'diagnostic-command-gap':
            compact = re.sub(r'\s+', ' ', buffer)
            ok = ok and 'Logical reads: 0 /' in compact and 'Payload: 0 unique bytes written; 0 compared; 0 persisted' in compact
            ok = ok and not any('--rw=read' in line or re.search(r'\bif=(?:/dev/|/proc/self/fd/)', line)
                                for line in emitted)
    if name in ('hot-hdd', 'hot-ssd', 'nvme-temperature'):
        compact = re.sub(r'\s+', ' ', buffer)
        stages = re.search(r'Steps: (\d+) complete / (\d+) planned', compact)
        coverage = ('Full zero write: COMPLETE' if name == 'hot-hdd' else
                    'Full readback: full logical read complete')
        ok = ok and 'Temperature guard: off' in compact and coverage in compact
        not_needed = re.search(r'Steps: \d+ complete / \d+ planned; (\d+) not needed', compact)
        ok = ok and bool(stages and int(stages[1]) > 0 and
                        int(stages[1]) + (int(not_needed[1]) if not_needed else 0) == int(stages[2]))
    if name in ('hpe-hdd', 'hpe-ssd'):
        emitted = emitted_synthetic_commands(buffer)
        ok = ok and any('--rw=write' in line for line in emitted)
        ok = ok and any('--rw=read' in line or re.search(r'\bif=(?:/dev/|/proc/self/fd/)', line) for line in emitted)
        ok = ok and not any('dd if=/dev/zero' in line or 'smartctl -t long' in line for line in emitted)
        ok = ok and 'Full readback: full logical read complete' in re.sub(r'\s+', ' ', buffer)
    if name in ('missing-host-tools', 'read-backend-unavailable'):
        emitted = emitted_synthetic_commands(buffer)
        compact = re.sub(r'\s+', ' ', buffer)
        ok = ok and any('smartctl -t long' in line for line in emitted)
        ok = ok and 'Internal tests: short, long fresh completion verified' in compact
        ok = ok and 'Full zero write: COMPLETE' not in compact and 'Full readback: full logical read complete' not in compact
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    options = parser.parse_args()
    destination = options.output_dir.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    script = ROOT / 'disktest.py'
    before = sha(script)
    harness_before = sha(Path(__file__))
    version, scenarios = runtime_metadata(script)

    def run(name):
        argv = [sys.executable, '-I', '-B', str(script), '--simulate', name,
                '--yes', '--job-checked', '--allow-destructive', '--no-log',
                '--accept-optional-smart-gap', '--color', 'never', '--progress', 'plain']
        if name == 'discard-error':
            argv.append('--discard')
        completed = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, timeout=30, cwd=str(ROOT))
        buffer = completed.stdout + ('\nSTDERR:\n' + completed.stderr if completed.stderr else '')
        path = destination / (name + '.txt')
        path.write_text(buffer)
        expected_code, expected_text = EXPECTED[name]
        ok = check_cli_result(name, completed.returncode, buffer)
        return {'scenario': name, 'argv': argv, 'expected_exit': expected_code,
                'expected_disposition': expected_text, 'actual_exit': completed.returncode,
                'status': 'passed' if ok else 'failed', 'buffer': path.name,
                'buffer_sha256': sha(path), 'bytes': path.stat().st_size}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        cases = list(pool.map(run, scenarios))
    unchanged = before == sha(script)
    harness_unchanged = harness_before == sha(Path(__file__))
    report = {'version': version, 'source_sha256': before, 'source_unchanged': unchanged,
              'harness_sha256': harness_before, 'harness_unchanged': harness_unchanged,
              'python_version': platform.python_version(), 'concurrent_process_limit': 4,
              'utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'scope': 'Actual CLI processes; synthetic hardware only; no physical commands',
              'status': 'passed' if unchanged and harness_unchanged and all(row['status'] == 'passed' for row in cases) else 'failed',
              'cases': cases}
    (destination / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
    print('%s / %s synthetic CLI scenarios passed; source unchanged: %s' %
          (sum(row['status'] == 'passed' for row in cases), len(cases), unchanged))
    for row in cases:
        if row['status'] != 'passed':
            print('FAILED', row['scenario'], 'expected', row['expected_exit'], row['expected_disposition'],
                  'actual', row['actual_exit'], 'see', row['buffer'])
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
