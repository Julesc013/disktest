# DiskTest 0.8.5: concise continuation and consistent prompts

Work started 3 December 2026 (Australia/Melbourne) from the published 0.8.4
source, merge commit `693357bde402229230faa062b8c1bb0fce2f23f9`. This patch changes
the interactive workflow after operator clarification. It does not replace the
0.8.4 tag/assets or reinterpret its historical evidence.

## Problem and intended behavior

The 0.8.4 scoped-exception path required a numeric offer, exception selection,
risk acknowledgement, authority reference, reason, typed target/reference and
later Start. The operator wanted a concise explanation at the stopping point
and one deliberate decision, with Enter declining approval. Optional pauses
between steps were meant to wait for Enter, not repeat authorization.

The revised contract is:

| Interaction | Behavior |
| --- | --- |
| Physical target check | Compare the observed drive with the physical label; Yes/No, default No. |
| Work-order check | Confirm the order, part, system and required coverage once before continuation; unresolved means No. |
| Eligible scoped continuation | Explain the condition, changed operations and consequences; Yes approves and starts the displayed scope. |
| No or Enter at continuation | Stop without starting the proposed work. It is not an implicit choice of a different procedure. |
| Ordinary Start | Yes/No with default No; normal review actions remain available. |
| Completed-stage pause | Enter resumes the already approved plan after execution revalidation; stop ends progression. |
| Material plan or evidence change | Invalidate affected approval and review the new scope. |

Binary decisions share one presentation and accept `y` / `n` aliases. Settings
with genuinely different alternatives retain focused menus. Color reinforces
labels and consequences without becoming the sole carrier of meaning.

## Approval records and preserved execution gates

Interactive continuation records an explicit Yes/No confirmation method,
verified target and scope. It must not fill a fictitious typed confirmation or
claim a work-order reference that the operator never supplied. Structured
argument-mode exceptions retain their existing explicit input contract.

Both interactive and argument-mode records use the same eligibility, target,
plan and evidence bindings. A displayed proposal cannot become execution
authority through Enter, a navigation command, saved preferences or a generic
`--yes`. Once approved, only its exact selected effects can run.

The diagnostic record retains the original per-query health observations from
0.8.4. Counter growth, reset or loss from an alternative query remains relevant;
fresh investigation cannot silently substitute a worse baseline. Missing health
remains a qualification gap after any permitted host workload. The original
[0.8.4 field findings](WORK_0.8.4.md) remain the evidence for those restrictions.

No new generic override is added for active use, target/geometry conflicts,
required security or activity uncertainty, actual media/path faults,
contradictory evidence, protected encrypted layouts, OEM restrictions or
unsupported payload backends. Native 520/528 payload qualification remains
outside the implemented backend.

## Verification method

Focused regressions exercise the real interactive entry path, including Yes,
`y`, No, `n`, Enter, interruption, a changed plan and a non-eligible target. They
check that one accepted continuation reaches the selected host workload without
another approval and that declining never starts it. The existing diagnostic
continuity and operation-boundary regressions retain their authority.

Completed-stage tests distinguish a pause from a new approval: Enter resumes
only after the stage has finished, current execution requirements are checked
again, and stopping preserves truthful incomplete coverage. Shared prompt tests
cover narrow/no-color output, safe defaults, invalid answers and aliases.

The actual PTY capture harness supplies the terminal transcripts/screenshots.
Its manifest binds the runtime, capture generator, terminal sizes and retained
artifacts. The complete release suite and package checks execute on the final
committed revision. The published `VALIDATION.json` is the authoritative record
of method counts, outcomes, skipped checks, versions and file hashes; this work
record does not promote earlier test totals into new results.

No physical drive is tested by this patch's software, simulator or disposable
regular-file checks. A workshop run must establish current state, completion and
physical qualification for its actual target and host path.
