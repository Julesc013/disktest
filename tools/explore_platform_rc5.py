#!/usr/bin/env python3
"""Explicitly limited native-host CLI probes; never accept a device operand."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from source_metadata import runtime_binding, runtime_declarations


ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--platform', choices=('Linux', 'Darwin'), required=True)
    parser.add_argument('--architecture', required=True)
    parser.add_argument('--python-version')
    parser.add_argument('--expect-python-refusal', action='store_true', help='Require an actual interpreter below the supported floor; only refusal cases')
    parser.add_argument('--portable', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    system, machine, interpreter = platform.system(), platform.machine(), platform.python_version()
    if (system != args.platform or machine != args.architecture or
            (args.python_version and interpreter != args.python_version)):
        parser.error('Actual native host/interpreter does not match requested probe')
    old_python = sys.version_info < (3, 8)
    if args.expect_python_refusal != old_python:
        parser.error('Actual interpreter age does not match requested supported/refusal scope')
    if not hasattr(os, 'geteuid') or os.geteuid() == 0:
        parser.error('Only ordinary-account exploratory probes are permitted')
    before = runtime_binding(ROOT)
    version = runtime_declarations(ROOT / 'disktest.py')['VERSION']
    commands = [
        ('version', ['--version']), ('help', ['--help']),
        ('catalog', ['catalog', 'steps', '--no-log']),
        ('config', ['config', 'show', '--json', '--no-log']),
        ('synthetic-inspection', ['inspect', '--simulate', 'sata-ssd', '--yes', '--no-log', '--color', 'never']),
        ('synthetic-plan', ['--simulate', 'sata-ssd', '--plan-only', '--no-log', '--color', 'never']),
    ]
    routes = [('source', ROOT / 'disktest.py')]
    portable_identity = None
    if args.portable:
        if not args.portable.is_file():
            parser.error('Portable artifact is not a regular file')
        manifest = json.loads((args.portable.parent / 'DELIVERY_MANIFEST.json').read_text())
        file_record = manifest.get('files', {}).get(args.portable.name, {})
        actual = sha(args.portable.read_bytes())
        if (manifest.get('version') != version or manifest.get('runtime_tree_sha256') != before['runtime_tree_sha256'] or
                manifest.get('formats', {}).get('pyz') != args.portable.name or file_record.get('sha256') != actual or
                file_record.get('bytes') != args.portable.stat().st_size):
            parser.error('Portable artifact identity differs from source-bound delivery manifest')
        portable_identity = {'sha256': actual, 'delivery_commit': manifest['commit']}
        routes.append(('portable', args.portable.resolve()))
    checks = []
    with tempfile.TemporaryDirectory(prefix='disktest-exploratory-native-') as work:
        base = Path(work)
        home = base / 'home'
        home.mkdir()
        env = dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(home / 'state'))
        env.pop('DISKTEST_ADVISORY_DEFAULT', None)
        for route, entry in routes:
            for label, argv in commands:
                try:
                    got = subprocess.run([sys.executable, '-I', '-S', '-B', str(entry)] + argv,
                                         cwd=base, env=env, stdin=subprocess.DEVNULL,
                                         capture_output=True, timeout=30)
                    if system != 'Linux' or old_python:
                        # The source/portable entry rejects before the package
                        # bootstrap. Match either exact reviewed refusal, not
                        # a generic exit code or arbitrary subprocess failure.
                        scope_messages = (b'DiskTest requires Linux and Python 3.8 or newer.\n',
                            b'DiskTest 0.9 and 1.0 support Linux only. Native ports are planned for 2.0.\n')
                        good = got.returncode == 125 and not got.stdout and got.stderr in scope_messages
                        reason = 'expected-python-refusal' if old_python else 'expected-platform-refusal'
                        status = reason if good else 'unexpected-disposition'
                    else:
                        good = got.returncode == 0 and bool(got.stdout.strip())
                        if good and label == 'version':
                            good = got.stdout.strip() == ('disktest ' + version).encode('ascii')
                        elif good and label == 'config':
                            report = json.loads(got.stdout)
                            good = (report['version'] == version and report['target_accessed'] is False and
                                    report['operation_authorization'] is False)
                        elif good and label.startswith('synthetic-'):
                            good = b'SIMULATION - no real device access' in got.stdout
                        status = 'passed' if good else 'failed'
                    checks.append({'route': route, 'case': label, 'exit': got.returncode, 'status': status,
                                   'stdout_sha256': sha(got.stdout), 'stderr_sha256': sha(got.stderr),
                                   'stdout_bytes': len(got.stdout), 'stderr_bytes': len(got.stderr),
                                   'scope_refusal': got.stderr.decode('ascii').strip() if status in ('expected-platform-refusal', 'expected-python-refusal') else None})
                except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
                    checks.append({'route': route, 'case': label, 'status': 'failed', 'error': type(exc).__name__})
    wanted = 'expected-python-refusal' if old_python else 'passed' if system == 'Linux' else 'expected-platform-refusal'
    passed = all(row['status'] == wanted for row in checks) and runtime_binding(ROOT) == before
    record = {'schema': 1, **before, 'source_commit': subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip(),
              'program_version': version, 'python_version': interpreter, 'platform': system,
              'architecture': machine, 'kernel': platform.release(), 'checks': checks,
              'scope': 'Native host target-free CLI and explicit synthetic inspection/plan; only refusal on unsupported hosts',
              'physical_target_access': False, 'physical_qualification': False, 'full_suite': False,
              'portable_identity': portable_identity,
              'status': wanted if passed else 'failed'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')
    print(json.dumps({key: record[key] for key in ('source_commit', 'python_version', 'platform', 'architecture', 'status')}, sort_keys=True))
    print('Observed cases:', len(checks), '|', record['status'])
    for row in checks:
        if row['status'] != wanted:
            print('Unexpected:', row)
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
