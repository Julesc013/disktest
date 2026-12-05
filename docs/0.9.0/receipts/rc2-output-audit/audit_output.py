#!/usr/bin/env python3
"""Supplementary all-scenario display audit; synthetic CLI only, no devices."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
import hashlib
import json
import pathlib
import platform
import re
import runpy
import subprocess
import sys


LEVELS = ('readable', 'normal', 'native', 'debug')
FIELDS = ('Target', 'Why', 'Procedure', 'Activity', 'Changes', 'Coverage',
          'Full readback', 'Still required', 'Next')
GAP_CASES = ('missing-host-tools', 'read-backend-unavailable', 'nvme-8k',
             'encrypted-layout', 'inactive-member', 'diagnostic-gap',
             'diagnostic-command-gap', 'cancel', 'flush-error', 'medium-error',
             'identity-change', 'sed-locked')
READ_ONLY_CASES = ('unknown-media', 'encrypted-layout', 'inactive-member',
                   'diagnostic-gap', 'diagnostic-command-gap')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compact(text):
    return re.sub(r'\s+', ' ', text).strip()


def leading_facts(card):
    """Read only the first Result card, preserving the complete wrapped values."""
    facts = {}
    key = None
    for line in card.splitlines():
        match = re.match(r'^  ([A-Za-z][A-Za-z /-]*):\s*(.*)$', line)
        if match:
            key = match.group(1)
            facts[key] = match.group(2)
        elif key is not None:
            if not line or not line.startswith(' '):
                break
            facts[key] += ' ' + line.strip()
    return {name: compact(facts.get(name, '')) for name in FIELDS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=pathlib.Path)
    parser.add_argument('output', type=pathlib.Path)
    args = parser.parse_args()
    args.root = args.root.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    script = args.root / 'disktest.py'
    canonical_harness = args.root / 'tools/validate_cli08.py'
    this_harness = pathlib.Path(__file__).resolve()
    hashes = {'source_sha256': sha(script),
              'canonical_harness_sha256': sha(canonical_harness),
              'audit_harness_sha256': sha(this_harness)}
    inputs = args.output / 'inputs'
    inputs.mkdir(exist_ok=True)
    for source, name in ((script, 'disktest.py'), (canonical_harness, 'validate_cli08.py'),
                         (this_harness, 'audit_output.py')):
        (inputs / name).write_bytes(source.read_bytes())
    definitions = runpy.run_path(str(canonical_harness))
    expected, labels = definitions['EXPECTED'], definitions['RESULT_LABELS']
    version, names = definitions['runtime_metadata'](script)
    assert len(names) == 43, 'The reviewed audit scope is all 43 built-in scenarios'
    assert len(set(names)) == len(names) and set(names) == set(expected)
    started = datetime.now(timezone.utc).isoformat(timespec='seconds')
    git = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(args.root),
                         capture_output=True, text=True, check=True).stdout.strip()

    def run(item):
        name, level = item
        command = [sys.executable, '-I', '-B', str(script), '--simulate', name,
                   '--yes', '--job-checked', '--allow-destructive', '--no-log',
                   '--accept-optional-smart-gap', '--color', 'never',
                   '--progress', 'plain', '--output', level]
        if name == 'discard-error':
            command.append('--discard')
        process = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 timeout=60, cwd=str(args.root))
        stdout = process.stdout.decode('utf-8')
        stderr = process.stderr.decode('utf-8')
        data = process.stdout + (b'\nSTDERR:\n' + process.stderr if process.stderr else b'')
        buffer = data.decode('utf-8')
        path = args.output / (name + '-' + level + '.txt')
        path.write_bytes(data)
        code, disposition = expected[name]
        card = re.split(r'\nResult\n-+\n', stdout)[-1]
        facts = leading_facts(card)
        commands = definitions['emitted_synthetic_commands'](buffer)
        checks = {
            'canonical_exit': process.returncode == code,
            'canonical_result_title': card != stdout and labels[disposition] in compact(card),
            'no_stderr': not stderr,
            'no_traceback': 'Traceback' not in buffer,
            'synthetic_label': 'SYNTHETIC' in buffer,
            'plain_output': '\x1b' not in stdout,
            'all_leading_facts_present': all(facts.values()),
            'one_result_heading': len(re.findall(r'^Result$', stdout, re.M)) == 1,
            'one_procedure_fact': len(re.findall(r'^\s+Procedure:', card, re.M)) == 1,
            'one_readback_fact': len(re.findall(r'^\s+Full readback:', card, re.M)) == 1,
            'one_required_work_fact': len(re.findall(r'^\s+Still required:', card, re.M)) == 1,
            'footer_matches_display_scope': len(re.findall(r'^\s+Next:', card, re.M)) == (1 if level == 'readable' else 2),
        }
        if level != 'readable':
            # Keep the code-owned canonical validator unchanged. Its extra
            # detailed metrics are intentionally absent from readable output.
            checks['canonical_detailed_cli_contract'] = definitions['check_cli_result'](name, process.returncode, buffer)
        if name in GAP_CASES:
            checks['required_gap_visible'] = bool(facts['Still required']) and facts['Still required'] != 'none in this assessed procedure'
        if disposition == 'TRANSFER':
            # Completing a diagnostics-only scope does not invent missing
            # active stages. Its unresolved handoff must remain explicit.
            checks['transfer_diagnostics_only'] = facts['Procedure'] == 'Diagnostic information only'
            checks['transfer_zero_host_coverage'] = facts['Coverage'] == '0 unique bytes read; 0 written; 0 compared; 0 persisted'
            checks['transfer_handoff_preserves_format'] = 'before testing; preserve the current sector format and protection information.' in facts['Next']
            checks['transfer_no_active_commands'] = not any(
                'parted ' in line or 'wipefs --all' in line or '--rw=' in line
                or re.search(r'\bif=(?:/dev/|/proc/self/fd/)', line)
                or 'blkdiscard ' in line or 'smartctl -t ' in line or 'device-self-test' in line
                for line in commands)
        if name in READ_ONLY_CASES:
            checks['no_unapproved_mutation_commands'] = not any(
                'parted ' in line or 'wipefs --all' in line or '--rw=write' in line
                or 'dd if=/dev/zero' in line or 'blkdiscard ' in line for line in commands)
        if name in ('diagnostic-gap', 'diagnostic-command-gap'):
            checks['no_firmware_test_commands'] = not any(
                'smartctl -t ' in line or 'device-self-test' in line for line in commands)
        if name == 'diagnostic-gap':
            checks['completed_read_remains_visible'] = facts['Full readback'].startswith('full logical read complete')
            checks['diagnostic_gap_no_write_credit'] = '; 0 written; 0 compared; 0 persisted' in facts['Coverage']
        if name == 'diagnostic-command-gap':
            checks['no_host_commands'] = not any(
                '--rw=read' in line or re.search(r'\bif=(?:/dev/|/proc/self/fd/)', line)
                for line in commands)
            checks['zero_host_coverage'] = facts['Coverage'] == '0 unique bytes read; 0 written; 0 compared; 0 persisted'
            checks['no_host_readback_explained'] = facts['Full readback'] == 'not established; no host coverage credited'
            checks['no_host_guidance'] = 'No host coverage was credited.' in facts['Next'] and 'Completed host coverage remains recorded.' not in facts['Next']
        if name in ('flush-error', 'cancel'):
            checks['one_partial_change_warning'] = facts['Changes'].count('no rollback') == 1
            checks['unconfirmed_byte_limit_visible'] = 'unconfirmed bytes receive no coverage credit' in facts['Changes']
        if name in ('hot-hdd', 'hot-ssd', 'nvme-temperature'):
            checks['temperature_safeguards_off_visible'] = 'Temperature: off; reported values are still recorded' in compact(buffer)
        return {'scenario': name, 'output': level, 'argv': command,
                'expected_exit': code, 'actual_exit': process.returncode,
                'expected_disposition': disposition,
                'canonical_detailed_contract': 'checked unchanged' if level != 'readable' else 'not applicable: detailed metrics are intentionally hidden',
                'checks': checks, 'leading_facts': facts,
                'status': 'passed' if all(checks.values()) else 'failed',
                'buffer': path.name, 'buffer_sha256': sha(path), 'bytes': len(data),
                'stdout_sha256': hashlib.sha256(process.stdout).hexdigest(),
                'stderr_sha256': hashlib.sha256(process.stderr).hexdigest(),
                'stderr_bytes': len(process.stderr),
                'lines': len(stdout.splitlines()), 'result_lines': len(card.splitlines())}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        cases = list(executor.map(run, ((name, level) for name in names for level in LEVELS)))
    unchanged = {'source_unchanged': sha(script) == hashes['source_sha256'],
                 'canonical_harness_unchanged': sha(canonical_harness) == hashes['canonical_harness_sha256'],
                 'audit_harness_unchanged': sha(this_harness) == hashes['audit_harness_sha256']}
    comparisons = []
    for name in names:
        group = [item for item in cases if item['scenario'] == name]
        reference = next(item for item in group if item['output'] == 'normal')['leading_facts']
        differences = {item['output']: {field: {'normal': reference[field], 'observed': item['leading_facts'][field]}
                                       for field in FIELDS if reference[field] != item['leading_facts'][field]}
                       for item in group if item['leading_facts'] != reference}
        comparisons.append({'scenario': name, 'status': 'failed' if differences else 'passed', 'differences': differences})
    ok = all(unchanged.values()) and all(item['status'] == 'passed' for item in cases + comparisons)
    receipt = {'schema_version': 1, 'version': version, 'source_tree_git_commit': git,
               **hashes, **unchanged, 'python_version': platform.python_version(),
               'python_executable': sys.executable, 'python_executable_sha256': sha(pathlib.Path(sys.executable)),
               'retained_inputs': {'runtime': 'inputs/disktest.py', 'canonical_harness': 'inputs/validate_cli08.py',
                                   'audit_harness': 'inputs/audit_output.py'},
               'started_utc': started, 'finished_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
               'scope': 'Supplementary local output audit: actual noninteractive CLI processes; all built-in synthetic scenarios at all four display modes; no native hardware or physical qualification',
               'concurrent_process_limit': 4, 'scenario_count': len(names), 'display_modes': LEVELS,
               'case_count': len(cases), 'status': 'passed' if ok else 'failed',
               'cases': cases, 'cross_mode_fact_comparisons': comparisons}
    (args.output / 'output-summary.json').write_text(json.dumps(receipt, indent=2) + '\n')
    failures = [{'scenario': item['scenario'], 'output': item['output'],
                 'failed_checks': [key for key, value in item['checks'].items() if not value]}
                for item in cases if item['status'] != 'passed']
    print(json.dumps({'status': receipt['status'], 'cases': len(cases), **hashes, **unchanged,
                      'receipt': str(args.output / 'output-summary.json'), 'failures': failures,
                      'cross_mode_failures': [item for item in comparisons if item['status'] != 'passed']}, indent=2))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
