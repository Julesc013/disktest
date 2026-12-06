#!/usr/bin/env python3
"""Repeat the RC5 intake observations without accessing a real target.

Run against a reviewed checkout with Python 3.8+ (AST feature-version parsing
uses the running interpreter). All target procedures here explicitly use the
synthetic backend; doctor only queries host utility versions. Output stays in
the requested scratch directory, and the receipt retains hashes and counts
rather than publishing machine-local paths or raw host inventory.

This is an investigative probe, not a release gate: a reproduced defect is a
recorded observation, not a passing candidate test. The implementation phase
must convert each applicable defect into an independent regression assertion.
"""
import argparse
import ast
import base64
from collections import Counter, defaultdict
import concurrent.futures
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[3]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root)] + list(args))


def runtime_binding(root):
    sys.path.insert(0, str(root / 'tools'))
    from source_metadata import runtime_binding as binding
    return binding(root)


def inventory(root, ref):
    files = [p for p in git(root, 'ls-tree', '-r', '--name-only', ref, 'disktest_core').decode().splitlines()
             if p.endswith('.py')]
    sizes, broad, definitions, duplicates, grammar, imports = {}, Counter(), [], defaultdict(list), [], defaultdict(set)
    members = {Path(p).stem for p in files}
    fields = {}
    for p in files:
        raw = git(root, 'show', ref + ':' + p).decode('utf-8')
        sizes[p] = len(raw.splitlines())
        tree = ast.parse(raw)
        try:
            ast.parse(raw, feature_version=(3, 8))
        except (SyntaxError, ValueError) as exc:
            grammar.append({'path': p, 'error': str(exc)})
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = node.end_lineno - node.lineno + 1
                branches = sum(isinstance(n, (ast.If, ast.For, ast.While, ast.ExceptHandler,
                                              ast.IfExp, ast.BoolOp)) for n in ast.walk(node))
                definitions.append({'path': p, 'name': node.name, 'line': node.lineno,
                                    'physical_lines': length, 'branch_like_ast_nodes': branches})
                # Same exact-body threshold as the earlier RC4 audit. This is
                # deliberately not evidence of absence of semantic clones.
                body = '\n'.join(ast.dump(n, include_attributes=False) for n in node.body)
                if len(node.body) >= 4 and len(body) >= 250:
                    duplicates[body].append(p + ':' + node.name + ':' + str(node.lineno))
            elif isinstance(node, ast.ExceptHandler) and (node.type is None or
                    isinstance(node.type, ast.Name) and node.type.id in ('Exception', 'BaseException')):
                broad[p] += 1
            elif isinstance(node, ast.ImportFrom) and node.level == 1:
                for other in ([node.module.split('.')[0]] if node.module else [a.name for a in node.names]):
                    if other in members:
                        imports[Path(p).stem].add(other)
            elif isinstance(node, ast.ClassDef) and p.endswith('/models.py') and node.name in ('Config', 'Device'):
                fields[node.name] = sum(isinstance(n, ast.AnnAssign) for n in node.body)
    remaining = {m: set(imports[m]) for m in members}
    while remaining:
        ready = [m for m, deps in remaining.items() if not deps.intersection(remaining)]
        if not ready:
            break
        for m in ready:
            del remaining[m]
    return {'commit': git(root, 'rev-parse', ref).decode().strip(),
            'package_modules': len(files), 'package_physical_lines': sum(sizes.values()),
            'module_sizes': dict(sorted(sizes.items(), key=lambda item: (-item[1], item[0]))),
            'largest_definitions': sorted(definitions, key=lambda row: (-row['physical_lines'], row['path']))[:24],
            'broad_exception_handlers': sum(broad.values()), 'broad_by_module': dict(broad),
            'config_device_fields': fields, 'runtime_python38_grammar_errors': grammar,
            'relative_import_edges': sum(len(v) for v in imports.values()),
            'relative_import_unsettled_nodes': sorted(remaining),
            'exact_body_candidates': sum(len(v) for v in duplicates.values()),
            'exact_body_duplicate_groups': [v for v in duplicates.values() if len(v) > 1]}


def json_lines(data):
    rows, malformed = [], []
    for index, line in enumerate(data.splitlines(), 1):
        try:
            value = json.loads(line)
            if not isinstance(value, dict) or not isinstance(value.get('sequence'), int) or not value.get('kind'):
                raise ValueError('not an application event')
            rows.append(value)
        except (ValueError, UnicodeError):
            malformed.append(index)
    return rows, malformed


def verify_events(rows):
    streams, started, ended = {}, Counter(), Counter()
    errors = []
    gaps = []
    if rows:
        first = rows[0]['sequence']
        if [r['sequence'] for r in rows] != list(range(first, first + len(rows))):
            errors.append('sequence discontinuity')
            gaps = [{'previous': a['sequence'], 'next': b['sequence'],
                     'previous_kind': a['kind'], 'next_kind': b['kind']}
                    for a, b in zip(rows, rows[1:]) if b['sequence'] != a['sequence'] + 1]
    for row in rows:
        kind, ident, p = row['kind'], row.get('command_id'), row.get('payload', {})
        if kind == 'command.start':
            started[ident] += 1
            for stream in ('stdout', 'stderr'):
                streams[(ident, stream)] = (0, hashlib.sha256())
        elif kind == 'command.output':
            key = (ident, p['stream'])
            if key not in streams:
                errors.append('output without open stream')
                continue
            count, sha = streams[key]
            part = base64.b64decode(p['data'], validate=True)
            if count != p['offset'] or len(part) != p['bytes']:
                errors.append('stream byte discontinuity')
            sha.update(part)
            streams[key] = (count + len(part), sha)
        elif kind == 'command.stream_close':
            key = (ident, p['stream'])
            if key not in streams:
                errors.append('close without open stream')
                continue
            count, sha = streams.pop(key)
            if not p['observed_eof'] or p['bytes'] != count or p['sha256'] != sha.hexdigest():
                errors.append('unverified stream closure')
        elif kind == 'command.terminal':
            ended[ident] += 1
    if streams or started != ended or any(v != 1 for v in started.values()):
        errors.append('unsettled or repeated command lifecycle')
    return {'event_count': len(rows), 'command_count': sum(started.values()),
            'terminal_count': sum(ended.values()), 'last_kind': rows[-1]['kind'] if rows else None,
            'kinds': dict(Counter(r['kind'] for r in rows)), 'errors': errors, 'sequence_gaps': gaps}


def run_cli(root, directory, name, args):
    directory.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, LC_ALL='C.UTF-8', LANG='C.UTF-8', TERM='dumb')
    for key in ('SUDO_UID', 'SUDO_GID', 'SUDO_USER'):
        env.pop(key, None)
    argv = [sys.executable, '-I', '-S', '-B', str(root / 'disktest.py')] + args
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=env, cwd=str(directory), timeout=45)
    for stream in ('stdout', 'stderr'):
        (directory / (name + '.' + stream)).write_bytes(getattr(result, stream))
    return result


def describe(result):
    rows, malformed = json_lines(result.stdout)
    try:
        doc = json.loads(result.stdout)
        single_doc = isinstance(doc, dict)
    except (ValueError, UnicodeError):
        single_doc = False
    return {'exit_code': result.returncode, 'stdout_bytes': len(result.stdout),
            'stdout_lines': len(result.stdout.splitlines()), 'stdout_sha256': digest(result.stdout),
            'stderr_bytes': len(result.stderr), 'stderr_sha256': digest(result.stderr),
            'json_document': single_doc, 'application_event_lines': len(rows),
            'non_event_lines': len(malformed), 'first_non_event_line': malformed[0] if malformed else None}


def matrix(root, out):
    combinations = [(scenario, display, level) for scenario in ('sata-ssd', 'flush-error')
                    for display in ('concise', 'normal', 'verbose', 'debug')
                    for level in ('none', 'concise', 'normal', 'verbose', 'debug')]
    def case(values):
        scenario, display, level = values
        name = '-'.join(values)
        folder = out / 'matrix' / name
        logfile = folder / 'activity.log'
        args = ['--simulate', scenario, '--yes', '--job-checked', '--allow-destructive',
                '--color', 'never', '--progress', 'plain', '--output', display, '--log-level', level]
        if level != 'none':
            args += ['--log', str(logfile)]
        result = run_cli(root, folder, 'process', args)
        row = {'scenario': scenario, 'display': display, 'log_level': level, **describe(result),
               'expected_exit': 0 if scenario == 'sata-ssd' else 3, 'log_exists': logfile.is_file()}
        if display == 'debug':
            rows, _ = json_lines(result.stdout)
            row['screen_events'] = verify_events(rows)
        if logfile.is_file():
            data = logfile.read_bytes()
            row['log_bytes'] = len(data)
            row['log_sha256'] = digest(data)
            row['log_lines'] = len(data.splitlines())
            if level == 'debug':
                log_rows, invalid = json_lines(data)
                row['log_events'] = verify_events(log_rows)
                row['log_non_event_lines'] = len(invalid)
                if display == 'debug':
                    by_seq = {r['sequence']: r for r in rows}
                    row['all_log_events_present_and_equal_in_screen'] = all(by_seq.get(r['sequence']) == r for r in log_rows)
                    row['log_only_event_kinds'] = dict(Counter(r['kind'] for r in log_rows if r['sequence'] not in by_seq))
                    row['shared_event_payload_mismatches'] = sum(by_seq[r['sequence']] != r for r in log_rows if r['sequence'] in by_seq)
                    row['screen_only_event_kinds'] = dict(Counter(r['kind'] for r in rows if r['sequence'] not in {v['sequence'] for v in log_rows}))
        return row
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(case, combinations))


def special_cases(root, out):
    folder = out / 'edge'
    common = ['--simulate', 'sata-hdd', '--output', 'debug', '--no-log']
    requests = {
        'interactive-debug-without-control': common + ['--interactive'],
        'debug-invalid-preferences': common + ['--yes', '--preferences-file', str(folder / 'absent-preferences.json')],
        'debug-rejected-argument': common + ['--not-an-option'],
        'doctor-json-normal': ['--doctor-json', '--output', 'normal', '--no-log'],
        'doctor-json-verbose': ['--doctor-json', '--output', 'verbose', '--no-log'],
        'doctor-json-debug': ['--doctor-json', '--output', 'debug', '--no-log'],
    }
    rows = {name: describe(run_cli(root, folder, name, argv)) for name, argv in requests.items()}
    # The existing guard explicitly recognizes tmpfs; no target is selected.
    if Path('/dev/shm').is_dir() and os.access('/dev/shm', os.W_OK):
        with tempfile.TemporaryDirectory(prefix='disktest-rc5-doctor-', dir='/dev/shm') as tmp:
            log = Path(tmp) / 'doctor.jsonl'
            result = run_cli(root, folder, 'doctor-json-logged', ['doctor', '--json', '--log-level', 'debug', '--log', str(log)])
            row = describe(result)
            row['log_exists'] = log.is_file()
            if log.is_file():
                events, invalid = json_lines(log.read_bytes())
                row['log_events'] = verify_events(events)
                row['log_non_event_lines'] = len(invalid)
                row['doctor_report_event_present'] = any(r['kind'] == 'doctor.report' for r in events)
            rows['doctor-json-logged'] = row
    else:
        rows['doctor-json-logged'] = {'status': 'unavailable', 'reason': 'no writable tmpfs for target-free protected journal'}
    return rows


def projection_probe(root):
    sys.path.insert(0, str(root))
    from disktest_core import events, host, terminal_ui, models, operator_review, simulation
    event_rows = []
    stream = events.EventStream(event_rows.append, session_id='synthetic-audit')
    start = stream.start_command('audit', ['sample-utility', 'literal argument'],
                                 executable='/synthetic/resolved/utility', supplied_input=b'example input\x00', simulated=True)
    stream.native_bytes('audit', 'stdout', b'sample\n')
    stream.close_stream('audit', 'stdout')
    stream.close_stream('audit', 'stderr')
    terminal = stream.finish_command('audit', {'status': 7, 'interrupted': True,
        'timed_out': False, 'skipped': False, 'elapsed_seconds': 1.234567,
        'paused_seconds': 0.123456, 'actor_state': 'terminated', 'stop_kind': 'operator',
        'capture_truncated': False, 'cleanup_causes': [], 'simulated': True})
    verbose_start = events.render_event(start, 'verbose')
    verbose_end = events.render_event(terminal, 'verbose')
    result = {'verbose_start': verbose_start, 'verbose_terminal': verbose_end,
              'debug_start_payload_keys': sorted(start.as_dict()['payload']),
              'debug_terminal_payload_keys': sorted(terminal.as_dict()['payload']),
              'verbose_includes_resolved_executable': '/synthetic/resolved/utility' in verbose_start,
              'verbose_includes_supplied_input': ('example input' in verbose_start or
                    base64.b64encode(b'example input\x00').decode() in verbose_start),
              'verbose_retains_exact_elapsed_value': '1.234567' in verbose_end}
    try:
        host.collect_host_capabilities()
    except Exception as exc:
        result['doctor_internal_default'] = {'error_type': type(exc).__name__, 'message': str(exc)}
    else:
        result['doctor_internal_default'] = {'status': 'returned'}
    # Exercise the real setting editor with a synthetic device and a controlled
    # choice. No CLI process, real I/O, or approval is created by this probe.
    config = models.Config(simulate='sata-hdd', interactive=True, log_level='none')
    ui = terminal_ui.UI(stream=io.StringIO(), output='normal')
    ui.question = lambda *_args, **_kwargs: 'debug'
    try:
        operator_review.edit_setting(config, 'audit_output', simulation.simulated_device('sata-hdd'), ui)
        result['editor_debug_transition'] = {'output_level': ui.output, 'control_stream_present': ui.control_stream is not None}
    except Exception as exc:
        result['editor_debug_transition'] = {'error_type': type(exc).__name__, 'message': str(exc)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, out = args.root.resolve(), args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if git(root, 'status', '--porcelain', '--', 'disktest.py', 'disktest_core', 'tools/source_metadata.py'):
        raise SystemExit('Audit requires committed, unchanged runtime and source metadata inputs')
    before = runtime_binding(root)
    result = {'schema': 1, 'intake_commit': git(root, 'rev-parse', 'HEAD').decode().strip(),
              'intake_tree': git(root, 'rev-parse', 'HEAD^{tree}').decode().strip(),
              'observed_at_utc': datetime.now(timezone.utc).isoformat(),
              'python_version': platform.python_version(), 'platform': platform.system(),
              'kernel': platform.release(), 'architecture': platform.machine(),
              'scope': 'Synthetic target processes, target-free doctor queries and static source analysis; no physical qualification',
              'runtime_binding': before,
              'source_inventory': {ref: inventory(root, ref) for ref in ('v0.9.0-rc.3', 'v0.9.0-rc.4', 'HEAD')},
              'matrix': matrix(root, out), 'edge_cases': special_cases(root, out),
              'projection_observations': projection_probe(root)}
    result['runtime_unchanged'] = runtime_binding(root) == before
    (out / 'baseline.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    rows = result['matrix']
    print('Matrix cases:', len(rows), 'expected exits:', sum(r['exit_code'] == r['expected_exit'] for r in rows),
          'runtime unchanged:', result['runtime_unchanged'])
    print('Edge observations:', json.dumps(result['edge_cases'], sort_keys=True))
    print('Projection observations:', json.dumps(result['projection_observations'], sort_keys=True))


if __name__ == '__main__':
    main()
