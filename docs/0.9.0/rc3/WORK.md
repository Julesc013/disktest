# RC3 review recovery checkpoint

**Historical record — [amendment 02](amendment-02/README.md) is active.**
The [RC 3 publication report](../RC3-PUBLICATION-VERIFICATION.md) records the released implementation and outstanding bench trials. Its [planning handoff](amendment-02/HANDOFF.md) and [work packages](amendment-02/PLAN.md) retain the original development sequence.
The current contract is default-on logging with **none, concise, normal, verbose,
debug** choices: debug in 0.9, verbose in 1.0, independent of display.
**0.9 and 1.0 are Linux-only; non-Linux work is deferred to 2.0.** Retain
**Python 3.8** unless a necessary change has a specific, justified compatibility
cost. Earlier conflicting recommendations below, including opt-in logs,
mandatory Windows work and F00/F01 entry, are historical. Source findings,
measurements and immutable identities retain their original scope.

The [first follow-up](followup/README.md) previously superseded parts of this
review. This is its predecessor's historical checkpoint, not the live recovery
entry. The follow-up's [VALIDATION.json](followup/VALIDATION.json) describes its
committed historical snapshot, not these later navigation edits.

Historical checkpoint dated 5 December 2026 (AEDT). Status then: **review, report, design, implementation
plan and independent documentation validation complete**. RC3 implementation has
not started. The runtime remains the published RC2 bytes.

The owner requested scrutiny of hardcoded facts, duplicated functions and logic,
reuse, exceptions and callbacks, compatibility, performance, complete debug
visibility, underlying architecture and test/hardening quality. The deliverable
is a comprehensive report and an actionable RC3 overhaul design and plan.

## Exact starting state

Read [README.md](README.md) for immutable baseline identities. The working dev
head was `510379f6a7bea72c06e3ef858600e8952b6e4f15`, matching the remote, with a
clean worktree. The production runtime is the verified RC2 file. The audit
does not relabel existing RC2 passes as evidence for a future RC3 implementation.

## Parallel review ownership

- Root: source inventory, independent cross-checks, consolidated findings,
  architecture decisions, migration plan, test gates, documentation integration
  and frequent durable commits on dev.
- Architecture reviewer: `audits/ARCHITECTURE-AND-DATA.md`.
- Control/debug reviewer: `audits/CONTROL-AND-DEBUG.md`.
- Performance/test reviewer: `audits/PERFORMANCE-AND-VALIDATION.md` and measured
  probe scripts/receipts under `measurements/`.

Reviewers use isolated worktrees from the audited baseline. Runtime, tests,
release tooling and existing captures are not modified by the review. Safe
synthetic or disposable-file probes may establish specific findings. Preserve
their exact commands, source hashes, interpreter/environment, outputs and limits.

## Review rules

- Examine existing registries and boundaries before proposing replacements.
- A large function, repeated literal, exception or callback is a review lead,
  not by itself proof of a bug.
- Assign each recommendation an evidence-backed priority, owner boundary,
  proposed contract and positive/negative validation conditions.
- Distinguish immutable safety constraints, supported protocol facts,
  configurable policy, user preferences and derived state.
- Preserve target identity, permissions, fresh approval, actual worker custody,
  ambiguous-mutation containment, exact coverage and honest outcomes.
- Define debug completeness through structured event coverage and bounded data,
  with explicit redaction and delivery failure, rather than unrestricted dumps.
- Keep Python 3.8 and single-file deployment decisions explicit. Remove only
  compatibility whose users, schema and migration consequences are understood.

## Completed review work

- [REPORT.md](REPORT.md), [DESIGN.md](DESIGN.md),
  [IMPLEMENTATION-PLAN.md](IMPLEMENTATION-PLAN.md) and
  [VALIDATION-MATRIX.md](VALIDATION-MATRIX.md) define the proposed overhaul.
- [FINDINGS.csv](FINDINGS.csv) contains 22 uniquely identified items: 13 P1 and
  nine P2 integration priorities, not security vulnerability ratings. Each item
  has evidence class, source, limits, owner, acceptance gates and work packages.
- Three source-backed specialist reports and four executable review probes are
  retained with nine JSON inventory/measurement receipts. All implementation
  changes described there remain proposals.
- Root independently reran the scalar/view reproduction and control/debug probe:
  the strict-parser/internal-config difference, shared nested view dictionaries,
  debug projection gaps, injected internal-fault behavior, 17/16 diagnostic
  omission and interrupted finalization were reproduced. Runtime bytes remained
  unchanged; control CLI exits were 0/0/0/3 as expected.
- The performance review retained 43 focused existing passing tests, zero
  failures/errors/skips, plus separate parser/wrapper timing and work-count
  measurements, a controlled Python-worker supervision probe and actual
  disposable builder/verifier controls. The renamed checksum fixture passed
  4,368 checks/eight synthetic CLI runs; that count is not a release receipt.
- Cross-review corrected the design's actual four output modes, UTF-8-byte
  bounds, conservative dispatch charging, immutable event payloads and
  post-completion projection failure semantics. It also corrected version-before-
  capture sequencing, authored-source provenance inventories, conditional build
  scope, worst-shape JSON allocation tests and the distinction between a doubling
  smoke check and an absolute linear-work budget.
- RSS interpretation is explicit: child peak RSS can include the lightweight
  collector's inherited pre-exec footprint; that recorded footprint is not
  subtracted. Measurements themselves were not changed.

## Integrated source and durable checkpoints

The complete report/design integration was local preparation commit
`7ddb61b7278fa59f85d194e07001b68636ae1dd6`. Its exact tree
`bce0aaa07d91dc42a5442894bb002a4d17a2f29b` was pushed as dev
`56929ca7f43b6966783a37398308e52af2ae24cc`, following five earlier durable review
commits. This final checkpoint includes two independently reviewed corrections:
the package-test source range ends at its actual line 156, and dispatch receipts
cover every failure after reservation, including failures before successful
launch. It also records the clarified pause/sink failure contracts.

Remote review sequence: `9e8778e` charter, `7e3554f` static inventory, `a8d55c3`
architecture, `858795b` control/debug, `4bdefe5` performance evidence, and `56929ca`
consolidated report/design/plan. The containing final checkpoint follows them.
Local preparation metadata may differ; inspect actual refs and compare trees
before alignment. Never reset away intervening work.

This checkpoint cannot contain its own eventual commit identity. Use containing
Git history and actual remote state to identify later report/checkpoint commits.
No runtime, installer, production tests/tools, workflow, release tag, published
asset or companion bytes were modified by the review.

## Gate state and next action

Independent final review checked 159 local path/heading references, 194 immutable
source references across 25 source files, all 22 finding IDs and gate/package
references, all nine receipt generator hashes and 151 unique bound input-file
hashes. It also checked source metrics, numerical rounding, 43 individual test
outcomes, the checksum positive control and `git diff --check`. No remaining
material inconsistency was found after the two corrections above. These are
documentation/source/evidence checks, not RC3 release qualification.

The complete software suite, real Python 3.8/3.15 matrix, native regular-file
qualification, captures and publication preflight were not rerun locally or used
as new release evidence for this documentation review. Historical RC2 evidence
remains attached to RC2. Physical/operator G5 remains unperformed; no software
review can close it. The final containing commit is synchronized and checked
against the remote tree as part of handoff; use actual refs to recover its SHA.

The current implementation entry is **amendment 02 A-WP-00/A-WP-01** in its
[active plan](amendment-02/PLAN.md). The earlier WP-01
scalar-validation, finalization and parser-scaling regressions with controls
remain part of that work, followed by the mapped correctness fixes. Do not
begin with an all-at-once module move or treat proposed performance limits as
already measured candidate guarantees. A passing documentation check does not
establish RC3 release readiness; follow the declared implementation/qualification
plan and the existing session's applicable release authorization/gates.
