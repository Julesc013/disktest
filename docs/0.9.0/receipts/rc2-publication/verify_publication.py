#!/usr/bin/env python3
"""Independently verify newly published DiskTest RC2 assets; no source edits."""
import argparse
from collections import Counter
import concurrent.futures
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import subprocess
import sys
import traceback
import urllib.parse
import urllib.request
import uuid
import zipfile

REPOSITORY = 'Julesc013/disktest'
VERSION = '0.9.0-rc.2'
TAG = 'v' + VERSION
TITLE = 'DiskTest 0.9.0 RC 2'
COMMIT = '78ca6ece36e40464babc7e9bd76958fb7a380866'
TREE = '08d99026e6325acee0c879556c4582ece046b665'
RUNTIME = '13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb'
ZIP_NAME = 'DiskTest-' + VERSION + '-python.zip'
ASSETS = (ZIP_NAME, 'VALIDATION.json', 'SHA256SUMS')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(str(temporary), str(path))


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def require(value, message):
    if not value:
        raise AssertionError(message)


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root)] + list(args), text=True).strip()


def run(argv, stem, directory, cwd=None, timeout=60):
    completed = subprocess.run(argv, cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    stdout = directory / (stem + '.stdout.txt')
    stderr = directory / (stem + '.stderr.txt')
    stdout.write_bytes(completed.stdout)
    stderr.write_bytes(completed.stderr)
    row = {'name': stem, 'argv': list(map(str, argv)), 'returncode': completed.returncode,
           'stdout_path': str(stdout), 'stderr_path': str(stderr),
           'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr),
           'stdout': completed.stdout.decode('utf-8'), 'stderr': completed.stderr.decode('utf-8')}
    return row


def download(asset, directory):
    name = asset['name']
    expected_url = 'https://github.com/' + REPOSITORY + '/releases/download/' + TAG + '/' + name
    require(asset['browser_download_url'] == expected_url, 'Unexpected public asset URL: ' + name)
    request = urllib.request.Request(expected_url, headers={'User-Agent': 'DiskTest-RC2-publication-verification',
                                                            'Accept': 'application/octet-stream'})
    path = directory / name
    temporary = directory / (name + '.part')
    maximum = 256 * 1024 * 1024 if name == ZIP_NAME else 16 * 1024 * 1024
    count = 0
    with urllib.request.urlopen(request, timeout=60) as response, temporary.open('wb') as output:
        require(response.status == 200, 'Public download did not return 200: ' + name)
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            count += len(chunk)
            require(count <= maximum, 'Public asset exceeds bounded expected size: ' + name)
            output.write(chunk)
        parsed = urllib.parse.urlsplit(response.geturl())
        transport = {'status': response.status, 'final_host': parsed.hostname,
                     'final_path': parsed.path, 'content_type': response.headers.get('Content-Type'),
                     'content_length': response.headers.get('Content-Length')}
    os.replace(str(temporary), str(path))
    actual = sha(path)
    require(count == asset['size'], 'Public bytes differ from GitHub asset size: ' + name)
    declared = asset.get('digest')
    if declared is not None:
        require(declared == 'sha256:' + actual, 'Public bytes differ from GitHub digest: ' + name)
    return {'url': expected_url, 'bytes': count, 'sha256': actual,
            'github_asset_id': asset['id'], 'github_digest': declared,
            'metadata_digest_verified': declared == 'sha256:' + actual,
            'downloaded_utc': now(), 'transport': transport}


def extract_checked(archive_path, directory):
    require(not directory.exists(), 'Extraction destination must be fresh')
    root_name = 'DiskTest-' + VERSION + '-python'
    with zipfile.ZipFile(archive_path) as bundle:
        names = bundle.namelist()
        require(len(names) == len(set(names)) and 0 < len(names) < 10000, 'ZIP names duplicated or unbounded')
        require(sum(item.file_size for item in bundle.infolist()) < 1024 * 1024 * 1024, 'ZIP contents unbounded')
        require(bundle.testzip() is None, 'ZIP CRC verification failed')
        for item in bundle.infolist():
            path = PurePosixPath(item.filename)
            mode = item.external_attr >> 16
            require(not path.is_absolute() and '\\' not in item.filename and
                    path.parts[0] == root_name and all(part not in ('.', '..') for part in path.parts) and
                    stat.S_ISREG(mode) and not mode & 0o7000 and not item.is_dir(),
                    'Unsafe ZIP member: ' + item.filename)
        for item in bundle.infolist():
            target = directory / item.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(item))
            target.chmod((item.external_attr >> 16) & 0o777)
    return directory / root_name, len(names)


def installer_smoke(extracted, destination):
    prefix = destination / ('disposable-install-prefix-' + uuid.uuid4().hex[:12])
    logs = destination / 'installer-logs'
    logs.mkdir()
    installer = extracted / 'install.py'
    base = [sys.executable, '-I', '-S', '-B', str(installer), '--product', 'disktest',
            '--scope', 'custom', '--prefix', str(prefix), '--disktest-shell', 'none', '--no-inventory']
    checks = {'fresh_prefix_absent': not prefix.exists()}
    steps = []
    def invoke(name, argv):
        row = run(argv, name, logs, cwd=extracted)
        steps.append(row)
        save(destination / 'public-download-install-smoke.json',
             {'schema': 1, 'status': 'running', 'checks': checks, 'steps': steps, 'prefix': str(prefix)})
        require(row['returncode'] == 0 and not row['stderr'], 'Installer smoke command failed: ' + name)
        return row['stdout']
    preview = json.loads(invoke('01-preview', base + ['--json']))
    checks['default_preview_leaves_prefix_absent'] = preview['status'] == 'preview' and not prefix.exists()
    checks['preview_changes_only_prefix'] = all(
        os.path.commonpath((str(prefix), action['path'])) == str(prefix) for action in preview['actions'])
    require(all(checks.values()), 'Preview changed state or escaped the disposable prefix')
    applied = json.loads(invoke('02-apply', base + ['--apply', '--json']))
    checks['installation_committed'] = applied['status'] == 'committed'
    entry = prefix / 'bin/disktest'
    runtimes = list(prefix.glob('share/disktest/versions/*/disktest.py'))
    checks['installed_executable_present'] = entry.is_file() and os.access(entry, os.X_OK)
    checks['installed_runtime_matches_download'] = len(runtimes) == 1 and sha(runtimes[0]) == sha(extracted / 'disktest.py')
    checks['only_disktest_product_manifest'] = (prefix / 'share/disktools/disktest.json').is_file() and not (prefix / 'share/disktools/lsblk-auto.json').exists()
    require(all(checks.values()), 'Installed files failed verification')
    checks['installed_version_correct'] = invoke('03-installed-version', [str(entry), '--version']).strip() == 'disktest ' + VERSION
    output = invoke('04-installed-simulation', [str(entry), '--simulate', 'sata-ssd', '--plan-only', '--no-log'])
    checks['synthetic_plan_only_completed'] = 'PLAN ONLY: no test' in output and 'SYNTHETIC' in output
    preview_remove = json.loads(invoke('05-uninstall-preview', base + ['uninstall', '--json']))
    checks['uninstall_preview_preserves_entry'] = preview_remove['status'] == 'preview' and entry.is_file()
    removed = json.loads(invoke('06-uninstall-apply', base + ['uninstall', '--apply', '--json']))
    checks['uninstall_committed'] = removed['status'] == 'committed'
    checks['engine_entry_removed'] = not entry.exists()
    checks['engine_runtime_removed'] = not runtimes[0].exists()
    checks['product_manifest_removed'] = not (prefix / 'share/disktools/disktest.json').exists()
    require(all(checks.values()), 'Fresh installer smoke failed')
    record = {'schema': 1, 'check': 'public_download_install_smoke', 'status': 'passed',
              'source_commit': COMMIT, 'runtime_sha256': sha(extracted / 'disktest.py'),
              'installer_sha256': sha(installer), 'source_directory': str(extracted),
              'prefix': str(prefix), 'python': platform.python_version(), 'interpreter': sys.executable,
              'finished_utc': now(), 'scope': 'Disposable custom prefix only; no shell startup edits, sudo, native physical disk commands or system/user installation. Installed executable runs only version and synthetic plan-only.',
              'checks': checks, 'steps': steps,
              'remaining_prefix_files': sorted(str(path.relative_to(prefix)) for path in prefix.rglob('*') if path.is_file())}
    save(destination / 'public-download-install-smoke.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent / 'source')
    parser.add_argument('--release-json', type=Path, required=True)
    parser.add_argument('--tag-json', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent / 'verification')
    parser.add_argument('--skip-download', action='store_true', help='Recheck already downloaded bytes after an interrupted verification')
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    downloads = output / 'downloads'
    downloads.mkdir(exist_ok=True)
    record = {'schema': 1, 'document_type': 'post_publication_verification', 'status': 'running',
              'repository': REPOSITORY, 'version': VERSION, 'source_commit': COMMIT, 'source_tree': TREE,
              'runtime_sha256': RUNTIME, 'verification_harness_sha256': sha(Path(__file__)),
              'started_utc': now(), 'independent_checks': {},
              'physical_qualification_performed': False, 'unassisted_operator_qualification_performed': False}
    path = output / 'publication-verification.json'
    save(path, record)
    try:
        release = json.loads(args.release_json.read_text())
        tag = json.loads(args.tag_json.read_text())
        require(git(root, 'rev-parse', 'HEAD') == COMMIT and git(root, 'rev-parse', 'HEAD^{tree}') == TREE,
                'Verification checkout differs from expected remote candidate')
        require(sha(root / 'disktest.py') == RUNTIME, 'Runtime differs from frozen RC2 source')
        require(release['tag_name'] == TAG and release['name'] == TITLE and
                release['target_commitish'] == COMMIT and release['draft'] is False and
                release['prerelease'] is True and bool(release['published_at']), 'Release metadata mismatch')
        require(tag['ref'] == 'refs/tags/' + TAG and tag['object']['type'] == 'commit' and
                tag['object']['sha'] == COMMIT, 'Public tag does not identify the release commit')
        assets = {asset['name']: asset for asset in release['assets']}
        require(len(assets) == len(release['assets']) and set(assets) == set(ASSETS) and
                all(asset['state'] == 'uploaded' for asset in assets.values()), 'Published assets incomplete, extra or duplicated')
        save(output / 'release-metadata.json', release)
        save(output / 'tag-metadata.json', tag)
        record['raw_metadata'] = {name: {'path': name, 'sha256': sha(output / name)}
                                  for name in ('release-metadata.json', 'tag-metadata.json')}
        record.update(release_url=release['html_url'], published_at_utc=release['published_at'],
                      release_id=release['id'], tag=TAG, tag_commit=COMMIT, prerelease=True)
        record['independent_checks']['tag_and_release_target_equal_validated_source'] = True
        print('Verified published release metadata and immutable tag.', flush=True)
        if args.skip_download:
            downloaded = json.loads((output / 'downloads.json').read_text())
            for name, row in downloaded.items():
                require(sha(downloads / name) == row['sha256'] and (downloads / name).stat().st_size == row['bytes'],
                        'Retained download changed: ' + name)
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                rows = list(pool.map(lambda name: (name, download(assets[name], downloads)), ASSETS))
            downloaded = dict(rows)
            save(output / 'downloads.json', downloaded)
        record['downloaded_assets'] = downloaded
        record['independent_checks']['public_asset_sizes_equal_github_metadata'] = True
        record['independent_checks']['public_asset_hashes_equal_github_metadata'] = all(row['metadata_digest_verified'] for row in downloaded.values())
        save(path, record)
        print('Downloaded all three public assets and checked their metadata.', flush=True)
        sys.path.insert(0, str(root / 'tools'))
        from publish_release import local_release
        local = local_release(root, downloads, COMMIT, root / 'docs' / ('RELEASE_' + VERSION + '.md'))
        require(release['body'] == local['body'], 'Published notes differ from committed RC2 notes')
        for name, info in local['files'].items():
            require(assets[name]['label'] == info['label'], 'Published asset label mismatch: ' + name)
        save(output / 'independent-local-release.json', local)
        record['independent_checks'].update(checksums_bind_exact_zip_and_validation=True,
            public_archive_equals_independent_build_of_release_commit=True,
            embedded_interpreter_receipts_revalidated_against_exact_source_catalog=True,
            published_notes_equal_committed_notes=True)
        validation = json.loads((downloads / 'VALIDATION.json').read_text())
        published = {}
        for key, evidence in sorted(validation['interpreters'].items()):
            suite = evidence['suite']
            published[key] = {'python_version': suite['python_version'],
                'test_methods_run': suite['test_methods_run'],
                'test_outcome_counts': dict(Counter(row['status'] for row in suite['test_outcomes'])),
                'failure_entries': suite['failure_entries'], 'error_entries': suite['error_entries'],
                'skips': suite['skips'], 'source_tests_and_fixtures_unchanged': suite['source_tests_and_fixtures_unchanged'],
                'duration_seconds': suite['duration_seconds'], 'cli_scenarios': len(evidence['cli']['cases']),
                'cli_status': evidence['cli']['status'], 'package_check_count': evidence['package']['check_count'],
                'package_status': evidence['package']['status'], 'package_checksums': evidence['package']['checksums']}
        record['published_interpreter_evidence'] = published
        native = validation['native_regular_files']
        record['native_regular_files'] = {key: native[key] for key in
            ('status', 'python_version', 'source_unchanged', 'harness_unchanged',
             'native_executables_unchanged', 'unavailable')}
        record['native_regular_files'].update(checks=len(native['checks']), commands=len(native['commands']))
        save(path, record)
        print('Independent byte-for-byte rebuild and all embedded receipt bindings verified.', flush=True)
        extracted, members = extract_checked(downloads / ZIP_NAME, output / 'extracted')
        manifest = json.loads((extracted / 'RELEASE_MANIFEST.json').read_text())
        require(manifest['commit'] == COMMIT and manifest['tree'] == TREE and
                manifest['runtime_sha256'] == RUNTIME, 'Extracted release manifest mismatch')
        record['independent_checks']['archive_crc_and_safe_paths'] = True
        record['archive_members'] = members
        suite_path = output / 'embedded-suite-3.12.json'
        save(suite_path, validation['interpreters']['3.12']['suite'])
        fresh_path = output / 'public-download-package-verification.json'
        verifier = run([sys.executable, '-B', str(extracted / 'tools/verify_release08.py'),
            '--root', str(extracted), '--suite-report', str(suite_path), '--output', str(fresh_path)],
            'fresh-package-verification', output, cwd=extracted, timeout=120)
        save(output / 'fresh-package-verification-command.json', verifier)
        require(verifier['returncode'] == 0 and not verifier['stderr'], 'Fresh downloaded package verification failed')
        fresh = json.loads(fresh_path.read_text())
        require(fresh['status'] == 'passed' and fresh['runtime_sha256'] == RUNTIME, 'Fresh package receipt mismatch')
        record['independent_checks']['extracted_package_fresh_verification'] = True
        record['fresh_downloaded_package'] = {key: value for key, value in fresh.items() if key not in ('checks', 'cli_runs')}
        record['fresh_verifier_receipt'] = {'path': fresh_path.name, 'sha256': sha(fresh_path)}
        save(path, record)
        print('Fresh extracted package verification passed: %d checks.' % fresh['check_count'], flush=True)
        smoke = installer_smoke(extracted, output)
        smoke_path = output / 'public-download-install-smoke.json'
        record['fresh_installer_smoke'] = {'path': smoke_path.name, 'sha256': sha(smoke_path),
            'status': smoke['status'], 'actual_commands': len(smoke['steps']), 'scope': smoke['scope']}
        record['status'] = 'passed'
        record['checked_utc'] = now()
        record['scope'] = 'Independent public-asset downloads, exact-source rebuild and embedded receipt validation, plus fresh verification of the extracted published package and a disposable-prefix installer smoke. Published full suites are retained evidence, not newly rerun suites.'
        save(path, record)
        print(json.dumps({'status': 'passed', 'receipt': str(path), 'source_commit': COMMIT,
                          'runtime_sha256': RUNTIME, 'package_checks': fresh['check_count'],
                          'installer_commands': len(smoke['steps'])}, indent=2), flush=True)
        return 0
    except BaseException as error:
        record['status'] = 'failed'
        record['checked_utc'] = now()
        record['error'] = repr(error)
        save(path, record)
        (output / 'verification-error.txt').write_text(traceback.format_exc())
        raise


if __name__ == '__main__':
    sys.exit(main())
