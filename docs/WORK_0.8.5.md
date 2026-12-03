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
| Explicit `limited` action | Keep the original permitted scope, then obtain its ordinary Start approval; no exception is granted. |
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

## Additional operator requirements before publication

The operator extended the pending patch before any 0.8.5 merge, tag or release.
The earlier source and capture checkpoints remain development history; the
following interaction contract supersedes the immediate-exit behavior described
above and requires fresh final evidence:

- Ctrl+C opens or retains safe interruption controls throughout the interactive
  workflow. Repeated Ctrl+C must not unexpectedly terminate the run.
- Declining continuation opens a separate **Quit this run?** confirmation with
  default **No**. Declining that returns to the original decision. Repeated Enter
  neither approves an exception nor exits the session.
- Completed-stage pauses remain optional and off by default. When enabled,
  Enter continues the already approved plan after current safety checks.
- Program-composed normal output is capped at 100 columns, designed for 60–100
  columns and adaptable to narrower terminals. Default diagnostic output should
  remain bounded while complete enabled logs retain the evidence.
- Conclusions must identify the result, its concrete cause and the next action;
  vague HOLD/TRANSFER terminology alone is insufficient. Internal classification
  and exit-code meanings remain stable.
- Interrupted-session discovery must use a bounded structured record tied to the
  exact drive and geometry, display its age and last known stage, and require
  fresh checks and approval. A filename, serial match or timestamp is not proof
  of completed effects, unchanged disk contents or qualification.

Recovery must not evaluate log text as commands, inherit prior execution
authority, count an interrupted mutation as complete or retry an ambiguous
partial write without a newly reviewed procedure. Final implementation details
and verification are recorded in subsequent checkpoints before publication.

## Wrapped native diagnostic reasons

A fresh-discovery reproduction found that a native SMART diagnostic containing
a line break or tab could reach the eligible continuation proposal, then fail
the printable-text check on the automatically recorded reason. This was a false
refusal caused by record presentation, not by a newly unsafe observation.

Checkpoint `ec9503b27212eea3a3df297ded6d4409b9c2ef87` uses the existing
`safe_text()` escaping for that bounded reason. The complete original message
and health observations remain in the bound diagnostic evidence. A regression
covers both line-break and tab forms through fresh discovery, proposal, explicit
Yes adoption and execution: the permitted host workload completes while missing
health remains **HOLD INCOMPLETE**. Final suite and terminal evidence were then
regenerated for the corrected runtime.

## Recorded local checks for the frozen runtime

The local receipts and final capture manifest identify runtime SHA-256
`73ba06063527c4155109eeab4eb674a78940257415a08470cd4396e62948337d`.

| Check | Recorded result |
| --- | --- |
| Full local suite | 1,441 methods run; zero failure/error entries; two native-fio dependency skips. |
| Synthetic CLI scenarios | 40 of 40 passed. |
| Software qualification mapping | 190 checklist items across 19 cases mapped to 54 executed supporting test methods. |
| Physical checks | Zero executed; physical qualification remains pending. |
| Actual terminal evidence | 49 sessions, 98 PNGs and 278 prompt interactions, including the identified historical 0.8.1 comparison. |

The two skipped local methods require the native Flexible I/O Tester with
status-interval support, unavailable in this local environment. They are
`test_native_fio_read_pause_resume_exact_coverage` and
`test_native_fio_stream_live_progress_and_bounded_final_document` in
`test_runner_07.InterruptPTYTests`. The source/test/tool inputs remained unchanged
during the recorded suite run. These are local results. Release CI records its separate
interpreter matrix with native dependencies and requires complete passing
receipts without skips before publication.
