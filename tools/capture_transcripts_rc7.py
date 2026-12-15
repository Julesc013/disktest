#!/usr/bin/env python3
"""Capture/verify real DiskTest CLI transcript projections, without images.

Every invocation uses a built-in synthetic target. A displayed synthetic
command is an observation of the simulator, never a physical device action.
The matrix checks all scenarios at all five equal display/file levels, plus
all 25 independent combinations on the same representative workload.
"""
import argparse
import concurrent.futures
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
from disktest import events, transcript
from validation_lanes import RC10_LAYOUT
from source_metadata import runtime_binding, verify_runtime_binding
from validate_cli08 import EXPECTED, RECOVERED_SCENARIOS, scenario_result_label, check_cli_result, runtime_metadata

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
    return ''.join(events.project_events(rows, level))


def validate_recovery_witness(rows, name, version):
    """Bind the retained interrupted attempt to actual settled replacement proof.

    The two RC10 resume scenarios each deliberately contain one interrupted
    data operation followed by an admitted equivalent-range replacement.
    Do not infer this subtype from headline wording, a generic exit zero,
    or a resolved finding concerning an unrelated command.
    """
    if version not in RC10_LAYOUT or name not in RECOVERED_SCENARIOS:
        return True
    step = 'read' if name == 'read-resume' else 'zero'
    expected_kind = 'read' if step == 'read' else 'write'
    try:
        indexed = [(i, row['kind'], row['payload']) for i, row in enumerate(rows)]
        created = [(i, p) for i, kind, p in indexed if kind == 'finding.created' and p.get('category') == 'surface-interruption']
        if len(created) != 1:
            return False
        origin_i, origin = created[0]
        origin_ids = origin['source_observation_ids']
        if (origin['step'] != step or origin['state'] != 'unresolved' or len(origin_ids) != 1 or
                not isinstance(origin_ids[0], str) or not origin_ids[0] or
                origin['evidence']['actor_state'] != 'terminated' or origin['evidence']['complete'] is not False):
            return False
        closed = [(i, p['transition']) for i, kind, p in indexed
                  if kind == 'finding.transition' and p.get('finding_id') == origin['id']]
        if len(closed) != 1:
            return False
        close_i, closure = closed[0]
        evidence = closure['evidence']
        replacement = evidence['provenance']['command_id']
        if (closure['state'] != 'resolved' or not closure['resolution'] or evidence['complete'] is not True or
                evidence['actor_state'] != 'terminated' or not isinstance(replacement, str) or not replacement or
                replacement in origin_ids):
            return False
        original_terminal = [(i, row['payload']) for i, row in enumerate(rows)
                             if row['kind'] == 'command.terminal' and row.get('command_id') == origin_ids[0]]
        replacement_terminal = [(i, row['payload']) for i, row in enumerate(rows)
                                if row['kind'] == 'command.terminal' and row.get('command_id') == replacement]
        if len(original_terminal) != 1 or len(replacement_terminal) != 1:
            return False
        old_i, old = original_terminal[0]
        new_i, new = replacement_terminal[0]
        if (not old_i < origin_i < new_i < close_i or old['actor_state'] != 'terminated' or
                not (old.get('interrupted') or old.get('timed_out')) or new['actor_state'] != 'terminated' or
                type(new['status']) is not int or new['status'] != 0 or
                any(new.get(key) for key in ('interrupted', 'timed_out', 'skipped', 'capture_truncated'))):
            return False
        proofs = [(i, p) for i, kind, p in indexed if kind == 'coverage.accepted' and p.get('step') == step and
                  p.get('kind') == expected_kind and replacement in p.get('source_observation_ids', [])]
        if len(proofs) != 1:
            return False
        proof_i, proof = proofs[0]
        if (not new_i < proof_i < close_i or type(proof['range_start']) is not int or proof['range_start'] < 0 or
                type(proof['range_bytes']) is not int or proof['range_bytes'] <= 0):
            return False
        proof_ids = {proof['id']}
        if expected_kind == 'write':
            persisted = [(i, p) for i, kind, p in indexed if kind == 'coverage.accepted' and p.get('kind') == 'persist' and
                         p.get('step') == step and proof['id'] in p.get('dependencies', []) and
                         (p.get('range_start'), p.get('range_bytes')) == (proof['range_start'], proof['range_bytes'])]
            if len(persisted) != 1 or not proof_i < persisted[0][0] < close_i:
                return False
            proof_ids.add(persisted[0][1]['id'])
        if any(i > proof_i and kind == 'coverage.invalidated' and p.get('previous_proof_id') in proof_ids
               for i, kind, p in indexed):
            return False
        stages = [(i, p) for i, kind, p in indexed if kind == 'stage.terminal' and p.get('key') == step]
        results = [(i, p['result_guidance']) for i, kind, p in indexed if 'result_guidance' in p]
        if len(stages) != 1 or len(results) != 1:
            return False
        stage_i, status = stages[0]
        result_i, result = results[0]
        return (close_i < stage_i < result_i and status['status'] == 'COMPLETE' and
                status['attempted'] is True and status['required'] is True and
                result['result'] == 'PASS — Recovered' and result['verdict'] == 'PASS' and
                'the original incident and verified recovery remain in the evidence' in result['why'])
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return False


def decision_message(decision, rows, code, internal_debug, journal, console_debug=None):
    """Reconstruct only the post-close view. Verify all captured bytes independently."""
    if not decision:
        raise ValueError('Missing committed decision')
    record = json.loads(decision)
    identifier = record.pop("decision_id")
    encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    if hashlib.sha256(encoded).hexdigest() != identifier or record["schema"] != 2:
        raise ValueError("Invalid decision identity")
    approvals = [row for row in rows if row["kind"] == "procedure.approved"]
    post = [row["payload"] for row in rows if row["kind"] == "health.final"]
    if (len(approvals) != 1 or approvals[0]["target_epoch"] != record["epoch"]
            or approvals[0]["payload"] != {k: record[k] for k in ("epoch", "plan_sha256", "job_id")}
            or post != [record["post"]] or record["post"]["target_epoch"] != record["epoch"]
            or record["result"]["exit_code"] != code
            or record["result"]["verdict"] != record["card"]["verdict"]):
        raise ValueError("Decision contradicts actual target or outcome")
    if any("result_guidance" in row["payload"] for row in rows):
        raise ValueError("Premature result in closed journal")
    def receipt(role, text, sequence):
        body = text.encode("utf-8")
        return dict(role=role, sequence=sequence, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    receipts = [receipt("internal-debug", internal_debug, len(rows))]
    if journal is not None:
        closes = [row for row in rows if row["kind"] == "journal.close"
                  and row["payload"].get("role") == "operator"]
        if len(closes) != 1:
            raise ValueError("Operator receipt count")
        close = closes[0]
        # Human levels may project no bytes at the closing boundary.
        # Their receipt covers the last event that actually wrote bytes.
        retained = (close["sequence"] if project([close], close["payload"]["level"])
                    else close["payload"]["last_written_sequence"])
        receipts.append(receipt("operator", journal, retained))
    if record["journals"] != receipts:
        raise ValueError("Closed content differs from the committed decision")
    message = events.result_message(**record["card"], decision_id=identifier)
    last = rows[-1]
    # Human projections need only the kind, payload and simulation context.
    # Timestamps belong to actual delivery and are never reconstructed.
    view = dict(kind="message", category="display", payload=message, command_id="", sequence=len(rows) + 1,
                simulated_context=last.get("simulated_context", False))
    if console_debug is not None:
        observed = event_rows(console_debug)
        if not console_debug.startswith(internal_debug) or len(observed) != len(rows) + 1:
            raise ValueError("Debug stdout must contain the exact prefix and one decision")
        event = observed[-1]
        if (any(event.get(k) != v for k, v in view.items()) or event["target_epoch"] != last["target_epoch"]
                or event["event_id"] != "%s:%d" % (last["session"], len(observed))
                or event["command_id"] or event["schema"] != last["schema"]):
            raise ValueError("Delivered result differs from committed decision")
        return event
    return view


def validate_case(name, display, log, code, console, journal, stderr, internal_debug, *, decision=None, version=None):
    expected_code, expected_disposition = EXPECTED[name]
    if code != expected_code:
        raise ValueError('Expected exit %s, got %s' % (expected_code, code))
    if '\x1b' in console or 'Traceback (most recent call last)' in console or 'Traceback (most recent call last)' in stderr:
        raise ValueError('Captured plain output contains controls or a traceback')
    if display == 'none' and console:
        raise ValueError('Silent display emitted routine output')
    if log == 'none' and journal is not None or log != 'none' and journal is None:
        raise ValueError('Log choice does not match actual activity file')
    rows = event_rows(internal_debug)
    if rows[-1]['kind'] != 'journal.close' or rows[-1]['payload'].get('role') != 'internal-debug':
        raise ValueError('Required internal Debug did not reach its close boundary')
    view = decision_message(decision, rows, code, internal_debug, journal,
                            console if display == 'debug' else None)
    operator_closes = [r for r in rows if r['kind'] == 'journal.close' and r['payload'].get('role') == 'operator']
    if log != 'none':
        if len(operator_closes) != 1:
            raise ValueError('Missing operator segment close')
        operator_rows = rows[:operator_closes[0]['sequence']]
        if log == 'debug':
            if event_rows(journal) != operator_rows:
                raise ValueError('Operator Debug differs from its canonical event prefix')
        elif project(operator_rows, log) != journal:
            raise ValueError('Journal differs from its Debug-event projection')
    elif operator_closes:
        raise ValueError('No-operator-file invocation closed an operator file')
    if display == log and display not in ('none', 'debug') and console != journal + project([view], display):
        raise ValueError('Equal-level closed prefix or committed view differs')
    rows = rows + [view]
    if display != 'debug' and project(rows, display) != console:
        raise ValueError('Console differs from its Debug-event projection')
    if rows:
        # Evaluate commands and result in a human projection of the actual
        # Debug stream, rather than require technical dumps in Normal.
        verbose = project(rows, 'verbose')
        if not check_cli_result(name, code, verbose, version=version):
            raise ValueError('Debug command/coverage data contradicts expected outcome')
        if not validate_recovery_witness(rows, name, version):
            raise ValueError('Recovered outcome lacks its original, settled replacement or accepted range/persistence witness')
        actual = Counter(line.strip() for line in verbose.splitlines() if line.startswith('  $ '))
        starts = [row['payload'] for row in rows if row['kind'] == 'command.start']
        expected = Counter(transcript.command_text(item).strip() for item in starts)
        if actual != expected:
            raise ValueError('Verbose does not retain each actual command start exactly once')
        normal = project(rows, 'normal')
        normal_commands = Counter(line.strip() for line in normal.splitlines() if line.startswith('  $ '))
        from disktest.surface_recovery import checked_extent
        terminal_by_id = {row['command_id']: row['payload'] for row in rows if row['kind'] == 'command.terminal'}
        mandatory = Counter()
        surface, shown = None, set()
        for row in rows:
            payload = row['payload']
            if row['kind'] == 'stage.start':
                surface = payload if payload.get('surface_total', 0) > 0 else None
                shown.clear()
            elif row['kind'] == 'stage.terminal':
                surface = None
            elif row['kind'] == 'command.start' and payload.get('normal_visibility') == 'live':
                terminal = terminal_by_id.get(row['command_id'], {})
                failure = (terminal.get('status') != 0 or terminal.get('interrupted') or terminal.get('timed_out') or
                           terminal.get('skipped') or terminal.get('capture_truncated') or terminal.get('cleanup_causes') or
                           terminal.get('native_warning_count') or terminal.get('actor_state') not in ('terminated', None))
                if surface:
                    effect = payload.get('presentation_effect')
                    argv = payload['argv']
                    extent = checked_extent(argv, surface['surface_logical'])
                    if effect == 'persistence barrier' and not failure:
                        continue
                    if extent is not None and extent.mode == surface['key'] and extent.offset + extent.length <= surface['surface_total']:
                        key = (Path(argv[0]).name, effect, payload.get('presentation_purpose'),
                               tuple(arg for arg in argv if arg.startswith('--ioengine=')))
                        repeated = key in shown
                        shown.add(key)
                        if repeated and not failure:
                            continue
                mandatory[transcript.command_text(payload).strip()] += 1
        if any(normal_commands[command] < count for command, count in mandatory.items()):
            raise ValueError('Normal omitted a principal task, changed backend or material attempt')
        concise = project(rows, 'concise')
        for stage in (row['payload'] for row in rows if row['kind'] == 'stage.start'):
            if 'Step %s of %s - %s' % (stage['index'], stage['total'], stage['title']) not in concise:
                raise ValueError('Concise omits an attempted stage')
    # A selected file ends at its verified close. The durable card is a
    # separately committed projection, including when display is silent.
    joined = journal + project([view], log) if log in ('concise', 'normal', 'verbose') else None
    for level, body in ((display, console), (log, joined)):
        if level not in ('concise', 'normal', 'verbose') or body is None:
            continue
        cards = re.findall(r'\nResult\n-+\n', body)
        expected = scenario_result_label(name, version)
        card = re.split(r'\nResult\n-+\n', body)[-1]
        if len(cards) != 1 or expected not in ' '.join(card.split()) or 'Why:' not in card or 'Next:' not in card:
            raise ValueError('Missing, duplicate or incorrect result card (%s)' % level)
        if level == 'concise' and any(line.startswith('  $ ') for line in body.splitlines()):
            raise ValueError('Routine native command leaked into %s' % level)
        if level in ('normal', 'verbose') and re.search(r'^\s*\{"(?:category|schema|event_id|command_id|jobs|blockdevices|smartctl)"\s*:', body, re.M):
            raise ValueError('Raw machine event/native body leaked into ' + level)
        if '[SYNTHETIC]' in body or re.search(r'^\s*stdout:', body, re.M):
            raise ValueError('Redundant output/provenance labels in ' + level)
        if level == 'verbose' and not check_cli_result(name, code, body, version=version):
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
            'events': len(rows) - 1, 'decision_id': view['payload']['decision_id'], 'stages': [{'key': s['key'], 'status': s['status'], 'attempted': s.get('attempted')} for s in stages],
            'equal_prefix_bytes': display == log and display != 'debug', 'debug_projection_verified': bool(rows), 'status': 'passed'}


def verify(directory, root=ROOT):
    report = json.loads((directory / 'transcripts.json').read_text())
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    verify_runtime_binding(report, root, require)
    version, scenarios = runtime_metadata(root / 'run.py')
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
        actual = validate_case(row['scenario'], row['display'], row['log'], row['exit'], contents['console'], contents.get('journal'), contents['control'], contents['internal_debug'], decision=contents['decision'], version=version)
        require(actual == row['assessment'], 'Transcript assessment differs from actual bytes: ' + str(keys))
    require(not any(p.suffix.lower() in ('.png', '.jpg', '.jpeg') for p in directory.rglob('*')), 'Text evidence contains an image')
    return report


def capture(directory, selected, workers=8, cross=True):
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError('Use a fresh transcript destination')
    before = runtime_binding(ROOT)
    version, scenarios = runtime_metadata(ROOT / 'run.py')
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
        argv = [sys.executable, '-I', '-S', '-B', str(ROOT / 'run.py'), '--simulate', name,
                '--yes', '--job-checked', '--allow-destructive', '--accept-optional-smart-gap',
                '--color', 'never', '--progress', 'plain', '--output', display, '--log-level', log]
        if log != 'none':
            argv += ['--log', str(log_path)]
        if name == 'discard-error':
            argv.append('--discard')
        began = time.monotonic()
        proc = subprocess.run(argv, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
            env=dict(os.environ, XDG_STATE_HOME=str(folder / 'state'), TERM='dumb', COLUMNS='100', LINES='30', PYTHONIOENCODING='utf-8'))
        paths = {'console': folder / 'console.txt', 'control': folder / 'control.txt'}
        paths['console'].write_bytes(proc.stdout)
        paths['control'].write_bytes(proc.stderr)
        if log_path.is_file():
            paths['journal'] = log_path
        internal = list((folder / 'state' / 'disktest' / 'logs').glob('session-*.jsonl'))
        if len(internal) == 1:
            paths['internal_debug'] = folder / 'internal_debug.jsonl'
            internal[0].rename(paths['internal_debug'])
        decisions = list((folder / 'state' / 'disktest' / 'jobs').glob('*.job.decision.json'))
        try:
            if len(decisions) != 1:
                raise ValueError("Expected one durable decision")
            paths['decision'] = decisions[0]
            if len(internal) != 1:
                raise ValueError('Expected exactly one private Debug journal')
            result = validate_case(name, display, log, proc.returncode, proc.stdout.decode('utf-8'),
                log_path.read_text() if log_path.is_file() else None, proc.stderr.decode('utf-8'), paths['internal_debug'].read_text(),
                decision=paths['decision'].read_text(), version=version)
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
