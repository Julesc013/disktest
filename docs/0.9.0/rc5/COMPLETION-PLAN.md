# DiskTest RC5 and stable 0.9 — finite completion plan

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

**Current finishing checkpoint:** [7 December finishing status and exact-scoped local evidence](FINISHING-STATUS-20261207.md). This preserves the adopted milestone/gate boundaries below.

**Reviewed 7 December 2026 (AEDT).** This is the current completion direction,
superseding the intake-era next actions in the original [plan](PLAN.md).
The accepted contracts remain in [DESIGN.md](DESIGN.md), the work/FIO/fixture
registers and the original requirement traceability. This document does not
silently reduce that scope or equate an automated pass with completed design.

**Decision:** RC5 is implemented in part and has a strong measured software
baseline. It is not ready for publication. Stable 0.9 additionally requires
qualified stable recovery/package behavior, a frozen 1.0 contract, named physical
and operator evidence, and separately qualified stable bytes.

**Policy correction:** the owner already clarified HP/HPE policy on 4 December
2026: full read is the quicker default, while selected/required HDD full zero
remains permitted under the normal gates. The erroneous RC5 brand-only veto was
corrected at `d500212` with 234 focused methods and actual synthetic captures.
Full candidate and physical qualification remain separate. See the
[public evidence and correction](POLICY-RECONCILIATION.md) and the
[complete adaptive procedure decisions](ADAPTIVE-PROCEDURE-DECISIONS.md).

## Recovery priority before M1

The [7 December recovery design](RECOVERY-DESIGN-20261207.md) records the exact 55be28f hosted failures, diagnosed PTY fixture counter race, verified replacement capture branch 44178ac (not integrated), and ordered architecture/fixture acceptance. Perform those P0 fixes and source-binding review first; preserve all prior evidence and existing gate checks. The actual stable package/default/migration rehearsal at 40cd378 passed 710 ordinary-user checks; remaining system/guest/shell and distinct final-source qualification stay open.

## 1. Current source and evidence

The independent audit inspected dev `8f0cf6da9f4a52ce1d08f90a270a924baef3242e`.
Its 50 authored runtime files have SHA-256 tree
`739987880816e8fd652a59c488f542714b17f1c5710313b0a57ba95f816e8410`.
Installer status was subsequently committed at
`5bf5fdda3199b03e6c2b30906b8da6126f6810e5`; that changes installer/tests, not
the application runtime. Inspect the live dev head before continuing.

Original source-bound evidence is preserved in the
[evidence index](receipts/qualification-8f0cf6d/INDEX.json), including the full
compressed hosted validation attachment. It is not rebound to later commits.

| Observed result | What it establishes | Remaining limit |
| --- | --- | --- |
| 1,924 methods passed on each of eight stable Python series and the 3.16.0a2 preview; zero failures/errors/skips | The executed exact-source regression catalog passed | Not all accepted requirements are represented by that catalog |
| 43 actual synthetic CLI cases per interpreter | Expected process outcomes and captured output | Synthetic hardware, not physical drive qualification |
| 61 native disposable-file checks, no missing prerequisite in that lane | Real selected native tools, alignment, corruption, range and file semantics | No controller/cache/firmware, block-device or power-loss proof |
| All 12 named Linux userspace lanes passed their declared scopes | Exact source/portable/managed and available-tool controls in recorded images | Shared kernel; UBI fio/ext4 and SystemRescue fio unavailability remain explicit |
| Five cases, ten RC4-paired repetitions each, applied wall/RSS gates passed | Measured software overhead within existing budgets | Not storage throughput or a claim that RC5 is faster |
| Eleven stream/observation stress cases passed | Exact raw reconstruction and bounded measured stream/ledger behavior | Retained observation provenance grows with the number of observations |
| 75 actual gallery sessions, 181 images, 555 prompt frames | Source-bound output and capture checks for the implemented case list | Does not prove all 82 registered states or every generated setting/step |
| Forty display/log combinations plus early-error/document checks passed | Representative projection and invocation routes | Remaining event, segment, fault and registered dialogue coverage must be mapped |
| Nine actual delivery checks at `73dd147`, same runtime tree | Ordinary-user/custom/portable/wheel/sdist lifecycle | No full system/root/guest lifecycle qualification |
| Actual Python 3.8.0 and Linux AArch64 safe smoke; Darwin early refusal at `f767b8d` | Six floor cases, twelve AArch64 cases, six correct Linux-only refusals | Not a full floor/ARM storage matrix or native macOS support |
| 41 installer and six delivery methods pass after status review | Read-only status, drift/malformed/race controls and valid existing lifecycle | Final all-interpreter/platform qualification still required |

The full-suite counts are repeated executions of the same method catalog, not
17,316 different tests. CLI, native, gallery and mapping counts overlap and
must not be added into one coverage number. Local missing-libaio skips cannot
replace the hosted zero-skip required lanes.

## 2. One finite work inventory

[completion-register.csv](completion-register.csv) gives every one of the 51
RC5 work items, 24 FIO items and 11 fixture acceptance items a milestone,
release boundary, current disposition, remaining action and evidence pointer.
These 86 rows overlap; they are not 86 independent features. The original
acceptance text stays in its originating register.

Register evidence paths resolve relative to this dossier when present there,
otherwise relative to the repository root. Owner labels identify the responsible
maintenance role, not a fabricated assignment or sign-off by a named person.

Two coverage registers need explicit closure rather than a larger test count:

- [screens.csv](screens.csv): all 82 states, plus generated editable settings
  and operation-step states, must map to actual case/frame/semantic assertions.
  [SCREEN-COVERAGE-STATUS.md](SCREEN-COVERAGE-STATUS.md) now maps every state,
  all 22 registered settings and 14 operations to implementation, representative
  evidence and a finite next action; it is not executable acceptance.
- [traceability.csv](traceability.csv): all 172 inherited mappings (129 original
  requirements, 22 findings, 14 amendment decisions and seven RC4 packages)
  need current owners, actual tests, evidence and an explicit disposition.

`implemented_focused` means a demonstrated fix with scoped regressions.
`implemented_partial` means working mechanisms exist but acceptance is not
closed. `planned` means the promised change is still absent. `conditional`
means an inclusion/exclusion decision is required, not permission to claim a
feature. `external_open` needs an actual environment or human observation.
No item is promoted to final acceptance solely by updating its status text.

The [read-only audit receipt](receipts/completion-audit-20261207.json) records
the actual Config count and pure recovery-version counterexamples. Repeat
planning/link/register/retained-evidence integrity with
`python3 -B tools/check_rc5_completion.py`; its
[recorded result](receipts/completion-plan-validation-20261207.json) is a
documentation check, explicitly not a release-readiness attestation.

## 3. Ordered finishing milestones

### M0 — Recoverable evidence and enforced release decision

**Owner:** release maintainer, independently reviewed. Preserve original
receipts; correct stale present-tense docs; commit this plan, the TODO and the
coverage/testing map. Finish read-only installer status and review its limits.
Add the publication readiness guard described below. Keep RC4 immutable and
main/latest stable at 0.8.5. Preserve isolated exploratory tooling and its
original source identity; it must not acquire release permissions.

**Done when:** current documents agree on scope; every work/FIO/FIX ID is mapped
exactly once; retained evidence hashes match; open requirements prevent actual
publication even when ordinary software CI is green. M0 does not close G1–G9.

Current implementation: the plan/evidence commit is `f573349`, the installer
status commit is `5bf5fdd`, and the following publication-control increment has
85 passing focused methods with independent review of its four final corrections.
See the [guard receipt](receipts/release-readiness-20261207.json) and the actual
eventual commit's CI for their separate scopes. The release register stays open.

### M1 — Canonical selections, capabilities and reviewed migrations

**First slice implemented — DT090-013 (R5-FIO-24):** `d500212` removes the
erroneous HP/HPE zero/compare and dd execution vetoes, restores selected/required
HDD zero through ordinary independent gates and corrects acceptance expectations.
Full-read default, SSD behaviour, restrictive-policy and missing-authority
controls remain. Explicit 3PAR evidence now selects preservation treatment.
The [reconciliation](POLICY-RECONCILIATION.md) records focused evidence and its
limits. Do not restart this completed correction from historical intake text.

**Current procedure closure:** the specialist baseline/read/post cap is committed
at `c44cbe3`, truthful runner control status at `fa8f277` and native capacity
consistency at `527661d`, each with independent focused review. Narrow explicit
self-test selection provenance is corrected at `a3b40ca`; the broader canonical
origin model remains open below. Regenerate source-bound captures and qualify
the integrated source. Implement reviewed target-bound reclassification separately;
preserve the now-settled optional-final SSD discard contract: off by default,
after required samples/read/applicable cleanup and before final assessment. The
[decision](receipts/discard-order-decision-20261207.json) records why preparation
ordering was not adopted; positive physical qualification remains separate. The [adaptive decisions](ADAPTIVE-PROCEDURE-DECISIONS.md)
specify these boundaries, geometry/PI handling and the complete operator flow.

**Then:** the settings/request maintainer closes R5-010–014 and related backend
contracts. The 88-field Config at 8610a5d was narrowed to 63 explicit ProcedureContext
fields; the subsequent classification attribution adds its review and target
epoch binding. Invocation-only presentation,
inventory, destination and preference fields remain outside the operation view.
This is a real ownership reduction;
the procedure/evaluated capability/approval context still needs finer ownership
review, not another wholesale rewrite.
Define immutable selections separately from target observations, attestations,
approved plans and live resources. Keep independent safety validators and
material fingerprints. Finish one metadata owner for default, choice, unit,
validation, origin, applicability, persistence and material effect.

Target-free config show/validate expose typed metadata, units, scope, value,
origin and default strategy. Config template emits a directly validatable
portable preferences document without implicit launcher hints or version-pinned
unset logging. Preferred/strict engine selection is now implemented; strict
does not enter the alternate-engine recovery path, while preferred may use
reviewed zero-I/O fallback. Final delivery and capture evidence remains open.

**Stable mapping defect corrected:** `c8c48ea` adds literal reviewed stable 0.9
and 1.0 reader/producer pairs, preserving strict unknown/future/downgrade
rejection. Sixty-one focused methods and independent recovery/logging controls
exercise actual record production/restore under patched versions. Only selections
are adopted; authority, coverage, leases and old approvals remain fresh. Actual
stable-version package/default/migration rehearsal has now passed on isolated
actual packages derived from `40cd378`: 710 audit checks, four reproducible
formats per version, packaged producers/readers and ordinary-user lifecycle.
See the [retained rehearsal](receipts/stable-rehearsal-20261207.json). Its base
galleries predate regeneration; it does not qualify full stable source or
system installation. The earlier version-patched tests remain separately scoped.

**Done when:** CLI/preferences/editor/config/recovery roundtrips share declared
semantics; accepted old choices are preserved; changed material scope revokes
approval; unknown state stays unknown; the existing acyclic import graph stays
acyclic. No line-count target or broad rewrite substitutes for these outcomes.

### M2 — Complete common advisory inventory and target selection

**Owner:** startup/provider maintainer, independent custody review. Stock,
kernel, none, Adaptive and custom now share the common application entry.
The external-provider path uses the extracted shared pidfd/subreaper custody
implementation with bounded literal argv, closed stdin, ordinary-account
execution and one captured command terminal. S56 has the editor. Final
route-specific capture, cancellation/sink/selector and delivered-package
acceptance remain required; the separate companion bytes/config are unchanged.

The accepted default is **five seconds per route**, at most three attempts
(15 seconds route processing), plus separately bounded stop and terminal-receipt
handling per started route (the external capture helper allows four seconds for stop/receipt overhead). This is not a five-second global deadline or a
promise that stalled kernel work can be killed. An unresolved actor holds the
next route and target continuation. Preserve stdin, machine stdout, exit
status, cancellation and elevated-provider trust boundaries.

**Done when:** real safe helper processes cover success, missing/invalid
provider, new-session descendants, timeout, signals/EOF, failing journal and
unresolved custody; source/pyz/managed entries agree; no implicit installation,
network request, shell interpolation, guessed target or bypassed hard hold.
Complete selector/layout late-change coverage without rebuilding the already
working pages, filter, refresh and bound partition warning.

### M3 — Finish operation, event and evidence ownership

**Owner:** execution/evidence maintainer; separate safety reviewer. Preserve the
existing typed operations, command builders, independent completion validators,
canonical observations and immutable outcome assessment. Extract explicit
start/observe/control/settle/finalize ownership from large execution functions
in small equivalent slices. Share lifecycle meanings with simulation while
retaining its prohibition on native target I/O.

Finish the event producer/material-field inventory, typed operation/result
events, stream framing, segment/reselect/none/re-enable transitions, original
causes, independent finalizers and truthful post-close delivery. Protected
segments and incomplete-close reporting already exist; map their remaining
edges instead of writing a second journal. Complete backend capability states,
direct/alignment/range equivalence, missing-tool behavior and custody matrices.

**Done when:** every attempt has one accountable terminal outcome or explicit
unresolved hold; actual argv/bytes/causes are retained once; no copied state can
grant authority; partial or ambiguous writes are never retried automatically;
screen and complete-log material semantics agree. Preserve performance budgets
and run the bounded stress harness after ownership changes.

### M4 — Complete UI state coverage and current documentation

**Owner:** interface/documentation maintainer. Keep the existing Back/0,
default-No, pause/quit, staged review and Result/Why/Next contracts. Complete
selected/effective/default/origin/reason display and missing inventory options.
Add stable screen IDs and an executable coverage map:

`screen/setting/step ID -> actual case -> frame/decision -> semantic assertions -> receipt`.

The current `complete_matrix` capture flag means all generator cases ran; it
does not establish completeness against screens.csv. The verifier must reject
unmapped required states, wrong frames and stale source/generator identities.
Exercise narrow/plain/normal/large/resize paths where their layout or controls
differ, with real buffers and PNGs. Keep critical effects and required-evidence
warnings visible while removing repeated low-value context.

**Done when:** all required states and inherited requirements have reviewed
dispositions and current evidence; safe guide examples execute; no current
document claims an unimplemented feature or hides a limitation. The actual
unassisted operator pilot remains a separate stable gate.

### M5 — Complete delivery and environment acceptance

**Owner:** delivery/compatibility maintainer. Retain all four reproducible
formats and actual user lifecycle evidence. Finish the declared status,
interrupted recovery, update/rollback/downgrade/uninstall/conflict/preservation
matrix across supported routes, including administrator-owned system scope
in an isolated authorized guest. Retain Bash/Zsh/unmanaged hooks, literal paths,
interpreter checks, opt-out semantics and offline packaging controls.

Preserve eight stable Python series plus the recorded preview, all 12 named
userspaces and precise reduced-tool outcomes. The 3.8.0 floor and ARM safe
smokes remain scoped. Real RHEL/SELinux, booted rescue and native non-Linux
claims require their own actual environments. Provisioning can proceed in
parallel with M1–M4, without authorizing device work on the host.

**Done when:** required software routes pass their declared tests on frozen
inputs; missing tools/environments have truthful claim boundaries; no ordinary
user lifecycle is presented as root/system or booted-kernel qualification.

### M6 — Freeze and qualify RC5 once the software contracts close

**Owner:** release maintainer and independent reviewer. Finish M1–M5 before
the final expensive matrix. Run the [test plan](TEST-PLAN.md) on one clean
committed source: complete required suites, native files, CLI, lifecycle,
performance/stress, full registered gallery, documentation/traceability and
reproducible package verification. Preserve failed attempts as well as success.

Existing software budgets stay applied: paired median wall regression must
exceed both 15% and 25 ms to fail; RSS must exceed both 10% and 8 MiB to fail.
Use at least ten paired repetitions per case. The ledger stress worker has a
512 MiB address-space cap; reaching it is a finding, not a passing result.
Do not improve results by removing evidence, reducing required coverage,
loosening custody, hiding a rerun or silently raising limits.

**Done when:** R5-G1–G9 have exact reviewed closure evidence and the actual
publication input fingerprint is sealed. The preceding green 8f0cf6d run is
a baseline, not this future source's receipt. Candidate freeze includes the
version and intentional compatibility decisions, not just the runtime hash.

### M7 — Publish and independently verify the immutable RC5

Create the exact `release/disktest-0.9.0-rc.5` route only after M6. Verify the
tag, commit, tree, seven assets, `prerelease=true`, `make_latest=false`, exact
downloaded checksums, independent rebuild and safe extracted smoke. Commit
the postpublication result on dev. This closes R5-G10. Main/latest stable and
the independent companion remain on their separate routes.

### M8 — Named external acceptance, stable freeze and promotion

Follow [STABLE-ACCEPTANCE.md](../STABLE-ACCEPTANCE.md). Obtain actual authorized
bench, device, operator and company evidence for a defined support envelope;
apply the accepted workshop policy and establish actual target/effect authority
before physical mutation. Exercise distinct 0.9.0 and
1.0 dry-built migration/default/rollback behavior. Freeze the public contracts.
Material findings require another immutable candidate and affected retests.

Only then qualify the distinct stable source and merge/publish it. A 1.0 dry
build is not a 1.0 release. The stable workflow trigger was corrected and
structurally reviewed at `c8c48ea`: it watches disktest_core/version.py, retains
main-only publication and requires exact-commit validation. Its actual stable
publication path remains a later gate. Do not merge to main merely to obtain
a download.

## 4. Concrete blockers and unblocking actions

| Blocker | Who/what can resolve it | Closure and release boundary |
| --- | --- | --- |
| Missing accepted software contracts and coverage | M1–M5 implementers/reviewers | Exact tests and register-linked evidence; blocks RC5 |
| Stale completion prose / no enforced readiness | M0 maintainer | Current register and fail-closed publication guard; does not invent passes |
| Stable package/reader rehearsal incomplete | M1/M8 settings and delivery owner | Reviewed version pairs are implemented at c8c48ea; actual stable package/default/migration/lifecycle evidence remains required |
| Final integrated policy and capture qualification pending | M1/M6 planner/effect maintainer and independent reviewer | HP/HPE restored at d500212 and specialist preserved reads at c44cbe3; repeat exact-source full suite, CLI and captures while retaining ordinary authority controls |
| Real system/guest lifecycle and booted/security claims missing | Authorized isolated guest/images and delivery owner | Actual tests or explicit exclusion of the untested claim; containers are not substitute evidence |
| Local libaio/other native prerequisites unavailable | Hosted required lanes or isolated provisioned environment | Required lane really executes with zero skips; local skips stay recorded |
| Hardware/cache/controller behavior unobserved | Named bench and approved expendable media | Applicable physical template observations; blocks stable claims within that scope |
| Unassisted usability unobserved | Representative actual operators | Recorded tasks, assistance/errors/time, fixes and retests; blocks stable acceptance |
| Final immutable candidate not yet frozen | Completion of M1–M5 and exact-source M6 | New package/receipt/closure identity, then M7 |

The confirmed 4 December owner clarification and published 0.8.5 correction
settle the general HP/HPE workshop rule; the earlier unresolved-permission
classification was incorrect. [POLICY-RECONCILIATION.md](POLICY-RECONCILIATION.md)
links the public evidence. No private procedure, credential, work order or real
customer identity is published here. Actual target/effect approval and physical
compatibility remain separate requirements; their evidence is still open.

## 5. Stop expanding scope without an accepted reason

Retain current HDD read/write defaults and fio sample/comparison semantics
unless equivalent-effect and physical performance evidence justifies a change.
Fio-first HDD reads, a different zero writer, extra diagnostic programs,
native deb/rpm/repository/PyPI delivery, new destructive effects, remote fencing,
global HBA scheduling and full non-Linux ports are conditional/deferred
projects. Record an explicit rationale and next qualifying evidence; do not
add them simply to turn a row green.

Unqualified physical classes may be excluded from the declared support
envelope with a reviewed reason. A required intended-workshop class cannot be
silently excluded to obtain a stable label. Preserve safe diagnostic/transfer
routes and clear missing obligations.

## 6. Publication readiness is distinct from software CI

The machine register [RELEASE-READINESS.json](RELEASE-READINESS.json) starts
open. Actual publication must check exact version, a fingerprint of tracked
paths/modes/bytes (excluding only that register to avoid self-reference), and
reviewed gate-specific evidence. RC5 needs G1–G9. Stable also needs G11's
physical, operator, company, design and 1.0-readiness components. G10 describes
verification after publication and cannot be a prerequisite for publication.

Ordinary software assembly/dry-run remains useful while requirements are open.
The guard verifies recorded decisions and bindings, not the truth of a
physical measurement. Public gate summaries may refer to retained private
evidence by redacted reference and digest; they must not disclose private raw
records or manufacture sign-off. There is no force/waiver route for an open gate.

To avoid a receipt/commit cycle, first commit finalized inputs and real reviewed
gate summaries with the register still open. Run
`python3 -B tools/release_readiness.py --fingerprint`, enter that identity and
the accepted gate evidence, and commit only the excluded register. Then run
final exact-commit CI/build/assembly. The final hosted/publication attachments
need not be committed into their own source snapshot. Any other tracked edit
invalidates the sealed review; the publisher independently verifies the final
software/package receipts as well.

The current preview actually passed. Although older design prose contemplated
an upstream-alpha exception, the executable publisher requires a passing
preview. Any future exception needs a reviewed policy/schema/code change and
tests; prose alone does not override that gate.

## 7. Evidence reuse and disciplined stopping

Use focused tests after each coherent slice; update the recovery checkpoint
and commit frequently. Run the complete expensive matrix at a candidate
freeze, and repeat only what a concrete change invalidates. Runtime/capture
changes require new matching gallery evidence; installer/tools/tests/fixture
or physical-template changes invalidate hashed suite inputs. Any changed
source commit requires new package and publication binding. Host/controller
changes require affected environment/physical qualification.

There is no justified completion percentage or calendar promise from the
current counts. Finish when these accepted contracts and the named support
envelope have evidence. Absolute perfection, every future drive and zero
possible defects are not verifiable release criteria.
