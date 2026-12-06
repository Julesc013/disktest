#!/usr/bin/env python3
"""Check the RC5 planning dossier at its unchanged-runtime intake checkpoint.

This is deliberately not the application's release validator or a claim of RC5
implementation. It verifies the preserved plan/evidence identities, inherited
IDs, references and selected safe quick-start commands. After implementation
changes runtime bytes, use the immutable planning commit to reproduce this
check; run the normal release qualification for the new source.
"""
import argparse
import ast
import collections
import csv
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from source_metadata import runtime_binding


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def rows(path):
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT)] + list(args), text=True).strip()


def heading_anchors(path):
    counts = collections.Counter()
    anchors = set()
    fenced = False
    for line in path.read_text(encoding='utf-8').splitlines():
        if re.match(r'^\s*(?:```|~~~)', line):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = re.match(r'^#{1,6}\s+(.*?)(?:\s+#+)?$', line)
        if match:
            label = re.sub(r'<[^>]*>', '', match[1])
            label = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', label).lower()
            slug = ''.join(c for c in label if c in ' -_' or c.isalnum()).replace(' ', '-')
            count = counts[slug]
            counts[slug] += 1
            anchors.add(slug + ('-' + str(count) if count else ''))
    return anchors


def validate(output, assets):
    receipt = {'schema': 1, 'validated_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
               'scope': 'Planning/evidence consistency and selected safe guide examples; NOT RC5 software or physical qualification',
               'checks': []}

    def require(condition, label):
        receipt['checks'].append({'label': label, 'status': 'passed' if condition else 'failed'})
        if not condition:
            output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
            raise ValueError(label)

    path = HERE / 'receipts'
    intake = read_json(path / 'INTAKE.json')
    first = intake['intake']
    current = runtime_binding(ROOT)
    require(current['runtime_tree_sha256'] == first['runtime_tree_sha256'], 'Complete authored runtime is still the intake runtime')
    require(git('rev-parse', first['commit'] + '^{tree}') == first['tree'], 'Original intake commit/tree identity')
    require(git('rev-parse', 'v0.9.0-rc.4^{commit}') == intake['immutable_rc4']['commit'], 'Immutable RC4 tag')
    require(git('rev-parse', intake['immutable_rc4']['commit'] + '^{tree}') == intake['immutable_rc4']['tree'], 'Immutable RC4 tree')
    require(subprocess.run(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', first['commit'], 'HEAD']).returncode == 0, 'Intake is an ancestor')
    changed = set(git('diff', '--name-only', first['commit'], '--').splitlines())
    changed.update(git('ls-files', '--others', '--exclude-standard').splitlines())
    changed.discard('')
    allow_root = {'AGENTS.md', 'CHANGELOG.md', 'README.md', 'CONTRIBUTING.md'}
    require(all(x in allow_root or (x.startswith('docs/') and
                                    (x.endswith('.md') or x.startswith('docs/0.9.0/rc5/'))) for x in changed),
            'Only planning and documentation files differ from intake')
    require(not git('diff', '--name-only', first['commit'], '--', 'disktest.py', 'disktest_core', 'install.py', 'tools', 'tests',
                    'companion', '.github', 'pyproject.toml', 'disktest_build.py'), 'Runtime, companion, test/build/publish and CI files unchanged')
    receipt.update(intake=first, runtime_tree_sha256=current['runtime_tree_sha256'],
                   changed_path_count_excluding_self_receipt=len(changed - {'docs/0.9.0/rc5/receipts/PLANNING-VALIDATION.json'}))

    for filename, meta in intake['evidence_files'].items():
        data = (path / filename).read_bytes()
        require(len(data) == meta['bytes'] and sha(data) == meta['sha256'], 'Retained intake receipt: ' + filename)
    event = read_json(path / 'baseline.json')
    matrix = event['matrix']
    require(event['runtime_binding'] == current and event['runtime_unchanged'], 'Event probe runtime binding and source stability')
    require({(r['scenario'], r['display'], r['log_level']) for r in matrix} ==
            {(s, d, l) for s in ('sata-ssd', 'flush-error') for d in ('concise', 'normal', 'verbose', 'debug')
             for l in ('none', 'concise', 'normal', 'verbose', 'debug')} and len(matrix) == 40, 'Complete baseline 2 x 4 x 5 matrix')
    require(all(r['exit_code'] == r['expected_exit'] for r in matrix), 'All 40 baseline exit outcomes agree')
    debug = [r for r in matrix if r['display'] == 'debug']
    require(len(debug) == 10 and all(r['non_event_lines'] == 0 for r in debug), 'Ten debug stdout runs syntactically JSONL')
    require(sum(bool(r['screen_events']['sequence_gaps']) for r in debug) == 8, 'Preserve eight reproduced screen-sequence defects, NOT a pass of the event contract')
    complete = [r for r in matrix if r['log_level'] == 'debug']
    require(len(complete) == 8 and all(r['log_events']['errors'] == [] for r in complete), 'Eight complete debug files pass measured lifecycle/stream controls')
    both = [r for r in debug if r['log_level'] == 'debug']
    require(all(r['log_only_event_kinds'] == {'journal.open': 1} and r['shared_event_payload_mismatches'] == 0
                for r in both), 'Retain debug/debug parity defect evidence')
    suite = read_json(path / 'python3.13-exploratory-suite.json')
    require(all(suite[k] == v for k, v in current.items()) and suite['source_tests_and_fixtures_unchanged'], 'Exploratory suite exact source binding')
    require(suite['test_methods_run'] == len(suite['test_outcomes']) == 1874 and suite['status'] == 'failed'
            and suite['failure_entries'] == 0 and suite['error_entries'] == 1 and len(suite['skips']) == 13, 'Preserve actual Python 3.13 failed full-gate outcome')
    cli = read_json(path / 'cli-current-dev.json')
    require(all(cli[k] == v for k, v in current.items()) and cli['source_unchanged'] and cli['status'] == 'passed'
            and len(cli['cases']) == 43 and all(r['status'] == 'passed' for r in cli['cases']), '43 current synthetic CLI results bind exact source')
    delivery = read_json(path / 'actual-delivery.json')
    require(len(delivery['assets']) == 6 and len(delivery['checks']) == 78 and delivery['status'] == 'passed'
            and all(r['status'] == 'passed' for r in delivery['checks']) and not delivery['physical_qualification'], 'Six actual published downloads, 78 ordinary-user delivery controls')
    gallery = read_json(path / 'gallery-intake.json')
    require(all(gallery[k] == v for k, v in current.items()) and not gallery['complete_matrix'], 'Partial intake gallery bound to current dev, not full release evidence')
    require(gallery['summary']['sessions'] == len(gallery['cases']) == 7 and
            sum(len(c['images']) for c in gallery['cases']) == 16 and sum(c['prompt_count'] for c in gallery['cases']) == 41 and
            all(c['exit_status'] == c['expected_exit'] for c in gallery['cases']), 'Seven actual journeys, sixteen images, forty-one prompts and expected exits')
    for img in gallery['retained_images']:
        data = (path / img['path']).read_bytes()
        require(sha(data) == img['sha256'] and len(data) == img['bytes'] and
                data[:8] == b'\x89PNG\r\n\x1a\n' and int.from_bytes(data[16:20], 'big') == img['width'] and
                int.from_bytes(data[20:24], 'big') == img['height'], 'Retained exact observed PNG: ' + img['path'])
    wrong = next(c for c in gallery['cases'] if c['name'] == 'settings-output')['label_mismatch']
    require(wrong['observed_source_end_byte'] == 486 and
            [p['byte_offset'] for p in wrong['matching_prompts']] == [486, 7696], 'Preserve actual first-match capture label defect')
    old = read_json(ROOT / 'docs/images/startup-manifest.json')
    require(old['runtime_tree_sha256'] == intake['immutable_rc4']['runtime_tree_sha256'] != current['runtime_tree_sha256'],
            'Canonical RC4 gallery remains intact and intentionally stale for dev')

    work = rows(HERE / 'work-items.csv')
    screen = rows(HERE / 'screens.csv')
    trace = rows(HERE / 'traceability.csv')
    work_ids = {r['id'] for r in work}
    require(len(work) == 51 and work_ids == {'R5-%03d' % n for n in range(1, 52)}
            and all(all(r.values()) for r in work), '51 unique, populated RC5 acceptance entries')
    require({r['work_package'] for r in work} == {'WP%02d' % n for n in range(12)}
            and all(re.fullmatch(r'R5-G(?:1[01]|[0-9])(?:/R5-G(?:1[01]|[0-9]))*', r['gates']) for r in work), 'Unambiguous work-package and RC5 gate namespace')
    require(len(screen) == 82 and {r['screen_id'] for r in screen} == {'S%02d' % n for n in range(1, 83)}
            and all(all(r.values()) and r['rc5_capture_status'] == 'planned' for r in screen), '82 unique proposed screen states, no fictitious completed capture')
    by_register = collections.defaultdict(dict)
    for r in trace:
        by_register[r['source_register']][r['prior_id']] = r
    require(len(trace) == 172 and len({(r['source_register'], r['prior_id']) for r in trace}) == 172 and
            all(all(r.values()) for r in trace), '172 unique/populated inherited mappings')
    original = rows(HERE.parent / 'requirement-status.csv')
    require(len(original) == 129 and {r['id'] for r in original} == set(by_register['original']) and
            all(by_register['original'][r['id']]['prior_requirement_or_finding'] == r['requirement'] and
                by_register['original'][r['id']]['prior_status'] == r['implementation_status'] and
                by_register['original'][r['id']]['rc4_record'] == r['rc4_state'] for r in original), 'All 129 original IDs and exact text/status retained')
    findings = rows(HERE.parent / 'rc3/FINDINGS.csv')
    require(len(findings) == 22 and {r['finding_id'] for r in findings} == set(by_register['rc3_finding']) and
            all(by_register['rc3_finding'][r['finding_id']]['prior_requirement_or_finding'] == r['title'] and
                by_register['rc3_finding'][r['finding_id']]['prior_status'] == r['status'] for r in findings), 'All 22 RC3 finding IDs and exact titles/status retained')
    amendment = (HERE.parent / 'rc3/amendment-02/AMENDMENT.md').read_text(encoding='utf-8')
    require(set(re.findall(r'\bA\d{2}\b', amendment)) == set(by_register['rc3_amendment']) ==
            {'A%02d' % n for n in range(1, 15)}, 'All 14 amendment decisions retained')
    old_plan = (HERE.parent / 'rc4/REPORT-AND-PLAN.md').read_text(encoding='utf-8')
    require(set(re.findall(r'\bR4-\d{2}\b', old_plan)) == set(by_register['rc4_work']) ==
            {'R4-%02d' % n for n in range(1, 8)}, 'All seven RC4 residual work packages retained')
    references = [set(r['rc5_work_items'].split(';')) for r in trace]
    require(all(ref and ref <= work_ids for ref in references) and set.union(*references) == work_ids, 'Every inherited mapping resolves; all RC5 work IDs covered')
    require(all(r['status'] in {'intake_recorded', 'open_reproduced', 'planned', 'conditional', 'external_open'} for r in work)
            and [r['id'] for r in work if r['status'] == 'intake_recorded'] == ['R5-001'],
            'Only the intake is recorded complete, no fabricated implementation closure')

    md_files = sorted(ROOT / x for x in changed if x.endswith('.md'))
    count = 0
    bad = []
    for doc in md_files:
        for number, line in enumerate(doc.read_text(encoding='utf-8').splitlines(), 1):
            for link in re.findall(r'\]\(([^\s)]+)\)', line):
                uri = urllib.parse.urlsplit(link)
                if uri.scheme or uri.netloc:
                    continue
                count += 1
                target = (doc.parent / urllib.parse.unquote(uri.path)).resolve() if uri.path else doc
                if (not target.exists() or (uri.fragment and target.is_file() and target.suffix == '.md'
                                             and urllib.parse.unquote(uri.fragment) not in heading_anchors(target))):
                    bad.append('%s:%d %s' % (doc.relative_to(ROOT), number, link))
    require(not bad, 'Local document path/heading references (%d across %d Markdown files)' % (count, len(md_files)) + (
        '; unresolved: ' + ', '.join(bad) if bad else ''))
    for script in sorted(HERE.glob('*.py')):
        ast.parse(script.read_text(encoding='utf-8'), filename=script.name)
        require(True, 'Planning/replay script parses: ' + script.name)
    receipt['registries'] = {'work_items': len(work), 'screen_states': len(screen), 'inherited_rows': len(trace),
                             'work_packages': 12, 'gate_namespace': 'R5-G0..R5-G11', 'relative_markdown_references': count}

    # Safe actual quick-start commands; only target-free utility versions and
    # explicit synthetic plan-only invocations, never selects a physical target.
    guide = []
    with tempfile.TemporaryDirectory(prefix='disktest-planning-guide-') as scratch:
        entry = [sys.executable, '-I', '-S', str(ROOT / 'disktest.py')]
        def check_guide(label, argv, predicate):
            completed = subprocess.run(argv, cwd=scratch, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            ok = completed.returncode == 0 and predicate(completed.stdout)
            guide.append({'label': label, 'exit': completed.returncode, 'stdout_sha256': sha(completed.stdout),
                          'stderr_sha256': sha(completed.stderr), 'status': 'passed' if ok else 'failed'})
            require(ok, label)
        check_guide('Guide current source version', entry + ['--version'], lambda data: data.strip() == b'disktest 0.9.0-rc.4')
        case = ['--simulate', 'sata-ssd', '--plan-only', '--no-log']
        check_guide('Guide current source synthetic plan', entry + case, lambda data: b'SIMULATION - no real device access' in data)
        def target_free_json(data):
            report = json.loads(data)
            return report['report_type'] == 'host_capability_inventory' and report['target_accessed'] is False
        check_guide('Guide doctor single JSON document (normal, explicit no-log)', entry + ['--doctor-json', '--output', 'normal', '--no-log'], target_free_json)
        check_guide('Guide target-free step catalog', entry + ['catalog', 'steps'], bool)
        if assets:
            pyz = assets / 'DiskTest-0.9.0-rc.4.pyz'
            require(sha(pyz.read_bytes()) == delivery['assets'][pyz.name]['sha256'], 'Guide exact published portable artifact identity')
            check_guide('Guide exact published portable synthetic plan', [sys.executable, '-I', '-S', str(pyz)] + case,
                        lambda data: b'SIMULATION - no real device access' in data)
    receipt['safe_guide_examples'] = guide
    receipt['published_pyz_guide_executed'] = assets is not None
    require(runtime_binding(ROOT) == current, 'All guide checks left authored runtime bytes unchanged')
    receipt['file_hashes'] = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in sorted(
        {ROOT / x for x in changed if (ROOT / x).is_file() and (ROOT / x).resolve() != output.resolve()})}
    receipt['status'] = 'passed'
    receipt['still_open'] = ['Current dev release verification (stale canonical gallery)',
                             'RC5 implementation, software qualification and publication',
                             'Physical and unassisted operator qualification and stable release']
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print('Planning-only checks passed:', len(receipt['checks']),
          '| inherited rows:', len(trace), '| work items:', len(work), '| screens:', len(screen))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    parser.add_argument('--assets', type=pathlib.Path, help='Optional verified RC4 asset folder for actual portable quick-start check')
    args = parser.parse_args()
    validate(args.output.resolve(), args.assets.resolve() if args.assets else None)
