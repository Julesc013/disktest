# RC3 review recovery checkpoint

Updated 5 December 2026 (AEDT). Status: code review and design in progress.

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

Next: complete source inventory and focused probes, integrate the three
specialist findings, cross-check each proposed defect, then publish the complete
report/design/work packages with reproducible evidence and a recovery-ready
implementation sequence.
