# RC3 review recovery checkpoint

Updated 5 December 2026 (AEDT). Status: source review, report and design written;
final documentation integration checks in progress. RC3 implementation has not
started. The runtime remains the published RC2 bytes.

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

Before this report/design integration, local preparation HEAD was
`aab349db0e3d67d434351317ebaca8be17d5c04d`. The exact same tree
`44bbfc753192fbd5885379e7f4f76a2780f84172` was pushed as dev
`4bdefe560a813686ece7ef729fc3d7305073c654`, following four earlier durable review
commits. The Git-data transport preserves exact tree content while commit metadata
can differ from local preparation; inspect actual refs and compare trees before
alignment. Never reset away intervening work.

This checkpoint cannot contain its own eventual commit identity. Use containing
Git history and actual remote state to identify later report/checkpoint commits.
No runtime, installer, production tests/tools, workflow, release tag, published
asset or companion bytes were modified by the review.

## Gate state and next action

The source review and its bounded probes are complete. Final package link/hash/
cross-reference checks and dev synchronization are being closed. The complete
software suite, real Python 3.8/3.15 matrix, native regular-file qualification,
captures and publication preflight were not rerun for this documentation-only
change. Historical RC2 evidence remains attached to RC2. Physical/operator G5
remains unperformed; no software review can close it.

Before declaring this documentation handoff complete, finish the independent
package review, fix concrete reference/claim issues, commit and verify the exact
remote tree, and update this checkpoint. Thereafter the next implementation
action is **RC3-WP-01**: focused scalar-validation, finalization and parser-scaling
regressions with valid controls, followed by bounded WP-02/03/04 fixes. Do not
begin with an all-at-once module move or treat proposed performance limits as
already measured candidate guarantees. A passing documentation check does not
establish RC3 release readiness; follow the declared implementation/qualification
plan and the existing session's applicable release authorization/gates.
