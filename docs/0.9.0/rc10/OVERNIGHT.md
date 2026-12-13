# DiskTest RC10 · What ends an unattended job?

**Engineering review and proposed requirements · 13 December 2026 AEDT.** This is a planning record for the unpublished candidate. The [reviewed implementation](https://github.com/Julesc013/disktest/tree/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1) still has the limits below. The experiments use the existing simulated executor or its accounting class. No real drive was accessed. Keep the [earlier scheduling audit](CONTINUATION-AUDIT.md) for its original observations.

**Recommendation.** Remove lifetime attempt counts as the default reason for abandoning a recoverable read or a safe continuation. Make ordinary coverage the responsibility of the whole job. Keep deadlines on individual workers, rate limits on repeated questions and explicit limits on effects. When one attempt ends, DiskTest must decide what to do next for the same job. It owes the operator a completed procedure, a substantiated drive failure, or a specific account of why it could not do its job. Count the last case as an unsuccessful job even when refusing to guess was correct.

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

**Source map.** [Configuration](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/disktest_core/models.py#L129-L152) · [settings and help](../../../disktest_core/settings.py#L90-L104) · [accounting](../../../disktest_core/incidents.py#L9-L99) · [route types](../../../disktest_core/dispatch.py#L12-L25) · [admission](../../../disktest_core/recovery_control.py#L96-L132) · [repeat dispatch](../../../disktest_core/recovery_control.py#L195-L253) · [conditional scope](../../../disktest_core/plan_model.py#L365-L395) · [one-shot enforcement](../../../disktest_core/local_remedy.py#L253-L341).

### Why ten rounds can stop after two failed rechecks

The [read handler](https://github.com/Julesc013/disktest/blob/4bffa91be1f3d604ea84f6f6e0abb76a90a07ef1/disktest_core/execution_flow.py#L1373-L1439) wants two consecutive good local checks before verifying the rest. It breaks after two failed local checks **in total**. An intervening success clears neither failure. A distinct final check occurs after the remaining parts of the failed request. Failure there returns immediately. A conditional correction has separate eligibility. Otherwise the [disjoint-read path](../../../disktest_core/execution_flow.py#L1293-L1328) may test the sides without scheduling the missing centre again.

For the HPE fixture with a localizable error, F means the next read touching the suspect address fails. S means it succeeds. Other reads do not consume a letter. Unspecified subsequent hits succeed. The normal read failed before round one.

| Input | What the handler spends | Current result at defaults |
| --- | --- | --- |
| F | Two local successes, two surrounding reads, one later success | Five rounds, PASS |
| FF | One failed local check, two local successes, two surrounding reads, one later success | Six rounds, PASS |
| FFF | Two failed local checks, two surrounding reads | Four rounds, HOLD with 4 MiB missing. The fourth hit is never requested. |
| FSSF | Two local successes, two surrounding reads, failed later check | Five rounds, HOLD. The surrounding successes have no accepted read-stage coverage on this path. |
| FSSSF | Same observations as F | Five rounds, PASS. The later scripted error is unobserved. This tests the limits of sampling. |

There are more independent exits. [Optional syntax fallback](../../../disktest_core/execution_flow.py#L722-L757) considers at most two iterations. [Terminal diagnostic reads](../../../disktest_core/execution_flow.py#L2548-L2603) normally request two attempts for a single selected window, subject to admission. A successful observation there does not send the procedure back to the missing step. [Assessment](../../../disktest_core/evidence_ledger.py#L893-L935) can map a flag or unmet fact to HOLD without checking for available work. Increasing the integer in one loop cannot repair any of these other exits.

### Which clock is running?

| Clock | Present behaviour | Consequence for the redesign |
| --- | --- | --- |
| Ordinary transfer | [Automatic deadline](../../../disktest_core/execution_flow.py#L640-L650) uses transfer size at 1 MiB/s plus 600 s, bounded to 600 s through seven days unless overridden. The [checkpoint builder](../../../disktest_core/command_builders.py#L37-L45) ordinarily uses 16 GiB chunks and caps the number at 1,024. | A normal multi-hour scan can continue past the fault budget. Report progress on the actual child and the job separately. |
| Incident read | [Additional read](../../../disktest_core/execution_flow.py#L1265-L1274) gets at most 600 s, reduced to the remaining allowance. The round is charged before dispatch. | A large healthy remainder inherits the suspect interval's short clock. For example, 16 GiB at 20 MiB/s takes 819.2 s before overhead. Size or schedule healthy rework independently. |
| Transfer watchdog | [Native supervisor](../../../disktest_core/command_runner.py#L954-L969) uses a 300 s default with a reporting-interval floor when progress reporting applies. Quiet commands have separate deadlines. | Check the worker, controller and last meaningful byte movement. Settlement and fresh admission precede any replacement. |
| Reader contention | [Reader wait](../../../disktest_core/storage_state.py#L496-L531) defaults to 30 s per event, 600 s cumulative between qualifying advances and two clear observations. | Keep the exclusion rule. A temporary reader can be re-evaluated later. Never override a live writer. |
| Heat and firmware | The optional temperature threshold defaults off. [Cooling](../../../disktest_core/execution_flow.py#L456-L505) has 900 s by default when applicable. [Automatic self-test wait](../../../disktest_core/disk_health.py#L1055-L1075) uses four hours without an estimate and otherwise considers the estimate up to seven days. | Separate a user threshold, a device warning and a mandatory safety rule. Renew observation of the original firmware activity without starting a competing test. |

### New counterexamples

Python 3.12.16, reviewed source above. The following controls isolate separate mechanisms. They do not model a physical failure or validate a revised implementation.

1. **A control that changes something.** With `retries` set to 0, 1, 2 and 5, both `read-resume` and `write-resume` were interrupted at zero and passed after exactly one replacement in the other three runs. At zero the write retained 16 GiB of persisted coverage. That supports keeping checkpoint recovery for proven interruptions.
2. **A control that changes effort without finishing the job.** For `write-local-fault` the same values produced one, two, two and two diagnostic dd reads. All four ended in HOLD CONNECTION. All four `flush-error` runs also held. Neither a read nor a retry setting supplies a missing write or a failed persistence acknowledgement.
3. **Lost return opportunity.** With an injected monotonic clock, charge one read and spend one second inside the investigation. Leave it, advance to 899 s and one second remains. At 900 s the incident is unavailable even though only one second counted toward the two-hour total. With maximum settings it expires at 1,800 s. A revisit after an hour is already too late at either setting.
4. **One extra region affects all regions.** With the clock fixed, open adjacent, non-overlapping 4 KiB ranges in the same epoch. At 32 regions the first and last are available. On opening number 33 both are unavailable. The maximum reproduces at 64 and 65. This is a test of the actual budget class. The current procedure may stop earlier. A future work queue must survive this boundary without losing the first gap.

The previous plan proposed retaining the old ceilings for an initial comparison. Retain them only to reproduce this baseline and to honour explicitly restricted jobs. They are unsuitable as the default completion policy for unattended work.

## 2. The missing requirement is completion, including on a failing drive

A qualifying run has two independent questions. **What could the drive actually do?** and **Did DiskTest complete the requested work?** A real drive failure can coexist with incomplete execution. An interrupted job can have useful coverage. A drive with a malfunctioning controller can remain unclassified even when every local option has been tried. Show all three facts separately. Include the intended-system or return-to-stock rule alongside them.

I checked eleven simulated sessions against the same source using the stage ledger. The three existing drive-FAIL fixtures all lack a completed `post` stage. Merely obtaining the expected failure label misses this distinction.

| Case | What happened in the executor | What the new tests must establish |
| --- | --- | --- |
| `medium-error` | Read stage stopped, zero accepted bytes in the main read stage. Earlier samples and metadata steps completed. | Capture current medium evidence, test its attribution, localize and account for remaining readable ranges. Determine whether the drive can complete the rest and collect fresh final evidence. |
| `ata-pending` | Failure before a completed stage. No full zero write. | Distinguish a disqualifying baseline from a stale counter. Record whether admission occurred. Complete every permitted diagnostic. Never start a forbidden write to improve a coverage statistic. |
| `write-growing-fault` | Media and path flags both set. Zero stage stopped, no current full-zero-stage persistence credit. | Preserve both findings. Prove what changed, test the path independently and account for all still-safe work. A genuine disqualification survives a recovered path. |
| `write-local-fault` | A connection hold with no persisted zero-stage bytes. | Separate uncertain write effect, possible host issue and device condition. A diagnostic read cannot complete the original write. |
| `crc-error` and `nvme-temperature` | The full zero persistence or read respectively was credited and post completed. The job still held. | Reopen just the path or warning question, wait where appropriate, revalidate affected evidence, refresh post and finish. No default full-disk restart. |
| `diagnostic-command-gap` and `identity-change` | Missing evidence before any stage completed in the first. Identity stop during preparation in the second. | Move foreseeable omissions before Start. Always fence genuine replacement, even after admission. |
| `sata-hdd`, `hpe-hdd` and `sata-ssd` | The first proved its full persisted zero write. The others proved the full main read. All three passed. | Leave healthy plans alone. Make the scope explicit. A persisted zero write does not also prove full readback. |

All these simulated devices are 2,147,484,160 bytes. Zero stage credit means no accepted proof for that particular stage and proof kind. It says nothing about bytes that may already have been touched. The fixtures are small and some simulate failure by matching command shape. [For example](../../../disktest_core/simulation.py#L301-L366), the medium-error case can fail a fio request and a whole-device dd request differently. A changed request size can appear to fix a fixture without fixing anything. New faults must follow a physical hypothesis, target, time and range across tools, request sizes and process restarts.

### Revised public contract

This section replaces the proposed terminal HOLD in the [first continuation design](CONTINUATION-PLAN.md), its suggestion that the program may abandon useful coverage once the drive has failed, and any conflicting scoring in the [first validation plan](CONTINUATION-VALIDATION.md). Keep the fourteen stage contracts, authority checks and existing observations. The fields below are a proposed schema, not current CLI output.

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

**No drive verdict.** When both a healthy drive behind a dead controller and a dead drive behind a healthy controller would produce the same observations, no classifier can reliably choose PASS or FAIL. Try every approved way to distinguish them. If the only possible change is a physically independent path and none is available, record exactly that external dependency. A software bug, unhandled input or lost mandatory journal is an execution failure. A confirmed quit is cancellation. None is a third kind of drive. Never rebrand old HOLD as STOP, leave the job silently waiting forever or remove it from the denominator.

Keep the [legacy exit mapping](../../../disktest_core/result_model.py#L120-L138) available during migration and publish a versioned structured result before changing consumers. Exit 2 currently conflates unsafe stop and drive failure. Exit 3 cannot indicate a qualified drive. An unresolved job needs a nonzero process status, a named failure owner, preserved intervals and the smallest missing external change. An old export may still spell that HOLD. The new supervisor must treat it as a failed completion and open a review record. Require an explicit mapping test for every legacy label and every display, log, machine and installed entry path.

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

The [current executor](../../../disktest_core/execution_flow.py#L2248-L2377) walks the stage list once. [Independent continuation](../../../disktest_core/execution_flow.py#L2072-L2093) admits a narrow capability rejection and explicitly declines media and path flags. This prevents a true adverse finding from being investigated under an appropriate narrower scope. Simply deleting those guards would also admit unsafe actions.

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

Preserve ordinary HDD, HPE full-read default, SSD, preserve-only and specialist rules. The [current correction envelope](../../../disktest_core/plan_model.py#L365-L395) is narrower than the general design. It requires, among other things, a specific read plan, ATA or SCSI, validated geometry, tools and a supported evidence path. Do not claim NVMe, full-zero or comparison correction is already covered. If additional write stress is ever supported, bind its exact maximum bytes, addresses, patterns, repeats, expected final state, persistence, verification, health limits and authorization before Start. Evaluate it independently. It is unnecessary for the first continuation fix.
