#!/usr/bin/env python3
"""Read-only release identity checks and disposable installation lifecycle audit.

Only the six known published RC3/RC4 artifacts are accepted. All installation,
wheel, rollback and uninstall steps use an owned temporary directory, isolated
home and venv; all application procedures explicitly use synthetic targets.
This is intake evidence for the published bytes, not RC5 qualification.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import stat
import subprocess
import sys
import tempfile
import venv
import zipfile
from datetime import datetime, timezone


EXPECTED = {
    'DiskTest-0.9.0-rc.3-python.zip': '732c5640164ecc55c0daf258125c9d666fa6749abf4f14df6eca2aab7b89411c',
    'disktest-0.9.0rc3-py3-none-any.whl': '0027298abad8c5b23c7ae98079cfbcd3b8e3b69ed0bd983ab119c4aa07ad1eb7',
    'DiskTest-0.9.0-rc.4-python.zip': 'f1b81c0ad9d02bfd4f552b2bc833644a62cdb8ec3229be5018e27bb5a127fc55',
    'DiskTest-0.9.0-rc.4.pyz': '601fee59acdfcfdfa867cf636af36f814578087cb100d7d056952a21c6e08382',
    'disktest-0.9.0rc4-py3-none-any.whl': '6772dcefd168dab0ddc96ee7cb16aa0734e95b07e67136b60e35437d60be2e5c',
    'disktest-0.9.0rc4.tar.gz': '28abba68c802317eb21dc358ab270fb67e2f114fcf739016d06d69c93fdac9f0',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def extract_source(archive, root):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p = PurePosixPath(info.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in info.filename or stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError('Unsafe archive member')
        z.extractall(root)


def audit(assets, output):
    facts = {}
    for name, expected in EXPECTED.items():
        file = assets / name
        observed = digest(file.read_bytes())
        if observed != expected:
            raise ValueError('Published bytes differ: ' + name)
        facts[name] = {'sha256': observed, 'bytes': file.stat().st_size}
    receipt = {'schema': 1, 'scope': 'Actual published RC3/RC4 downloads; non-root disposable installation/venv and synthetic CLI only',
               'observed_at_utc': datetime.now(timezone.utc).isoformat(),
               'python_version': platform.python_version(), 'platform': platform.system(),
               'kernel': platform.release(), 'architecture': platform.machine(),
               'assets': facts, 'checks': [], 'physical_qualification': False}
    if os.geteuid() == 0:
        raise ValueError('Run this ordinary-account lifecycle audit unprivileged')
    with tempfile.TemporaryDirectory(prefix='disktest-rc5-delivery-') as tmp:
        root = Path(tmp)
        home = root / 'isolated home'
        home.mkdir()
        env = dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(home / 'state'), XDG_CONFIG_HOME=str(home / 'config'),
                   PYTHONDONTWRITEBYTECODE='1', PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1', LC_ALL='C.UTF-8', LANG='C.UTF-8')
        for key in ('SUDO_UID', 'SUDO_GID', 'SUDO_USER', 'PYTHONPATH', 'PYTHONHOME'):
            env.pop(key, None)
        for version in ('3','4'):
            extract_source(assets / ('DiskTest-0.9.0-rc.' + version + '-python.zip'), root)
        sources = {n: root / ('DiskTest-0.9.0-rc.' + n + '-python') for n in ('3','4')}
        python = [sys.executable, '-I', '-S', '-B']

        def run(label, argv):
            result = subprocess.run(list(map(str, argv)), cwd=str(root), env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=75)
            row = {'label': label, 'exit': result.returncode,
                   'stdout_sha256': digest(result.stdout), 'stderr_sha256': digest(result.stderr),
                   'status': 'passed' if result.returncode == 0 else 'failed'}
            receipt['checks'].append(row)
            if result.returncode:
                # Keep evidence rather than make a false pass; output is isolated
                # and only retained outside the repo by the caller when debugging.
                message = result.stderr.decode('utf-8', 'replace')[-800:].replace(str(root), '<temporary>')
                raise ValueError(label + ': ' + message)
            return result.stdout

        def expect(label, value):
            receipt['checks'].append({'label': label, 'status': 'passed' if value else 'failed'})
            if not value:
                raise ValueError(label)

        def version(label, entry, n):
            ret = run(label, entry + ['--version'])
            expect(label + ' expected version', ret.strip() == ('disktest 0.9.0-rc.' + n).encode())

        def simulation(label, entry):
            buffer = run(label, entry + ['inspect', '--simulate', 'sata-ssd', '--yes', '--no-log', '--color', 'never'])
            expect(label + ' no qualification workload', b'No qualification workload was started' in b' '.join(buffer.split()))

        def installer(n):
            return python + [sources[n] / 'install.py']

        def group(name, action):
            start = len(receipt['checks'])
            try:
                action()
            except (ValueError, OSError, subprocess.TimeoutExpired, subprocess.SubprocessError) as exc:
                receipt['checks'].append({'label': name + ' completion', 'status': 'failed', 'reason': str(exc).replace(str(root), '<temporary>')[:800]})
            else:
                expect(name + ' completion', all(r['status'] == 'passed' for r in receipt['checks'][start:]))

        def portable_source():
            for label, entry in [('source', python + [sources['4'] / 'disktest.py']),
                                 ('pyz', python + [assets / 'DiskTest-0.9.0-rc.4.pyz'])]:
                version(label + ' version', entry, '4')
                simulation(label + ' inspection', entry)

        def custom_upgrade():
            prefix = root / 'managed prefix ü'
            common = ['--scope', 'custom', '--prefix', prefix, '--json']
            run('RC3 custom preview', installer('3') + common)
            expect('custom preview leaves prefix absent', not prefix.exists())
            run('RC3 custom install', installer('3') + common + ['--apply'])
            entry = [prefix / 'bin/disktest']
            version('installed RC3', entry, '3')
            operator = prefix / 'operator-record.txt'
            operator.write_text('preserve\n')
            update = json.loads(run('RC4 upgrade actual source', installer('4') + common + ['--apply']))
            version('installed RC4', entry, '4')
            simulation('installed RC4 inspection', entry)
            repeat = json.loads(run('RC4 repeat', installer('4') + common + ['--apply']))
            expect('idempotent install', repeat.get('status') == 'unchanged')
            transaction = update.get('transaction')
            expect('upgrade transaction printed', bool(transaction))
            run('RC4 rollback preview', installer('4') + ['rollback'] + common + ['--transaction', transaction])
            version('preview kept RC4 active', entry, '4')
            run('RC4 rollback apply', installer('4') + ['rollback'] + common + ['--transaction', transaction, '--apply'])
            version('rollback restored RC3', entry, '3')
            run('RC4 upgrade again', installer('4') + common + ['--apply'])
            version('re-upgrade RC4', entry, '4')
            run('uninstall preview', installer('4') + ['uninstall'] + common)
            expect('preview kept command', Path(entry[0]).is_file())
            run('uninstall apply', installer('4') + ['uninstall'] + common + ['--apply'])
            expect('uninstall removed only managed command and preserved operator record',
                   not Path(entry[0]).exists() and operator.read_text() == 'preserve\n')

        def user_scope():
            common = ['--scope', 'user', '--json']
            prefix = home / '.local'
            run('user scope preview', installer('4') + common)
            expect('default user prefix absent on preview', not prefix.exists())
            run('user scope install', installer('4') + common + ['--apply'])
            entry = [prefix / 'bin/disktest']
            version('user command version', entry, '4')
            simulation('user command inspection', entry)
            run('user scope uninstall', installer('4') + ['uninstall'] + common + ['--apply'])
            expect('user command removed', not Path(entry[0]).exists())

        def portable_prefix():
            prefix, moved = root / 'portable prefix', root / 'relocated ü portable'
            run('portable prefix install', installer('4') + ['--scope', 'portable', '--prefix', prefix, '--apply', '--json'])
            version('portable installed version', [prefix / 'bin/disktest'], '4')
            prefix.rename(moved)
            version('relocated installed version', [moved / 'bin/disktest'], '4')
            simulation('relocated inspection', [moved / 'bin/disktest'])
            run('relocated uninstall', installer('4') + ['uninstall', '--prefix', moved, '--apply', '--json'])
            expect('relocated entry removed', not (moved / 'bin/disktest').exists())

        def wheel_lifecycle():
            environment = root / 'wheel environment'
            venv.EnvBuilder(with_pip=True).create(environment)
            pip = [environment / 'bin/python', '-m', 'pip', '--disable-pip-version-check']
            entry = [environment / 'bin/disktest']
            first = assets / 'disktest-0.9.0rc3-py3-none-any.whl'
            second = assets / 'disktest-0.9.0rc4-py3-none-any.whl'
            run('wheel RC3 install', pip + ['install', '--no-index', '--no-deps', first])
            version('wheel RC3 version', entry, '3')
            run('wheel RC4 upgrade', pip + ['install', '--no-index', '--no-deps', '--upgrade', second])
            version('wheel RC4 version', entry, '4')
            simulation('wheel RC4 inspection', entry)
            marker = environment / 'operator-record.txt'
            marker.write_text('preserve\n')
            run('wheel RC3 explicit downgrade', pip + ['install', '--no-index', '--no-deps', first])
            version('wheel rollback version', entry, '3')
            run('wheel uninstall', pip + ['uninstall', '-y', 'disktest'])
            expect('wheel uninstall preserves unrelated data', not Path(entry[0]).exists() and marker.read_text() == 'preserve\n')
            wheelhouse = root / 'rebuilt wheel'
            wheelhouse.mkdir()
            run('offline PEP 517 wheel build from actual RC4 sdist',
                pip + ['wheel', '--no-index', '--no-deps', '--no-build-isolation', '--wheel-dir', wheelhouse, assets / 'disktest-0.9.0rc4.tar.gz'])
            rebuilt = wheelhouse / second.name
            expect('sdist rebuilt exact published wheel bytes', rebuilt.is_file() and digest(rebuilt.read_bytes()) == EXPECTED[second.name])
            run('sdist-derived wheel install', pip + ['install', '--no-index', '--no-deps', rebuilt])
            version('sdist-derived installation', entry, '4')
            simulation('sdist-derived inspection', entry)
            run('sdist-derived wheel uninstall', pip + ['uninstall', '-y', 'disktest'])

        for name, action in [('source and pyz', portable_source), ('real managed upgrade/rollback', custom_upgrade),
                             ('ordinary user scope', user_scope), ('portable relocation', portable_prefix),
                             ('actual wheel and sdist lifecycle', wheel_lifecycle)]:
            group(name, action)
    receipt['status'] = 'passed' if all(r['status'] == 'passed' for r in receipt['checks']) else 'failed'
    receipt['not_run'] = ['actual elevated system install/upgrade', 'shell hooks on all shells and OS versions',
                          'non-Linux runtime', 'physical storage operations']
    output.write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    print(receipt['status'], len(receipt['checks']), 'checks')
    for row in receipt['checks']:
        if row['status'] != 'passed':
            print(row['label'], row.get('reason', row.get('exit')))
    return 0 if receipt['status'] == 'passed' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.exit(audit(args.assets.resolve(), args.output.resolve()))
