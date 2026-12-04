# DiskTest 0.8.5: continuation, interruption and run recovery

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
| No or Enter at continuation | Grant nothing and open the quit question. It is not an implicit choice of a different procedure. |
| Quit this run? | Yes ends the run safely; No or Enter returns to the pending decision without approving or resuming work. |
| Explicit `limited` action | Keep the original permitted scope, then obtain its ordinary Start approval; no exception is granted. |
| Ordinary Start | Yes/No with default No; normal review actions remain available. |
| Completed-stage pause | Off by default; when enabled, Enter resumes the already approved plan after execution revalidation, while q or Ctrl+C opens quit controls. |
| Interrupted live operation | Show truthful worker/boundary/firmware state; Resume defaults to No, and repeated Ctrl+C retains the controls. |
| Saved-run recovery | Offer matching validated settings for a fresh procedure; import no prior coverage or authority. |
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
The earlier source and capture checkpoints remain development history. The
following implemented interaction contract supersedes their immediate-exit
behavior and requires fresh final evidence:

- Ctrl+C opens or retains safe interruption controls throughout the interactive
  workflow. Repeated Ctrl+C must not unexpectedly terminate the run.
- Declining continuation opens a separate **Quit this run?** confirmation with
  default **No**. Declining that returns to the original decision. Repeated Enter
  neither approves an exception nor exits the session.
- Completed-stage pauses remain optional and off by default. When enabled,
  Enter continues the already approved plan after current safety checks.
- Program-composed output is capped at 100 columns, designed for 60–100 columns
  and adaptable to narrower terminals. Normal diagnostic output uses bounded
  excerpts and states omissions; independently selected logs retain their
  configured detail.
- Final conclusion cards use Result / Why / Next after the detailed evidence:
  the outcome, concrete cause and relevant next action remain visible. Internal
  classification and exit-code meanings remain stable.
- Interrupted-session discovery uses a bounded structured record tied to the
  observed stable identity, geometry, protection/security state and loaded
  policy. It displays age and recorded stage before offering settings for a
  fresh run. A filename, serial match or timestamp is not proof of completed
  effects, unchanged contents or qualification.

Recovery does not evaluate log text as commands, inherit prior execution
authority, count an interrupted mutation as complete or retry an ambiguous
partial write without a newly reviewed procedure. Same-process pause/resume is
the supported continuation of an owned operation. Recovery after process exit
starts the selected procedure again from its first stage.

## Durable recovery progress checkpoint

`RecoveryJournal` writes a private structured sidecar beside an enabled log.
Snapshots are saved at run start, before each stage, after synchronized stage
evidence and at finalization. They contain a bounded settings allowlist and
historical context; they do not contain executable command text or reusable
approval. Atomic publication uses the held checked off-target parent directory
and supervised filesystem I/O, preserving the original text log. No-log runs
create no sidecar and explicitly report that saved recovery is off.

The discovery helper scans only the selected directory with bounded entries,
candidate count and file size. It rejects duplicate/unknown JSON keys,
malformed or future timestamps, mismatching observed identity, changed files,
symlinks, hardlinks and unsafe ownership/permissions. The checksum detects
corruption, not authenticated authority. Automatic suggestions select recent
matching unfinished records within 24 hours; explicit interactive
`--recover PATH` can review an older valid matching record.

Restoration is transactional and uses the ordinary configuration/step
validators. The current independently loaded policy digest must match, and
current full-write/full-read/full-compare requirements are retained. Prior
plan approval, work-order checks, exceptions, destructive and removal permission,
backend/tool observations and completion evidence are not restored. Main may
retain only a physical-label attestation freshly completed against the target
in the current invocation. The next execution creates an empty ledger and
fresh procedure, including the full write when selected and applicable.

An expected auxiliary journal failure disables recovery and reports its cause
without turning that filesystem problem into a failed-drive verdict. Existing
primary-log, output or command-supervision failures still propagate. A previous
complete snapshot remains available if a later atomic update fails; its stage
context cannot supply missing completion evidence.

The following local checks were executed for this helper checkpoint. They are
not a claim that the expanded patch's final full suite or captures have passed:

| Scope | Checkpoint result |
| --- | --- |
| New recovery helpers, `tests/test_recovery_085.py` | 17 methods passed, no skips. |
| Existing logging regressions, `tests/test_logging_07.py` | 15 methods passed, no skips. |
| Existing settings regressions, `tests/test_settings_083.py` | 21 methods passed, no skips. |
| Combined focused checkpoint | 53 methods passed, no failures, errors or skips. |

These checks cover private bounded reads, corruption and identity/policy
mismatches, transactional restoration without inherited authority, preserved
required coverage, symlink/hardlink rejection, concurrent file changes,
atomic replacement and an injected auxiliary write failure. Disposable-file
integration includes the production isolated evidence-log writer alongside a
separately supervised recovery worker. This is software/filesystem evidence;
zero physical drives were tested. Main-flow, interruption, source-bound capture
and complete release validation must use the final expanded candidate.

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
health remains **HOLD INCOMPLETE**. The suite and terminal evidence recorded
below were then regenerated for that development checkpoint, before the later
interruption, readability and recovery expansion.

## Earlier prompt-patch checkpoint, before the expanded scope

The earlier local receipts and capture manifest identify runtime SHA-256
`73ba06063527c4155109eeab4eb674a78940257415a08470cd4396e62948337d`.
This hash and the following totals apply only to that earlier runtime. They do
not validate the subsequently added interruption, output and recovery changes.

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
during that recorded suite run. These are historical local checkpoint results.
Final validation must regenerate the full suite, CLI and capture receipts for
the expanded candidate. Release CI records its separate interpreter matrix
with native dependencies and requires complete passing receipts without skips
before publication.

## Recovery checkpoint — 4 December 2026, before the HP/HPE correction

The interrupted development session was recovered from `dev` commit
`4ca22993cda39088c05c8890b675b5d4f391b96e`. Its runtime and interaction changes
were committed, but the final terminal evidence commit was missing. The
repository still contained 0.8.4 captures. CI correctly refused those stale
captures instead of treating them as evidence for the 0.8.5 executable.

Fresh local checks were run against runtime SHA-256
`ab849a176848a6119f63bd3071772bb9f694a1e92869ba6bdfdcb15f7e3adf89`:

| Check | Pre-correction checkpoint result |
| --- | --- |
| Full local suite | 1,520 methods; zero failures or errors; two native-fio dependency skips; source, tests and fixtures unchanged. |
| Synthetic CLI scenarios | 40 of 40 passed against unchanged runtime and harness. |
| Focused independent review | 58 methods passed, with no skips. |
| Software performance | Five synthetic cases and 50 measured fresh processes passed; no physical-drive throughput measured. |
| Newly generated terminal evidence | 56 sessions, 120 images and 348 prompt interactions, bound to the runtime hash above. |

The two local skips are the native-fio methods identified in the earlier
checkpoint. Capture generation had completed while visual review was still
in progress; these totals alone do not claim that every image had been reviewed.
The subsequent HP/HPE and automatic self-test changes alter the runtime, so
these receipts and captures do not validate the final expanded patch. Fresh
suite, terminal, package and CI evidence must bind that later source. The final
published `VALIDATION.json` and publication receipt are authoritative for the
released merge commit; publication was still pending at this checkpoint.

## HP/HPE workshop policy correction added before publication

On 4 December 2026 the operator clarified the intended workshop procedure.
The earlier HP/HPE payload-write and discard ban was an incorrect translation
of that procedure. The requirement is a quicker default full read in place of
the ordinary HDD full zero pass, within the same master procedure. This is
operator-supplied workshop policy, not a claim that a manufacturer prohibits
all writes or guarantees every operation on every HP/HPE drive.

The corrected contract is:

| Situation | Required behavior |
| --- | --- |
| HP/HPE default procedure | Retain the applicable temporary partition, filesystem, front/tail sample and boundary checks; use a full logical read as the default full-device pass. |
| Deliberately selected or required HP/HPE HDD full zero write | Permit it when the normal target, effect, capability, ownership, preservation and approval requirements pass; the HP/HPE label alone does not prohibit it. SSDs retain the common sample-and-read procedure without a full zero stage. |
| HP/HPE SSD optional discard | Apply the same opt-in SSD eligibility, exact-range, effect and approval checks used for other SSDs; no brand-only prohibition. |
| Explicit restrictive policy or protected target | Continue enforcing the actual restriction. A changed default is not authority to defeat a policy cap, encryption preservation, active-use check or unsupported backend. |
| Conditional extended self-test | Include a supported long fallback in the reviewed default short-test scope; run it only when no full host pass completes and continued testing is permitted. Successful full host coverage makes it Not needed. |
| Explicit self-test/step choices | `none` or long-step off disables the conditional fallback. Explicit long/both or a required long test retains its ordinary behavior and all current-activity, diagnostic and completion checks. |
| Required host work remains unavailable | Record the missing host coverage. A completed firmware self-test cannot stand in for an explicit full read, write or compare requirement. |

The correction belongs in the existing planner, effect admission, command
preview and execution paths, with corresponding regressions and current
documentation. The illustrative restrictive policy rules remain unchanged.
A safely classified host-backend rejection can proceed to a firmware fallback
only when that conditional operation was already included in the reviewed
scope; the fallback is not new authority acquired after an error.
Actual media/path I/O errors still stop the affected work.
Historical 0.8.3/0.8.4 work and release records retain the behavior of those
versions; their HP/HPE restrictions do not define the corrected 0.8.5 policy.

### Source basis for firmware-test evidence

The upstream [smartctl manual](https://github.com/smartmontools/smartmontools/blob/main/src/smartctl.8.in),
reviewed 4 December 2026, describes `long` as ATA extended, SCSI background-long
or NVMe extended self-testing. It distinguishes ordinary background operation
from captive/foreground mode and reports results through device self-test
records. The official
[nvme-cli device-self-test documentation](https://github.com/linux-nvme/nvme-cli/blob/master/Documentation/nvme-device-self-test.txt)
likewise separates starting a short/extended test from querying its result,
with an explicit namespace argument and optional wait behavior.

Those command contracts support treating firmware testing as its own observed
operation. DiskTest's requirement that a firmware result cannot fill a host
read/write/compare byte ledger is an implementation and qualification decision:
the firmware result is not a completed DiskTest host transfer. These sources
do not establish an HP/HPE-wide write restriction or certify a particular
workshop drive; the HP/HPE default above comes from the operator's clarification.

## Final local qualification checkpoint — 4 December 2026

The corrected runtime was checkpointed in `94253bd`; the corresponding tests,
capture generators and qualification mapping were checkpointed in `964d900`.
The final local receipts below bind runtime SHA-256
`61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`.
They supersede the earlier local checkpoints for this source without changing
the historical results recorded above.

| Check | Final local result |
| --- | --- |
| Full suite, `evidence/suite-unified-final.json` | Python 3.12.16; 1,536 methods; zero failure/error entries; two native-fio dependency skips; 94.764 seconds total. The receipt confirms complete unique outcomes and unchanged source, tests, tools and fixture inputs. |
| Software qualification, `evidence/qualification-unified-final.json` | All 190 checklist items across 19 cases mapped to 56 executed passing supporting methods. Physical checks executed: zero; physical qualification and company acceptance remain pending. |
| Synthetic CLI journeys, `evidence/cli-unified-final/results.json` | 43 of 43 passed against unchanged runtime and harness. |
| Software profiling, `evidence/performance-unified-final.json` | Five synthetic cases and 50 measured fresh processes completed successfully. This measures software overhead; no physical throughput or hardware qualification was measured, and no performance threshold gate was applied. |
| Installed terminal evidence | 60 sessions, 129 images and 378 prompt interactions, including 59 current-runtime sessions and one identified historical comparison. All 129 images were visually reviewed. |
| Capture/source verification, `evidence/capture-verification-unified.json` | 973 checks passed before binding the suite receipt. |
| Source verification with the final suite, `evidence/source-verification-unified-final.json` | 976 checks passed with the final suite receipt bound to the checked source tree. This is source verification, not extracted-package verification. |

The two local skips are the same native Flexible I/O Tester dependency cases
identified above. They remain explicit and do not become passes. Release CI
must supply the native dependencies and complete its required interpreter
matrix without skips.

The regenerated [terminal gallery](TERMINAL_GALLERY.md) and
[visual review record](TERMINAL_REVIEW_0.8.5.json) retain the capture manifest,
source binding, image hashes, review scope and limitations. The reviewed
journeys include the single scoped continuation decision, default-No quit
return, Enter-only stage pauses, interruption controls, fresh-run settings
recovery, HP/HPE common sample/read procedures, explicitly required HDD
write/comparison, and both unavailable-host paths to the approved conditional
long test. Firmware completion never replaces missing required host coverage.

Final CI, extracted-package/build checks, merge and publication were still
pending at this checkpoint. These local results are not a published release
receipt. The released `VALIDATION.json`, package checksums and publication
receipt must identify the delivered merge commit and remain authoritative for
the final release; simulations, terminal review and disposable-file checks do
not establish physical-drive qualification.
