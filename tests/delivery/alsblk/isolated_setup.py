"""Run separately with unprivileged bubblewrap. Never touches host destinations."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile
from fixture_release import synthetic
from test_setup import builder

def run():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    record = {'standalone': True, 'still_simulated': 'private namespaces and disposable prefixes only', 'trials': []}
    target = builder.SOURCE / 'alsblk.py'
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        (top / '.disposable-alsblk-lab').touch()
        for tag, shell in [('dash', ['/bin/dash']), ('bash-posix-compat32', ['/bin/bash', '--posix', '-O', 'compat32'])]:
            step = []
            for rev in ['a', 'b']:
                source = top / ('source ' + rev)
                shutil.copytree(builder.SOURCE, source, dirs_exist_ok=True)
                if rev == 'b':
                    script = source / 'alsblk.py'
                    script.write_bytes(synthetic(script.read_bytes()))
                version, files = builder.payloads(source)
                with zipfile.ZipFile(io.BytesIO(files['alsblk-setup-v' + version + '.zip'])) as z:
                    assert len(z.namelist()) == 6 and z.read('alsblk.py') == files['alsblk.py']
                    z.extractall(top / ('payload ' + rev))
            home = top / 'home space'
            local = top / 'system'
            home.mkdir()
            local.mkdir()
            dst = home / '.local/bin/alsblk'
            syscmd = local / 'bin/alsblk'

            def invoke(name, *args, rc=0, rev='a', uid=1000, command=None, h='/home/A B'):
                cmd = [
                    'bwrap', '--die-with-parent', '--unshare-user', '--uid', str(uid),
                    '--gid', str(uid), '--unshare-pid', '--ro-bind', '/usr', '/usr',
                    '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
                    '--symlink', 'usr/bin', '/bin', '--dev', '/dev', '--proc', '/proc',
                    '--tmpfs', '/tmp', '--ro-bind', str(top), '/trial',
                    '--bind', str(local), '/usr/local', '--bind', str(home), '/home/A B',
                    '--clearenv', '--setenv', 'HOME', h, '--setenv', 'PATH',
                    '/trial:/usr/local/bin:/usr/bin:/bin', '--setenv', 'LC_ALL', 'C.UTF-8',
                    '--chdir', '/tmp', '--',
                ]
                program = command or shell + ['/trial/payload ' + rev + '/setup.sh', *args]
                run = subprocess.run(cmd + program, capture_output=True, timeout=8)
                assert run.returncode == rc, (tag, name, run.returncode, run.stderr)
                step.append(dict(test=name, code=rc, why=run.stderr.decode().strip()[:120]))
                return run.stdout

            invoke('default user', 'install')
            assert dst.is_symlink() and dst.read_bytes() == target.read_bytes() and (not syscmd.exists())
            original = dst.resolve()
            invoke('user repeated', 'install', '--user')
            assert dst.resolve() == original
            assert b'--live' in invoke('actual user --auto-help', command=['/home/A B/.local/bin/alsblk', '--auto-help'])
            invoke('system denied', 'install', '--system', rc=3)
            invoke('system only', 'install', '--system', uid=0)
            assert syscmd.read_bytes() == target.read_bytes() and dst.exists()
            assert b'--live' in invoke('actual system --auto-help', command=['/usr/local/bin/alsblk', '--auto-help'])
            syscmd.unlink()
            invoke('restore system link', 'repair', '--system', uid=0)
            assert syscmd.is_symlink() and syscmd.read_bytes() == target.read_bytes()
            syscmd.resolve().unlink()
            invoke('wrong system media', 'repair', '--system', uid=0, rev='b', rc=3)
            invoke('restore system program', 'repair', '--system', uid=0)
            assert syscmd.read_bytes() == target.read_bytes()
            invoke('system removal', 'uninstall', '--system', uid=0)
            assert dst.exists() and (not syscmd.is_symlink())
            invoke('user removal', 'uninstall')
            assert not dst.is_symlink()
            invoke('refuse paired elevation from user media', 'install', '--both', rc=3)
            assert not dst.is_symlink() and not syscmd.is_symlink()
            invoke('first user', 'install', '--user')
            invoke('first system', 'install', '--system', uid=0)
            assert dst.read_bytes() == syscmd.read_bytes() == target.read_bytes()
            invoke('upgrade user', 'upgrade', '--user', rev='b')
            invoke('upgrade system', 'upgrade', '--system', uid=0, rev='b')
            assert dst.read_bytes() == syscmd.read_bytes() and dst.resolve() != original and original.exists()
            invoke('user only uninstall', 'uninstall', '--user', rev='b')
            assert syscmd.is_file() and not dst.is_symlink()
            invoke('restore user', 'install', '--user', rev='b')
            invoke('remove system', 'uninstall', '--system', uid=0, rev='b')
            invoke('remove user', 'uninstall', '--user', rev='b')
            assert not syscmd.is_symlink() and not dst.is_symlink()
            invoke('repeated removal', 'uninstall', '--user')
            dst.write_text('someone else')
            invoke('unmanaged collision', 'install', rc=3)
            invoke('unmanaged uninstall', 'uninstall', rc=3)
            assert dst.read_text() == 'someone else'
            dst.unlink()
            dst.symlink_to('other')
            invoke('unmanaged link', 'install', rc=3)
            assert dst.is_symlink()
            dst.unlink()
            invoke('root both rejected', 'install', '--both', uid=0, rc=3)
            invoke('relative home', 'install', h='relative', rc=3)
            invoke('unknown option', 'install', '--global', rc=2)
            invoke('clean install', 'install')
            dst.write_text('locally modified')
            invoke('edited uninstall', 'uninstall', rc=3)
            invoke('edited upgrade', 'install', rev='b', rc=3)
            assert dst.read_text() == 'locally modified'
            (top / 'payload b/alsblk.py').write_text('mismatch')
            invoke('mismatched payload', 'install', '--system', uid=0, rev='b', rc=1)
            assert not syscmd.exists()
            record['trials'].append(dict(shell=tag, asserted_steps=step, count=len(step)))
            print(tag, len(step))
            shutil.rmtree(home)
            shutil.rmtree(local)
    print(json.dumps(record))


if __name__ == '__main__':
    run()
