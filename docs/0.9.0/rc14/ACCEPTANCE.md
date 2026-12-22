# RC14 acceptance and offline checks

[Queue](../../../TODO.md) · [Procedure](PROCEDURE.md) · [Engine](ENGINE.md) · [Bench](WORKSHOP.md) · [Open decisions](DECISIONS.md)

**Partial evidence only.** The [isolated model](../../../source/disktest/README.md) exercises the first four journeys and selected adverse cases below. Each row describes a broader product obligation. The [range examples](cases/ranges.json) and [independent reference](cases/check_ranges.py) remain separate from the candidate.

## How to use the cases

For each row define a fixture with the initial identity, geometry, permissions, tool capabilities, clock, observations and operator actions. Hand-author the expected sequence and forbidden effects. First run a failing example against the new public interface, then the success and refusal controls. Read the actual launch stream, changed bytes, coverage and explanations independently from the decision. Match the first divergence. Pin stable case IDs. One issue may exercise many rows. One checkmark cannot certify a whole column of behaviour.

### First executable design exercise

```sh
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
```

Use deliberately tiny media to enumerate each logical block as an independent oracle. Replay the same input into the [interval implementation](../../../source/disktest/coverage.py). Then compare both on generated overlaps, reorderings, shorter prefixes, invalid endpoints, multiple passes and byte conversions. Do not use this slow set representation for a physical drive. Include an analytical 14 TB case and a memory profile without allocating disk-sized storage.

### Four first end-to-end examples

Run `python3 -IB docs/0.9.0/rc14/cases/check_journeys.py` from the root. The [twelve paper journeys](cases/check_journeys.py) provide hand-authored time, stimulus and next-action rows for A01–A04. Their audit checks selected invariants and deliberately corrupts each response. The [separate replay](../../../tests/engine/test_timed.py) now drives each input into the model and checks the resulting actions against every row. Approval, status and review are model events. No real terminal, file logger or device participates.

Use an isolated target model with one current identity, one possible actor, reported and persisted extents and an independently observed dispatch list. Project the candidate's actions into these rows at the fixed input ticks. Suppress only display changes and internal bookkeeping. Keep every launch, refusal, effect, decision and unexpected extra operation. Check actual arguments, ranges and target independently before naming an action. Compare with `compare(example, observed)` and stop the comparison at the first mismatch. Waiting prefixes must remain controllable. The 14-hour jump permits observational polling between stimuli, never a hidden mutation.

| Journey | Fixture assumptions and first discriminator |
| --- | --- |
| A01 | Fictional ordinary HPE HDD, approved profile accepts a settled full zero plus separate comparison, generic destination and no partition obligation. Change only order brand to force transfer, or lose flush confirmation to keep persistence open. |
| A02 | Fictional HPE SSD with approved label, reconciled path, sample and conditional discard. Only the clean case supplies independent path resolution, acceptable wear and stable counters under synthetic rules. An increment by itself proves no cause. Compare the next dispatch after idle with [the archived omission](../rc13/receipts/archive-f57a36cc/reproduction.txt). Confirmed repeated media failure here is a test input, never a universal threshold. |
| A03 | A 512-byte logical target has 27,343,750,000 blocks. The first attempt covers [0, 1,000,008), only [0, 1,000,000) settles. Next request [1,000,008, 27,343,750,000), then [1,000,000, 1,000,008). Check the exact 4,096-byte retry and all persistence evidence. Progress without settlement leaves the attempt uncredited. |
| A04 | The same node with a different device never inherits the old handle. An interrupt shows the last possible effect. Even if the original returns, the actor settles and the old serial matches, the fixture has lost custody. Re-observe safely and obtain new approval before mutation. |

| ID | Given and perturbation | Required trace | Nearest refusal or adverse control |
| --- | --- | --- | --- |
| A01 | Healthy generic HPE HDD, matching Quality Order and destination | Inspect, order, brand, log, approved preview. One full zero with persistence, functional sample comparison, verified blank end, current final health, PASS. | Same detected model with 3PAR on the order transfers before any test effect. A missing barrier cannot prove a full persisted write. |
| A02 | HPE SAS SSD, non-medium increase by one after label, confirmed idle and independent raw read available | Preserve delta. Inspect path, permit independent full read without operator retry, recover useful sample work, resolve the incident under a named rule, check wear, end state and fresh post. | A second fixture with confirmed media errors keeps separate evidence. An unresolved path cannot silently pass. An active firmware actor forbids overlap. |
| A03 | 14 TB logical exercise, one known gap after a partial result | Continue outside the gap. Revisit only unproved intervals and any authorised stability samples. Equal byte totals from overlapping work cannot qualify. | A native progress report without a settled result grants no credit. A failed barrier leaves persistence open. Replaying the entire finished prefix fails the test. |
| A04 | Unplug during a partial write, another drive takes the node | Retain authority loss and possible range. Rediscover on a timer. No write, discard, cleanup, detach or inherited proof on the replacement. Show live wait and controls. | Reconnect the original through a verified route. Refresh evidence and allow safe observation. Lost custody needs distinct proof and authority before any resumed mutation. |

### Intake, eligibility and effects

| ID | Fixture | Required observation and opposite control |
| --- | --- | --- |
| A05 | Root on a device mapper stack, swap, hidden parent, log backing, removable USB automount | All backing devices protected. Picker and explicit path agree. A mount race revokes the old preview. An unmounted disposable ordinary disk with old GPT is eligible for review. |
| A06 | SATA on SAS HBA beside SAS, FC, PATA, USB, NVMe and aliased LUNs | Native SAS first, SATA correctly identified, aliases grouped, system disk unnumbered, more than eight rows supported, refresh cannot retarget input. |
| A07 | OEM aliases and contradictory evidence | EMC, Sun and 3PAR transfer even at 512. Unknown proprietary risk stays read-only. Distinguish FAT BPB from a confirmed array marker. No wildcard Dell ban or cleared risk from generic inquiry. |
| A08 | 512e, 4Kn, 520, 528, 8192 and incompatible PI paths | Compatible profiles keep data length and PI separate before and after. All unsupported geometries retain metadata and any independent safe inspections. Disable only unavailable effects. A synthetic compatible PI2 path stays PI2. A changed protection mode cannot pass. No format or reset. |
| A09 | Profile edits, invalid JSON, no provider, hard cycle, contradictory defaults, unknown field, duplicate rule and expired approval | Explain the offending input before launch. Show rule IDs and changed effects for a valid revision. History and saved preferences convey no approval. |
| A10 | Read-only order and a failing block on HPE or SSD | Preserve data when required. No write from failure alone. On an explicitly approved ordinary target perform an aligned local challenge and independent comparison within scope. |
| A11 | Blank input disk, old partition layout, required OEM layout, damaged paired GPT | Log received structure. Verify the selected final layout and geometry. A stray backup header, stale child or unresolved ownership prevents unsupported claims. |

### Additional intake controls for A05–A10

Apply the [discovery and policy contract](PROCEDURE.md#discovery-survives-an-unavailable-test) to the same observed drive throughout each pair. Check the **first divergence**, the retained observation and the absence of forbidden effects independently of the displayed reason.

| Pair | First difference and expected consequence | Contrary control |
| --- | --- | --- |
| A05/A06 | A report directory resolves to a mounted child. The row remains visible in exclusions and cannot start. | An unrelated process starts on another target. Refresh without changing this order. |
| A06/A08 | No block queue, unusable length, missing field or unsupported protection. Preserve identity, explain each unavailable method and keep the next disk visible. | A supported provider with matching units and protection may proceed to review. A missing queue never supplies a guessed size. |
| A07 routing | Same 512-byte device. Only the entered brand changes to an explicit specialist alias. Retain the original facts and remove conflicting effects. | A Dell order with a Dell EMC manufacturer string stays ordinary unless independent positive evidence restricts it. |
| A07/A08 | A protected signature on a normally sized device restricts effects. | An unfamiliar logical size with no signature leaves ownership undecided. A 512-byte data unit and separate protection bytes must never be conflated with a 520-byte logical unit. |
| A09/A10 | The illustrative order preference selects Read and omits optional scratch. Review still lists sample and potential corrective writes. | Deliberately select Verify when allowed. Enable preservation instead and prove no mutation can be launched, including a fallback after a failed read. |
| A09 policy change | Reorder overlapping rules, introduce an unknown fact, contradictory defaults or duplicate IDs. Verify deterministic resolution or an actionable pre-start explanation. | An unrelated display preference leaves the approval untouched. An effect change invalidates it. Invalid policy preserves passive inventory. |

The [earlier models](../../../tests/engine/field_models.json) represent one anonymised specification per model, not a stock count. Cases 101–119 supply known geometry for symbolic admission. Case 120 lacks physical geometry and exercises metadata only. A missing PI observation remains null in inventory. A fictional, explicitly supplied path in the [bench](../../../tests/engine/test_workshop_drives.py) is test data only. Repeat clean service, nine busy returns, confirmed recurrence, growth and late final health. Use [mixed inventory](../../../tests/engine/test_inventory.py) to challenge arbitrary unusual sizes, missing fields and the nearest usable controls. These tests do not execute the proposed site-rule syntax or prove native protocol support.

### Recovery and attribution

| ID | Fixture | Required observation and opposite control |
| --- | --- | --- |
| A12 | Command missing, unsupported SMART page, non-zero bitmask, truncated JSON, changed locale | Use known alternatives. Retain valid scoped fields and original error. Distinguish optional absence, invalid required evidence and a current health failure. No guessed values. |
| A13 | Firmware test unavailable, aborted, stale, already active or independently reporting failure | Unsupported optional tests need no phantom completion. No credit for an old result. Do not interrupt a foreign actor. Confirmed adverse evidence remains material. |
| A14 | Layout tool exits late, reports failure after success or may have applied only one change | Reconcile media, barrier, current child and kernel view. No duplicate mutation, unnecessary notification or competing writer. A changed partition identity invalidates affected claims. |
| A15 | Optional scratch failure versus separately required layout function | Run an eligible raw path and challenge the original failure. A full persisted zero plus proper comparison and verified end state can supersede a redundant method only. Never substitute for explicitly ordered layout proof. |
| A16 | Read or write failure on one extent, repeated identical retry, partial unknown, 4Kn edge, 512e shared alignment | Try the failed operation first where safe, challenge with both operations under authority, flush and independently compare. Preserve neighbouring bytes and the unresolved remainder. Never round into forbidden space. |
| A17 | First of two health reports fails, latest is clean. Repeat at every intake, setup, workload, teardown and post position | No false PASS. Preserve scoped evidence, recheck contradictory facts. Replace the serial on the adverse response and ensure the selected drive is not blamed. |
| A18 | Firmware log indicates new fault without an address, counter reset, CRC growth, isolated host EIO, medium error and exhausted SSD estimate | Keep unknown LBA unknown. Investigate scope and distinguish trends. Test each side of a synthetic threshold and no-threshold case. Host fault alone yields no disk verdict. |
| A19 | An alternative achieves the same diagnostic goal while a full zero order remains open | Exercise a useful full read or long self-test before revisiting the failed path. No unearned write, compare, wipe, or total host-read credit. |
| A20 | Pass count, time limit, sample ranges, barrier loss, discard supported or unsupported | Default one full pass. No partial time slice earns unseen coverage. Optional discard follows comparisons. No zero-read guarantee after discard. Mandatory end state is rechecked. |
| A21 | One method fails perpetually, two methods alternate the same error, one gate becomes true after 14 virtual hours | Eligible work advances. No starvation, spin, unattended retry prompt, implicit progress reset or time-based drive FAIL. The delayed method wakes and runs. |
| A22 | Drive conclusively failing, long-lived host outage or pending actor | Display established failure immediately, continue remaining useful tests. A controller outage alone never condemns a drive. No writes over an unsettled actor. Support manual end and a second technician's review. |

### Operator, resource and delivery cases

| ID | Fixture | Required observation and opposite control |
| --- | --- | --- |
| A23 | Eight terminals and one long transfer, delayed sibling refresh and unrelated udev churn | Seven other sessions progress where hardware allows. Verify no global drain or shared lock over a long transfer. Compare same versus separate controller and count actual launches. A legitimate target conflict still excludes concurrent effects. |
| A24 | Pause, repeated Ctrl+C, finish unit, skip, end now, automatic completion, review and reopen | One control panel and one close path. Preserve attempts, reasons and ranges. Previews remain editable. No stale PASS after new work. Retry only relevant sets. New invocation has no prior approval or coverage. |
| A25 | ASCII and Unicode at 12, 24, 40, 56, 57, 58, 59, 79 and 118 cells, resize, pipes and repeated progress | No overflow, scrolling duplicates or lost controls. Preserve rate and ETA at 56–58. Native reports stay distinct from confirmed bytes. Test real pseudo-terminal input and plain capture. |
| A26 | Every pair of four independent display and recording levels, plus headless and early failure | All 16 pairs share outcomes. Initial order header, plan before approval and meaningful events appear once when enabled. No terminal scraping. Mandatory private diagnostics remain. Closing an optional pipe does not cancel testing. |
| A27 | Quality Order with leading zeros, prefix deletion and paste, dissimilar brand, malicious filename characters, duplicate names, edited defaults and conflicting sessions | No wrong order, path traversal, overwritten logs, policy weakening or persistent change from a run-only edit. Every file can be joined by its session ID. |
| A28 | Disk full, volatile storage, partial final record, lost mandatory writer and process death between durable intent and completion | No fabricated receipt or duplicate effect. Bound diagnostic loss explicitly. Recover committed facts offline. A fresh session requires new authority and credit. |
| A29 | Clean, noisy and fragmented benchmark plus 12-hour and 63-hour clocks | Profile bounded memory, idle wakeups, CPU, actual disk bytes, barriers and UI latency. Compare exact observations before and after compression. Separate virtual from genuinely elapsed sessions. |
| A30 | Bash, Zsh, dash, fish, ambiguous installation, wrong executable first on PATH and offline rebuild | Identify actual invoked build and path. Test user and administrator lifecycle, update, rollback and uninstall. Verify source ZIP, pyz, wheel and source tar identities. Preserve the standalone companion. |
| A31 | Python floor, maintained series and preview, named Linux userspaces with missing or changed utilities | Record observed capabilities, explicit skips and refusal controls. No assumptions from distribution names. No extrapolation to booted kernels or other Unix ports. |
| A32 | Named bench with authorised disposable drives, unexpected removal, actual controller and firmware behaviour and two technicians | Report target-specific evidence privately, effective policy, counts, observed overlap, disputed intervals and second opinion. No physical credit for simulation or containers. |

### Operator controls and retention for A24–A29

**Acceptance method.** Feed one approved order into the existing session. Compare every permanent event in its chosen level with the UTF-8 activity file before terminal wrapping. Exclude only transient frames, prompts, keystrokes and terminal decorations. Keep a literal transcript too. Report the first missing or duplicated event and its sequence. Change only display or recording level, then resize in the middle of a ticket. Targets, approval, effect sequence, counters, coverage and assessment must remain identical. Exercise no display with no recording separately from a hidden guided confirmation, which must never authorise anything.

- **A24/A25.** Drive both an 80 × 50 and a 120 × 50 terminal through initial preview, revision, deliberate start, two interrupts, status, resume, progress, review and exit. Add 80 × 25, 43 × 50, 40 × 25, 160 × 80 and resize under load. Check narrow wrapping, unknown ETA, colour disabled, callback loss, scrollback after exit, active diagnostics and a partially written unit. A control request must not display an unconfirmed pause. Repeat the same journey through the optional live renderer only if adopted.
- **A26/A27.** Compare all four-by-four pairs, default and overridden paths, pre-selection cancellation, identical simultaneous names, an existing debug file and a closed output pipe. The private diagnostic begins before discovery even when both user levels are None. Ordinary logs are always plain text. Debug is automatic machine output only. Check 60, 80, 100, 120 and 160 columns, relocated portable storage, a listable home, a writable home and an archived settings file. A new session inherits preferences only.
- **A28/A29.** For [automatic diagnostic archives](WORKSHOP.md#automatic-diagnostics-and-compression), compare decoded bytes, final sequence and digest. Kill the encoder before its last frame, corrupt output, fill storage, deny a rename, remove the optional codec and race two closeouts. A complete earlier file must survive. Validate recovery in a new process and prove no test effects can be granted. Contrast a failed optional archive with unavailable mandatory evidence before a new write. Assess peak simultaneous storage and elapsed closeout under load.

### Continuation and operator input

This extends A05–A29. The rows are acceptance work. Only the individually cited executable cases count as implemented. Test the actual installed entry point and an ordinary foreground terminal with a separate observer of issued actions. Check both what the operator sees and what the worker actually receives.

| Boundary | Positive case | Adverse control and independent check |
| --- | --- | --- |
| A05–A10 · intake | Blank optional order, explicit QO with leading zeros, accepted observed brand, edited brand, eight simultaneous unnamed orders | Reused number after refresh, required missing ID, unchanged prefix, ambiguous brand, contradictory maker, confirmed transfer and unsupported geometry. Confirm stored origin, distinct files and zero effects before approval. |
| A11/A24–A25 · Start | Fresh Left, Enter or exact Yes, Enter starts the reviewed revision once. Every named choice works with both arrow pairs. | Hold Enter on No, type only a prefix, paste, use zero or a number, feed delayed escapes, Ctrl+C, EOF or stale Yes across revision, resize or device change. Count zero approvals, launches and extra permanent rows. |
| A24–A27 · Change | Move through every row in both directions, edit, inspect effects and apply once. Reopen, cancel and select an unchanged value. | Change capabilities or attachment during the edit, switch logging destination, corrupt a preference, close stdin. No stale consent. No conflicting concurrent file. Draft changes leave defaults intact. |
| A12–A23 · endurance | One remaining eligible action, several overdue peers, route returns, independent checks, deferred steps restored, and 12/24/64-hour virtual clocks | Vary outages before and after settlement, at 0, 1, 2, 59, 60 and 61 seconds and beyond a shift. Include a lost owner, logging failure, comparison dispute and controlled End. Verify issued tickets, actual ranges and final health after every material change. No retry ceiling or tight spin. |
| A16–A24 · assessment | Clean drive, recovered path, permitted sample-based grade with work outstanding, subsequently confirmed full pass | Seed known bad media, a false checker, stale health, later damage after provisional PASS, silent corruption and missing mandatory checks. Compare independent expected grade, obligations, current authority, next action and actual end state. Count erroneous passes and erroneous failures separately. Insufficient evidence must never be scored as a correct rejection. |
| A24–A29 · presentation | Exercise 60/80/100/120/160 columns, 25 and 50 rows, resize mid-key, both character sets, colour on/off and all sixteen level pairs | Freeze only meaningful transitions. Verify no bar ticks, menu navigation or unchanged No events leak into text. Vary one cause, span, revision, counter or command at a time. Count debug events separately. Confirm a short write or crash cannot become success. |
| A21–A29 · estimates | Deterministic read, write and compare traces with known rates, changing speeds and long units | Tiny cached samples, zero elapsed time, pause, stalled owner, overlapping retries, rate reversal, changed controller and eight competing targets. Withhold an unqualified forecast. Changing an estimate must never change approval, scheduling or grade. |

Start with [late closeout and clean controls](../../../tests/engine/test_fairness.py), [comparison attribution](../../../tests/engine/test_comparison_findings.py), [human output](../../../tests/engine/test_output_contract.py) and [resize and motion](../../../tests/engine/test_progress_layout.py). Pair the fictional traces with disposable-file reads and independently observed writes. Keep real hardware acceptance after an independently qualified GitHub candidate and before stable.

## Historical expectations

The [decision table](TRACEABILITY.csv) pairs each inherited family and RC13 case with its retained, corrected or retired expectation and an adverse example. Run `python3 -IB tools/check_rc14_lineage.py` from the repository root to check all historical source paths. Add `--csv` to inspect individual source ID, family, witness and current case paths. The old register remains the authority for original file, line and scope. A mapped path identifies a requirement. Only separate execution evidence can demonstrate it.

## Required evidence per increment

- Use a fake monotonic clock and exact event ordering for long recovery loops. Include stale wakeups, duplicate reports, late completions and worker death. Check finite progress across all runnable choices and controlled sleeping otherwise.
- Use disposable regular files for actual tool responses, persistence and exact byte comparisons. Corrupt one witness at a time. Verify the checker rejects wrong identity, coverage overlap, missing barrier, altered post, unauthorised extra action and missing required step.
- Trace each old case family to a retained fact, corrected expectation or explicit retirement with a reason and paired replacement. Start with [32 RC13 cases](../rc13/TRACEABILITY.csv), [earlier families](../rc12/TRACEABILITY.csv) and the [archival controls](../rc13/receipts/archive-f57a36cc/README.md). No blanket obligation to preserve old code, bad grades, old CLI syntax or a test count.
- Publish synthetic and physical results separately. Attach source revision, build digest, case and policy IDs, clock type, actual observed command and scope, first divergence, forbidden effects checked, end state, outstanding uncertainty and resource measures. Never post raw workshop identifiers or data.
- Before a new prerelease, complete positive and adverse cases, exact packaging and independent review for that version. Require a separately approved hardware protocol before any real experiment. Keep stable qualification distinct. No publishing by changing a version string during planning.

## Control and evidence checks

Run `python3 -IB docs/0.9.0/rc14/cases/check_controls.py` from the root. The [control traces](cases/check_controls.py) are independent requirements for W14-02. Twelve cases contain 68 response rows. Deleting each row, changing its response and injecting an unapproved effect in turn caused 204 rejections at the expected first divergence. This tests the comparison mechanism. None of these rows has yet been certified against an integrated controller.

Start each trace from its named precondition. In the approved-write examples, identity, activity, storage, baseline, sample obligations and approval are already established. The medium has 32 logical blocks. Zero and pattern effects identify half-open spans. A barrier after End is permitted only for the proved completed extent of work already admitted. A dash prohibits a new mutation or barrier and still permits applicable read-only observation. Review with an unproved partial result must not display PASS or release a possibly live writer. The skip and reopen examples start at a decision boundary, with no conflicting actor. A renewed approval presumes fresh identity, use, ownership, scope and evidence capacity.

The [restart review](REVIEW.md) measured five complete traces on its earlier input. The later [control implementation](https://github.com/Julesc013/disktest/commit/ae6d9f7080042f7fe11216bf48fd190f12a38b50) covers the 68 offline responses. [990cdd28](https://github.com/Julesc013/disktest/commit/990cdd28267ba5c57d18e318566062c7fe51e7ff) adds a real foreground skip, decline and approved retry with restoration of only the touched interval. Native worker behaviour and the installed review path still require independent checks.

Continue to consume only the stimulus field. Observe the selected panel, actual launch list, active ticket, possible extents, committed proof IDs and pending action independently. Compare the resulting triples including extra actions and early termination. Do not construct observed data from the expected second or third fields. Insert matching and mismatched tickets, repeated Ctrl+C, elapsed probes, cancellation, worker exit, delayed durability and stale buffered keys between every applicable pair. Exercise the explicit no-new-effects path and the positive resumption path together.

Add the [forty fault families](FAULTS.md), [adjudication trials](ADJUDICATION.md) and [process reference](BENCH.md) to the relevant A01–A32 rows. Keep A24 open until the actual input, worker and evidence paths agree. A01 Write needs no ordered full comparison by default. Also test Verify with swapped blocks and stale content. For A07 repeat an ordinary Dell EMC manufactured fixture under Dell and EMC orders. For A23 add twelve and sixteen job simulations and disposable-file trials to the eight-job reference. A32 uses separately approved hardware only.
