# DiskTest 0.9 operator-interface development

This file records the isolated R3-13/14 work. The root development checkpoint
remains `docs/WORK_0.9.0.md`; the immutable planning handoff remains unchanged.

## Exact commands

Parent source: `dc0117619f7166b33929b17ec4bb6906f1b13c5a`.

Generic prose wrapping inserted real newlines into long invocation paths. A
dedicated argument-vector renderer now preserves shell quoting and one logical
command line, including a long administrator reinvocation. Planned and captured
commands identify their provenance separately. Ordinary prose keeps its width
limit. Control-bearing arguments are shown as escaped data and are explicitly
not presented as a copyable command.

Validation: `test_ui_09.py` 4/4 and inherited `test_ux_regressions.py` 19/19
passed under Python 3.12.16. The latter includes the previously failing long
administrator-invocation regression. No physical device was accessed.
This increment does not implement terminal input or close the UI acceptance gate.

## Semantic input adapter

The shared code-owned `UIAction` / `UIPanel` projection now drives terminal
focus and line choices. `--input-mode auto|keyboard|line` is a presentation-only
setting. Unsupported/noninteractive terminals fall back to line interaction;
`NO_COLOR` does not disable keyboard navigation. The decoder bounds split
CSI/SS3 and UTF-8 sequences, bracketed paste, input size and unfinished paste.
Mnemonics focus only; Enter submits one action. New decisions discard queued
TTY responses and reset focus. Paste cannot submit a choice. Escaping a draft
or protected Quit is distinct from submitting a default. The root-review
caller must explicitly select `escape_value="stay"` in the next increment.

`ControlInput.feed` / `poll` are nonblocking so Runner can retain its selector,
deadlines and custody. Runner integration deliberately waits for R3-04's
process-control changes. A local owned prompt region redraws without clearing
the screen; resize begins a fresh region to retain preceding history. Saved
terminal attributes are restored on normal, EOF and catchable termination
paths. No claim is made for SIGKILL or power loss, or for authenticating human
intent from unbracketed input.

Validation: 21 `test_ui_09.py` methods (including 12 real controlling-PTY
methods), 21 inherited settings methods, 12 prompt methods and 31 interruption
methods pass under Python 3.12.16. PTY evidence covers focus-only mnemonics,
Tab, split arrows/UTF-8, nested/root Escape, protected repeated Enter, paste,
queued submissions, resize/history, line fallback, EOF and SIGTERM restoration.
The first false-TTY mock exposed a missing descriptor check; the adapter now
requires both the stream's TTY report and `os.isatty(fd)` before using the fd.

## Effective settings and parent navigation

Options now has three numbered groups: Test coverage, Run behaviour, and
Display and recording. A separate visible Advanced action opens the existing
per-step editor. Every group's index is generated from the rows shown in that
snapshot; the old invisible HDD discard index has been removed. Nested Back
returns one level and keyboard focus returns to the edited row. Line Enter
still returns safely. Accepted edits record a concise before/after statement.

The setting projection carries requested preference, evaluated effect, reason
and editability. HPE's policy-required full read is explicitly required, with
no ineffective No toggle. Log detail is inactive while recording is off;
exploring that row cannot enable a file or change an inactive preference.
Presentation-only edits preserve authority; plan and coverage changes invalidate
the corresponding previous approvals. The explicit Enable recording handler
uses existing guarded log creation and discloses unavailable earlier output;
its main-session lifetime integration is in the next increment.

Validation: 26 new UI methods and 90 affected inherited methods pass on Python
3.12.16. The inherited menu input sequences now follow the visible hierarchy;
their configuration, coverage, authority and no-file assertions are retained.
New cases separately establish effective HPE coverage, disabled log dependency,
snapshot-only rows, parent context/change history and presentation authority.

## Next increments

## Root review and target sessions

Root review now exposes Options, Details, Change drive, Help and Quit beside
the protected Yes/No decision. Existing full-word expert actions use the same
paths. Escape and Back remain at root review; nested views return one level.
Explicit Quit opens the protected default-No confirmation. Details projects
the evaluated plan, exact planned commands and previously collected identity
without issuing a query merely to view it. A read-only recheck remains explicit.

The compact internal target list reads structured native inventory independently
of the external LSBLK display. It shows model/capacity/transport/identity and a
qualified current-use indication, supports filtering and direct stable paths,
and binds visible indices to a snapshot. Discovery compares that snapshot before
the ordinary physical-match and work-order gates; listing is not permission.

Change drive finalizes the old target-bound record before opening a distinct
session, fresh Runner/Probe state and fresh target review. It clears target
approval, evidence caches, exceptions, identity assertions and work-order
attestations. Pending custody or started work prohibits the change. A failed
old-log close blocks the new session. Logging retains its selected directory
but uses a new target's guarded destination, never the old file. `_main` now
finalizes the current logger after a session change or explicit late recording.

Validation: 33 new UI methods and 174 focused inherited review/settings/logging/
UX/workflow/startup/interruption/exception methods pass under Python 3.12.16.
This includes an actual main-program keyboard PTY journey, a two-target/two-log
simulation, stale-index identity controls, failed log-close blocking, pending
worker rejection and a guarded late-recording file with unavailable earlier
output disclosed. Tests that formerly asserted hidden Back exit were changed
to assert the selected explicit Change drive lifecycle. No physical drive was
used and no human usability qualification is claimed.

## Remaining UI increments

Integrate the shared input adapter into the completed R3-04 Runner controls.
Use the canonical assessment/provenance API for result-first presentation.
Adapt the source-bound capture journeys to the visible menus, retain keyboard
event/visual evidence, and inspect the actual 60/80/100-column frames.

## Shared supervised interruption input

Runner pause and completed-command controls now use the same nonblocking semantic
input adapter as ordinary questions. Keyboard Escape follows the protected
Resume/ Quit route, focus-only Yes never resumes a worker, pasted choices cannot
authorize work, and a fresh decision generation discards stale queued input.
Line controls share those decisions without terminal mode changes. Terminal
attributes restore before resume and after orderly stop, with secondary cleanup
failures retaining the original stop cause. Native output and progress end the
active control region before appending; progress ends before controls redraw.

A SIGINT arriving after the final worker-loop exit decision is transferred to
the next safe boundary. A repeated pause while leaving a prelaunch decision is
also handled before any new process starts. This closes a narrow late-signal
window without replacing the process supervisor or its custody rules.

Validation: 36 UI, 31 interruption, 41 Runner and 15 runtime methods pass under
Python 3.12.16. Both suites with native methods used the verified private fio
3.39/libaio and dd tools; none skipped. New real-PTY cases establish Escape and
paste behavior while an actual disposable-file worker is paused, same-PID
resume, terminal restoration after TERM, and late-SIGINT handoff. Inherited
fixtures now recognize the current semantic prompt and ignore nonprinting ANSI
paste-mode controls before worker markers; their worker-state assertions remain.

Next: canonical result-first presentation, optional guarded qualification export,
and source-bound keyboard/line capture journeys.

## Result-first presentation and truthful quantities

The terminal now projects the canonical OutcomeAssessment disposition. A changed
friendly heading cannot change the displayed kind of result or the existing
exit. The explicit compatibility adapter preserves specific historical hold,
safety and drive-failure meanings for older hand-constructed Outcome callers.
The initial result gives the cause, target, observed native custody, confirmed
and possible changes, exact credited coverage and missing requirements before
detail. Existing detailed summaries remain available in normal output and end
with a compact Result/Next footer. Accepted history is retained.

Plan labels now distinguish Required, Conditional and Optional from execution
completion. Sample progress names its combined write-plus-read total; native
byte reports stay provisional until command and coverage/persistence checks.
Summed subprocess wall time is explicitly distinct from autonomous firmware
activity, and self-test wait bounds are deadlines rather than completion ETAs.
Captured SMART source argv use the exact command renderer with a captured-source
label. These presentation changes do not create observations or coverage.

Validation: 196 focused UI/display/CLI/native-output/readability/assessment/
review/SCSI/self-test-timing methods pass under Python 3.12.16. Exact-command
fixtures now verify preserved bytes/argv independently while retaining prose
width limits. Legacy CLI Back expectations follow root-stay and fresh selection
after rejected identity; one-execution and fresh-audit assertions are retained.
The local prerequisite integration through dev@204fa46 supplies source-bound
captured observations; integration-only merge commits are not UI deliverables.

Next: optional guarded qualification file and late Save, then capture journeys.

## Readable completion budget and repeatable Details

Readable mode now emits the initial factual result, compact stage/evidence notes
and final Result/Next footer. The complete existing summary is retained in an
enabled log and remains visible in normal/native modes or explicit Details. This
uses the selected detail level to remove duplicated completion material; it does
not hide commands, credited coverage or a missing requirement. Final temperature
accounting moved to the actual post-health observation, so displaying Details
again cannot create another temperature sample.

Validation: 41 UI and 19 transcript regression methods pass. The actual
nvme-4kn readable/short CLI fixture emits 247 lines, below its existing 300-line
budget, with exact fio argv and the expected PASS/coverage. No threshold changed.

## Optional qualification export and late Save

`--report PATH`, the corresponding Display and recording row, and the completed
run's explicit Save action now export `disktest-qualification` schema 1. The
immutable canonical assessment and existing exit mapping are shared with the
terminal. Exact counts/ranges, target/plan/policy/runtime/tool identity, captured
observation provenance, recovery events, causes, changes and activity are
projected without another device query or verdict. Early source identity and
export-time identity are distinguished; late saves do not invent an early hash.
Full native bodies are not reconstructed, and missing earlier native recording
is explicit. Doctor JSON and default no-file behavior are retained.

The exporter reuses EvidenceLog's secure creation, ownership, target-backing,
collision, inode/link/mode and synchronization checks via content hooks. Local
report writing is supervised after native-worker settlement. Unknown activity
blocks export. No existing file is overwritten, and a changed preflight parent
is refused. Write/sync failures and raced collisions retain the drive assessment
and have a separate optional delivery status. Change drive clears the destination
and retained export context. Completed Details/Save/Done controls cannot restart
work and restore the terminal on exit.

Validation: 16 new qualification methods and 91 existing logging/storage methods
pass under Python 3.12.16. These include real CLI PASS/FAIL/HOLD/interruption/
transfer agreement, exact bytes and source hashes, doctor/default no-file paths,
parent and symlink/hard-link/collision guards, target-storage rejection, simulated
short writes and fsync failures, unknown actor custody, source-change disclosure,
separate post-run delivery failure, target reset and an actual keyboard PTY late
save with terminal restoration. Shared-file guards remain green.

Strict completion-record and operation-state report fields are wired to retained
Outcome data and will receive the evidence agent's finalized API at integration.
The known inherited plan-marker/summary-order/Options fixtures and compact
procedure/readback presentation are the next focused integration repair; this
checkpoint does not claim the complete combined suite is green.

## Combined UI integration repair

The initial result now retains concise procedure and full-readback facts, using
one presentation projection for both compact and detailed views. This preserves
the distinction between a full logical read and independent byte comparison.
Required plan markers lead their state and title at every width, so a trailing
asterisk cannot become an empty-looking row.

Legacy journey tests now follow the visible Options hierarchy while still
requiring a fresh work-order confirmation after coverage changes. Result-order
assertions verify the first canonical result and the final compact footer. The
real PTY root-escape journey waits for the newly rendered input generation
before sending Quit; production typeahead rejection is unchanged. The SIGTERM
selector fixture permits exactly one structured inventory read and still forbids
all target/workload commands, asserting exit 130 and the preserved signal.

Validation: 198 focused completion, diagnostic exception, procedure approval,
settings/width, signal-policy, keyboard PTY and transcript regression methods
pass under Python 3.12.16. The existing readable output budget remains unchanged.
This addresses the named UI failures from the combined 1,689-method run; the
parent's next combined receipt remains the authority for overall suite status.

Next: source-bound keyboard/line capture tooling, then actual final candidate
captures after strict completion/report fields and version are integrated.

## Recovered capture tooling and keyboard gallery

The 0.9 capture journeys now follow the visible Options hierarchy, retain explicit
Back actions, and finish through the completed-run controls. The terminal replay
handles the emitted cursor-up/erase redraws and bracketed-paste negotiation while
still rejecting unsupported screen controls. Keyboard journeys respond once per
actual prompt lifetime, wait for the complete control footer and distinguish the
Details action from the Detail question. This avoids feeding stale scripted input
to a restored-focus redraw. Runtime input-generation policy is unchanged.

The gallery now includes actual 60/80/100-column, 24-row keyboard journeys and
independent no-colour and light-palette views. The light view changes only the
explicit ANSI terminal palette; all cells remain replayed from recorded program
bytes. Narrow scoped-decision checks retain Issue, Adds, Data, Result, Target and
explicit default-No requirements while allowing the additional visible actions.
The release verifier requires the new keyboard cases. Generator-source changes
during capture are rejected alongside runtime changes.

Preparation used runtime SHA-256
78834034e7ba4c9433e8e6e0a3b739aa777a68743185099762f5153789eba34c.
Seven terminal-replay and fifteen prompt/provenance methods passed on actual
CPython 3.8.20 and 3.12.16 before the added scoped-prompt negative controls. Six
line journeys produced 15 images and 111 prompts; four keyboard journeys produced
22 images and 56 prompts; the light-palette journey produced four images and
14 prompts. Target/effect/default/action visibility, settings and protected Quit
were visually inspected in those generated screenshots. These preparation
captures are outside the repository and are not final candidate evidence. A full
matrix run exposed the obsolete Yes/No-only capture assertion and stopped there;
it is not reported as a completed matrix. Final generation must use the integrated
candidate and unchanged current generators, followed by source verification.

## Narrow prompt title correction

Actual gallery inspection found duplicate long question titles at narrow widths:
the legacy input fallback rendered a heading before the semantic keyboard/line
adapter rendered its own full prompt. The fallback renderer now runs only when
that adapter is unavailable. The adapter retains the complete question, visible
safe default and keyboard help without consuming extra rows. The fallback's own
wrapping and recorded prompt stay unchanged, as do consent and signal handling.

A new actual controlling-PTY regression failed for both keyboard and line modes
before the correction (two title occurrences instead of one), then passed with
Enter returning No and terminal restoration verified. All 42 UI methods pass on
CPython 3.8.20 and 3.12.16; 74 inherited prompt/settings/startup/interruption methods
pass on 3.12.16, without failures or skips. Final source-bound captures still need
the integrated candidate runtime.

## Final capture preparation boundaries

The remaining-route preparation exercised all later current-runtime cases through
thermal handling and then stopped at the pinned historical comparison: its old
selector requires the original default device response, not the new index `1`.
The historical response is now explicitly separate; the original 0.8.1 runtime
bytes and digest remain unchanged. The corrected baseline and all five keyboard
cases then completed together (six sessions, 31 images, 78 actual prompts).

The 24-row keyboard start screenshots now also enforce visible target, destructive
scope, default-No focus, Enter/Escape help and all advertised review actions.
Negative fixtures prove each required item is checked. All 17 prompt/provenance
methods pass on CPython 3.8.20 and 3.12.16. The complete final gallery requires
64 current-runtime sessions and the pinned baseline (65 total), with 157 requested
images. None of the preparation collections is a final candidate receipt.

## Deterministic real terminal-signal witness

The integrated focused capture test intermittently retained an echoed Ctrl+C but
no Python exception receipt. Its child relied on inherited SIGINT handling and an
unbounded input() wait. Ordinary local repetition passed 120 times; deliberately
inherited SIG_IGN reproduced the exact failure. A proposed explicit-handler plus
unbounded pause() witness also failed once during repetition, so that proposal
was rejected. The original integrated failure's exact cause is not established.

The transport witness now verifies foreground process-group ownership, establishes
a known signal disposition, blocks SIGINT before announcing readiness and consumes
the real pending signal with sigwait. The parent still writes only the actual
Ctrl+C terminal byte; the kernel-delivered SIGINT and successful child exit are
required. Default, ignored and blocked inherited states are independently witnessed
and the parent's original state is restored. This isolates terminal signal delivery
from Python's readiness-to-blocking-wait gap; actual UI signal-handler and worker
control behavior remain covered by their real PTY tests.

Validation: forty repetitions of all three inheritance subcases pass under each
of CPython 3.8.20 and 3.12.16 (240 real terminal signal deliveries), and all seventeen
capture/provenance methods pass on both interpreters. No timeout was lengthened,
no direct kill signal supplied the positive witness, and no skipped or failed
preparation result was relabelled a pass. Runtime bytes remain unchanged.
