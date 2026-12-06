#!/usr/bin/env python3
"""Validate RC5 fio planning evidence; not an RC5 implementation/release test."""
import ast
import csv
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RECEIPTS = HERE / 'receipts'
sys.path.insert(0, str(ROOT / 'tools'))
from source_metadata import runtime_binding

checks = []
def check(value, label):
    checks.append({'label': label, 'status': 'passed' if value else 'failed'})
    if not value:
        raise AssertionError(label)

def data(name):
    return json.loads((RECEIPTS / name).read_text())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rows(path):
    with path.open(newline='', encoding='utf8') as f:
        return list(csv.DictReader(f))

context = data('fio-assets-and-test-context.json')
intake = data('INTAKE.json')
check(context['schema'] == 1 and not context['local_build']['system_installed'], 'Artifact and uninstalled-build scope')
check(len(context['receipt_sha256']) == 8 and
      all(sha(RECEIPTS / name) == digest for name, digest in context['receipt_sha256'].items()),
      'Eight preserved actual test receipts and outputs match recorded bytes')
check(context['audit_script_sha256'] == sha(HERE / 'audit_fio.py'), 'Both research runs bind the reproducible auditor')
stable = intake['immutable_rc4']
dev = intake['intake']
versions = (('fio-rc4-audit.json', stable['commit'], stable['runtime_tree_sha256']),
            ('fio-dev-audit.json', 'be47a64dbfa4670c7883852c10956b33e5eb10b5', dev['runtime_tree_sha256']))
for name, commit, digest in versions:
    r = data(name)
    check(r['runtime_commit'] == commit and r['runtime_binding']['runtime_tree_sha256'] == digest, name + ': exact-source binding')
    check(r['audit_sha256'] == context['audit_script_sha256'] and r['tool_sha256'] == context['local_build']['sha256'],
          name + ': same auditor and uninstalled source build')
    check(r['status'] == 'passed' and len(r['checks']) == 11 and
          all(x['status'] == 'passed' for x in r['checks']) and len(r['commands']) == 11,
          name + ': 11 bounded regular-file investigative controls (not an RC5 release gate)')
    event = r['production_supervisor_research']
    check(event['returncode'] == 1 and event['actor_state'] == 'terminated' and
          not any(event[k] for k in ('interrupted', 'timed_out', 'truncated')) and
          event['stdout_has_nonjson_prefix'] and event['job_error'] == 1 and
          event['read_bytes'] == event['write_bytes'] == 0, name + ': actual settled zero-I/O init denial')
    check(event['classifier_accepts_psync'] is False and event['research_control_split_stream_classifier_accepts_psync'] is True and
          event['explicit_test_control_psync']['counts'] == [4096, 0] and event['explicit_test_control_psync']['exit'] == 0,
          name + ': F19 reproduced; separate same-byte and psync controls established')
check(runtime_binding(ROOT)['runtime_tree_sha256'] == dev['runtime_tree_sha256'], 'No authored runtime changes')
native = data('fio-native-harness-failed.json')
check(native['status'] == 'failed' and native['failure']['type'] == 'FileNotFoundError' and
      'mke2fs' in native['failure']['message'] and not native['checks'] and len(native['commands']) == 1,
      'Retain failed native-harness prerequisite; no full-harness pass')
check(context['async_regressions']['methods_run'] == 5 and context['async_regressions']['passed'] == 1 and
      context['async_regressions']['skipped'] == 4 and context['existing_synthetic_recovery_tests']['passed'] == 11,
      'Report async skips and existing synthetic test outcome accurately')
items = rows(HERE / 'fio-capabilities.csv')
parent = {r['id'] for r in rows(HERE / 'work-items.csv')}
check(len(items) == 24 and {r['id'] for r in items} == {'R5-FIO-%02d' % n for n in range(1, 25)} and
      all(all(r.values()) and set(r['parent_work_items'].split(';')) <= parent for r in items),
      '24 complete, unique backend items map to existing RC5 work items')
check(items[0]['status'] == 'open_reproduced' and all(r['status'] in
      ('open_reproduced', 'planned', 'conditional', 'external_open') for r in items), 'No invented implementation closure')
artifacts = context['artifacts']
debs = {k: v for k, v in artifacts.items() if k.endswith('.deb')}
check(len(debs) == 5 and all(v['matches_debian_published_sha256'] for v in debs.values()),
      'Five published Debian digests recorded (not a fresh network verification)')
check(artifacts['fio-3.43-x64.msi']['matches_upstream_release_asset_digest'] and
      not artifacts['fio-3.43-x64.msi']['executed'], 'MSI identity recorded; Windows not tested')
snapshot = artifacts['fio-master.zip']
check(snapshot['actual_zip_blobs_compared'] == 745 and snapshot['matches_all_upstream_git_blobs'] and
      snapshot['commits_ahead_of_fio_3_43_release'] == 60, 'Source tree identity and development version disclosure')
for script in (HERE / 'audit_fio.py', Path(__file__)):
    ast.parse(script.read_text(), feature_version=(3, 8))
    check(True, script.name + ': parses under Python 3.8 grammar; not a substitute for 3.8 execution')
result = {'schema': 1, 'scope': 'Supplementary planning consistency and observed-evidence identities only; no candidate, hardware or full native gate',
          'status': 'passed', 'checks': checks, 'remaining': ['F19 production fix and negative controls', 'Full native gate with required utilities and libaio',
          'RC5 compatibility and release gates', 'HP/HPE policy confirmation', 'Physical and unassisted-operator qualification']}
(RECEIPTS / 'fio-amendment-validation.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
print('Fio amendment validation:', len(checks), 'checks passed; F19 remains open')
