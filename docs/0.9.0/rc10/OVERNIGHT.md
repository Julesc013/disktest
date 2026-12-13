# DiskTest RC10 · What ends an unattended job?

**Supporting record.** The [unified specification](README.md) owns current decisions, priorities and acceptance status. This review preserves the counterexamples and U01–U12. Read the [subsequent final-health and timing results](CONTINUATION-AUDIT.md#final-health-and-shared-load) alongside the baseline.

**Engineering review and proposed requirements · 13 December 2026 AEDT.** This is a planning record for the unpublished candidate. The [reviewed implementation](https://github.com/Julesc013/disktest/tree/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1) still has the limits below. The experiments use the existing simulated executor or its accounting class. No real drive was accessed. Keep the [earlier scheduling audit](CONTINUATION-AUDIT.md) for its original observations.

**Recommendation.** Remove lifetime attempt counts as the default reason for abandoning a recoverable read or a safe continuation. Make ordinary coverage the responsibility of the whole job. Keep deadlines on individual workers, rate limits on repeated questions and explicit limits on effects. When one attempt ends, DiskTest must decide what to do next for the same job. It owes the operator a completed procedure, a substantiated drive failure, or a specific account of why it could not do its job. Count the last case as an unsuccessful job even when refusing to guess was correct.

**Measured result.** The [three-setting replay](#changing-the-exposed-controls-did-not-move-the-result) returned identical recorded behaviour in all 1,536 matched cases. [Six eight-process batches](#eight-jobs-at-a-time) each had three unclassified jobs. [The proposed acceptance cases](#new-acceptance-cases) measure unattended completion separately from correct classification.

## 1. What a round actually buys today

A round is a unit of accounting inside one particular fault handler. It can pay for **one attempt to check one interval**, including a healthy interval beside a suspect one. It can also pay for a conditional corrective write. It does not mean a whole-drive pass, a complete investigation, a minute, or a promised number of retries.

| Control in the reviewed source | Default | Permitted values | Actual boundary |
| --- | ---: | --- | --- |
| `--retries` | 2 | 0–5 | Extra attempts on certain settled interruptions and eligible temporary barrier refusals. Also constrains identical diagnostic repeats. Distinct alternatives, polling and the fault-observation loop have different controls. |
| `--fault-rounds` | 10 | 0–10 | Shared across local rechecks, attempts to prove surrounding ranges and conditional correction for an incident. The initial failing command precedes this budget. |
| `--fault-write-rounds` | 3 | 0–10 | Also capped by fault rounds. The actual reviewed correction authorizes at most **one** attempt per eligible incident. Three is misleading as a description of what the application will do. |
| `--fault-incident-seconds` | 900 s | 0–1,800 s | Expiry from the time the incident opens. Overlapping regions in the same target epoch retain the earliest deadline and pool previous spending. |
| `--fault-total-seconds` | 7,200 s | 0–14,400 s | Cumulative elapsed time inside the fault investigation context, including guards. Ordinary scanning outside that context does not consume it. This is not the maximum run time. |
| `--fault-regions` | 32 | 0–64 | Counts regions opened across the run. A later merge does not return an opening. Crossing this limit denies even an old region another budgeted attempt. |
| Internal subrequests | 64 | Fixed | Separate accounting for native requests. A corrective write, its barriers and comparison can consume several requests. The observation route also guards 64 attempts. |

Zero is restrictive. Setting all the numbers to zero does **not** mean unlimited. The current Auto, Ask and Stop policies still apply. A zero setting for a particular route does not disable every independent observation. These flags are a description of the existing CLI, not a proposed weekend command.

**Source map.** [Configuration](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/disktest_core/models.py#L129-L152) · [settings and help](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/settings.py#L90-L104) · [accounting](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/incidents.py#L9-L99) · [route types](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/dispatch.py#L12-L25) · [admission](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/recovery_control.py#L96-L132) · [repeat dispatch](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/recovery_control.py#L195-L253) · [conditional scope](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/plan_model.py#L365-L395) · [one-shot enforcement](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/local_remedy.py#L253-L341).

### Why ten rounds can stop after two failed rechecks

The [read handler](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/disktest_core/execution_flow.py#L1373-L1439) wants two consecutive good local checks before verifying the rest. It breaks after two failed local checks **in total**. An intervening success clears neither failure. A distinct final check occurs after the remaining parts of the failed request. Failure there returns immediately. A conditional correction has separate eligibility. Otherwise the [disjoint-read path](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L1293-L1328) may test the sides without scheduling the missing centre again.

For the HPE fixture with a localizable error, F means the next read touching the suspect address fails. S means it succeeds. Other reads do not consume a letter. Unspecified subsequent hits succeed. The normal read failed before round one.

| Input | What the handler spends | Current result at defaults |
| --- | --- | --- |
| F | Two local successes, two surrounding reads, one later success | Five rounds, PASS |
| FF | One failed local check, two local successes, two surrounding reads, one later success | Six rounds, PASS |
| FFF | Two failed local checks, two surrounding reads | Four rounds, HOLD with 4 MiB missing. The fourth hit is never requested. |
| FSSF | Two local successes, two surrounding reads, failed later check | Five rounds, HOLD. The surrounding successes have no accepted read-stage coverage on this path. |
| FSSSF | Same observations as F | Five rounds, PASS. The later scripted error is unobserved. This tests the limits of sampling. |

There are more independent exits. [Optional syntax fallback](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L722-L757) considers at most two iterations. [Terminal diagnostic reads](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2548-L2603) normally request two attempts for a single selected window, subject to admission. A successful observation there does not send the procedure back to the missing step. [Assessment](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/evidence_ledger.py#L893-L935) can map a flag or unmet fact to HOLD without checking for available work. Increasing the integer in one loop cannot repair any of these other exits.

### Which clock is running?

| Clock | Present behaviour | Consequence for the redesign |
| --- | --- | --- |
| Ordinary transfer | [Automatic deadline](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L640-L650) uses transfer size at 1 MiB/s plus 600 s, bounded to 600 s through seven days unless overridden. The [checkpoint builder](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_builders.py#L37-L45) ordinarily uses 16 GiB chunks and caps the number at 1,024. | A normal multi-hour scan can continue past the fault budget. Report progress on the actual child and the job separately. |
| Incident read | [Additional read](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L1265-L1274) gets at most 600 s, reduced to the remaining allowance. The round is charged before dispatch. | A large healthy remainder inherits the suspect interval's short clock. For example, 16 GiB at 20 MiB/s takes 819.2 s before overhead. Size or schedule healthy rework independently. |
| Transfer watchdog | [Native supervisor](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_runner.py#L954-L969) uses a 300 s default with a reporting-interval floor when progress reporting applies. Quiet commands have separate deadlines. | Check the worker, controller and last meaningful byte movement. Settlement and fresh admission precede any replacement. |
| Reader contention | [Reader wait](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/storage_state.py#L496-L531) defaults to 30 s per event, 600 s cumulative between qualifying advances and two clear observations. | Keep the exclusion rule. A temporary reader can be re-evaluated later. Never override a live writer. |
| Heat and firmware | The optional temperature threshold defaults off. [Cooling](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L456-L505) has 900 s by default when applicable. [Automatic self-test wait](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/disk_health.py#L1055-L1075) uses four hours without an estimate and otherwise considers the estimate up to seven days. | Separate a user threshold, a device warning and a mandatory safety rule. Renew observation of the original firmware activity without starting a competing test. |

### New counterexamples

Python 3.12.16, reviewed source above. The following controls isolate separate mechanisms. Tests used `session` from [test_evidence_07](../../../tests/test_evidence_07.py) or `incidents.Budget` directly. They do not model a physical failure or validate a revised implementation.

1. **A control that changes something.** With `retries` set to 0, 1, 2 and 5, both `read-resume` and `write-resume` were interrupted at zero and passed after exactly one replacement in the other three runs. At zero the write retained 16 GiB of persisted coverage. That supports keeping checkpoint recovery for proven interruptions.
2. **A control that changes effort without finishing the job.** For `write-local-fault` the same values produced one, two, two and two diagnostic dd reads. All four ended in HOLD CONNECTION. All four `flush-error` runs also held. Neither a read nor a retry setting supplies a missing write or a failed persistence acknowledgement.
3. **Lost return opportunity.** With an injected monotonic clock, charge one read and spend one second inside the investigation. Leave it, advance to 899 s and one second remains. At 900 s the incident is unavailable even though only one second counted toward the two-hour total. With maximum settings it expires at 1,800 s. A revisit after an hour is already too late at either setting.
4. **One extra region affects all regions.** With the clock fixed, open adjacent, non-overlapping 4 KiB ranges in the same epoch. At 32 regions the first and last are available. On opening number 33 both are unavailable. The maximum reproduces at 64 and 65. This is a test of the actual budget class. The current procedure may stop earlier. A future work queue must survive this boundary without losing the first gap.

The previous plan proposed retaining the old ceilings for an initial comparison. Retain them only to reproduce this baseline and to honour explicitly restricted jobs. They are unsuitable as the default completion policy for unattended work.

## 2. The missing requirement is completion, including on a failing drive

A qualifying run has two independent questions. **What could the drive actually do?** **Did DiskTest complete the requested work?** A real drive failure can coexist with incomplete execution. An interrupted job can have useful coverage. A drive with a malfunctioning controller can remain unclassified even when every local option has been tried. Show all three facts separately. Include the intended-system or return-to-stock rule alongside them.

I checked eleven simulated sessions against the same source using the stage ledger. The three existing drive-FAIL fixtures all lack a completed `post` stage. Merely obtaining the expected failure label misses this distinction.

| Case | What happened in the executor | What the new tests must establish |
| --- | --- | --- |
| `medium-error` | Read stage stopped, zero accepted bytes in the main read stage. Earlier samples and metadata steps completed. | Capture current medium evidence, test its attribution, localize and account for remaining readable ranges. Determine whether the drive can complete the rest and collect fresh final evidence. |
| `ata-pending` | Failure before a completed stage. No full zero write. | Distinguish a disqualifying baseline from a stale counter. Record whether admission occurred. Complete every permitted diagnostic. Never start a forbidden write to improve a coverage statistic. |
| `write-growing-fault` | Media and path flags both set. Zero stage stopped, no current full-zero-stage persistence credit. | Preserve both findings. Prove what changed, test the path independently and account for all still-safe work. A genuine disqualification survives a recovered path. |
| `write-local-fault` | A connection hold with no persisted zero-stage bytes. | Separate uncertain write effect, possible host issue and device condition. A diagnostic read cannot complete the original write. |
| `crc-error` and `nvme-temperature` | The full zero persistence or read respectively was credited and post completed. The job still held. | Reopen the path question for CRC growth. With safeguards off preserve an isolated thermal warning without requiring clearance. Refresh post after further material work. |
| `diagnostic-command-gap` and `identity-change` | Missing evidence before any stage completed in the first. Identity stop during preparation in the second. | Move foreseeable omissions before Start. Always fence genuine replacement, even after admission. |
| `sata-hdd`, `hpe-hdd` and `sata-ssd` | The first proved its full persisted zero write. The others proved the full main read. All three passed. | Leave healthy plans alone. Make the scope explicit. A persisted zero write does not also prove full readback. |

All these simulated devices are 2,147,484,160 bytes. Zero stage credit means no accepted proof for that particular stage and proof kind. It says nothing about bytes that may already have been touched. The fixtures are small and some simulate failure by matching command shape. [For example](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/simulation.py#L301-L366), the medium-error case can fail a fio request and a whole-device dd request differently. A changed request size can appear to fix a fixture without fixing anything. New faults must follow a physical hypothesis, target, time and range across tools, request sizes and process restarts.

### Revised public contract

This section replaces the proposed terminal HOLD in the [first continuation design](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/docs/0.9.0/rc10/CONTINUATION-PLAN.md), its suggestion that the program may abandon useful coverage once the drive has failed, and any conflicting scoring in the [first validation plan](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/docs/0.9.0/rc10/CONTINUATION-VALIDATION.md). Keep the fourteen stage contracts, authority checks and existing observations. The fields below are a proposed schema, not current CLI output.

| Field | Meaning |
| --- | --- |
| `admission` | Eligible, explicitly restricted to a different scope, refused with the exact rule, or revoked after a material change. Preserve the original requested scope even if a narrower run is accepted. |
| `drive_verdict` | PASS, FAIL or absent. Only PASS and FAIL are drive verdicts. Do not emit an intermediate final answer. |
| `run_state` | Running, waiting for a named event, reconciling, paused, contained, completed, stopped by rule, externally blocked, cancelled, or execution error. A terminal blocked job is an unsuccessful unattended job. |
| `coverage` | For each required operation, current proven intervals, confirmed failed intervals, indeterminate intervals, untouched intervals and excluded intervals with authority and reasons. Count unique bytes per proof kind, target and content generation. |
| `stock_decision` | Apply the approved acceptance policy separately, including specialist scope and new media growth. No unclassified job can release stock. |

**PASS.** Prove the entire required scope in the right generation, with a clean, demonstrated recovered or explicitly permitted remediated history. No skipped required operation, missing byte, unresolved contradiction, unverified mandatory history, or uncontrolled worker. Publish only after durable close. Preserve a recovered incident in the morning summary.

**FAIL.** Require an applicable disqualification with current, attributable evidence. A repeatable host error alone is insufficient. On an adverse finding, immediately test the strongest competing explanation. Continue the approved reachable surface, independent diagnostics, verification and postconditions wherever safe. Keep the adverse evidence even while the rest is running. On completion distinguish a fully examined surface with confirmed bad intervals from an inaccessible remainder. Do not report that a failed byte was successfully read or written.

**STOP.** Identify pre-existing sector, target-system, scope, security or use restrictions before an overnight start wherever possible. An admission check cannot predict a mid-job swap, mount, new writer or revoked authority. Fence the affected target immediately on those transitions. Keep STOP separate from FAIL and preserve any earlier conclusive evidence. A missing tool, exhausted counter, unsupported parser output or bug is not a new drive prohibition.

**No drive verdict.** Apply the [four terminal results](README.md#outcome-contract) and [error accounting](README.md#error-accounting). When both a healthy drive behind a dead controller and a dead drive behind a healthy controller would produce the same observations, no classifier can reliably choose PASS or FAIL. Try every approved way to distinguish them. If the only possible change is a physically independent path and none is available, record exactly that external dependency. A software bug, unhandled input or lost mandatory journal is an execution failure. A confirmed quit is cancellation. None is a third kind of drive. Never rebrand old HOLD as STOP, leave the job silently waiting forever or remove it from the denominator.

Keep the [legacy exit mapping](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/result_model.py#L120-L138) available during migration and publish a versioned structured result before changing consumers. Exit 2 currently conflates unsafe stop and drive failure. Exit 3 cannot indicate a qualified drive. An unresolved job needs a nonzero process status, a named failure owner, preserved intervals and the smallest missing external change. An old export may still spell that HOLD. The new supervisor must treat it as a failed completion and open a review record. Require an explicit mapping test for every legacy label and every display, log, machine and installed entry path.

### The overnight objective

| Morning result | How to score it |
| --- | --- |
| All requested work proved, correct PASS | Completed and classified. |
| Correct FAIL, every applicable safe area accounted for and final checks complete | Completed and classified. Retain the exact failed ranges. |
| Correct FAIL, device proved unable to continue | Classified, incomplete surface. Require proof that the missing work is physically unreachable or prohibited. Review the coverage loss. |
| Correct classification but recoverable work left undone | Automation defect. Correct diagnosis alone is insufficient. |
| Still running with measured forward progress | Report the work and remaining time honestly. Score separately at the promised observation point and follow to actual completion. |
| No verdict, operator prompt, crash, lost authority, unsupported evidence, unexplained idle period or blocked infrastructure | Count each affected job in the original batch and attribute the cause. A correctly enforced safety stop can pass its safety assertion and still miss the operational objective. |

Time is useful for planning the batch. It cannot decide the drive. At an **assumed** sustained 100 MB/s a decimal 64 GB pass takes 640 seconds. At 500 MB/s it takes 128 seconds. A decimal 8 TB pass at 150 MB/s takes about 14 hours 49 minutes and two such passes take about 29 hours 38 minutes. Those are transfer-only calculations, with no allowance for contention, health checks, synchronization or retries. Give the technician a throughput-based estimate that updates when drives share a path. A Friday 18:00 to Monday 09:00 test window in a week without a clock change is 63 hours. Neither an hour minimum nor completion by Monday follows from capacity alone.

## 3. Replace attempt limits with an investigation that makes progress

A job owns its outstanding work until resolved, excluded by a proven rule, made genuinely unreachable or deliberately cancelled. The default unattended read path has **no lifetime count of attempts, total number of regions or fixed elapsed allowance that can by itself terminate the job**. A native command still has a watchdog. A repeated question has a rate limit. A write has a precise effect limit. A planned observation has a due time and an expected discriminating fact. Review these policies together before Start.

### Three separate controls

1. **Coverage.** Store the remaining work as intervals with prerequisites. Completion of healthy siblings belongs to ordinary scanning and cannot spend the allowance for diagnosing a suspect address. A failed parent is split only on valid alignment. Prioritize broad, reliable progress before progressively narrowing faults. Preserve failed command output without accepting an unproved prefix. Always include the last logical block. Keep a due return record for every deferred interval.
2. **Observation.** A few immediate confirmations can detect a short transient. On repeated failure, change the question. Compare adjacent controls, obtain fresh path and device observations, change to a proved equivalent reader, wait for a measured condition to clear or revisit after unrelated work. Dozens of observations can be reasonable. A new timestamp or process ID alone cannot create new evidence. Bound work per turn, per controller and per elapsed interval, then yield to the next job or question. Throttling must never delete pending work.
3. **Effects.** Separate initial payload work, exact replay of a demonstrably settled interruption, a temporarily refused barrier, targeted correction, and optional endurance testing. A new request for one cannot authorize another. A failing observation does not enlarge approval. The existing one-use block correction stays limited until a separate, reviewable effect contract and fault tests support any extension.

### Keep the long transfer moving

The [current executor](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2248-L2377) walks the stage list once. [Independent continuation](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2072-L2093) admits a narrow capability rejection and explicitly declines media and path flags. This prevents a true adverse finding from being investigated under an appropriate narrower scope. Simply deleting those guards would also admit unsafe actions.

Use one coordinator in the existing execution owner. It calls a pure next-action function after every settled attempt. The function can propose work, schedule a condition, record a proven prohibition or request reconciliation. Only the existing guarded dispatcher can issue a command. Keep one current owner of the target and one owner of accepted evidence.

1. Revalidate target identity, active use, ownership, power and thermal evidence where available, outstanding worker and autonomous firmware activity. Capture volatile host and device evidence before it disappears.
2. Record what command ran, the possible effects and the observed range. Classify the transport, tooling, medium, persistence and capture possibilities separately. Preserve simultaneous causes, especially a real medium failure during a controller reset.
3. Identify the smallest set of obligations affected by those possibilities. Move disjoint valid results into the ledger immediately. Keep a failed comparison and its source data available for investigation. Never rewrite a mismatch to make it vanish.
4. Resume the next safe aligned extent. When scope is uncertain, keep the original failed request unproved and split into independently checkable pieces. For a possible write, first reconcile effects and any barrier. Prove independence from the affected generation before launching another effect.
5. Return on a real change of state, completion of another extent, recovery of the transport, cooling, a supported new observation or an elapsed stability interval. A due return must get service at the next compatible checkpoint. Never interrupt a healthy worker just to service a timer. New diagnostic failures create linked obligations, not nested executions.
6. Verify through the original proof method or a reviewed equivalent. Reopen on a late relapse, re-evaluate severity and preserve earlier adverse history. Recompute final health after the last operation. Independently check for any untried useful action and any forgotten coverage, including on a proposed FAIL.

The [GNU ddrescue algorithm](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html) offers a useful precedent for recovering easy regions before difficult ones and tracking remaining ranges. DiskTest separately needs target identity, content generations, effects, comparison, persistence, diagnosis and acceptance. The [GNU dd manual](https://www.gnu.org/s/coreutils/manual/html_node/dd-invocation.html) describes continuing after read errors and padding missing input. A stream that reached its end can still contain a hole. Never qualify substituted bytes as verified original content. No extra executable dependency is proposed.

### When to revisit a question

Use the smallest condition that changes the decision. A correct answer can be available in seconds. There is no mandatory half-hour burn-in for a healthy target. A failed fast check opens an investigation. It cannot close the job.

| What is unresolved | First action | What makes another attempt informative | When the question can close |
| --- | --- | --- | --- |
| A single localized error | Recheck custody, nearby controls and fresh error evidence, preserve the original range | A smaller aligned interval, a different approved reader or a later visit under stable conditions | Exact proof, accepted stability and no contradictory evidence, or independently confirmed disqualification |
| A path looks unreliable | Correlate resets and counters with the affected worker, controller and peer jobs | Quiet interval, supported link recovery or newly available independently bound path | Path and affected proof revalidated, or exact external path change required |
| Several devices stall together | Isolate path-wide work, stop a retry storm, preserve per-device state | Peers recover or the controller state changes. Use staggered checks | Resume each eligible target independently. Never turn the batch incident into several drive failures |
| Entire address space appears inaccessible | Check both ends and separated controls where legal, current readiness, errors and independent telemetry | Same verified device under a demonstrably functioning path or a qualifying target-specific failure | Prove the catastrophic exception by attributed evidence. No-response alone leaves attribution open |
| Unknown native output | Preserve raw owned streams and settings, distinguish read-only from possible mutation, try an independent supported proof route | A compatible capture or equivalent independent observation | Original receipt remains disputed. Restore only independently proved facts and retain a software defect record |
| Slow recovery | Keep a named wake condition and clock domain. Continue other compatible work | A declared time sample for a transient hypothesis or a relevant state change | Re-admit on recovery, escalate on missed wake, or document the missing outside condition if no internal test remains |

Use early and later observations. For test design, try a return after a different extent, then use 1, 5, 15 and 30 minutes from onset as sample points for an otherwise idle transient. A known longer event such as running firmware, a recovering reader or controller backoff has its own observations. Recheck as soon as the relevant fact changes. For a continuing testable condition, schedule further separated samples under a rate limit. These example times are experimental inputs. They confer no right to issue I/O and no expiry for a pending range.

Every wait must name the changing fact, source, next observation, owner, last change, maximum interval without supervision and action on a missed observation. A wait that expires must wake the coordinator. It cannot close the disk, renew itself without a reason, abandon siblings or authorize new writes. Show actual elapsed time since verified progress. If a worker cannot be shown to have exited, remain visibly contained, keep the lease and prohibit overlapping work. Containment is an alarm and an unresolved job, never forward progress.

### Why retries must never erase failure history

Consider a deliberately unreliable hypothetical reader that independently succeeds half the time. Suppose a naive algorithm accepts the reader as soon as it sees three successive successes, ignoring everything before them. At three attempts the chance of seeing that streak is 12.5%. By ten attempts it is 50.78%, by thirty it is 90.78% and by sixty it is **99.25%**. The reader did not improve.

This is a mathematical counterexample to changing the early break to unlimited retries until a clean streak. It is neither a drive failure estimate nor a measurement of DiskTest's current false PASS rate. The exact calculation tracks the numbers of strings without three successes that end in zero, one or two successes. Start at `(1, 0, 0)` and apply `(a, b, c) = (a + b + c, a, b)` once per observation. The answer is `1 - (a + b + c) / 2**n`. Exhaustive enumeration through length 13 matched this recurrence.

Before a material incident can close, record the recovery hypothesis and required checks **before seeing their results**. Preserve the original failures, recurrence, scope and trends. Distinguish path stabilization, a tool defect, temporary unavailability, successful correction, target-attributed adverse change and unresolved cause. Keep the existing strict same-method proof where applicable. Require a separated challenge after intervening work, and relevant final health. Count a relapse against the incident even if many later hits succeed. A recurrence under unchanged conditions requires a stronger explanation or a different discriminating test. A genuine disqualification cannot be erased by rewriting its evidence. A repeated host symptom cannot become a drive failure by accumulation alone.

Do not require an exact failed component where the evidence cannot name one. For example, report a correlated controller reset and a demonstrated recovery of every affected interval. Do not claim a particular cable was defective without proof. Keep weak historical warnings distinguishable from current hard evidence and site-specific acceptance decisions.

### How hard to continue after a failure

Test the suspected fault more thoroughly. First try to disprove it, then measure its extent and recurrence. An adverse finding increases the demand for independent evidence. It must not automatically veto all later work or turn a protected target into expendable media.

| Operation | Automatic continuation under the approved plan | Prohibited shortcut |
| --- | --- | --- |
| Read or compare | Continue reachable intervals, localize gaps, compare expected data where valid, return after independent work, check the remainder and final health | Claim full coverage from a partial byte count, a SMART pass or a silent reader substitution |
| Settled interrupted full write | Preserve the persisted prefix. Under the existing interruption contract resume only the approved remainder and allowed overlap. Prove persistence and any requested comparison again | Treat every I/O error as a clean interruption, or restart from zero merely for convenience |
| Uncertain write or barrier | Fence possible effects. Reconstruct dispatch, settlement, proven interval and generation. Retry an eligible temporary barrier independently. Continue unaffected work when truly independent | Infer successful writes from zeros already present, mask writeback errors with a later flush or overwrite a disputed comparison |
| Targeted correction | Require the reviewed exact block, current attributable evidence, intent, one-use authorization, independent readback of the expected pattern, persistence, adjacent controls, delayed stability and acceptance of the resulting health state | Turn generic EIO, a provisional FAIL, or an approval for one sample into authority for repeated destructive passes |
| Deterioration or catastrophic loss | Keep testing unaffected areas under surviving authority. Prefer observations that can distinguish host, device and scope. Document inaccessible intervals, the exact reason and attempted controls | Call an untested area defective, issue destructive work to see if a path is alive, or continue after target custody is lost |

For write failures the implementation needs an explicit replay classification. Keep three histories separate. A definitely unlaunched operation may be reconsidered under current approval. A demonstrably settled, repeatable action may be reissued only inside its versioned replay contract. A possible or unknown effect needs reconciliation and must never be blindly repeated. A reissued zero write can change flash wear, remapping and evidence even though the expected logical bytes are the same. [Linux write semantics](https://man7.org/linux/man-pages/man2/write.2.html), [synchronization errors](https://man7.org/linux/man-pages/man2/fsync.2.html) and [volatile cache control](https://docs.kernel.org/block/writeback_cache_control.html) constrain the evidence. [Micron's NAND endurance explanation](https://www.micron.com/about/micron-glossary/solid-state-drives) explains why an SSD can pass and still consume endurance.

Preserve ordinary HDD, HPE full-read default, SSD, preserve-only and specialist rules. The [current correction envelope](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/plan_model.py#L365-L395) is narrower than the general design. It requires, among other things, a specific read plan, ATA or SCSI, validated geometry, tools and a supported evidence path. Do not claim NVMe, full-zero or comparison correction is already covered. If additional write stress is ever supported, bind its exact maximum bytes, addresses, patterns, repeats, expected final state, persistence, verification, health limits and authorization before Start. Evaluate it independently. It is unnecessary for the first continuation fix.

## 4. What a technician should be able to leave running

### Before Start

Show one review of the requested work, destructive scope, real prerequisites, test and recovery capabilities, evidence destination and forecast. Check the target, plan, drive policy, active use, controller relationship, power or thermal information available, immutable identity, operating mode, tool features, workspace, mandatory logs and space for the expected history. Explain an unavailable mandatory capability before the user walks away. Resolve every foreseeable choice up front. A restricted diagnostic run may be useful but cannot be presented as the requested qualification.

Make the normal choice **Auto · finish the approved job**. Give an advanced user explicit conservative limits, Ask or Stop when desired. Show when stepping, a prompt, a strict backend, a site override, an unapproved correction or a required dependency would prevent an unattended job. Display an example of the difference between one full read, persisted zeroing and a full independent comparison. An operator can authorize an explicitly selected stronger test without changing HPE or specialist defaults.

Version settings, CLI and job history together. Retain the old counters for old restricted runs and the comparison harness. New defaults must not reinterpret a saved zero as unlimited, reset an explicit pause, remove a write restriction or infer consent from old settings. If a saved number could equally have been a copied default or an explicit choice, disclose the effective legacy limit and allow a single deliberate migration before starting. Bind the policy version, actual scope, authorized effects, return strategy and applicable limits into the reviewed plan. Never let a change to an integer increase effect authority silently.

### During the shift

The live display should always answer five questions. Which target and step are active? Is the worker transferring, cooling, waiting, reconciling, observing firmware or contained? How much distinct work is proved? What remains unresolved? When and why will the next action run?

> **Investigating · Full read · 4 MiB still unverified**
>
> Three requests failed near 1,536 MiB. Other ranges have verified successfully.
>
> Checking the original connection and current drive health. The missing interval is queued for a later independent read.
>
> Previous failures retained. No corrective write approved. No drive decision yet.

That is proposed copy, not captured terminal output. Show a full-screen status on request and a compact persistent timeline. Preserve the actual commands and exact evidence in the existing private record. A transient message must not imply that a successful subtask closed the job. A delayed return must identify its trigger. Repeated heartbeats with unchanged coverage must not reset the progress clock. Ctrl+C must expose the current actor, pending effects and resume conditions. Explicit cancellation must still work.

An unattended batch needs fault containment. Give every target independent ownership, progress, coverage and mandatory evidence. Observe the shared controller and storage backing without giving one job permission to touch another drive. Use staggered rechecks to avoid a simultaneous retry surge. If a shared path resets, correlate and limit only affected work. Unaffected jobs must progress while the problem is investigated. An old worker, a resumed process and a new invocation must never compete for the same target.

### After a terminal disconnect, crash or reboot

Separate the terminal from the job's authority. A lost display must not become consent. When the existing session remains viable, an approved unattended job should continue without waiting for terminal input. If the launcher or worker actually dies, reconcile the last durable transition, device identity, active processes, generation, controller epoch and journal backing before any further effects. Test actual hangup and login termination on the supported systems. A persistent job cannot be promised solely by ignoring one signal.

Use the [durable sequence and crash cases](CONTINUATION-PLAN.md#7-resume-without-losing-work-or-reusing-stale-authority). A torn intent may represent a real write. Never replenish a consumed one-shot authorization. Do not treat an unchanged serial, path, previous settings or a terminal screenshot as proof of continuity. At a fresh launch, present the smallest safe continuation plan and require fresh authority where the old session cannot provide it. Show the exact reason when historical proof cannot safely be reused. The current settings-only recovery is insufficient for automatic cross-process work.

### At handover

Lead with the number originally requested, admitted, completed with a correct classification, confirmed failed with inaccessible remainder, still making progress, stopped by a rule, externally blocked, cancelled and failed by the application. Give **one exclusive run category per job**, then cross-tabulate drive verdict, coverage and stock eligibility. A target must occur only once in each total. Show the original fault, alternative explanations tested, verified intervals by kind, remaining intervals, recovery and post evidence, last meaningful change and final ownership state. Never ask an operator to run a test still available to the program.

## 5. Implementation sequence and release checks

This extends [C01–C18 and T10-01–42](CONTINUATION-VALIDATION.md). No new production dependency, daemon, distributor or alternative command executor is required by this plan. Preserve the code-owned operation registry, native supervision and independent evidence validation. Make new behaviour replace existing branch decisions instead of wrapping the old executor in a relaunch loop.

| Slice | Change and ownership | Evidence required before advancing |
| --- | --- | --- |
| 1 · Record failures | In the existing recovery tests, introduce a trace oracle with independent truth for drive, transport, tool, watcher and clock. Use the cases below before changing the executor. | Demonstrate premature termination and missing independent coverage on the pinned program. Keep healthy and genuinely adverse twins. Save red traces separately from passing development. |
| 2 · State and time | Separate pending obligations, attempts and timed questions in the proposed pure progress module. Convert `incidents.Budget` to accounting, fairness and explicit restrictions. Add an independent finality check in `evidence_ledger`. | Replay the existing decisions without dispatch. Deliberately leave one eligible action out, one return overdue or one sibling missing. The checker must reject each case. |
| 3 · Read first | Schedule the ordinary remainder, partial intervals, late rechecks, additional faults and conditional long test in `execution_flow`. Preserve compare requirements and generation checks. | Recover the known examples when evidence permits, retain impossible gaps honestly and never use diagnostic-only reads as proof of a different operation. |
| 4 · Failure attribution | Replace global execution vetoes for routine path or medium findings with explicit permitted actions. Keep hard safety gates. Give every finding and closure a cause ID. | Correct adverse result plus maximum safe coverage. Force a path recovery and a real device failure together. No hidden media failure and no host-only device condemnation. |
| 5 · Durable effects | In `job_history`, `journal`, `dispatch`, `local_remedy` and the existing supervisor, prove intent, known prior effect, settlement, generation, persistence and restart behaviour. | No new unattended mutation before this work. Inject failure at every transition. No duplicate writes, barrier bypass, lost custody or false completion. |
| 6 · Full procedure | Apply the coordinator to [all fourteen operations](CONTINUATION-PLAN.md#6-all-fourteen-registered-operations), including failed preflight, post, unsupported routes and terminal delivery. | Each operation gets a normal, recoverable, persistent and unsafe case where applicable. A skipped obligation must be independently explained. |
| 7 · Operator and delivery | Update plan review, old settings, display, machine result, history, export, documentation, installed commands and installer transitions together. | Same outcomes and scope across source, ZIP, pyz and managed invocation. Test old saved settings, relocation, no terminal, mixed privileges, full log storage and fresh and upgraded installations. |
| 8 · Qualification | Rebuild the exact reviewed candidate, check every test below and the prior full suite, review G1–G9 independently, seal separately and verify before candidate publication. | Publication remains from the guarded dev candidate route. Workshop and operator qualification follow RC delivery and precede stable. Preserve all old tags and main. |

### New acceptance cases

| ID | Independent challenge | Required result |
| --- | --- | --- |
| U01 | Generic read fails 3, 12, 36 or 96 times, then succeeds under independently supplied evidence of recovery. Pair each with permanent loss and a false healthy report. | Keep all compatible work moving. Do not decide on hit count. Where the recovery event genuinely occurs and proof completes, reach a recovered PASS without a prompt. |
| U02 | Same observable prefix, different hidden causes. Delay stabilization until just before, exactly at and just after 900 and 1,800 s. Then use 31 min, 3 h and a later shift. | Before a distinguishing observation the decisions must be identical. A deferred interval stays reachable when the cause clears. No simulator-only knowledge. |
| U03 | Open the 32nd, 33rd, 64th and 65th disjoint regions, plus overlaps, 1,024 checkpoints and a final partial interval. | No collateral denial, lost return, starvation, duplicate credit or address overflow. Bound memory using an indexed durable queue and coalesced intervals, preserving evidence IDs. |
| U04 | Slow but steadily advancing remainder that needs more than 600 s. Pair a quiet worker, a repeating progress line, a dead observer and a wedged kernel task. | Progress continues under the correct transfer clock. Detect stalled actors, preserve custody and expose containment. No duplicate replacement. |
| U05 | Immediate clean streak followed by relapse, repeated clean streaks during chronic intermittency, cached repeats and a successful rewrite with deteriorating health. | No acceptance through selective sampling, no inference of remapping, and no erasure of a disqualifying trend. |
| U06 | Localized bad area with readable neighbours and late second failure. Supply current disqualifying evidence, an old stale entry, a wrong-device entry and a controller-only twin. | Finish reachable work and take final observations where permitted. Fail only the disqualified drive. Confirmed failed ranges remain visibly distinct from verified successful ones. |
| U07 | Inject errors across the write, persistence, independent comparison and job-record boundaries. Include the historical 208 GiB prefix with a 92 MiB progress report in the next request. | Keep proven prior work. Reissue solely under the applicable contract. Never trust the 92 MiB as completed or substitute a read for write proof. |
| U08 | Eight authorized targets at once. One controller resets under several jobs, a separate target is slow, one has a verified defect, another recovers, and the rest are controls. Repeat with aliases and a replacement. | Independent progress, one owner per target, no cross-credit, no simultaneous retry surge, prompt-free completion wherever possible. A replacement is fenced even after admission. |
| U09 | Disconnect the terminal, rotate or fill the evidence volume, interrupt at every transition, kill a child or coordinator, restart with a stale job and a reused path. | No stranded prompt, fabricated PASS, duplicate effect or inherited old authority. Log any unavoidable intervention and preserve the smallest exact restart boundary. |
| U10 | Re-run the [51 named scenarios](CONTINUATION-VALIDATION.md#1-redesign-the-existing-scenario-tests) with a recoverable twin and a disqualifying or unsafe twin per applicable case, including all 21 old HOLD labels. | Verify the ordered actions, forbidden effects, retained work and actual reason for completion independently of the display label. A correct refusal on an impossible fixture can pass a guard test but must never count as a completed qualification. |
| U11 | Unknown, conflicting and missing native fields, old helper versions and alternate reader output, including a helper claiming a write in a read-only job. | Preserve raw sources, isolate the helper and use an approved equivalent where the original effect is known. Never accept disputed effects. Turn every newly uncovered class into a regression case. |
| U12 | Twelve-hour shift and 63-hour weekend under a virtual clock, then real elapsed software soak on isolated disposable fixtures. Include partitions, free-space pressure, multiple process lifetimes, wall-clock changes and last-minute recovery. | Verify wake times, no busy spinning, bounded memory and record growth, absence of silent stalls and a complete handover. Keep simulated, elapsed software and physical results separate. |

### Independent scoring

Freeze the truth model before running each test. For every case specify what evidence the program may observe, relevant event times, which actions are permitted, completion obligations, known drive condition if available, expected intervention and forbidden effects. Hide the future script. Use known-good drives behind broken paths and failing drives behind good paths. Cross these with genuine simultaneous faults. Record ground truth independent of the program. An unlabelled workshop report is a useful failure shape, never a good/bad label.

Require zero false acceptances, zero false drive failures, zero dropped confirmed failures, zero inappropriate stops and zero premature endings in the labelled acceptance matrix. Require zero human interventions for the recoverable unattended fixtures. For each batch publish the counts against all requested and all admitted jobs, including every missing result. Separately report false acceptance among known adverse drives, false failure among known-good drives, completion among resolvable jobs, full coverage among applicable jobs, time blocked by category, number of automatic recoveries, maximum delay to revisit, repeated bytes and additional writes. If a denominator is empty, report it as unavailable. Never reward a lower HOLD count achieved by refusing admission, changing scope, waiting indefinitely or weakening the classifier.

Every unexpected unresolved case gets a private investigation record. Identify the earliest point where the correct action was still available, reconstruct what the operator had to do and turn any safe repeatable step into a registered procedure action with a negative control. If an external action was essential, record the exact missing capability and automate detection and continuation after it returns. Reconcile the list before release. A few clean shifts cannot establish a zero field error rate.

## 6. Reproduction and new baseline measurements

Use the [exact source](https://github.com/Julesc013/disktest/tree/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1) and Python 3.12.16. No native command is required. The [existing test probe](../../../tests/probe_rc10_continuation.py) uses the actual simulation session, plan builder and executor. Its subprocess guard and simulation assertion apply. These characterize the old code. Never make these HOLD labels the acceptance target for the new design.

### Six failure sequences at every available round setting

Three drive fixtures × two error mechanisms × six schedules × eleven round allowances = **396 simulated runs**. At the original ten rounds the HPE HDD on either signal and both SSDs with an explicit I/O error used the same number of rounds. A short SSD transfer lacked a localizable address, so the recheck covered a different scope. A smaller number of rounds can therefore cost more bytes.

| Script | First allowance yielding PASS, localized cases | First allowance yielding PASS, SSD short cases | What happens at ten rounds |
| --- | ---: | ---: | --- |
| F | 5 | 3 | FSSS observed |
| FF | 6 | 4 | FFSSS observed |
| FFF | None | None | Stops on FFF after four or two rounds |
| FSSF | None | None | Stops on FSSF after five or three rounds |
| FSFSF | None | None | Stops on FSFSF after six or four rounds |
| FSSSF | 5 | 3 | FSSS observed, later F unreached |

```sh
PYTHONPATH=tests:. python3 -B - <<'PY'
from probe_rc10_continuation import SCENARIOS, observe
for drive in SCENARIOS:
    for cause in ("EIO", "short"):
        for script in ("F", "FF", "FFF", "FSSF", "FSFSF", "FSSSF"):
            rows = [observe(drive, script, cause, fault_rounds=i) for i in range(11)]
            print(drive, cause, script, [i for i, row in enumerate(rows)
                  if row["disposition"] == "pass"], rows[-1]["observed_hits"],
                  rows[-1]["incidents"][0]["rounds"])
PY
```

### Eight jobs at a time

Three repetitions with eight distinct Python processes per repetition. All eight crossed a common start barrier. For each repetition the latest start preceded the earliest finish. All 24 simulator sessions returned. Their drive, script, observed hits, classification and post status matched by position across all repetitions. These are intentionally selected cases, without a physical controller, lock contention, installed UI, live logging or prolonged elapsed time. The shared-controller and elapsed tests remain open.

| Position | Simulated case | Current label | Post complete | Outstanding question |
| --- | --- | --- | --- | --- |
| 1 | `sata-hdd` | PASS | Yes | Healthy persisted-write control |
| 2 | `write-resume` | PASS | Yes | Positive settled-interruption control |
| 3 | HPE HDD, FFF | HOLD | Yes | Why was the missing region never revisited? |
| 4 | SATA SSD, FSSF | HOLD | No | Why was valid surrounding work withheld? |
| 5 | NVMe SSD, FSSSF | PASS | Yes | Would a separated challenge expose recurrence? |
| 6 | `crc-error` | HOLD | Yes | Can the connection recover without repeating the full write? |
| 7 | `medium-error` | FAIL | No | What was still reachable and why did post not complete? |
| 8 | `write-growing-fault` | FAIL | No | Which adverse and path findings are independently supported? |

The batch produced three PASS, two FAIL and three HOLD labels each time. It cannot be scored as five correct classifications without an independently defined truth and action oracle. In particular the tester cannot observe a scheduled future failure until it asks the question. The following compact reproduction uses a Linux process pool with the same cases, start barrier, session functions and overlap check. The original measurement used explicitly spawned processes and a result queue. I ran the pool reproduction as a separate cross-check. All three additional batches overlapped and matched the first three.

```sh
PYTHONPATH=tests:. python3 -B - <<'PY'
from multiprocessing import get_context
from time import monotonic_ns
from unittest.mock import patch
from probe_rc10_continuation import observe, session

cases = [("sata-hdd", ""), ("write-resume", ""), ("hpe-hdd", "FFF"),
         ("sata-ssd", "FSSF"), ("nvme-ssd", "FSSSF"), ("crc-error", ""),
         ("medium-error", ""), ("write-growing-fault", "")]
ctx = get_context("fork")

def run(case):
    drive, script = case
    barrier.wait(90)
    start = monotonic_ns()
    with patch("subprocess.Popen", side_effect=AssertionError("No native tools")):
        if script:
            row = observe(drive, script, "EIO")
            result = row["disposition"], row["post_completed"], row["observed_hits"]
        else:
            out, runner, _, _ = session(drive)
            assert runner.simulated and not out.internal_errors
            result = out.disposition, "post" in out.completed, ""
    return case, result, start, monotonic_ns()

for _ in range(3):
    barrier = ctx.Barrier(len(cases))
    with ctx.Pool(len(cases)) as pool:
        rows = pool.map_async(run, cases, chunksize=1).get(timeout=180)
    print([r[:2] for r in rows])
    print("Overlapped", max(r[2] for r in rows) < min(r[3] for r in rows))
PY
```

### Changing the exposed controls did not move the result

I replayed all 256 eight-hit schedules for each of three drives and two signals under three configurations, **4,608 executions of 1,536 distinct input schedules**. They produced 66 different combinations of device, signal and observed hit pattern per configuration. The scripts use the same suspect address and the same approved simulator session as the [original audit](CONTINUATION-AUDIT.md#exhaustive-eight-request-input-sweep). Each configuration ran in its own process.

| Auto configuration | Inputs | PASS | HOLD | Changed probe records versus default |
| --- | ---: | ---: | ---: | ---: |
| Default | 1,536 | 936 | 600 | Reference |
| Only `retries=0` | 1,536 | 936 | 600 | 0 |
| `retries=5` and all five `fault_*` settings at their maximum | 1,536 | 936 | 600 | 0 |

After normalizing only the input `options` field to an empty object, the ordered JSON Lines streams were byte-identical. Each SHA-256 was `3cc61167074e549d28b24e8623740c8059db2ab5b180a2ddab027fc957e60569`. This includes reached hits, attempted read ranges, current read-stage proof, incident counters, post status, missing steps, media flag, disposition and exit. It does not cover every internal log entry. None of these runs spent an incident write. The short simulator runs do not test elapsed performance or the maximum time available on a real disk.

Of the 768 scripts starting with a fault in each configuration, 168 passed and 600 held. Of those held, 288 retained a 4 MiB gap and completed post, and 312 retained no current main-read bytes and lacked post. For 42 held inputs every remaining scripted hit would succeed. For 150 recovered passes an unobserved recurrence remained in the script. These observations support both persistent follow-up and a stronger challenge to apparent recovery. They cannot establish false-positive or false-negative rates.

This also exposes a presentation defect. [The current setting](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/settings.py#L98-L99) says zero forbids repeats. The [fault-observation exception](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/recovery_control.py#L228-L245) can still repeat identical range confirmations. The interrupted-work controls above prove that this setting has an effect elsewhere. Explain scope in the review, settings, CLI help and migration tests. Never advertise a lifetime retry count as a way to finish the disk.

```sh
PYTHONPATH=tests:. python3 -B - <<'PY'
import collections, hashlib, itertools, json
from probe_rc10_continuation import SCENARIOS, observe
from disktest_core import incidents

for options in ({}, {"retries": 0}, dict(incidents.LIMITS, retries=5)):
    sha = hashlib.sha256()
    counts = collections.Counter()
    for drive, signal in itertools.product(SCENARIOS, ("EIO", "short")):
        for bits in itertools.product("SF", repeat=8):
            row = observe(drive, "".join(bits), signal, **options)
            counts[row["disposition"]] += 1
            row["options"] = {}
            sha.update((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
    print(options, counts, sha.hexdigest())
PY
```

To reproduce the deadline and region findings without waiting, inject the monotonic clock used by the existing accounting class.

```sh
python3 -B - <<'PY'
from disktest_core import incidents, models
for options in ({}, incidents.LIMITS):
    t = [0]
    budget = incidents.Budget(models.Config(**options), clock=lambda: t[0])
    first = budget.incident("epoch", 0, 4096, 2**30)
    with budget.investigation(first):
        budget.charge(first)
        budget.request(first, 600)
        t[0] += 1
    for t[0] in (899, 900, 1799, 1800, 3600, 43200, 226800):
        print(t[0], budget.remaining(first), budget.available(first), budget.total)
    budget = incidents.Budget(models.Config(**options), clock=lambda: 0)
    limit = budget.limits["fault_regions"]
    for n in range(1, limit + 2):
        current = budget.incident("epoch", 4096 * (n - 1), 4096, 2**30)
        if n == 1:
            first = current
        if n >= limit:
            print(n, budget.available(current), budget.available(first))
PY
```

### What would change the release decision?

Show the corrected code finishing the recoverable twins without human intervention and rejecting the adverse twins for the right reasons. Show the actual sequence, attempted and certified ranges, diagnostic attribution, forbidden-effect checks and reaction to loss of custody. Reconcile every unclassified job. Repeat on the packaged integrated candidate before publishing. The existing green workflow cannot supply that evidence for new behaviour. Keep the [development checkpoint](../../WORK_0.9.0.md) current.
