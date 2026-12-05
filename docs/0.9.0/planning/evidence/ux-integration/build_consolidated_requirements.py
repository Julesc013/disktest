"""Build a lossless requirements consolidation; does not modify any input file."""
from pathlib import Path
import collections
import csv
import hashlib
import json
import shutil

ROOT = Path('/workspace/scratch/1bb0f35b12b0')
OUT = ROOT / 'deliverable/DiskTest-0.9.0-Consolidated-Handoff'
SOURCES = [
    ('DT090', ROOT / 'review/handoff/DiskTest-0.9.0-Handoff/core-requirements.csv', 'DiskTest-0.9.0-Handoff.zip!DiskTest-0.9.0-Handoff/core-requirements.csv'),
    ('AL090', ROOT / 'review/handoff/DiskTest-0.9.0-Handoff/audits/integration/integration-requirements.csv', 'DiskTest-0.9.0-Handoff.zip!DiskTest-0.9.0-Handoff/audits/integration/integration-requirements.csv'),
    ('AM090', ROOT / 'review/amendment/DiskTest-0.9.0-Amendment-1-Handoff/amendment-requirements.csv', 'DiskTest-0.9.0-Amendment-1-Handoff.zip!DiskTest-0.9.0-Amendment-1-Handoff/amendment-requirements.csv'),
]

OLD_TO_R3 = {
    1: [1], 2: [2], 3: [4, 5, 7], 4: [8], 5: [3, 9],
    6: [6, 10], 7: [6, 10], 8: [3, 4, 11], 9: [12],
    10: [13, 14], 11: [15], 12: [16], 13: [17],
    14: [18], 15: [19], 16: [20],
}

SECTION_LABELS = {
    'baseline': 'Baseline and product boundaries',
    'capability-and-policy': 'Capabilities, policy and approvals',
    'evidence-and-verdicts': 'Evidence, causes and verdicts',
    'command-and-process-control': 'Native command and process control',
    'remedies-and-recovery': 'Bounded remedies and recovery',
    'identity-and-ownership': 'Identity, ownership and scope',
    'operator-interface': 'Operator interface and presentation',
    'reports-and-provenance': 'Reports and observation provenance',
    'launcher': 'Advisory inventory and launcher',
    'installer': 'Installation and component ownership',
    'validation-and-qualification': 'Validation and qualification',
    'releases-and-checkpoints': 'Releases, checkpoints and source identity',
    'deferred-scope': 'Explicitly deferred scope',
}

DT_SECTIONS = {
    1: ['baseline', 'releases-and-checkpoints'],
    2: ['evidence-and-verdicts', 'remedies-and-recovery'],
    3: ['evidence-and-verdicts', 'remedies-and-recovery'],
    4: ['evidence-and-verdicts', 'remedies-and-recovery'],
    5: ['evidence-and-verdicts', 'remedies-and-recovery'],
    6: ['evidence-and-verdicts'],
    7: ['remedies-and-recovery', 'identity-and-ownership'],
    8: ['evidence-and-verdicts'],
    9: ['validation-and-qualification', 'releases-and-checkpoints'],
    10: ['baseline'],
    11: ['evidence-and-verdicts', 'capability-and-policy'],
    12: ['capability-and-policy'], 13: ['capability-and-policy'],
    14: ['evidence-and-verdicts', 'command-and-process-control'],
    15: ['evidence-and-verdicts', 'capability-and-policy'],
    16: ['capability-and-policy', 'evidence-and-verdicts'],
    17: ['reports-and-provenance', 'evidence-and-verdicts'],
    18: ['evidence-and-verdicts'],
    19: ['command-and-process-control'],
    20: ['capability-and-policy', 'command-and-process-control'],
    21: ['reports-and-provenance', 'identity-and-ownership'],
    22: ['remedies-and-recovery'],
    23: ['command-and-process-control', 'capability-and-policy'],
    24: ['identity-and-ownership', 'capability-and-policy'],
    25: ['remedies-and-recovery'], 26: ['remedies-and-recovery'],
    27: ['remedies-and-recovery'], 28: ['remedies-and-recovery'],
    29: ['capability-and-policy', 'remedies-and-recovery'],
    30: ['capability-and-policy', 'operator-interface'],
    31: ['operator-interface'],
    32: ['identity-and-ownership'], 33: ['identity-and-ownership'],
    34: ['identity-and-ownership'],
    35: ['command-and-process-control'],
    36: ['remedies-and-recovery', 'identity-and-ownership'],
    37: ['identity-and-ownership', 'remedies-and-recovery'],
    38: ['deferred-scope'],
    39: ['reports-and-provenance'], 40: ['reports-and-provenance'],
    41: ['evidence-and-verdicts', 'reports-and-provenance'],
    42: ['operator-interface'], 43: ['launcher', 'identity-and-ownership'],
    44: ['releases-and-checkpoints'],
    45: ['validation-and-qualification'], 46: ['validation-and-qualification'],
    47: ['operator-interface', 'validation-and-qualification'],
    48: ['validation-and-qualification'],
    49: ['releases-and-checkpoints'], 50: ['releases-and-checkpoints'],
}

AL_STEPS = {
    1: [16,17,18,20], 2: [15,16,18], 3: [15,16,18], 4: [15,16,18],
    5: [15,18], 6: [15,18], 7: [15,16,18], 8: [15,16,18],
    9: [15,16,18], 10: [15,18], 11: [15,18], 12: [15,18],
    13: [15,18], 14: [15,18], 15: [15,18], 16: [15,18],
    17: [15,18], 18: [15,18], 19: [15,16,18], 20: [15,16,18],
    21: [15,16,18], 22: [15,18], 23: [16,18], 24: [16,18],
    25: [16,18], 26: [15,16,18], 27: [16,17,18],
    28: [17,18,20], 29: [17,18,20], 30: [17,18,19,20], 31: [17,19],
}

AM_SECTIONS = {
    1: ['evidence-and-verdicts', 'remedies-and-recovery'],
    2: ['command-and-process-control', 'identity-and-ownership'],
    3: ['command-and-process-control'], 4: ['command-and-process-control'],
    5: ['command-and-process-control'],
    6: ['command-and-process-control', 'evidence-and-verdicts'],
    7: ['command-and-process-control', 'reports-and-provenance'],
    8: ['command-and-process-control', 'reports-and-provenance'],
    9: ['identity-and-ownership', 'remedies-and-recovery'],
    10: ['identity-and-ownership'],
    11: ['remedies-and-recovery'], 12: ['remedies-and-recovery'],
    13: ['reports-and-provenance', 'operator-interface'],
    14: ['reports-and-provenance'],
    15: ['reports-and-provenance', 'operator-interface'],
    16: ['capability-and-policy', 'evidence-and-verdicts'],
    17: ['operator-interface'], 18: ['operator-interface'],
    19: ['operator-interface'], 20: ['operator-interface'],
    21: ['capability-and-policy', 'operator-interface'],
    22: ['reports-and-provenance', 'operator-interface'],
    23: ['operator-interface'],
    24: ['operator-interface', 'identity-and-ownership', 'launcher'],
    25: ['operator-interface'],
    26: ['operator-interface', 'command-and-process-control'],
    27: ['operator-interface', 'command-and-process-control'],
    28: ['validation-and-qualification', 'reports-and-provenance'],
    29: ['launcher', 'installer'], 30: ['installer'],
    31: ['releases-and-checkpoints'],
    32: ['validation-and-qualification', 'command-and-process-control'],
    33: ['validation-and-qualification'], 34: ['validation-and-qualification'],
    35: ['validation-and-qualification'], 36: ['releases-and-checkpoints', 'validation-and-qualification'],
}

CONDITIONAL = {
    'DT090-023': (
        'Preserve and qualify the existing native NVMe self-test initiation route. Add direct native status/result/health alternatives only when a demonstrated polling limitation and complete operation contract justify them; do not add duplicate initiation merely because the old wording says add.',
        'Existing initiation remains present and guarded. Any new status/result/health adapter has source-bound fixtures, exact command and namespace/controller scope, ownership/activity checks, non-aborting UI interruption and fresh completion evidence before enablement. Unsupported combinations stay explicitly unavailable; no duplicate initiation backend is required.',
        'Only new native status/result/health adapters are conditional; preservation and qualification of existing initiation and all ownership/completion restrictions are required.'),
    'DT090-024': (
        'Add read-only HBA topology adapters only where supported tools, provenance and actual fixtures establish their utility and bounded scope.',
        'Name and qualify each added tool/controller envelope; retain unknown topology when evidence is absent; discovery cannot authorize array mutation or establish exclusive custody.',
        'Adapter expansion is evidence-dependent. Existing hard scope/ownership gates remain required.'),
    'DT090-027': (
        'Preserve only guarded, bounded diagnostic rereads of an exact known failing range; extend or enable a route only under an explicit qualified investigation rule.',
        'Keep the original fault after a successful reread, apply recovery mode/budget and current target/activity admission, forbid speculative full passes and any policy-forbidden stress, and record distinct diagnostic evidence.',
        'Diagnostic reread admission is conditional on exact range, permitted stress and qualified backend; existing safety restrictions and original-fault preservation are mandatory.'),
    'DT090-034': (
        'Enforce actual device/controller scope conflicts. Add optional heavy-I/O scheduling only after explicit configuration and relevant bench measurement justify it.',
        'Controller-wide effects have matching ownership; ordinary independent-drive operation is preserved. Optional queues have finite documented admission rules and visible reasons, without invented bandwidth/power/thermal predictions or false drive FAIL.',
        'Only added scheduling/limits are conditional. Scope awareness and real-conflict enforcement remain required.'),
    'DT090-037': (
        'Guide physical recovery only for an identified supported bench action with verified power/removal conditions; otherwise give an actionable limitation.',
        'Each admitted action names the bench and safe physical prerequisites, then rediscovers/rebinds and reviews material changes. Never infer electrical hotplug safety from software detach or resume an uncertain write.',
        'Physical-action automation/guidance is conditional on a verified bench; fresh identity/ownership/approval and honest limitation text remain required.'),
    'AM090-010': (
        'Evaluate optional cooperative block-node locking without replacing private leases or weakening current-use checks; enable only after a qualified non-deadlocking contract.',
        'Prove phase/alias acquisition and release order, udev deferral, child-partition visibility, tool-lock compatibility, inheritance, cancellation and unsupported-platform handling. No global service disablement and no claim of exclusion of all local or remote consumers.',
        'Cooperative lock integration is conditional; existing ownership checks and no unsafe service-disablement boundary remain required.'),
    'AM090-028': (
        'Measure query, observer and output overhead and implement only justified optimisations while preserving current safety observations, responsiveness and truthful reporting.',
        'Benchmark fixed named idle/active and large-process fixtures against baseline with source/tool/environment identity and repeated measurements; report wall/CPU/output costs, uncertainty and real-device limits. Do not replace fresh mutable checks with stale caches, present already implemented deduplication as new, or require an arbitrary improvement percentage without a measured baseline.',
        'Performance changes are evidence-dependent; baseline measurements, correctness constraints and required UI/output fixes remain mandatory.'),
}

SYN = [
    (1,'P0','added',[1,2],['evidence-and-verdicts','remedies-and-recovery'],
     'Close the optional NVMe mixed-fault retry/false-PASS route through shared admission and cause-specific finding closure.',
     'Connection reset, Transport error, Medium error and Unrecovered read combined with optional id-ctrl syntax rejection must not be retried as pure compatibility, resolved by a later syntax-only success, followed by mutating workload, or assessed PASS while the original material fault is unresolved. Preserve Input/output error and access-denied blocked controls and a genuine syntax-only successful fallback. Assert exactly one injected original response and original cause/event provenance.',
     'Fresh EVIDENCE-AUDIT.md §E1; optional-mixed-faults.json; reproduce_optional_mixed_faults.py; root-optional-mixed-faults.json'),
    (2,'P0','added',[1,3,4],['command-and-process-control','identity-and-ownership'],
     'Prevent a detached workload with closed inherited output pipes from being treated as quiescent or overlapping a replacement command.',
     'Retain the detached closed-pipe counterexample and same-group positive control. A supported backend must prevent unsupported actor topology before effects or account for all registered work; leader exit and pipe EOF alone cannot produce complete/quiescent state or release replacement admission while work continues. Preserve deadlines, pending/unknown state and custody; distinguish constructed topology evidence from unproved actual-fio and physical-lock-release claims.',
     'Fresh RUNTIME_REVIEW.md §§Outcome, Fresh experiment results and correction 2; detached-closed-pipes-results.json; reproduce_detached_closed_pipes.py'),
    (3,'P1','added',[14,18],['operator-interface','validation-and-qualification'],
     'Render suggested executable commands without corrupting arguments or shell quoting at long paths and narrow widths.',
     'Retain the actual extracted-path nonroot failure and short-path control. Copying the displayed command according to its advertised format reconstructs the intended argv across long tokens, spaces, Unicode, quotes and shell metacharacters. Use an exact valid launcher, a deliberate shell-safe multiline representation, or an explicit width exception for unbreakable tokens; ordinary prose wrapping must not split command tokens. Keep nonroot startup free of discovery, native I/O and prompts.',
     'Fresh EVIDENCE-AUDIT.md §E2; nonroot-command-wrap.json; reproduce_nonroot_command_wrap.py; offline-suite.json'),
    (4,'P1','tightened',[7,12,14],['evidence-and-verdicts','reports-and-provenance'],
     'Keep canonical verdicts, exit meanings, host doctor output, recovery records and optional qualification-file reports as explicit distinct interfaces.',
     'Publish a mapping from each authoritative assessment to canonical result, existing exit meaning and friendly Result/Why/Next. Preserve --doctor-json as host inventory and its clean stdout contract. Version the qualification-file schema separately, retain integer ranges/explicit unknowns and do not expose private recovery data as that schema. Report saving is opt-in; a new JSON stdout stream is not implied. Cross-view tests cover failed, partial, not-started, interrupted and successful runs.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-07; baseline disktest.py doctor_report and outcome_exit; DT090-040/041; AM090-015'),
    (5,'P0','tightened',[13,18],['operator-interface'],
     'Apply one selected Escape/focus/input-generation contract to keyboard and line interfaces.',
     'Root-review Escape stays at review; nested Escape returns the declared parent or cancels the uncommitted field; Escape at Quit declines; active Escape cannot silently cancel. Explicit Quit/q opens default-No confirmation. Repeated Enter cannot approve or exit without a fresh affirmative selection; deliberate focus-Yes then Enter is one scoped consent. New consequential contexts reset safe focus and reject stale/queued/bracketed-paste approval events. Test real PTY bytes, split keys, delayed delivery, resize, EOF and Ctrl+C; supersede conflicting historical preview checks.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-01 and Minimal consolidated interface contract; research/ux/UX_AUDIT_AND_INTERACTION_CONTRACT.md §4.3; historical research/ux-preview/preview-checks.json'),
    (6,'P1','tightened',[12,14],['operator-interface','reports-and-provenance'],
     'Lead with the immediate result/cause/next action and retain useful terminal history through local redraw and optional detailed output.',
     'A stopped run shows cause, possible partial changes and feasible next action before coverage detail. If detail follows, a compact final footer repeats the same authoritative outcome/next action without a second conflicting dossier. Redraw only the pending region; accepted material changes, consent and final evidence remain durable in terminal history. Renderer/output failure cannot delay containment or be misreported as successful final delivery.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-04; AM090-015/025/027; base plan §10.3 versus amendment §5.2'),
    (7,'P0','tightened',[15,16,18],['launcher','installer'],
     'Enforce the launcher trust boundary when the launcher is already elevated, as well as in ordinary user shell hooks.',
     'A user shell provider executes before selected elevation. An elevated launcher does not execute user-writable providers/interpreters/startup files, user-controlled manifests or arbitrary inherited path overrides as root; choose a trusted administrator route or skip convenience listing. Test actual identity/path ownership, writable parent/symlink, inherited LSBLK_AUTO_REAL, sudo-like environment and unavailable elevation. No automatic sudoers/setuid change or display-derived destructive permission.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-05; AL090-26; ux-integration-additions.csv UXS-007/008'),
    (8,'P1','tightened',[16,18],['installer'],
     'Make multi-file installation/update/rollback recoverable without overstating atomicity or taking over external components.',
     'Stage and verify selected payloads, define the activation point and interruption recovery, detect concurrent edits/installers, and preserve permissions/unrelated text. Exercise changed managed files, symlink destinations, failure between stages, partial rollback, portable relocation and per-product uninstall. A single rename is not claimed to make arbitrary cross-filesystem/multi-file changes atomic. Never delete externally managed providers or roll back an independently changed companion.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-09; AL090-23/25/27; AM090-030; ux-integration-additions.csv UXS-016/017'),
    (9,'P1','tightened',[11,12,13],['identity-and-ownership','reports-and-provenance','operator-interface'],
     'Specify target-session changes, late evidence saving and settings-only recovery-schema compatibility as explicit transactions.',
     'Logged Back does not silently quit. Change drive finalizes the prior target-bound record or routes through a clearly explained protected new-run transition; all old target authority is invalidated, and unresolved active work prevents switching. Late saving identifies missing earlier raw data and cannot invent a complete log. Save errors stay distinct from device faults. Migrate explicitly supported old preference/recovery schemas or reject with actionable guidance; never restore old approval, completed coverage, write offsets or actor state.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-06/07; RUNTIME_REVIEW.md correction 4; AM090-009/020/022; baseline restore_recovery_settings'),
    (10,'P1','tightened',[19,20],['releases-and-checkpoints'],
     'Freeze exact candidate and merge-source evidence without impossible self-referential commit-hash manifests.',
     'Commit the candidate before final builds/tests; bind external receipts to the observed commit and source/member hashes. If committing receipts changes HEAD, record their separate evidence commit and prove relevant payload/tree identity, or rerun the affected gate. Do not embed an intended commit SHA into content whose addition would change that SHA and claim exact self-identity. Validate the exact merge result, artifact membership/version, tag and public asset hashes; preserve intervening work and immutable release collisions.',
     'DT090-049/050; AM090-036; DiskTest-0.9.0-Implementation-Handoff-Rev2.md R2-19/R2-20; consolidated release/source-freeze decision'),
    (11,'P1','tightened',[19,20],['validation-and-qualification','releases-and-checkpoints'],
     'Separate software readiness from outstanding named hardware/human qualification and use candidate status without waiving stable-release criteria.',
     'Record each applicable gate as passed, failed, blocked or not performed with exact evidence. If implementation/software checks complete while required physical or novice evidence is unavailable, produce a clearly labeled candidate and remaining-gate list; do not silently relabel it stable or qualified. No known unresolved advertised P0/P1 defect is promoted. Name the supported envelope; five novice users remain formative evidence and no population-accuracy percentage is inferred. Automatic publication paths stay gated accordingly.',
     'UX-INTEGRATION-REVIEW.md UI-SYN-10; AM090-032..036; fresh EVIDENCE-AUDIT.md and RUNTIME_REVIEW.md evidence limits; consolidated release readiness decision'),
    (12,'P1','tightened',[1,18,19],['validation-and-qualification','command-and-process-control','evidence-and-verdicts'],
     'Use meaningful source-bound failure/positive controls and measured performance baselines while preserving guarded cleanup after uncertain stops.',
     'Keep executed method counts, skips, separate reruns, bug-presence probes, planned acceptance and historical/physical evidence distinct. Each injection must positively enter its intended branch; compare false PASS, false device-FAIL and avoidable abandonment on the declared corpus. Measure named native/observer/UI cases and pure-zero/field-monitoring baselines only where supported, with units/environment/variance; do not invent arbitrary speedup or field-accuracy percentages. Cleanup required, cleanup admissible and cleanup complete are distinct: unknown ownership/activity prohibits metadata/payload/deallocation cleanup, while a clean control completes it. No finally-block writer is introduced to force mandatory stages complete.',
     'Fresh EVIDENCE-AUDIT.md §§Fresh verification ledger,E3; cleanup-boundaries.json; RUNTIME_REVIEW.md Fresh experiment results; UX-INTEGRATION-REVIEW.md UI-SYN-10 and Fresh verification; AM090-028/033'),
]

ORIGINAL_FIELDS = ['id','priority','status','requirement','acceptance','source','sources','evidence','planned_commit','planned_tests','rev2_commit','source_area']
NEW_FIELDS = ['origin_family','origin_file','origin_csv_row','source_row_sha256','normalized_requirement','normalized_acceptance','r3_steps','area','disposition','disposition_reason','implementation_status','consolidation_status','canonical_spec_file','canonical_spec_section']
FIELDS = ORIGINAL_FIELDS + NEW_FIELDS


def row_digest(row):
    return hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def step_string(values):
    return ';'.join('R3-%02d' % value for value in sorted(set(values)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    inherited = []
    records = []
    source_metadata = []
    for family, path, locator in SOURCES:
        with path.open(newline='', encoding='utf-8') as stream:
            reader = csv.DictReader(stream)
            originals = list(reader)
            source_metadata.append({'family':family, 'locator':locator, 'workspace_path':str(path), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'rows':len(originals), 'original_fields':reader.fieldnames})
        for index, original in enumerate(originals, 2):
            inherited.append((family, original))
            record = {name:'' for name in FIELDS}
            for key,value in original.items():
                record['source_area' if key == 'area' else key] = value
            number = int(original['id'].rsplit('-',1)[1])
            if family == 'DT090':
                steps = [new for old in original['planned_commit'].split(';') if old for new in OLD_TO_R3[int(old)]]
                sections = DT_SECTIONS[number]
                if number == 38:
                    steps = [11,19]  # Scope-boundary enforcement/docs, not deferred feature implementation.
            elif family == 'AL090':
                steps = AL_STEPS[number]
                if number in [28,29,31]: sections=['releases-and-checkpoints']
                elif number == 30: sections=['validation-and-qualification','releases-and-checkpoints']
                elif number in [23,24,25,27]: sections=['installer']
                elif number in [1,2,3,4,7,8,9,19,20,21,26]: sections=['launcher','installer']
                else: sections=['launcher']
            else:
                steps = [int(value.rsplit('-',1)[1]) for value in original['rev2_commit'].split(';') if value]
                sections = AM_SECTIONS[number]
            record.update(origin_family=family, origin_file=locator, origin_csv_row=str(index), source_row_sha256=row_digest(original),
                          normalized_requirement=original['requirement'], normalized_acceptance=original['acceptance'],
                          r3_steps=step_string(steps), area='; '.join(SECTION_LABELS[key] for key in sections),
                          disposition='required', disposition_reason='Retained requirement or baseline behavior to preserve; no silent deferral.',
                          implementation_status='not_started_or_preserve_baseline', consolidation_status='retained',
                          canonical_spec_file='DiskTest-0.9.0-Master-Specification.md', canonical_spec_section=';'.join(sections))
            if record['id'] in CONDITIONAL:
                normalized, acceptance, reason = CONDITIONAL[record['id']]
                record.update(normalized_requirement=normalized, normalized_acceptance=acceptance, disposition='conditional', disposition_reason=reason, consolidation_status='tightened')
            elif record['id'] == 'DT090-038':
                record.update(disposition='deferred', disposition_reason='Feature work explicitly outside 0.9. Enforcing/documenting the exclusion remains required; R3 steps track that boundary, not implementation of deferred backends.')
            records.append(record)

    for number,priority,change,steps,sections,requirement,acceptance,evidence in SYN:
        record = {name:'' for name in FIELDS}
        record.update(id='SYN090-%03d'%number, priority=priority, status=change+'_requirement; implementation pending', requirement=requirement,
                      acceptance=acceptance, evidence=evidence, origin_family='SYN090', origin_file='Current consolidation review dated 2026-12-04',
                      normalized_requirement=requirement, normalized_acceptance=acceptance, r3_steps=step_string(steps),
                      area='; '.join(SECTION_LABELS[key] for key in sections), disposition='required',
                      disposition_reason='Added or tightened source-grounded acceptance; this row records planning, not implementation.',
                      implementation_status='not_started_or_preserve_baseline', consolidation_status=change,
                      canonical_spec_file='DiskTest-0.9.0-Master-Specification.md', canonical_spec_section=';'.join(sections))
        records.append(record)

    path = OUT / 'requirements.csv'
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)

    shutil.copyfile(ROOT/'review/fresh/ux-integration/ux-integration-additions.csv', OUT/'planned-ux-additions.csv')

    with path.open(newline='', encoding='utf-8') as stream:
        emitted = list(csv.DictReader(stream))
    by_id = {row['id']:row for row in emitted}
    differences = []
    for family, original in inherited:
        actual = by_id.get(original['id'])
        if actual is None:
            differences.append({'id':original['id'], 'issue':'missing row'})
            continue
        for field,value in original.items():
            output_field = 'source_area' if field == 'area' else field
            if actual[output_field] != value:
                differences.append({'id':original['id'], 'field':field, 'issue':'altered original value'})
        if actual['source_row_sha256'] != row_digest(original):
            differences.append({'id':original['id'], 'issue':'source row hash mismatch'})

    counts = dict(collections.Counter(row['origin_family'] for row in emitted))
    conditionals = sorted(row['id'] for row in emitted if row['disposition']=='conditional')
    deferred = sorted(row['id'] for row in emitted if row['disposition']=='deferred')
    checks = {
        'exactly_129_rows':len(emitted)==129,
        'exactly_129_unique_ids':len(by_id)==129,
        'expected_family_counts':counts=={'DT090':50,'AL090':31,'AM090':36,'SYN090':12},
        'all_117_inherited_rows_preserved':len(inherited)==117 and not differences,
        'all_original_field_values_preserved':not differences,
        'only_requested_conditional_rows':conditionals==sorted(CONDITIONAL),
        'only_DT090_038_deferred':deferred==['DT090-038'],
        'all_other_rows_required':sum(row['disposition']=='required' for row in emitted)==121,
        'all_r3_steps_valid':all(row['r3_steps'] and all(part in {'R3-%02d'%i for i in range(1,21)} for part in row['r3_steps'].split(';')) for row in emitted),
        'all_section_keys_valid':all(all(part in SECTION_LABELS for part in row['canonical_spec_section'].split(';')) for row in emitted),
        'no_implementation_claim':all(row['implementation_status']=='not_started_or_preserve_baseline' for row in emitted),
        'synthesis_rows_added_or_tightened':all(row['consolidation_status'] in ['added','tightened'] for row in emitted if row['origin_family']=='SYN090'),
        'nvme_original_wording_preserved':by_id['DT090-023']['requirement']=='Add a native NVMe self-test adapter only behind a complete existing-operation contract.',
        'nvme_normalized_existing_initiation_preserved':'Preserve and qualify the existing native NVMe self-test initiation' in by_id['DT090-023']['normalized_requirement'],
        'ux_additions_copied_byte_exact':(OUT/'planned-ux-additions.csv').read_bytes()==(ROOT/'review/fresh/ux-integration/ux-integration-additions.csv').read_bytes(),
    }
    validation = {
        'review_date':'2026-12-04',
        'artifact':'requirements.csv',
        'artifact_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'artifact_bytes':path.stat().st_size,
        'row_count':len(emitted), 'unique_id_count':len(by_id), 'family_counts':counts,
        'disposition_counts':dict(collections.Counter(row['disposition'] for row in emitted)),
        'checks':checks, 'all_checks_passed':all(checks.values()), 'original_field_differences':differences,
        'original_field_mapping':{'id':'id','priority':'priority','status':'status','requirement':'requirement','acceptance':'acceptance','source':'source','sources':'sources','evidence':'evidence','planned_commit':'planned_commit','planned_tests':'planned_tests','rev2_commit':'rev2_commit','area':'source_area'},
        'normalization_rule':'Inherited source columns retain exact parsed CSV values. New normalized_* columns and semantic mappings state consolidation decisions. AL source area is retained as source_area; new area is normalized. CSV physical encoding/quoting is intentionally not claimed byte-identical to the input CSVs.',
        'original_to_r3_crosswalk':{str(k):step_string(v) for k,v in OLD_TO_R3.items()},
        'crosswalk_source':'DiskTest-0.9.0-Implementation-Handoff-Rev2.md §5; R3 retains each corresponding R2 function. Original increment 2 maps to R3-02; its first-green milestone also depends on R3-03/R3-04. DT090-038 R3-11/R3-19 record boundary enforcement only.',
        'conditional_rows':conditionals,'deferred_rows':deferred,
        'canonical_spec_file':'DiskTest-0.9.0-Master-Specification.md','section_key_map':SECTION_LABELS,
        'input_sources':source_metadata,
        'planned_ux_additions':{'artifact':'planned-ux-additions.csv','rows':18,'status':'proposed; not executed integration acceptance','sha256':hashlib.sha256((OUT/'planned-ux-additions.csv').read_bytes()).hexdigest()},
        'evidence_boundary':'This validates matrix completeness, exact preservation of inherited field values and chosen normalization. It does not validate implementation or satisfy the 129 requirements.'
    }
    (OUT/'requirements-coverage-validation.json').write_text(json.dumps(validation,indent=2,ensure_ascii=False)+'\n')
    if not all(checks.values()):
        raise SystemExit(json.dumps({'checks':checks,'differences':differences},indent=2))
    print(json.dumps({'rows':len(emitted),'unique':len(by_id),'family_counts':counts,'dispositions':validation['disposition_counts'],'all_checks_passed':True,'csv_sha256':validation['artifact_sha256']}))


if __name__ == '__main__':
    main()
