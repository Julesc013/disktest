# RC5 implementation checkpoint

> **Historical status — 9 December 2026 (AEDT).** [RC5 is published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.5) at `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`.
> The original content below retains its dated review, planning and design scope; pending/current status wording describes that checkpoint.
> Current work: [RC6 status](../rc6/STATUS.md) and [RC6 plan](../rc6/PLAN.md).

**Current closeout — 8 December 2026:** See the [integrated RC5 review](RC5-CLOSEOUT-20261208.md)
and [retained exact evidence](receipts/qualification-7e0b6d4/README.md).
Integrated software, screen/requirement/delivery review is complete within
its declared scope. Current actions are reviewed register seal, exact
sealed-source validation and immutable candidate publication/verification.
The following earlier stage/status text retains historical source and
accepted design/qualification contracts; its earlier open software items
are superseded by the current [completion register](completion-register.csv).
Stable hardware/operator/company/design acceptance remains external.

---

7 December 2026 (AEDT). Active development, not releasable. Entries below retain
their original source and evidence scope; later entries do not rewrite earlier results.

## Current preserved-read, status and release foundation — 7 December 2026

The specialist increment is `c44cbe3`, native-worker status is `fa8f277`, and
stable recovery/workflow preparation is `c8c48ea`. They have focused review evidence.
They do not close the remaining M1–M5 work, qualify a current release or replace
the final exact-source suite, capture, package and environment gates.

**Useful specialist reads.** Derived `Policy.allowed_operations` caps observed
EMC/DGC, Sun and 3PAR targets, and the closed built-in preservation routes, to
`baseline`, `read`, `post`. Fresh ordinary identity, geometry, current-use and
other admission gates still apply. Explicit site handoffs and hard holds can
prevent the read. The cap survives settings/step choices, material approval
binding and execution guards; it permits no firmware-test start, metadata or
payload write, discard or detach. Ordinary HP/HPE retains the corrected common
procedure and its full-read default.

Only completed local requirements with separately recorded
`intended_system_gaps` outstanding yield `transfer-local`, exit 4. Those
destination obligations remain visible; general acceptance/evidence limitations,
missing required work and unresolved findings are not deferred. Unsafe stop,
media, thermal and path faults retain precedence. Diagnostics-only transfer is
still distinct, and no specialist-local completion becomes PASS.

**Truthful native-worker status.** `command_runner.py` retains the latest native
byte report during silence, separates output age from time without increasing
progress, and exposes command/attempt identity, PID/group/task observations,
elapsed/confirmed-pause time, deadline and recording state. Repeated Ctrl+C
updates state and pause accounting from the same current task observation
before rendering. Unknown, continuing and kernel-blocked states are not called
confirmed paused; buffered recording is not called an open file. Structured
`command.status` and human output do not convert progress into coverage or
userspace suspension into hardware quiescence. Rendering adds no blocking probe.

**Native capacity consistency.** `disk_health.native_capacity_error` validates
a present SMART block count against that observation's own exact positive
logical length and byte capacity, including the signed 64-bit product bound.
Absent optional counts remain allowed; malformed, contradictory and overflowing
counts cannot be cleared by discovery, fresh binding or ATA/SCSI core-query
fallback. PI metadata is not added to logical data capacity. The additional optional sg_readcap(16) report now has structured human-output parsing and cross-source contradiction checks; no raw binary CDB decoder or native surface-I/O backend is inferred.

**Stable preparation.** `saved_settings.py` now has explicit 0.9.0/1.0.0
reader/producer mappings. Prepared stable readers accept only their reviewed
history and restore settings without old authority, backends or completion;
older readers still reject future stable records. `test_stable_recovery_090.py`
uses the actual journal producer/parser/restore path with patched versions,
synthetic targets and temporary logs. Distinct stable/1.0 packages and delivered
migration/lifecycle checks remain required. The stable workflow's `main` push
filter now watches `disktest_core/version.py`, retaining manual dispatch and
independent source/version/readiness publication checks. No publication is
asserted by these changes.

### Focused independent review scope

| Increment | Executed focused evidence | Boundary |
| --- | --- | --- |
| Specialist cap, assessment and ordinary-route regressions | 168 methods passed in 13.651 seconds across `test_specialist_read_090`, `test_unified_085`, `test_policy_audit`, `test_routing`, `test_admission_08`, `test_qualification_083`, `test_disposition_084`, `test_evidence_07`; 18 additional closed-synthetic controls passed | Inactive layout/read preservation, hard holds, profile caps, required work, approval binding and fault precedence; no physical drive test |
| Native-worker status and capacity consistency | 103 methods passed in 5.146 seconds across `test_rc5_pause_status`, `test_native_capacity_090`, `test_probe`, `test_recovery_06`, `test_smart_recovery_051` | Disposable subprocess/PTY and synthetic observation checks; no proof of physical kernel/firmware behavior or all-actor coverage |
| Stable settings and workflow structure | 61 focused methods passed in 3.467 seconds; independent review passed 38 recovery and five logging methods, 50 additional log-level combinations and workflow assertions | Patched-version semantics and local workflow structure; no distinct delivered stable/1.0 build or publication |

The retained [specialist-read receipt](receipts/specialist-local-read-20261207.json)
also records the implementation's 334 passing methods and 43 passing CLI cases.
The [runner-status receipt](receipts/runner-status-20261207.json) retains its
118-method implementation run with two declared native-fio prerequisite skips,
the independent review and six development PTY sessions producing 14 images.
The [stable preparation receipt](receipts/stable-settings-workflow-20261207.json)
records exact inputs, negative cases and independent workflow checks. None is
relabeled as a full candidate matrix or physical result.

The status review also reran the counterexample in which a task observation
changes to injected `D` while repeated Ctrl+C arrives. The refreshed view no
longer reports a stale confirmed pause. This injected observation is not a real
blocked storage task. Source-bound final captures must be generated and reviewed
against the frozen candidate; focused or historical images retain their own
source identities.

### Remaining work is explicit

- Canonical immutable selections and complete origins remain M1 work. The
  narrow self-test origin correction is implemented: explicit invocation/editor
  requests and newly adopted saved values remain obligations when unavailable,
  prohibited or disabled. The current request binds approval; old authority is
  not imported. Its [focused receipt](receipts/selftest-request-20261207.json)
  records 323 affected methods and independent 96-method/15-control review.
- Reviewed exact site-part reclassification is implemented, with explicit identity/part review, new plan and no inherited approval. A brand annotation cannot erase observed specialist identity or independent gates. Final UI and physical/site acceptance remain open.
- Complete PI capability/state and device/tool-version qualification, binary CDB decoding if justified, and a qualified new unusual-format native reader remain open.
- The combined activity snapshot now includes the observed native worker, local helper, advisory subtree, firmware activity and recording owner/counters without fresh probes. Complete blocked-journal, cancellation and native/firmware capture coverage remain open.
- The remaining screen/requirement mappings, actual delivery/environment matrix,
  distinct stable/1.0 exercise and physical/operator/company acceptance stay open.

Use the [adaptive procedure decisions](ADAPTIVE-PROCEDURE-DECISIONS.md),
[completion plan](COMPLETION-PLAN.md) and latest
[recovery checkpoint](../../WORK_0.9.0.md) for the remaining dependency order.
The entries below preserve their original source-specific assessments.

## Preceding HP/HPE restoration and validation repair — 7 December 2026

`a57718b` corrects the real `76f34f6` hosted failures: the extracted package
omitted linked TODO.md, while newer Python JSON decoders invalidated an implicit
recursion-limit assumption. The archive now includes TODO and review JSON has
explicit 64-container/1 MiB bounds. Forty focused methods pass, independently
reviewed; actual new full hosted results remain separate.

`d500212` restores ordinary HP/HPE selected/required HDD zeroing through normal
independent gates and distinguishes explicit 3PAR/3PARdata evidence. The final
focused run passed 234 methods without failures/errors/skips. Three actual
synthetic PTY sessions produced five images and fourteen prompts, with expected
HPE default/required-write completion and the then-current 3PAR handoff. These
are focused software observations, not final-source or physical qualification.

The [adaptive procedure decisions](ADAPTIVE-PROCEDURE-DECISIONS.md) specify the
next useful specialist-read cap, status/control improvements, reviewed
reclassification, PI/geometry investigation and complete release boundaries.
Read the latest [recovery checkpoint](../../WORK_0.9.0.md) before acting.
The following entries preserve historical source-specific assessments.

## Historical HP/HPE policy reconciliation — 7 December 2026

The owner clarification of 4 December and the public 0.8.5/DT090-013 records
confirm full read as the quicker HP/HPE default, with selected/required HDD
zero allowed through normal independent gates. The earlier interpretation of
an unresolved permission question was incorrect. The later RC5 brand-only
planner/execution hold is a regression, and the passing HOLD expectations below
record that implementation rather than establish the intended policy.

[POLICY-RECONCILIATION.md](POLICY-RECONCILIATION.md) specifies the first M1
restoration slice, including affected runtime, tests, catalog and capture owners.
Current runtime still imposes the hold. This update corrects documentation and
remaining-action classification only; it changes no runtime, tests, captures or
historical receipts and supplies no physical/operator acceptance. Original
source-bound checkpoints below are retained and superseded on policy by this
correction.

## Completion plan and publication control — 7 December 2026

The finite completion plan, TODO, all 86 work/FIO/fixture mappings, testing and
stable acceptance protocols, corrected current guidance and original retained
qualification evidence are committed at
`f573349556a5f5e7f29b50cf2dfb1ac6b6127993`. Installer status is committed at
`5bf5fdda3199b03e6c2b30906b8da6126f6810e5`.

The next increment enforces reviewed readiness before actual publication and
again before each remote mutation. RC5 requires G1–G9; stable also requires
the five distinct G11 components. Ordinary software assembly and dry-run remain
available. Every tracked path, executable mode and file byte is bound except
the register itself, allowing a register-only sealing commit. Historical
exemptions are restricted to 17 explicitly known versions. Review evidence is
bounded, typed and source-bound; missing, stale, ambiguous, linked, changed or
unpassed inputs reject publication. No new approval or measurement is inferred.

Independent review reproduced the historical-exemption and opening-mode defects;
both are corrected, with growing-JSON and deep-JSON rejection also verified.
The parent's combined 85-method readiness/current/product/historical publication
run passes with zero failures, errors or skips. The
[focused receipt](receipts/release-readiness-20261207.json) records commands,
observed output and tested-file hashes. All remote mutations in these tests use
fake clients and disposable repositories. No real publication was attempted.

The register deliberately remains open and unsealed. Final whole-source CI
results must be read for the eventual commit; focused tooling tests do not
close runtime requirements or physical/operator/company gates. The guard checks
review records and bindings, not reviewer identity or measurement truth.

Next implementation: M1 HP/HPE policy regression restoration, then canonical
settings/capabilities and explicit migration regressions, with M5 isolated guest
preparation in parallel. The completion plan
defines the remaining dependency order; do not repeat the historical intake.

## Installer status and independent review — 7 December 2026

Predecessor dev: `8f0cf6da9f4a52ce1d08f90a270a924baef3242e`. This increment
finishes the previously uncommitted managed-status route. It observes ownership,
entrypoints, bytes/modes, shell blocks and an active transaction record without
creating a prefix, taking a transaction lock, executing an interpreter/provider,
downloading, repairing or granting storage authority. Missing/unmanaged/drifted
and inaccessible states remain distinct. Status is an unlocked observation,
not a globally atomic or guaranteed-duration filesystem snapshot.

Independent review reproduced omitted-entrypoint, concurrent mode/hash and
ambiguous-record failures. The correction samples bytes/mode together and rejects
duplicate/non-finite/deep records, malformed schema types and unrecorded required
entrypoints. Limits are documented in the installation guide. These strict record
checks also apply to existing installer actions; the ordinary lifecycle controls
remain part of the focused validation.

The [focused receipt](receipts/installer-status-20261207.json) records the actual
installer/delivery tests and exact changed input hashes. This is partial R5-030
closure; system installation, full common provider custody, remaining lifecycle
coverage and final all-interpreter qualification are still required. The previous
hosted 1,924-method result belongs to `8f0cf6d`, not these changed installer/tests.

At this installer checkpoint, the next work was the closeout register and release
guard, now recorded above. Remaining contracts still precede the RC5 publication
branch or stable route; the preceding green matrix alone does not approve either.

## Intake (WP00)

- Recovered clean dev `e6c5fad47e5e244878a9668879b948d746dbd13e`;
  tree `ea9e8da0366eeabad4a866b49ec90f0ff9da99e9`.
- Remote main and v0.8.5 both `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`.
  RC4 tag `ab611498f3c0c3a3e660eca3ac373bc44a391170`; no RC5 tag or release branch.
- Read the live development instructions, RC5 design, work gates, fixture and fio amendments.
  Main runtime merge triggers stable publication; RC5 must use the separate immutable
  candidate route. Do not create a candidate branch until its software gates are met.
- Version owner advanced to RC5; reviewed RC1–RC4 and RC5 settings readers, including
  0.8.5 migration, remain explicit. Unknown/future producer versions remain rejected.
  No schema/approval/coverage expansion.
- Direct push cannot authenticate from the checkout. Sync exact committed trees through
  the authorized repository connector with expected-head verification; do not force-push.
- Known stale gallery, missing full fresh qualification, HP/HPE policy ambiguity,
  and external hardware/operator acceptance remain open.

Next: independent red/positive F01–F04 controls, then F19. Record source-bound outcomes
and outstanding gates before advancing any requirement. No real storage targets tested.

Validation: `python3 -I -S -B disktest.py --version` returned RC5; `python3 -B -m unittest discover -s tests -p test_rc4_contracts.py` ran 13 methods, all passed (Python 3.12.16).

## WP01 first coding slice — F01–F04

- Predecessor remote commit `1600af2b494624502c18edc055bf155ebed0176e`.
- Parent now owns journal opening; the isolated creator only supplies verified private
  descriptors; the parent replays the prelude to the new file, emits the common opening
  event once, verifies writer acknowledgment and syncs before any workload. Failed
  initialization settles/releases the writer and descriptors; no complete receipt.
- Explicit valid debug stdout is selected before preference/control/log resolution.
  Early typed rejection stays on the invocation stream; grammar errors remain stderr
  with empty stdout. Current human/machine representation is frozen, and recovered
  target settings do not silently replace it. Human detail can be changed in-session.
- Doctor JSON is a single stdout document at concise/normal/verbose; debug JSONL is
  available with ordinary doctor, not simultaneously with its machine document.
  The typed doctor report belongs to the same event stream and any requested complete
  journal. Human notices and journal delivery for document mode go to stderr.
- Independent regression: eight methods reproduced intake defects (five failed
  assertions and five subtest/error entries); all eight pass after correction.
  The first 40-case real synthetic display/log matrix had 40 expected exits, ten
  contiguous debug streams and both debug/debug pairs identical through file close.
  First 43-case CLI corpus passed. First full 1,886-method suite at intermediate
  source failed two methods and skipped 13 (missing native fio); inputs unchanged.
  Subsequent targeted supervision (35), RC2 migration (18) and event routes (8)
  passed after correcting both failures. The full corrected source is not yet qualified.
- [Scoped receipt](receipts/wp01-events.json) records exact runtime binding and prior
  failure hashes without elevating intermediate evidence to the new candidate. R5-002
  through R5-005 implemented with focused acceptance; R5-G1 remains open for the
  remaining event schema, failure/segment and recording scope acceptance.

Next: correct F19 strictly on the observed initialization prefix, exercise all positive
and negative synthetic controls and real ordinary-file native supervision. Then continue
event-completeness/ownership and startup work; no candidate branch yet.

## F19 — fio initialization and evidence follow-up

Predecessor `56c9767c8c2a793e98608d46f8406be71f24474d`. The newly built upstream
fio 3.39 tag reproduced io_uring EPERM on an owned ordinary file: terminated
actor, zero I/O and diagnostic-prefixed stdout. The original classifier rejected
it. The correction recognizes the precise io_uring initialization prefix with
consistent errno and one strict JSON document; it does not discard raw bytes,
accept arbitrary prose, allow duplicate counters, allow nonzero transfers or
infer settled custody from process exit alone. Existing clean libaio stderr-only
and split-stream controls remain supported. Live fallback requires terminated
actor and no unresolved cleanup; verification work, mixed faults and unknown or
incomplete results cannot follow this route.

- Enforce all 28 deterministic fio classifier cases, with 13 added F19 controls.
  The 57 synthetic discovery cases are unchanged. Four fixture methods, 11 remedy
  methods and 17 recovery-policy methods pass (overlap the complete suite).
- Three new methods passed: the positive/negative actual synthetic recovery-dispatch
  branch, matching engine/actor boundary, and real supervised ordinary-file read.
- Fresh 11-check native fio/GNU dd audit passed: the actual settled prefixed result
  is now admitted by the production classifier, and the explicit same-descriptor
  psync control completes 4096 read bytes and no writes. Native raw hashes retained
  in the [bounded receipt](receipts/f19-implementation.json). The separate
  unbound result is intentionally not authorized. Actual io_uring is unavailable
  here and the local build lacks libaio; no physical effect or full native gate.
- R5-FIO-01/02 implemented with scoped controls; remaining backend equivalence,
  broader effect/authority and qualification items remain explicit and open.

Next: complete application event/projection contracts, user-facing target-layout and
selector controls, common startup and release tooling. Preserve tool/host limits.

## WP01 second coding slice — event/projection lifecycle

- At exact remote predecessor `a6df2091e4b3ce13a1e1fbb2525820c8bcfda153`, a detached
  checkout completed all 1,889 methods under Python 3.12.16 in 134.655s:
  no failures/errors, eight native libaio prerequisite skips, source/tests/fixtures
  unchanged. The method count is not a zero-skip release gate.
- Event schema 1 has additive event IDs and monotonic timing. Verbose command
  attempts retain resolved executable, observed identity/version state, supplied
  input encoding and exact command; terminals retain exact time/flags/custody,
  cleanup/stop details, and reversible native bodies remain single-copy.
  Human message context is explicit in verbose while the existing rendered body
  remains single-copy. Normal/concise semantics remain independent.
- Typed invocation request and pre-delivery exit, dialogue presented/resolved
  records with stable per-invocation decision IDs, and internal I/O start/terminal
  records keep exact scope, original cause and elapsed timing. A failed terminal
  event during descriptor receipt closes the newly received handles before
  propagation. No event grants authority or coverage.
- Existing focused UI, logging, native output, launcher-independent command,
  supervision and writer tests passed, except eight declared native libaio skips.
  The new 11-method event-route suite passes including actual local I/O descriptor
  settlement under injected sink failure. [Scoped receipt](receipts/event-projection.json).
- R5-006/007 partial: additional producer coverage, event invariants and complete
  exact-candidate performance/capture remain open. No gallery or release gate waived.

Next: implement selector/layout and settings/recording behavior, shared startup and
candidate matrix; preserve the P0 authority/custody contracts.

## Target layout, selection pages and protective OEM boundary

**Current correction:** the historical hold and its rationale below are
superseded by [policy reconciliation](POLICY-RECONCILIATION.md). The code still
contains the hold; restoring accepted DT090-013 behavior is first in M1.

Predecessor `0d7e271cbe0a468520c03060127e462e2d14927b`. Plan review now
discloses the count and actual paths of detected partitions, explicitly including
unmounted layouts without signatures. Unknown/negative signatures do not imply
an empty disk. Mutation approval fingerprints carry observed partition
identity/range, signature set and completeness. Fresh layout changes before the
first mutation force new review (existing during-test custody and scratch
transition guards remain mandatory). A large selector has 12-row pages, exact
visible numbers, filter reset and refresh. Hidden numbers cannot select a disk.

The HP/HPE no-dd-write ambiguity remains awaiting authoritative owner/work-order
scope. Conservatively withhold the disputed full-device dd zero stage and its
dependent comparison in RC5 development; an independent execution check rejects
a dd payload write even if such a command is proposed outside the plan. Required
zero/compare evidence is not removed or relabelled as a successful read. Ordinary
HPE samples/metadata/read retain their separate approval and restrictions. No
new fio full-zero writer, broad HPE write exception or physical test was added.

Five new selection/authority tests and the named existing 41-plan, 42-UI,
4-fixture, 23-procedure, 41-admission, 13-late-admission, 11-remedy, 16-unified,
22-capability focused methods passed at their incremental source states.
[Receipt](receipts/selection-and-oem.json). R5-018 and R5-FIX-01 have partial
software acceptance; still require actual startup selector integration and
physical/operator evidence. R5-FIO-24 stays open because the policy question and
physical acceptance are not answered by the conservative hold.

Next: common explicit startup inventory and log/config migration, then candidate
matrix and regenerated source-bound gallery. Full exact-source suite remains a gate.

## Shared recording defaults and configuration routes

Predecessor `5972ce21490b09daf5c2ef3db91580f806183af8`. All meaningful
invocations now use the 0.9 debug default unless an explicit or preserved saved
choice overrides it. Help/version remain conventional file-free text. Target-free
helpers use the same journal lifecycle but verify a held directory's mount and
intended owner without claiming physical target separation; the new guard refuses
a selected device. Target-capable invocation backing, target admission and active
work protections remain separate. The test harness uses a disposable state home.

Added `config show` and `config validate --preferences-file PATH`, human or
single-document JSON. Actual preference resolution is shared; defaults, origins,
choices and verified preference digest are included without selecting a target,
importing authority or installing anything. Explicit None takes precedence.
Settings templates, complete typed effective configuration and cross-delivery
discoverability remain open.

The predecessor's [hosted CI](https://github.com/Julesc013/disktest/actions/runs/47647395454)
passed seven Linux userspace lanes but failed all three interpreter jobs. An
intermediate local suite of 1,900 methods had 11 failure entries and eight missing
libaio skips. Corrections separate fully contextual stored verbose events from
already rendered human message bodies; the exact typed command/native representation
is unchanged. The recovery regression now proves exact preservation of the original
journal inode and bytes, matched append-only I/O events and the synchronized byte
boundary before the atomic snapshot. The new default-on route has exactly one extra
destination prompt; EOF at the first log choice remains a stopped, unapproved run.

153 focused methods passed with zero skips, and the four-method direct projection
follow-up passed, including the newly added single-body/log-context regression.
[Receipt](receipts/config-recording.json). R5-008 implemented with focused controls,
R5-014 partial. Full exact-source suite and wider qualification remain mandatory.

Next: correct common startup inventory and authoritative blank selection, then
release validation lane ownership and further qualification.

## Common stock/kernel startup and blank selection

Exact predecessor `3d2b86d5cd240c7878cf66c3e08c90a05969e692` ran 1,901
methods locally (zero failures/errors, eight libaio prerequisite skips; inputs
unchanged). [Hosted Verify run 47648568584](https://github.com/Julesc013/disktest/actions/runs/47648568584)
ran all 1,901 methods on each Python 3.8, 3.12 and 3.15 with zero skips/failures,
and passed all seven Linux userspaces. Post-suite qualification stopped on the
obsolete HPE test ID; the map now references the actual missing-write,
read-coverage and independent execution-hold controls (58 references, none
missing). Publication preflight passed. No final release verification claimed.

After protected logging, a human unselected interactive invocation uses shared
stock/kernel advisory inventory. The code-owned system lsblk has closed stdin,
a bounded five-second default (0.1–30 configurable), typed start/terminal and
settled-custody checks; the kernel fallback is supervised, bounded to 4,096
nodes/256 rows, and reads only metadata. None or redirected/exact unattended auto
launches no advisory actor. Cancellation, evidence failure and uncertain worker
settlement cannot become a new route. The internal selector independently uses
bounded JSON topology, a recognized reduced-column retry, or kernel-only rows with
unknown type/use; none establishes target eligibility. Refresh propagates
unresolved supervision. Interactive synthetic selection now also requires an
explicit path/row, including actual PTY journeys. Noninteractive synthetic
scenario execution remains in-memory.

The existing Adaptive LSBLK companion creates its own new-session subprocesses:
the stock same-session runner is not a qualified custody route for it. No
companion bytes changed and no arbitrary provider execution was added. The
legacy explicit optional launcher remains independent; common adaptive/custom
custody, installer opt-out/duplicate-list migration and complete startup contract
are still open (R5-015..017 partial). R5-018 has further software controls but
retains physical and full gallery gates. 250 legacy wizard/PTY/settings methods
and 34 startup/config/registry methods passed without skips; new tests include
actual controlled stock fixture execution, real deadline/settled fallback,
unknown-actor refusal, legacy columns, kernel limits, and blank selection
without discovery. [Receipt](receipts/common-startup.json).

Next: repair capture-state attribution and expand the exact validation lane
catalog; run fresh candidate-bound software validation.

## Recovery schema ownership and actual capture correction

At predecessor `2229c4deca52bd76df6cc15a91074cfa34c0848c`, the broad
1,911-method local run found nine errors in old 0.8.5 settings migration; no
assertion failures, eight missing libaio skips. Adding startup fields to the
live setting registry had accidentally changed recovery's dynamic field set.
The recoverable run-selection fields are now frozen separately by reviewed
schema/version. Inventory mode/deadline apply before recovery and are never
serialized, imported from a saved run, or changed by it. 91 focused methods and
the subsequent 64 terminal/recovery methods passed with zero skips.

The capture harness distinguishes the startup Log level decision and the
actual later display/recording editor (selected from Setting 2). The RC5
independent verifier requires both distinct prompt offsets, menu action and
nested viewport context. Updated required-HPE-write journey expects the
conservative HOLD, not the historical full-zero PASS. Actual four-journey
capture: **13 images, 45 prompts**, including inspected nested settings frame;
old capture remains unmodified until the full source-bound matrix is ready.
All 43 synthetic CLI scenarios passed with unchanged runtime and harness.
[Receipt](receipts/recovery-and-capture.json). Wider screen-register and
exact full gallery gates remain open (R5-028/043 partial).

Next: exact interpreter/Linux/preview lane policy, RC4 baseline and full
capture branch. Do not publish a candidate with missing gates.

## Exact gallery, four development formats, and reviewed qualification matrix

At `8cf47e4a26d1c6f4b16d91ccd73eaaa7d299ba32` the complete local suite
ran 1,913 methods with zero failures/errors, eight unavailable libaio skips,
and unchanged inputs. The [capture workflow](https://github.com/Julesc013/disktest/actions/runs/47650499590)
generated 75 sessions, 181 screenshots, 555 prompts at gallery-only commit
`ffc1a67b161e60cf33bcd5cbc5203a91b4dbae50`. Independently verified its exact
parent, 406 changed entries all within docs/images, current runtime/generator
binding, hashes, prompt offsets and nested/HPE controls. Fast-forwarded dev to
that commit. Source verification passed 1,294 checks without attaching a full
zero-skip suite. Built the source ZIP, pyz, wheel and sdist from the exact
gallery commit; all are development assets, not a published candidate.

The reviewed lane catalog now selects eight exact stable CPython patch releases
across 3.8–3.15, and separately attempts the pinned 3.16 alpha. CI, artifact
download, assembly and publication reference the same version-sensitive catalog;
historical three-interpreter and seven-userspace branches keep their original
sets. Required current Linux userspaces add Debian 12, Rocky 10 and official
UBI 8/9/10. SystemRescue and UBI are explicitly reduced-tool lanes if fio is
unavailable; they cannot satisfy native async or actual RHEL/boot qualification.
All other required checks remain strict. Stable/experimental evidence cannot be
mixed, and an unsuccessful preview needs explicit reviewed disposition before
publication. Whole tool input hashes include authored shell helpers.

The performance reference is now the independently read immutable RC4 48-member
runtime, commit `ab611498f3c0c3a3e660eca3ac373bc44a391170`, tree digest
`55805ae0144ba327f763780d05696f64362bd1220b104cde9d6fe73d9822b3d6`.
Assembly and publisher require this baseline for RC5; existing wall/RSS gates
remain unchanged. 83 focused tooling/qualification methods passed without skips;
workflow YAML parsed and both shell files passed syntax checks. [Receipt](receipts/validation-lanes.json).

R5-034/035/038 are implementation-partial until the expanded actual lanes and
source-bound receipts have been verified. The complete existing journey gallery
is regenerated, not the entire proposed screen-register/operation matrix.
Floor/guest/external qualifications, further operation ownership, long-run
stress, installer lifecycle and all release gates remain open.

## Actual expanded run and provisioning/receipt correction

[Verify run 47651232539](https://github.com/Julesc013/disktest/actions/runs/47651232539)
at `c5d4b67d2e958d19dc855014a517379d58f97454` instantiated the reviewed
matrix. Every provisioned stable 3.9.25 through 3.15.2 and experimental
3.16.0a2 lane completed **1,920 methods, zero failures/errors/skips** each.
Local exact runtime completed 1,920 (eight unavailable libaio skips, unchanged
inputs). Nine named Linux userspaces passed, including new Debian12 and
Rocky10. Source-only 3.8.20 was unavailable as a hosted Ubuntu24.04 binary;
UBI8/9/10 package provisioning failed specifically on absent e2fsprogs.
The post-suite reconciler refused the expanded receipts because .sh inputs were
hashed but misclassified as fixture data. Shared test receipt categorization
now matches the independent verifier exactly.

Provision 3.8.20 from its official source archive with pinned independently
reviewed SHA-256, ordinary runner-private build/install, actual version,
OpenSSL/stdlib, venv and ensurepip checks. The [official release](https://www.python.org/downloads/release/python-3820/)
was source-only; the archive SHA is also pinned in [pyenv python-build](https://github.com/pyenv/pyenv/blob/f3bd9757cb508f7635897209593e6323fc17b149/plugins/python-build/share/python-build/3.8.20).
No newer patch or global system Python substitution. Actual hosted fallback
remains to be executed.

UBI remains a required reduced userspace observation. Attempt both fio and
e2fsprogs from its actual repos. A missing ext4 route is accepted only in
declared UBI lanes as **unavailable**, with explicit actual missing executable
names corroborated by doctor and a passed real-capability/synthetic-device
planner negative control; no native ext4 credit. Still require actual zero/read
regular-file, installation, route and journal controls. The local Debian
missing-tool control performed two 32 MiB regular-file transfers, observed
both mkfs names/e2fsck absent and proved no missing-tool operations enabled;
it is not a UBI run. 41 focused receipt/qualification methods passed.

The actual paired [RC4 profile receipt](receipts/rc4-paired-performance.json)
passed all five cases at 10 repetitions (100 measured fresh processes),
wall and peak RSS gates unchanged, no hardware throughput claim.
[Provisioning and matrix receipt](receipts/expanded-matrix-provisioning.json).
R5-040 now implemented with local applied controls, retaining the exact hosted
candidate gate; R5-034/035/038 still partial until actual current receipts pass.

## Completed source-only lane, real delivery lifecycle and long-run finding

[Verify run 47652003404](https://github.com/Julesc013/disktest/actions/runs/47652003404)
at exact `495fdf40ab5a5659b9d4d684e5a123863858f4f1` successfully built and
qualified source-only CPython **3.8.20**, including 1,920 methods, zero failures,
errors and skips in 217.569 seconds. All eight stable Python lanes and the
experimental 3.16.0a2 lane completed successfully; nine named Linux userspace
lanes passed. All three UBI jobs still failed during provisioning because the
existing `coreutils-single` conflicts with the requested `coreutils` package.
Keep the existing coreutils provider rather than forcing replacement; real
mandatory file-transfer checks remain required. Aggregate evidence was skipped;
no UBI runtime or release qualification credit. [Exact job dispositions](receipts/source-build-hosted-matrix.json).

At that same source, independently built four delivery formats twice, identical
checksum files and every archive checksum verified. Extracted-source verifier:
5,143 checks passed (without release suite receipt). Actual local ordinary-account
RC4 source/RC5 source upgrade, rollback and downgrade/re-upgrade; external and
user data retained, package relocation, offline wheel lifecycle and identical
sdist-derived wheel. Eight [actual lifecycle checks](receipts/delivery-lifecycle-495fdf4.json)
passed. No system scope, legacy core opt-out or guest qualification claim.
The exact local suite completed 1,920 methods, with no failures/errors and eight
libaio prerequisite skips. Independent software reconciler mapped 190 physical
checklist items to 58 executed methods; **zero physical checks** were performed.

[Bounded long-run stress](receipts/stress-events-495fdf4.json) observed all eight
protected journal-stream cases and 1k/10k/100k synthetic observations intact.
At 100k × 256 bytes, Debug and Verbose parent RSS were 14,592 and 14,720 KiB;
all raw stream offsets, digests, closing sequence and sync were checked. The
retained observation ledger peaked at 469,100 KiB (512 MiB address-space ceiling).
Remove the retained second full report projection: a canonical record remains
owned by the runner and caller/report snapshots are detached on demand. In a
focused repeat of the 100k ledger case peak RSS fell to 277,528 KiB and wall time
from 20.304 to 16.349 seconds, with all observations retained. Linear retained
provenance is intentional; this is not a constant-memory claim. The reusable
`tools/stress_events_rc5.py` harness is bounded and operates only on temporary
regular files and synthetic observations. Fresh exact-source full stress is
still required.

Managed launcher schema 2 separates the startup advisory default from the old
explicit legacy listing, retains schema 1 reads, preserves an explicit new
opt-out on subsequent updates and provides `--inventory-mode auto` to reset.
A schema-1 false Boolean cannot distinguish the old default from an explicit
choice; core migrates to Auto unless explicitly set. Core flag > saved preference
> launcher default. A settled/resumed ordinary-account legacy listing may skip
only duplicate core Auto advisory; inherited marker is removed by the managed
launcher and is never custody, target discovery or mutation authorization.
Elevated legacy routing cannot suppress the core default just by skipping the
provider. 73 focused launcher/installer/inventory/config methods passed; 74
prior observation/event controls passed (two native prerequisite skips).
R5-029–032 and R5-039/041 remain partial, not formal release-gate closure. Shared
adaptive/custom provider custody, full ownership split, screen register and
scope/guest/operator qualification remain explicit open work.
