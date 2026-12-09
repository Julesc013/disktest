#!/usr/bin/env python3
"""Capture/verify real DiskTest CLI transcript projections, without images.

Every invocation uses a built-in synthetic target. A displayed synthetic
command is an observation of the simulator, never a physical device action.
The matrix checks all scenarios at all five equal display/file levels, plus
all 25 independent combinations on the same representative workload.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from disktest_core import events
from source_metadata import runtime_binding, verify_runtime_binding
from validate_cli08 import EXPECTED, RESULT_LABELS, check_cli_result, runtime_metadata

LEVELS = events.LOG_LEVELS
REPRESENTATIVE = 'sas-short-same-hour'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def event_rows(body):
    rows = [json.loads(line) for line in body.splitlines()]
    if not rows or [r['sequence'] for r in rows] != list(range(1, len(rows) + 1)):
        raise ValueError('Missing or noncontiguous Debug events')
    if len({r['session'] for r in rows}) != 1:
        raise ValueError('Mixed invocation identities')
    return rows


def project(rows, level):
    return ''.join(events.render_event(events.Event(json.dumps(row, ensure_ascii=True, sort_keys=True,
        separators=(',', ':'), allow_nan=False)), level) for row in rows)


def validate_case(name, display, log, code, console, journal, stderr):
    expected_code, expected_disposition = EXPECTED[name]
    if code != expected_code:
        raise ValueError('Expected exit %s, got %s' % (expected_code, code))
    if '\x1b' in console or 'Traceback (most recent call last)' in console or 'Traceback (most recent call last)' in stderr:
        raise ValueError('Captured plain output contains controls or a traceback')
    if display == 'none' and console:
        raise ValueError('Silent display emitted routine output')
    if log == 'none' and journal is not None or log != 'none' and journal is None:
        raise ValueError('Log choice does not match actual activity file')
    if display == log and display != 'none' and console != journal:
        raise ValueError('Equal-level console and activity file are not byte-identical')
    rows = event_rows(console) if display == 'debug' else event_rows(journal) if log == 'debug' else None
    if rows:
        if log != 'none' and rows[-1]['kind'] != 'journal.close':
            raise ValueError('Debug record did not reach its journal close boundary')
        if log != 'debug' and journal is not None and project(rows, log) != journal:
            raise ValueError('Journal differs from its Debug-event projection')
        if display != 'debug' and project(rows, display) != console:
            raise ValueError('Console differs from its Debug-event projection')
        # Evaluate commands and result in a human projection of the actual
        # Debug stream, rather than require technical dumps in Normal.
        verbose = project(rows, 'verbose')
        if not check_cli_result(name, code, verbose):
            raise ValueError('Debug command/coverage data contradicts expected outcome')
    for level, body in ((display, console), (log, journal)):
        if level not in ('concise', 'normal', 'verbose') or body is None:
            continue
        cards = re.findall(r'\nResult\n-+\n', body)
        expected = RESULT_LABELS[expected_disposition]
        card = re.split(r'\nResult\n-+\n', body)[-1]
        if len(cards) != 1 or expected not in ' '.join(card.split()) or 'Why:' not in card or 'Next:' not in card:
            raise ValueError('Missing, duplicate or incorrect result card (%s)' % level)
        if level in ('concise', 'normal') and 'CMD [SYNTHETIC]' in body:
            raise ValueError('Routine native command leaked into %s' % level)
        if level == 'verbose' and not check_cli_result(name, code, body):
            raise ValueError('Verbose commands/coverage contradict expected outcome')
    guidance = None
    if rows:
        records = [r['payload']['result_guidance'] for r in rows if 'result_guidance' in r.get('payload', {})]
        if not records:
            raise ValueError('Missing structured decision')
        guidance = records[-1]['result'].split(' — ', 1)[0]
        stages = [r['payload'] for r in rows if r['kind'] == 'stage.terminal']
        stage_ids = [stage['key'] for stage in stages]
        if len(stage_ids) != len(set(stage_ids)):
            raise ValueError('Duplicate terminal stage identity')
    else:
        stages = []
    return {'expected_disposition': expected_disposition, 'result': guidance,
            'events': len(rows or []), 'stages': [{'key': s['key'], 'status': s['status'], 'attempted': s.get('attempted')} for s in stages],
            'equal_bytes': display == log, 'debug_projection_verified': bool(rows), 'status': 'passed'}


def verify(directory, root=ROOT):
    report = json.loads((directory / 'transcripts.json').read_text())
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    verify_runtime_binding(report, root, require)
    version, scenarios = runtime_metadata(root / 'disktest.py')
    expected = {(s, level, level) for s in scenarios for level in LEVELS}
    expected |= {(REPRESENTATIVE, display, log) for display in LEVELS for log in LEVELS}
    rows = report['cases']
    keys = [(row['scenario'], row['display'], row['log']) for row in rows]
    require(report.get('version') == version and report.get('complete') is True and
            report.get('harness_sha256') == sha(root / 'tools/capture_transcripts_rc7.py') and
            len(keys) == len(set(keys)) and set(keys) == expected, 'Transcript matrix is incomplete or stale')
    for row in rows:
        contents = {}
        for kind, artifact in row['artifacts'].items():
            relative = Path(artifact['file'])
            require(not relative.is_absolute() and '..' not in relative.parts, 'Unsafe transcript path')
            path = directory / relative
            require(path.is_file() and not path.is_symlink() and path.stat().st_size == artifact['bytes'] and sha(path) == artifact['sha256'],
                    'Changed/missing transcript ' + str(relative))
            contents[kind] = path.read_text(encoding='utf-8')
        actual = validate_case(row['scenario'], row['display'], row['log'], row['exit'], contents['console'], contents.get('journal'), contents['control'])
        require(actual == row['assessment'], 'Transcript assessment differs from actual bytes: ' + str(keys))
    require(not any(p.suffix.lower() in ('.png', '.jpg', '.jpeg') for p in directory.rglob('*')), 'Text evidence contains an image')
    return report


def capture(directory, selected, workers=8, cross=True):
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError('Use a fresh transcript destination')
    before = runtime_binding(ROOT)
    version, scenarios = runtime_metadata(ROOT / 'disktest.py')
    targets = set(selected or scenarios)
    if not targets <= set(scenarios):
        raise ValueError('Unknown synthetic scenario')
    keys = {(s, level, level) for s in targets for level in LEVELS}
    if cross and REPRESENTATIVE in targets:
        keys |= {(REPRESENTATIVE, display, log) for display in LEVELS for log in LEVELS}
    keys = sorted(keys)
    def run(key):
        name, display, log = key
        folder = directory / name / ('display-' + display + '_log-' + log)
        folder.mkdir(parents=True)
        log_path = folder / ('activity.jsonl' if log == 'debug' else 'activity.log')
        argv = [sys.executable, '-I', '-S', '-B', str(ROOT / 'disktest.py'), '--simulate', name,
                '--yes', '--job-checked', '--allow-destructive', '--accept-optional-smart-gap',
                '--color', 'never', '--progress', 'plain', '--output', display, '--log-level', log]
        if log != 'none':
            argv += ['--log', str(log_path)]
        if name == 'discard-error':
            argv.append('--discard')
        began = time.monotonic()
        proc = subprocess.run(argv, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90,
            env=dict(os.environ, TERM='dumb', COLUMNS='100', LINES='30', PYTHONIOENCODING='utf-8'))
        paths = {'console': folder / 'console.txt', 'control': folder / 'control.txt'}
        paths['console'].write_bytes(proc.stdout)
        paths['control'].write_bytes(proc.stderr)
        if log_path.is_file():
            paths['journal'] = log_path
        try:
            result = validate_case(name, display, log, proc.returncode, proc.stdout.decode('utf-8'),
                log_path.read_text() if log_path.is_file() else None, proc.stderr.decode('utf-8'))
        except (UnicodeError, ValueError, KeyError) as exc:
            result = {'status': 'failed', 'reason': str(exc)}
        row = {'scenario': name, 'display': display, 'log': log, 'exit': proc.returncode,
               'elapsed_seconds': round(time.monotonic()-began, 3), 'assessment': result,
               'artifacts': {k:{'file': p.relative_to(directory).as_posix(), 'bytes':p.stat().st_size,'sha256':sha(p)} for k,p in paths.items()}}
        print('%s %s/%s: %s%s' % (name, display, log, result['status'], ': ' + result['reason'] if result['status']=='failed' else ''), flush=True)
        return row
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        rows = list(executor.map(run, keys))
    report = {'schema': 1, **before, 'version': version, 'harness_sha256':sha(Path(__file__)),
        'complete': targets == set(scenarios) and cross, 'physical_hardware_qualified':False,
        'source_unchanged':before == runtime_binding(ROOT), 'cases':rows,
        'status':'passed' if all(r['assessment']['status']=='passed' for r in rows) else 'failed'}
    (directory / 'transcripts.json').write_text(json.dumps(report, indent=2)+'\n')
    print('%s/%s transcript invocations passed' % (sum(r['assessment']['status']=='passed' for r in rows), len(rows)), flush=True)
    if report['status'] != 'passed' or not report['source_unchanged']:
        return 1
    if report['complete']:
        verify(directory)
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--case', action='append', default=[])
    parser.add_argument('--workers', type=int, default=8, choices=range(1,9))
    parser.add_argument('--no-cross', action='store_true')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.verify:
        verify(args.output.resolve())
        print('Text transcript evidence verified')
    else:
        sys.exit(capture(args.output.resolve(), args.case, args.workers, not args.no_cross))
