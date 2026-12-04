# RC3 implementation, qualification and maintenance plan

Status: **planned, not implemented**, 5 December 2026 AEDT. The audited source
is the published RC2 identified in [README.md](README.md). Work-package IDs here
start with `RC3-WP-`; the older `R3-*` IDs in the 0.9 master specification refer
to specification revision 3, not this release candidate.

The [report](REPORT.md) explains priorities, [design](DESIGN.md) defines intended
contracts, [findings register](FINDINGS.csv) maps the evidence, and
[validation matrix](VALIDATION-MATRIX.md) specifies acceptance. This plan does
not replace the existing 0.9 requirement register or downgrade an existing gate.

## 1. Delivery strategy

Use three implementation tranches: bounded correctness/performance repairs;
explicit state and diagnostic contracts; then decomposition and exact-source
qualification. These are review/integration boundaries within one RC3 programme,
not permission to describe an unfinished tranche as the complete overhaul.
The default candidate scope includes all mandatory contract work below. A partial
candidate or ADR-02 deferral requires an explicit recorded scope disposition
before publication, with remaining work named; it cannot claim the completed
overhaul or mark an unperformed modular-build gate as passed.

Preserve the RC2 reference and compare behavior at every changed boundary.
Characterize an existing defect before changing it, specify the desired behavior
separately, and retain a valid positive control. An audit witness records current
behavior; it is not automatically the regression test that should pass after a
fix. Convert its assertions deliberately rather than freezing the defect.

Keep policy changes separate from mechanical extraction and performance changes.
Do not begin by relocating the entire runtime or changing every constructor in
one commit. Shared interfaces are agreed first, then one consumer group migrates,
then the old path is removed. A temporarily duplicated path has a named consumer
inventory and deletion gate; it must not become permanent compatibility by default.

### Ordered work and ownership

| Work package | Boundary owner | Depends on | Exit evidence |
| --- | --- | --- | --- |
| RC3-WP-00 | Review/integration | This audit | Reviewed scope, classified findings, explicit source and recovery checkpoint |
| RC3-WP-01 | Regression harness | WP-00 | Reproduced defect witnesses and corrected-behavior assertions with positive controls |
| RC3-WP-02 | Configuration/policy/package correctness | Relevant WP-01 cases | Scalar parity, isolated effective settings, truthful HPE wording, exact nested checksum coverage |
| RC3-WP-03 | Failure/finalization | WP-01 and typed failure contract | Internal defects distinguished; independent finalization exercised under injected errors |
| RC3-WP-04 | Parsing/rendering/performance | WP-01 performance corpus | Bounded linear processing, response measurements and enforced report semantics |
| RC3-WP-05 | Settings/session ownership | WP-02; WP-03 failure handling | Classified immutable settings, explicit authority/state, no hidden Config mutation |
| RC3-WP-06 | Diagnostic events/projections | WP-03; frozen event contract | Full debug without logging; independent modes; visible bounded omissions and sink failures |
| RC3-WP-07 | Operation/backend/observation contracts | WP-05; producer contracts from WP-06 | Complete catalog, typed causes, preview/execute equivalence and canonical findings |
| RC3-WP-08 | Dispatch/control/recovery | WP-03, WP-05, WP-06; relevant WP-07 interfaces | Owned dispatch receipts, exact budgets, explicit control lifecycle and native custody gates |
| RC3-WP-09 | Compatibility and test support | WP-05 through WP-08 consumer migrations | Closed migration table, deliberate retained support, removed dead adapters and explicit fixtures |
| RC3-WP-10 | Modular authoring/build | Stable extracted contracts; WP-09 | Proven deterministic one-file generation and module/artifact equivalence |
| RC3-WP-11 | Documentation, operator UX and captures | Behavioral changes frozen | Current real outputs, tutorials, every supported verbosity, source-bound capture manifest |
| RC3-WP-12 | Candidate qualification/publication | WP-02 through WP-11 complete in the declared scope; any scope change recorded explicitly | Exact committed RC3 software gates, immutable candidate release and public-download verification |
| RC3-WP-13 | Maintenance and distinct stable promotion | WP-12; separate physical/operator evidence | Remaining G5 evidence, verified stable source and maintained ownership/compatibility registers |

“Depends on” allows independent characterization and isolated low-risk repairs
to run in parallel. It does not authorize simultaneous edits to Runner or shared
state definitions from several branches. Assign one integration owner per shared
boundary; use isolated worktrees and explicitly integrate reviewed commits.

## 2. Tranche A: fix demonstrated weaknesses

### RC3-WP-00 — Bind scope and recovery state

Adopt the immutable RC2 source, retained probes, classifications and proposed
ADRs. Record which findings are defects, internal-boundary mismatches, requested
contract expansions, architectural risks or measured opportunities. Keep physical
qualification separate. Record actual branch/ref/head before every resumed
session; preserve intervening work rather than resetting to a recorded SHA.

**Done when:** all planned changes map to a finding or explicit maintenance
decision; no unpublished code is being represented as tested RC3.

### RC3-WP-01 — Establish focused red/green contracts

Add focused regressions for invalid internal settings, shallow operation views,
HPE route output, nested checksum names, internal exception cause preservation,
independent finalizers, debug/no-log transition coverage, diagnostic eviction,
fragmented JSON and long-token wrapping. Use the audit probes as recipes, not
blindly as test assertions. Retain the malformed/valid and exceptional/ordinary
controls identified in the specialist reports.

Add targeted RC2 characterization for command argv/effects, plan material,
coverage/closure, recovery accounting, pause/quit and saved settings. Normalize
only actual nondeterminism such as timestamps/temporary roots; never normalize
away changed failure codes, ranges, missing events, target identity or budgets.

**Commits:** one regression family per concrete boundary; a deliberately red
checkpoint names its failing methods and is explicitly unreleasable. Integrate
its fix promptly rather than leaving dev ambiguously red.

### RC3-WP-02 — Repair configuration, catalog and package mismatches

Implement shared scalar canonical validation using the existing setting and
parameter machinery. First fix the actual invalid-color/self-test discrepancy;
then centralize duplicated limits and prove input/internal parity. Make effective
operation settings deeply isolated, with the same no-override/override contract.
Avoid deep-copying live authority/handles as a shortcut to immutability.

Correct obsolete HPE payload-prohibition text against the existing evaluated
policy; retain its required/full-read and optional-write semantics. Exclude only
the archive-root `SHA256SUMS` from manifest self-coverage; ordinary nested files
must remain included and verified. Preserve the independent verifier and exact
committed source bytes.

**Commits:** scalar validation; immutable effective settings; HPE text/output;
checksum exact-path repair. These are independent coherent changes. Do not mix a
policy-default change into this package.

### RC3-WP-03 — Preserve internal faults and complete eligible finalization

Introduce explicit internal-error information and distinguish it from expected
parse/native/domain errors. Preserve bounded type/cause/stack context. Stop new
optional device investigation after an unclassified programming defect; still
perform required containment and finalization. Keep classified recoverable
operational failures as the positive control.

Add `FinalizationReport` and resource ownership states. After established worker
settlement, attempt independent eligible finalizers despite a prior error, retain
the original/secondary failures and exact omission counts, and protect against
numeric-FD reuse after ambiguous close. Required unresolved custody must still
block release or subsequent effects. A failed optional diagnostic serialization
after completed ledger validation must not rewrite canonical evidence/assessment.

**Commits:** failure record/boundaries; internal-fault routing; resource finalizers;
secondary-output-failure integration. Exercise failures before launch, after
launch, after terminal accounting and during final rendering independently.

### RC3-WP-04 — Remove measured superlinear work and qualify performance

Implement incremental UTF-8-byte-bounded JSON framing and strict whole-frame
validation once per complete document. Preserve parser size/depth/numeric and
completion rules. Convert wrapping to a single scan with preserved Unicode cell
semantics and exact-command handling. Retain deterministic work counters alongside
unprofiled timings so instrumentation is not confused with elapsed performance.

Change profiling to compare with RC2 as the immediate product baseline, retaining
0.8.5 for historical context where useful. Record whether each budget is applied,
passed, failed or unavailable. A timing report alone must not be presented as a
performance pass. Calibrate the proposed timing targets in the validation matrix
on named reference workers before enforcing them; deterministic scaling limits
do not depend on shared-runner noise.

Evaluate a bounded batch Git reader for package creation after the checksum
correctness fix. Test malformed/truncated replies and interrupted archive writing
as well as byte-identical success. Preserve atomic final artifact publication and
do not overwrite a valid artifact with a partial one.

**Commits:** framing; wrapping; measured comparison/gate schema; optional batch
builder. Reconsider startup lazy-loading only if its measured cost justifies the
import-order and packaging complexity. No blanket caching of safety checks.

## 3. Tranche B: establish explicit ownership

### RC3-WP-05 — Separate settings, snapshots, authority and resources

Classify all existing Config fields before splitting the type. Implement the
records and projection rules in DESIGN, then migrate input/configuration,
planning, operation and persistence consumers in that order. Bind approval to
immutable reviewed values and current target/session. Material edits invalidate
the appropriate attestation; display-only edits follow their documented behavior.

Remove undeclared session attributes and cross-owner mutable dictionaries in the
migrated scope. Typed dependencies replace optional-global and partial-object
fallbacks only after their fixtures and consumers are identified. Keep a strict
temporary adapter with a finite consumer list, then delete it.

**Done when:** no migrated component obtains live authority by deserializing
settings; effective operation views cannot mutate parent state; field ownership
and materiality completeness are automatically checked.

### RC3-WP-06 — Make full debug a tested projection contract

Introduce a small immutable/detached event envelope and adapters for existing
retained provenance, recovery, observation and finding transitions. Migrate one
producer family at a time. Keep ledger facts and dispatch ownership where they
are; event consumers cannot execute, authorize, close findings or credit ranges.

Cover the four actual terminal modes (`readable`, `normal`, `native`, `debug`),
independent selected-log levels, logging off and optional export. Required
warnings/decisions appear at every level; full debug includes reason, source,
budget and control identity even with logging off. Native bodies appear once.
Selected-log/terminal failure and optional-export delivery failure retain their
different policies.

Add bounded ring retention, visible eviction/coalescing counts, first/last
sequence and sink retirement. Test backpressure, serialization failure, broken
terminal, failed selected log and full export destinations without recursive
failure storms or worker release. Preserve canonical assessment after a purely
post-completion projection failure.

**Commits:** envelope/sink contracts; provenance/finding producers; recovery and
control producers; mode projections/omission accounting; failure integration.

### RC3-WP-07 — Complete operation/backend and typed-observation contracts

Extend the current operation registry instead of installing a second dispatcher.
Declare virtual preview stages separately. Connect backend choice metadata,
tool/capability requirements, parameter contracts, command templates and evidence
requirements. Reject incomplete entries and dependency cycles. Keep exact bound
command/effect validation independently adversarially tested.

Migrate typed admission/stop/finding causes at producers, then their consumers.
Keep original source evidence and target epochs. Unknown and mixed causes remain
restrictive; changed user wording cannot change permission or recovery. Move
protocol decoding into coherent adapters without merging ATA/SCSI/NVMe semantics.

**Commits:** backend pair ownership; catalog completeness; immutable evaluated
plans; one operation/backend migration at a time; typed producer/consumer groups.
After each migration remove its obsolete branch/list, prove required evidence
still exists for deselected/unavailable steps and compare preview/execution values.

### RC3-WP-08 — Own dispatch receipts and control lifecycle explicitly

Replace history-length inference and dynamic recovery-result attributes with
owned reservation/dispatch receipts. Specify the charged boundary before changing
code. Preserve conservative charging for entered dispatch/failed spawn; refund
only proven pre-dispatch refusal. Reject cross-invocation route/result injection.
History formatting or retention must no longer change recovery accounting.

Introduce session-owned control requests and narrow observer/interaction ports.
Preserve stop precedence, fresh input/target/approval generations, late-request
handoff and actual pause attainment. Keep native subprocess, local-I/O worker,
firmware and launcher custody distinct. Extract only after the signal/PTY/native
failure tests for that boundary pass.

**Commits:** receipts/accounting; typed stop reasons; mailbox/lifecycle; explicit
ports; reducer/OS-adapter extraction where beneficial. Do not rewrite process
launching, evidence ownership and UI behavior in one commit.

### RC3-WP-09 — Retire accidental compatibility and strengthen test support

Create the compatibility inventory and closed saved-settings migration table.
Explicitly support or reject each known RC2/RC1/0.8.5 settings shape and semantics;
reject unknown future inputs. Preserve no-restored-authority/coverage guarantees.
Keep cooperative lock namespaces, supported native fallbacks and the documented
Python minimum unless a deliberate support change says otherwise.

Move shared synthetic constructors/runners/fixtures from old test modules into
an explicit `tests/support` boundary. Keep independent expected values and
negative validators independent of runtime builders. Update capture generation
to inject its dependencies instead of rebinding another module's globals.
Delete old test-only adapters after consumer searches and contract tests confirm
they are unused in production. Do not delete a test because a refactor makes its
fixture inconvenient.

**Done when:** each retained compatibility path has an owner/reason/test; deleted
paths have no production consumers; fixture reuse no longer relies on importing
an unrelated test case; screenshots still run the actual generated runtime.

## 4. Tranche C: decomposition and qualification

### RC3-WP-10 — Prove modular authoring and deterministic deployment

Write the small bundling ADR/proof first. Its accepted input syntax, import rules,
symbol collision handling, source map and artifact receipt must be explicit.
Use normal development modules and a closed build manifest; reject unsupported
forms rather than inventing a general dynamic loader. Keep source and artifact
interfaces contract-equivalent, including import-time default/decorator behavior.

Extract low-coupling pure definitions/decoders first, then planning/evidence,
then already-separated stateful boundaries, and the composition root last.
Run the relevant tests against both authoring modules and the generated file.
Rebuild in independent directories; require identical bytes and a clean generated
diff. Execute the extracted artifact under actual supported interpreters without
the source tree. Update development instructions to identify the authoritative
authoring files and prohibit hand-editing generated output.

Update the suite recorder, release assembler, publisher and package allowlist to
cover every authored module, manifest, source map and generator. Current consumers
do not automatically inventory a new `src/` tree or root build manifest. Require
changed/missing authored inputs to invalidate build and release evidence. State
which source inputs ship in the complete source ZIP and verify that inventory;
the supported standalone runtime must still execute without those files.

**Fallback:** if bundling proof fails, retain coherent components in the current
single file and record ADR-02 as deferred. This is incomplete decomposition,
not a reason to discard already validated correctness improvements. No release
may falsely claim the modular-authoring gate passed.

### RC3-WP-11 — Rebuild documentation and actual operator evidence

After behavioral interfaces stabilize, establish the distinct `0.9.0-rc.3`
version and final migration semantics, then rerun affected settings/version
regressions before generating final captures. Update architecture, CLI/settings help,
recovery/schema documentation, debug-event reference, support policy, tutorials
and troubleshooting. Explain the changed internal-error/cleanup behavior and
what full debug retains or bounds. Update samples from actual simulator/PTY runs.

Regenerate affected images and the complete required gallery using the existing
source-bound capture process. Include each verbosity, log-level independence,
success/fault/refusal/recovery, narrow/plain/Unicode modes, pauses, declined quit,
missing requirements and final delivery errors. Preserve the short prompt plus
complete preceding options. Human inspection checks ordering/readability;
automated buffer/image/manifest verification checks identities and omissions.
Do not draw illustrative screenshots and describe them as program output.

### RC3-WP-12 — Qualify and publish a new immutable candidate

Freeze the already versioned RC3 source and update release notes. Inspect the
current release workflow before creating the candidate branch. Validate the exact
committed candidate through the full software suite, CLI matrix, actual supported
interpreter matrix, applicable disposable-file native checks, measured performance
budgets, capture verifier and independently rebuilt extracted package.

Bind all receipts to final source/test/tool/fixture/artifact hashes; changed or
skipped required inputs/gates block publication. Re-run only the invalidated
gates during development, then run the full declared release gate on the frozen
candidate. Historical RC2 passes do not validate changed RC3 source.
Any late version, runtime or capture-generator edit invalidates the affected
migration, capture and package evidence and requires those gates to run again.

Use a new `release/disktest-0.9.0-rc.3` branch and `v0.9.0-rc.3` tag only if the
current publisher confirms that route. Publish as a prerelease without changing
latest stable. Do not rewrite RC2 or companion assets. Download the public result,
verify source/tag/assets, rebuild the archive independently and repeat extracted
package verification. Record exact results and remaining physical/operator scope.

### RC3-WP-13 — Maintain the result and close the stable boundary

Keep architectural ownership, compatibility dispositions, event schema and
budget definitions in the maintained project docs. New settings/operations must
pass completeness gates; new compatibility needs a bounded reason and deletion
condition. Performance updates include a same-host baseline and explicit gate
status. Failed/unknown evidence remains visible.

Physical-device/controller and unassisted-operator G5 remain a distinct programme
on explicitly authorized expendable media. Use the existing qualification guide;
record native tool/device/firmware/controller identities and actual outcomes.
Synthetic or regular-file evidence cannot close those gates. Stable 0.9.0 is a
separate final-source merge/publication decision after the remaining requirements
are met; candidate publication alone does not establish stable readiness.

## 5. Commit, recovery and review discipline

Each coherent commit describes the concrete problem, resulting behavior,
preserved invariant, exact focused validation and unrun/failed/skipped gates.
Use separate commits for characterization, behavior repair, mechanical extraction,
documentation and final qualification where that separation helps review. Do not
chase an arbitrary commit count or split a change into unreviewable fragments.

At every integration checkpoint record actual local/remote source identities,
work-package status, source hashes, test receipt paths and the next command/task.
Keep independent working branches until integrated and verified. Avoid a checkpoint
claiming its own eventual commit SHA; bind it through Git history or an external
receipt. Persist red gates plainly so a recovered chat cannot mistake an unfinished
candidate for a releasable build.

Reviews ask whether authority/state ownership is clearer, the old duplicate path
is removed, the independent oracle survives, and failure/positive controls prove
the intended boundary. Added classes, fewer lines or a faster single run do not
answer those questions by themselves.

## 6. Scope, effort and stop conditions

This is a substantial multi-boundary programme, not a small RC2 prompt patch.
The ordering is actionable; a calendar or person-hour estimate is **not yet
established**. Estimate after WP-01 reveals the migration surface and WP-05/WP-08
interfaces have a representative completed slice. Do not assign a release date
from line count or the prior test count.

Stop or split an increment if it changes an unplanned policy/default, loses
identity/custody or approval material, removes required evidence, makes diagnostic
delivery an execution authority, needs unapproved physical media, or cannot
distinguish test-double behavior from the real artifact. A measured improvement
in one subsystem does not compensate for a failed correctness gate elsewhere.

The immediate implementation action after this review is **RC3-WP-01**: land the
small scalar-validation, finalization and parser-scaling regressions with their
positive controls, then implement their bounded fixes in WP-02/03/04. Decomposition
follows those contracts; it does not precede understanding them.
