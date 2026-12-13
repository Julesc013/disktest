# DiskTest RC10 · Finish the investigation before deciding

**Design detail for the [unified specification](README.md).** This document describes the proposed coordinator and the fourteen stage contracts. Apply the unified result, stability, final health and concurrency requirements to every route. See the [observed failures](CONTINUATION-AUDIT.md#final-health-and-shared-load) and [implementation order](README.md#implementation-and-release-order).

**Release decision.** Keep RC10 in development. A successfully tested incomplete result proves that the program refused false credit. It does not prove that the investigation was complete. Before publication, demonstrate correct continuation as well as safe rejection. Keep the real workshop trial after the candidate and before stable. Preserve main, prior packages and the current open readiness register.

[Implementation sequence, 51-case review and release criteria](CONTINUATION-VALIDATION.md) · [Eight-request sweep](CONTINUATION-AUDIT.md#exhaustive-eight-request-input-sweep) · [Prior software qualification](QUALIFICATION-a508242.md)

**Overnight revision.** Apply the [source limits, revised result contract and long-running tests](OVERNIGHT.md) alongside this design. Score classification and completion independently. The owner requires continued safe work even on drives with adverse findings. Old settings are baseline evidence. No new runtime default has been shipped.

## 1. Operator contract

The operator should start one authorized job, leave it running, and normally return to a supported decision. When a fault occurs the program owns the follow-up. If a test fails, establish what actually ran, where it ran, what it proved and what questions remain. Look for a shared or external cause, test independent areas, revisit suspect ones, perform only approved corrections, verify their effects, complete the remaining procedure and reassess. All of these activities are part of the same job.

A single decision question governs finality. **Is there a safe, authorized action or bounded wait that can still change the evidence, complete an obligation or safely settle the job?** If yes, keep working. If no, retain the reason for each blocked route. The fact that the default command failed, a counter reached two or a particular handler returned is never sufficient by itself.

### Distinguish what the operator needs to know

| Question | Internal representation | Operator meaning |
| --- | --- | --- |
| What is happening now? | Session phase and current action | Testing, investigating, waiting for recovery, verifying, paused, settling a worker, finalizing or awaiting a specific external prerequisite. No drive verdict while work remains. |
| What is known about the drive? | Observations and cause-specific findings | A current media fault, a suspected link problem, a verified recovery, a disputed report or no fault observed under the applied tests. |
| What did the requested procedure establish? | Required, optional and conditional obligations, each with its own proof | Exact coverage by kind, remaining gaps, persistence, cleanup and health. A successful diagnostic read is never a successful write or comparison. |
| May this drive return to service? | Reviewed acceptance rule, intended system and unresolved conditions | A technical result, any site restriction and a release-to-stock decision are explicit. A local success must not bypass specialist or company acceptance. |
| Did DiskTest operate reliably? | Custody, audit integrity, persistence and session health | A failed journal, exception or broken tool belongs to the software or host unless independent evidence also establishes a drive fault. |

One final card, one canonical assessment, one exit mapping. Retain the other facts even when more than one condition applies. An operator must be able to see both a confirmed media failure and a later identity loss. An unsafe environment cannot turn a known failure into an apparently healthy drive.

### Proposed disposition rules

Use the [single outcome contract](README.md#outcome-contract) for every execution path. A pending question, waiting worker or containment is an active state. A cancelled or unclassified job counts against unattended completion. Keep a confirmed failure alongside later constraints or software errors. Emit the terminal decision only after the [final health requirement](README.md#final-health-is-a-completion-requirement) and mandatory closure have been reconciled. Preserve legacy process semantics during migration, including 130 on deliberate cancellation. Publish a versioned structured result before changing consumers.

### Limits of certainty

The program can be certain a specific command failed or a clearly specified procedure passed. It cannot always distinguish a drive defect from a controller fault when both produce the same observations. Report the strongest supported claim and the remaining alternatives. For example, “Three reads failed on controller A. Two other drives reset in the same interval. The controller path is suspect. The affected range passed after the path stabilized. No new drive errors were observed.” This is more useful than inventing an exact cable diagnosis.

Further testing of deteriorating media can destroy evidence, change its state or monopolize a failing shared path. Continue with useful checks, including disjoint work and delayed rechecks. A drive that appears dead still requires proof of target identity and a functioning test path. No response alone cannot establish a dead drive. Neither elapsed time nor a demand for a binary answer makes an ambiguous case a FAIL.

## 2. Proposed control flow

Replace the one-way stage walk with one procedure coordinator inside the existing execution owner. Compile the reviewed step list to obligations once. Ordinary healthy execution follows the same order and commands. After each settled receipt, choose the next admissible action using the complete current job state. Recovery never starts a nested procedure. Reporting never launches work.

```mermaid
flowchart TD
  A["Bind target, plan and authority"] --> B["List open obligations and incidents"]
  B --> C{"Worker settled and evidence usable?"}
  C -->|No| D["Contain, settle or reconcile"]
  D --> B
  C -->|Yes| E{"Safe useful action available?"}
  E -->|Yes| F["Reserve, revalidate and dispatch one action"]
  F --> G["Settle worker and record exact receipt"]
  G --> H["Update causes, proof and remaining ranges"]
  H --> B
  E -->|Wait due| I["Wait for a named change with a deadline"]
  I --> B
  E -->|None| J["Audit blocked alternatives and final state"]
  J -->|Missing action| B
  J -->|Complete| K["Commit evidence and publish one result"]
```

The containment loop has a separate supervisor clock. A deadline triggers escalation, reporting and a prohibition on new effects. It never converts an unknown worker to “exited”. The cancellation path enters settlement directly and bypasses discretionary recovery. If a mandatory record cannot be committed, deliver an execution-error receipt where possible and withhold acceptance.

### One owner per decision

| Existing source | Keep | Proposed change |
| --- | --- | --- |
| [operation_catalog.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/operation_catalog.py), [plan_model.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/plan_model.py), [settings.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/settings.py) | Code-owned operation registry, effect classes, plan validation and explicit selections. | Add typed proof requirements and permitted recovery families by operation. Bind authorized intervals, optional changes and limits into the approved digest. Never interpret configuration as commands. |
| [execution_flow.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py) | Execution instance, handler implementations, current target pins, live guards and session lifecycle. | Extract a small iterative scheduler. A stage attempt returns evidence and remaining work. Move scheduling decisions out of exception handlers. Maintain only one issuer of native commands. |
| Proposed `execution/selector.py` | New pure Python component only if it removes decision branches from the executor. | Derive pending actions, prerequisites, due times, priorities and rejected alternatives from immutable state. No device handles, shell strings, UI calls or authority. Support deterministic replay with an injected clock. |
| [incidents.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/incidents.py) and [surface_recovery.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/surface_recovery.py) | Budgets, strict extent parsing, native-mode classification, aligned read builders and validated candidate locations. | Model linked causes, range subdivisions, evidence generations, failed confirmations, deferred returns, next discriminating question and stop reasons. Decouple a cause from the command that happened to reveal it. |
| [recovery_control.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/recovery_control.py) and [dispatch.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/dispatch.py) | Existing route owner, reservations, approval modes and attributable dispatch receipts. | Require an action identity, proof goal, attempted alternatives, change since the last attempt, effective budget and scope. New command IDs cannot reset a logical question's budget. |
| [command_runner.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_runner.py), [process_supervision.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/process_supervision.py), [ownership_locks.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/ownership_locks.py) | Exclusive custody, observer settlement, descriptor binding and child supervision. | Expose typed worker states and progress deadlines to the coordinator. Retain the existing supervisor until fault tests protect all transitions. Do not add a second process supervisor. |
| [command_output.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_output.py), [command_contracts.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_contracts.py) | One native parser and strict command contracts for normal, failed and fallback paths. | Separate incomplete capture, malformed data, a reliable short count, explicit media, path and execution failure. Preserve conflicting signals together. Never credit an untrustworthy receipt. |
| [local_remedy.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/local_remedy.py) | Existing narrow conditional correction and independent closure validation. | Return explicit reasons for ineligibility. A refusal blocks that effect only. Keep all current protections and one attempted correction per eligible incident. |
| [evidence_ledger.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/evidence_ledger.py) and [completion_checks.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/completion_checks.py) | Sole authority to credit ranges and close findings. | Accept individually proved independent subranges without waiting for every other range to succeed. Validate stability, terminal completeness, exhaustion and adverse findings independently of the scheduler. Match closures by IDs, never prose. |
| [job_history.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/job_history.py), [journal.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/journal.py) and [engine.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/engine.py) | Off-target history, mandatory Debug evidence, separate optional output and prior settings recovery. | Persist intent, settlement, proof, invalidation and action eligibility. Reconcile interrupted jobs without inheriting permissions. Delay public results until mandatory close succeeds. |
| [result_model.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/result_model.py), [reporting.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/reporting.py), [terminal_ui.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/terminal_ui.py) and [transcript.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/transcript.py) | One assessment shared with machine output and independent projections of the same event stream. | Show progress, pending work, hypotheses and gaps while active. Render the next action from the coordinator. Render an external request only if the coordinator has actually exhausted that question. |

### Integration handoff

Use the [unified register](README.md#acceptance-register) for status and the [architecture map](../../ARCHITECTURE.md#target-layout) for destinations. The table assigns responsibilities to work areas. Branch names and an open row are proposals, not proof that anyone has claimed the work. Reconcile with the current dev tip and outstanding work refs at each handoff. Compare actual diffs and ancestry. Preserve a newer fix even when it invalidates an assumption in this document.

| Area | First owned change | Consumers and merge boundary |
| --- | --- | --- |
| Procedure and intake | Record T10-44, 57, 51–53 witnesses in the [specified order](README.md#implementation-and-release-order). Replace selective restore rules with one effective selection record, then compile a frozen plan containing all fourteen rows and their applicability. | Review, history and execution receive one plan ID. The integration owner handles shared edits to `engine`, `models`, `execution_flow` and the registry. No independent edits to their main loops. |
| Progress and proof | Define the attempt transitions, accepted proof events, invalidation and final observation reference. Implement the pure selector in shadow mode. Provide independent expectations for a failed window, a deferred sibling and late work after post. | The proof reviewer derives expected intervals and missing work directly from the reviewed plan and raw receipts. Reject a shadow request that would have widened an effect. Only one live issuer may act. |
| Native execution and storage | Preserve the supervisor and leases. Specify the lifecycle of reservation, durable intent, launch, settlement, effect accounting, proof, close and final commit. Retain a distinct unknown-effect state. | Reconcile journal, history and status before enabling new effects. Coordinate the sole result commit with the integration owner. Keep verification independent of the issuer. |
| Presentation and diagnosis | Project a decision trace and a pending-work view. Capture the two mandatory close failures, advisory temperature, cancellation, timeouts and corrected results across terminal and JSON. | Readers accept the common event schema. They cannot run the planner or propose hardware actions. No public stock authorisation before commit. |
| Layout, tools and distribution | Prepare a path and consumer inventory, test identity map and explicit product manifests. Preserve existing release inputs. Rehearse the [cutover checks](CONTINUATION-VALIDATION.md#structural-acceptance) on the same base. | One integrator lands each path change and its import, build, workflow, documentation and discovery updates together. Other work rebases at this boundary. Never combine a directory rename with a change to drive behaviour. |
| Independent review | Check hidden dependencies, forbidden commands, stale receipts, omitted alternatives, test losses, unexpected public files and old inputs. Use the old executable only for behaviours that remain intended. | Return the smallest conflicting trace to its owner and link the result to the existing T10 row. A passing comparison with a known broken baseline cannot resolve the defect. |

**Merge record.** Each worker supplies the base and proposed commit, R10/T10 IDs, owned files, affected inputs and outputs, one concrete before/after trace, forbidden effects, failing and corrected evidence, removed decisions or paths, unresolved risks, and a rollback point. The integrator records the agreed answer once in the controlling register and updates the [restart entry](../../WORK_0.9.0.md). Keep dissent and failed examples attached to the relevant evidence. If proposals disagree, replay the smallest shared case with the same clock, facts and permissions, compare the first differing decision and settle that rule before merging downstream changes.

**Review example.** For a late diagnostic read, the trace must expose the first stale decision. A candidate health observation at sequence 40 followed by material work at 41 leaves post pending. A compatible observation at 42 after settlement can satisfy it. A replacement target at 42 prohibits access. These numbers are illustrative. A valid passive display event at 41 must not trigger another device query.

Record the job, plan digest, epoch, obligation, attempt, incident, relevant generation, receipt references, rule and reason code, rejected alternatives, next wake condition, last material sequence, changed proof ranges and final decision ID when present. Feed the private Debug journal and Ctrl+C status from the same transition. Keep operator output concise. A replay reads retained facts and an injected clock with dispatch disconnected. It should answer “why did this stop here?” without requiring a fresh device run.

#### Worker refs reviewed on 13 December 2026 AEDT

At [f0fd510](https://github.com/Julesc013/disktest/tree/f0fd5107bd9c2d8caf8040f5ae55afdefb459d0f) 34 of 41 remote `work/rc10/*` tips were ancestors of dev. All seven remaining tips are contained in [incident-label at 2107762](https://github.com/Julesc013/disktest/compare/f0fd5107bd9c2d8caf8040f5ae55afdefb459d0f...21077626ad3368dc9517c8c19fba7847a56bf9b3). Its history includes `independent-ci`, `integration-next`, `pause-race`, `qualification-receipt`, `ui-additive-startup` and `ui-current-map`. There were 29 commits exclusive to that side and 78 exclusive to dev. Ancestry does not establish which changes were independently implemented. Compare the first missing assertion before bringing any of these changes forward.

| Scope | Disposition for the next review |
| --- | --- |
| Correction label and pause ordering | Keep [current multi-state correction ranges](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/transcript.py#L954-L975), [malformed-range control](../../../tests/test_rc10_ui.py#L100-L115) and [deterministic exit while controls remain open](../../../tests/test_rc5_pause_status.py#L145-L195). Check the older fixtures for unique controls only. |
| Independent CI observations | Under T10-60 review [the earlier workflow](https://github.com/Julesc013/disktest/blob/8e9802bd6b4e081a5db72e719c1e134f15bea022/.github/workflows/ci.yml) and its [prerequisite checks](https://github.com/Julesc013/disktest/blob/8e9802bd6b4e081a5db72e719c1e134f15bea022/tests/test_rc10_independent_ci.py). An unrelated capture failure should still allow independent evidence where prerequisites succeeded. Preserve cancellation, actual dependencies, failed status and publication refusal. |
| Profile and history cases | Compare [the extra route cases](https://github.com/Julesc013/disktest/blob/21077626ad3368dc9517c8c19fba7847a56bf9b3/tools/capture_routes_rc5.py) and [startup cases](https://github.com/Julesc013/disktest/blob/21077626ad3368dc9517c8c19fba7847a56bf9b3/tools/capture_startup.py) with the current [installed history checks](../../../tools/qualify_managed_lifecycle_rc5.py#L220-L275) and [purge controls](../../../tests/test_rc10_installer.py#L283-L318). Recover distinct checks for profile adoption and reset, damaged history, choice by ID and decline by file. Keep earlier receipts bound to their old commits. |

Recheck live refs before integration. No worker branch was modified by this review.

### Minimum state to carry

- **Job** binds job ID, software and schema versions, boot and monotonic clock domain, target epoch, plan digest, policy revision, approval, host evidence location, ownership and the current sequence. A command is never authorized by a row in history.
- **Obligation** binds stage instance, proof kind, endpoint and parent mapping, required interval, pattern or verification method, generation, prerequisites and applicability. Distinguish required, explicitly selected, opportunistic and conditional obligations. Failure cannot silently change the selection.
- **Attempt** records attempt ID, related incident IDs, requested range, expected effect, authority and reservation IDs, native command and tool identity, start and settlement observations, any partial effect and its status. Each attempt gets exactly one settled receipt or an explicitly unresolved state.
- **Incident** groups source observations, cause hypotheses, possible affected domains, current evidence for and against each cause, exact or candidate ranges, times, counters, stable sequence, invalidators and the next decision that could change. A media and path issue can coexist. Merging overlapping intervals must preserve both original IDs, earliest deadline and cumulative spend.
- **Action candidate** declares the question it answers, a code-owned route, prerequisites, effect ceiling, expected evidence, deadline, deduplication key, budget cost, earliest eligible time, guard results and the condition that could reopen it. A proposal is never a launch token.
- **Proof** links immutable receipt IDs to a specific obligation, kind, version of the contents, interval and validity state. A closed finding has its own closure rule, required sources, order and invalidators. A later contradiction reopens that question without deleting history.
- **Progress snapshot** contains outstanding obligations, accepted intervals, known holes, blocked actions and reasons, live actors, due events, current risks and the most recent durable checkpoint. It is reconstructible. No independent mutable “pass so far” flag exists.

### Attempt and stage lifecycle

`record_stage_terminal` currently rejects a duplicate terminal for the same key. Preserve that invariant. Introduce attempt-level events for starts, settlement, deferral, recovery and resumption. Keep an interrupted stage open while other work proceeds. An unmet dependency is pending, not permanently skipped. A stage receives one final outcome once its proofs are valid or its alternatives are exhausted. If a later effect can invalidate it, keep its obligation provisional until final reconciliation or create a successor generation referencing the earlier receipt.

The scheduler evaluates new work in this order.

1. **Contain and settle.** Handle operator stop, target loss, new consumers, a binding thermal guard or independent protection action, journal integrity and live actors first. Keep observation and cleanup under the appropriate independent guards.
2. **Preserve volatile evidence.** Record raw status, offsets, counters, time and epoch, quick health where safe, kernel correlation and witnesses before they expire. Revalidate after any wait or probe that may change binding.
3. **Resolve questions that unblock work.** Prioritize a safe barrier needed to settle a previous mutation, a decisive query that changes the legal action set, or a current fault that could make later actions unsafe. No competing launch while earlier ownership is unknown.
4. **Run other approved work.** Prefer the original healthy order. Select approved independent reads, diagnostics or an eligible conditional self-test when they do not overlap a conflicting effect, destroy evidence or violate firmware idleness. Use interval gaps and generation constraints, not just stage names.
5. **Return to due incidents.** Re-evaluate on completion of unrelated work, a new health sample, path stability, a settled actor or expiry of a bounded backoff. Service the oldest eligible question before another long checkpoint can starve it. Preserve the opportunity for a delayed confirmation.
6. **Reconcile and finalize.** Run all safe postconditions and current health checks. Reopen any contradictions. Recompute the remaining action set independently before publishing.

The following pseudocode expresses the control boundary. All named scheduling operations are proposals.

```python
while True:
    snapshot = reduce_committed_evidence(job)
    if snapshot.has_unsettled_actor or snapshot.must_contain:
        supervise_or_record_blocked_session(snapshot)
        if session_cannot_continue_safely():
            return session_interruption_receipt()
        continue
    if snapshot.confirmed_cancel:
        return settle_and_record_cancel(snapshot)
    choices = enumerate_reviewed_actions(snapshot)
    if choices.ready:
        action = select_fairly(choices.ready)
        receipt = revalidate_reserve_dispatch_and_settle(action)
        append_receipt_and_validated_proofs(receipt)
        continue
    if choices.wake_events:
        wait_for_change_or_deadline(choices.earliest_wake)
        continue
    candidate = independently_reconcile(snapshot, choices.blocked)
    if candidate.missing_action:
        persist_new_question_or_report_scheduler_fault(candidate)
        continue
    return commit_required_records_then_render(candidate)
```

Compare the state and reasons when the independent checker disagrees. Repair a missing action when its preconditions can be proved. If the same inconsistency returns without any meaningful change, preserve both decisions and invoke [fault handling](README.md#keep-working-while-evidence-can-change). Never hide the discrepancy behind a retry count or a drive verdict.

## 3. Eligibility, termination and evidence of exhaustion

For every mandatory gap, unresolved cause and final-state obligation, enumerate all relevant alternatives from the registry. Each alternative is ready, waiting for a named event, already satisfied, forbidden by scope, blocked by a missing external prerequisite, invalidated by new evidence, already answered without information gain, or exhausted under a specific effective limit. A missing registry entry for a reachable failure is a software defect. An empty list must never be accepted as proof of exhaustive investigation.

**Every proposed external handoff must carry a machine-checkable exhaustion record** with the affected obligation IDs and exact ranges, original incident IDs, classification confidence and conflicting evidence, tried action IDs and results, every remaining route and reason code, guards and budget values, pending timers, final health attempt, actor settlement, preserved progress and the minimum outside change needed. Independently recompute that no action remains ready or due. Reject any terminal handoff with a safe internal next step. A failed optional command unrelated to a required fact should remain an advisory unless policy or an actual possible effect makes it material.

An example of an unresolved job requiring a physical change is an authorized generic read where two different available readers repeatedly lose the same controller path, no independent path is present, the target never provides unambiguous media evidence and all safe local diagnostics have finished. Report exactly which intervals are unproved and why another host or controller is needed. The same case with a verified safe alternate reader still untried is an active investigation.

**Prevent loops without giving up early.** Key each question by target epoch, scope and content generation, cause, proof kind, evidence version, route and relevant tool capability. Do not use elapsed time, a fresh timestamp, a new process ID or wording alone as new evidence. Allow a repeat only for a required stability sample, a scheduled independent observation, a changed precondition or an explicitly bounded compatibility question. A retry that fails can open a different question. It cannot grant itself a new budget.

The existing [defaults](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/models.py) are two generic repeats, ten fault rounds, three configured conditional write rounds, 900 seconds per incident, 32 regions and 7,200 seconds of additional investigation per run. [Budget](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/incidents.py) also limits subrequests to 64 per incident. The configured write count does not override the single-use correction gate. Existing route deadlines, operator choices and stricter local settings still apply.

- Retain the current ceilings for baseline comparison and explicitly restricted jobs. In new unattended Auto operation use per-action deadlines and rate limits. Preserve due returns and necessary final checks. Account for diagnostic subdivisions, waits and failed attempts. A declined effect cannot consume an unrelated independent observation's entire opportunity.
- Do not abandon a safe independent part of the approved scan when one incident exhausts its own allowance. An explicit operator limit may restrict a route. Continue every unrelated authorized task and all necessary containment. No lifetime attempt or region count in default Auto may end useful read recovery. If time alone prevents resolution, identify the rule and untested work explicitly. Never label timeout as hardware failure.
- Budget by monotonic time, actual dispatch, scope and cumulative spend. Persist elapsed allowances across attempts. Never carry a monotonic timestamp into a new boot as if it were comparable. Bound concurrent work, in-memory state and diagnostic bytes per scheduling interval. Spill pending intervals to durable storage. Prevent overlap and churn from resetting spent resources or blocking previous questions. Measure before changing defaults.
- Distinguish a responsive long operation from a stalled or wedged process. Track independent native progress, fresh evidence, heartbeat, last change and hard deadline. Do not reset a deadline for repeated identical progress. Bound backoff and output frequency, use interruptible waits and keep the status screen responsive. A stuck OS task may be impossible to reap immediately. Preserve custody and surface that fact.
- Auto performs the already reviewed actions without repetitive questions. Ask and Stop stay deliberate restrictions. Loss of the terminal does not grant approval. Continue safe independent work when one action needs new approval. Present that outstanding decision once, with exact effects and a retained checkpoint.

**Design criterion for performance.** Avoid idle polling, unnecessary whole-drive repeats, excessive ledger growth and unresponsive controls. Track additional bytes, wall time, command count, journal growth and peak memory by recovery type. Do not optimize microseconds by weakening attribution, synchronization or cancellation.

## 4. Recover a range, including a late relapse

### A worked incident from the audit

For the HPE FFF fixture the target is unchanged, the worker has settled, current health is comparable and no media or path disqualifier exists. The failed read reports a count near 1,536 MiB. That observation nominates a 4 MiB question. It establishes neither a verified 1,536 MiB prefix nor a 4 MiB physical defect.

1. Store the original request, status, byte streams, error context and full interval. Freeze the affected proof. Establish target binding, consumers, firmware activity, temperature and the original worker's terminal status.
2. Check the telemetry and the request location. Reproduce the fault within the exact admitted read scope. The fixture fails both initial local rechecks. Do not create another write authorization or declare the disk defective.
3. Create a deferred range with a due condition. Here the condition is the completion of independent sibling reads plus a fresh path and health check. Record the two valid outside ranges as soon as each is independently proved. The hole remains 4 MiB. A second failure creates its own linked question.
4. Return to the gap. Use a materially different approved observation when available, such as a smaller aligned subdivision or an independently qualified read path. Preserve the original proof method for eventual completion. If the alternative does not have equivalent semantics, its result is diagnostic only.
5. Require three consecutive fresh same-obligation confirmations with distinct command IDs and a later separated check for a material recurrence risk. Introduce a final revisit after other work or an explicit, bounded observation interval. Do not assume that a second read of cached data represents an independent physical path. Account for all requests.
6. Revalidate comparable health, kernel attribution and coverage. Recompute whether the conditional long self-test is required. Do not start a competing read if a long test is already active. Settle or observe that actor first. Finish remaining stages including post. Only then consider PASS · recovered.

For this controlled trace a possible schedule uses two failed local rechecks, two independent remainder reads, three successful confirmations and a delayed return, eight fault-read actions within the default ten rounds. This is an example of feasibility. It excludes ordinary discovery and safety checks, which still have their own time and dispatch limits. It is not a universal retry target. If the last confirmation in FSSF fails, retain valid disjoint work, reset the overlapping stability streak and investigate the recurrence. If the late FSSSF challenge fails, the prior clean streak is insufficient. No new failure may disappear because three earlier reads succeeded.

A delayed return is meaningful when separated by other work, an independently recorded path or health observation, a tool change with equivalent proof, or a measured dwell. The first implementation should exercise an additional delayed check on material incidents only. The acceptance tests must measure its yield and cost. No finite test can promise that a drive will never fail again.

### Required interval arithmetic

- Normalize all ranges to half-open parent byte intervals [start, end). Store the original endpoint, namespace or child and base offset. Convert using the actual source unit, including different kernel and device sector units. Validate exact integer type, bounds, overflow, alignment offset, logical and physical units and tail length. A parent-relative observation cannot be credited to an unrelated partition.
- Separate required coverage from current valid coverage. For each obligation and content generation compute `pending = required − union(current valid proofs)`. Keep independent dimensions for written, persisted, read, expected-data comparison, deallocation, metadata state and independent tests. Never sum duplicate reads into completion.
- An original error count identifies a candidate only. With multiple addresses or no provable address, start from the full unverified request. Use bounded, aligned splits around viable child intervals. Split on a valid boundary inside the request, never extend past its end. When a region is too small or a format unsupported, record the precise unsupported proof. Favour immediately useful disjoint children over repeatedly probing the same unresolved parent.
- Independently accepted same-generation subranges survive unrelated unresolved sibling failures. An invalidating later observation retracts only the evidence it actually affects. An unknown write extent invalidates every plausibly affected overlapping proof until reconciled. Unknown scope may cover the entire approved effect. Record the reason, the previous proof IDs and the new generation. Never treat an absent receipt as “no effect”.
- A zero comparison is a comparison with expected zero bytes in the proper generation. A sample verification is tied to its actual pattern and location. A pure read can prove readability for an approved read obligation. It cannot prove either comparison, supply a missing write receipt or establish persistence.
- Reserve final checks and limit subdivision depth, aggregate commands and bytes. If no change can make another probe informative, stop that branch of the search. Complete other admitted work. Summarize remaining holes without expanding the disk into one object per sector.

### Why writes require a different route

A failed zero write can leave a changed prefix, an unchanged suffix and a partially changed boundary. Capture the intended interval and mark the possible effect. Reconcile worker settlement, target, known accepted ranges, expected pattern, barriers and independent observations. A read returning zeros may describe pre-existing data. It does not prove that a write was issued or that the original command persisted.

A new same-scope write can run only if the procedure has explicitly reviewed such a repeat, the earlier actor and effects are reconciled, the command is allowed on this class and the new effect has a new durable intent and remaining budget. Restrict any replay to legally replayable gaps, with fresh completion, barrier and comparison obligations. If the original execution itself must be proven, do not fabricate it from replacement work. Keep the exact historical failure visible. For a previously ambiguous effect without an approved reconciliation rule, collect independent evidence and retain the specific gap. Do not unconditionally reissue a mutation.

Keep the existing conditional read-stage repair restricted to its approved ordinary target, unambiguous physical-sized candidate and exact corroborating medium evidence. A guessed LBA, elapsed time, missing data, generic EIO, protection mismatch, unclear topology, new consumer or host fault cannot qualify it. Revalidate the binding immediately before dispatch. Durably reserve and consume the one-shot authority. Verify the effect, barriers, independent expected-data check, stable rechecks, restored wider coverage, neighbouring data and current health. A missing receipt or a crash never restores that authority. Other modes remain independent of this route.

## 5. Diagnosis before disposition

Build a cause set for each incident. Label observations by target, source, time, layer, scope and confidence. Keep both adverse and contradictory evidence. A duplicated kernel line and a tool reporting the same failed request are two reports of one observation, not two independent failures. A counter reset, rollback or unsupported field means the comparison is unknown. Never turn it into zero.

| Observation | Questions the procedure should answer itself | Decision boundary |
| --- | --- | --- |
| EIO, ENODATA, credible short read, timeout | Was there an actual request? Did it settle? Which endpoint and interval? Does the same area fail again? Do adjacent controls pass? What changed in the kernel and device? Can an approved different reader isolate a backend issue? | Use the bounded range route. Neither one host error nor repeated unlocalized errors establish media failure. |
| Conflicting fio options, bytes, counters, dropped I/O or malformed dd output | Is capture complete and from the owned worker? Do the raw channels reproduce the parser result? Was the request read only? Was there an unexpected effect? Is an independently validated backend available? | Reject the receipt. For a proven read-only accounting defect, reprove the full affected interval independently and diagnose the tool. If unexpected mutation or lost custody is plausible, restrict to safe observation and reconciliation. Never let another success excuse untrusted effects. |
| ATA, SAT or HPE telemetry gaps | Is the return status a bit mask for a failed optional page? Does a separately admitted core query bind the same model, serial, geometry and epoch? Is there a current health failure, pending media, old error history or interface CRC growth? | Distinguish absent optional detail from mandatory missing health. Never equate a helper exit code with a failed disk. Apply the adopted ordinary HPE full-read default and separate 3PAR policy. |
| SCSI, SAS or FC | Check current sense, additional sense codes, command scope, ready state, self-test history insertion, background status, grown defects, error counters and PHY changes. Determine whether the problem is media, unsupported request, protection, link or another operation. | Readiness alone cannot prove idle. An unchanged history or stale progress cannot establish a completed test. A byte length is not a defect count. |
| NVMe | Bind controller, namespace, LBA format and permitted evidence. Separate controller-wide health, critical flags, temperature and prior endurance from namespace-specific failures. Check controller resets and correlated events. | A controller count cannot by itself condemn one namespace. Never run competing maintenance or reset a shared controller to obtain clarity. |
| Link, bridge, cable, controller, power or host contention | Check identity, host errors in the same time window, resets, counters, consumer changes, other jobs' independently attributable controller events and a same-target control read when safe. Watch for a quiet interval and fresh revalidation. | A shared event can quarantine a path without blaming all its drives. No automatic host reset, driver reload, privilege escalation or use of another disk as a write control. No new path binding without identity and exclusive authority. |
| Temperature warning | Apply [the bench policy](README.md#bench-temperature) at every gate. Separate an observation, a warning, an explicit protection setting and a device action. Retain raw sensor and status evidence. | Off preserves all otherwise eligible work, including recovery and post. Only an enabled guard or independent restriction can constrain execution. A thermal warning alone never changes qualification. |
| Confirmed media change | Compare original, pre-remedy, post-remedy and final snapshots. Require comparable counters, scope and independent current attribution. Separate present, recurring, progressive and historical conditions. | A qualifying hard failure remains a failure even if later reads pass. Preserve unresolved site acceptance for a new remap or defect when policy gives no allowance. Do not keep rewriting until a counter disappears. |

### Decision examples

**Cable symptom after a successful write.** Record the completed write and linked persistence proof. Evaluate the host interval, correlated path changes and current health. Recheck agreed evidence on the stable path and repeat only invalidated obligations. If all path concerns close under explicit rules, complete the original job. If a second path or physical intervention is necessary, give the precise remaining evidence and preserve the completed work.

**No response.** Verify that a testable target still exists, guard against path reuse, observe bounded readiness and host health, check available passive topology and trusted previous identity. If the original target is absent or replaced, stop access immediately. Report the target loss and preserved evidence. Claim device failure only with independently sufficient device-specific evidence.

**Suspect system fault and confirmed target failure together.** Retain both findings. Diagnose the shared path without treating it as an excuse for an earlier independent current failure. Conversely an error that occurred only during a controller outage needs same-target attribution before becoming a drive failure.

**A helper is missing.** Verify availability and supported capabilities before changing the device. Choose an admitted equivalent if policy allows. A read-only replacement for a comparison or a SMART test in place of a full scan is insufficient. When an external tool is indispensable, keep doing independent work, then name the exact missing capability. A test run cannot silently install software, change privileges or alter the host.

## 6. All fourteen registered operations

Each row is an implementation obligation. A retry at any row must satisfy the global control flow, effect scope, custody and evidence gates. Follow the selected plan, not a universal fixed sequence. The registry includes alternatives and conditional steps.

| Operation | Automatic investigation or continuation | Evidence needed to finish and limits |
| --- | --- | --- |
| 1 · baseline | Bind the original discovery receipt. Retry a missing read-only role through an approved core or alternate query. Separate optional pages, protocol, bridge and model spelling. Keep inventory work going where allowed. | Fresh identity, geometry, activity and required health roles. No mutating admission on an unproven target. |
| 2 · short | Separate a rejected start from an accepted or ambiguous start. Inspect activity, wait, reconnect observations and compare the ordered result history against the pre-start baseline. | A fresh result or explicitly reviewed unsupported disposition. No second start while the first may be active. |
| 3 · prepare | Reinspect parent and children, signatures, expected extents, mounted state and refresh evidence. Wait for a known transition and rebind the intended child. | Require exact scratch topology, verified cleanup prerequisites and phase-specific receipts. Never recreate a partition table merely because a helper returned an error. |
| 4 · front | Reconcile exact sample write, expected-data verification, generation and barriers separately. Recover a pure settled interruption only under the approved route. Test independent reads when compatible. | Complete front sample and correct child-to-parent mapping. A successful arbitrary reread cannot replace the comparison. |
| 5 · filesystem | Determine whether creation completed, whether the expected filesystem exists on the intended temporary child, and whether only the independent read-only check failed. | Re-run the check independently when safe. A failed helper is insufficient to declare failed media. No blind format, repair or mounting. |
| 6 · teardown | Inspect expected temporary signatures, holders and parent/child refresh. Settle known barriers. Revalidate before any still-approved cleanup. | Exact intended final topology and verified removal of authorized temporary objects only. Keep dependent work blocked if the child may have changed. |
| 7 · zero | Preserve earlier proven checkpoints. Split the interrupted command from accepted writes whose barrier failed. Reconcile possible effects and permitted replay. Investigate independently around a suspect address. | Same-generation write and persistence across the selected range. A zero read, observed byte count or later flush alone cannot supply missing write proof. |
| 8 · compare | Recheck expected zeros on valid underlying write and persistence evidence. Split a failed readback into comparable subranges. Distinguish a true mismatch from a short request or parser fault. | Exact comparison and read proof. Repeated confirmed mismatch requires attribution. Do not overwrite the mismatch to obtain a better result. |
| 9 · tail | Recompute parent-relative tail alignment and remainder. Reconcile any overlap with older samples or zero evidence. | Correct tail range, sample pattern, verification and barriers. Prevent overshoot or accidental reuse of front proof. |
| 10 · read | Apply the deferred-interval protocol, authorized alternate backend and current health correlation. Schedule all compatible remaining checkpoints including odd tails. | Complete current read obligation, stable incident closure and no material unresolved cause. Preserve-only reads convey no write permission. |
| 11 · long | Re-evaluate the reviewed fallback after a gap. Admit only when supported, safe and idle. If already running, observe it to a fresh conclusion. | Independent self-test evidence. It can add diagnostic evidence but never fill a host byte gap. Revisit a deferred read after the self-test settles. |
| 12 · discard | Distinguish rejected before execution, partially applied, unconfirmed and completed deallocation. Preserve previous evidence by generation. | Require the selected range and barriers. Never infer success from zeros, read old contents as current or automatically replace discard with another destructive method. |
| 13 · post | Keep the obligation open after earlier failures. Run authorized health, path and kernel checks after the last material action. Invalidate and repeat the candidate snapshot if investigation performs more work. | All consumers use the same immutable observation IDs. A limited or prohibited sample needs a reason. A stale sample cannot support PASS. See [T10-44](README.md#acceptance-register). |
| 14 · remove | Prepare permitted checks and flushes before final health. Revalidate immediately before approved detach. Reopen on a late error if still safely bound. | Only the original target, approved slot, current settlement and valid final evidence permit removal. Never retry on a reused path. Keep a distinct removal receipt. |

**Ordering nuance.** Independent means that the action has the right approved inputs, an idle compatible actor, an unchanged target, valid evidence storage, no conflicting effect and no impact on required future proof. A later operation can destroy the evidence needed to understand an earlier one. Never count free time or disjoint addresses alone as independence. Containment and truly required safe cleanup must remain possible even if optional recovery is disabled.

## 7. Resume without losing work or reusing stale authority

Three different problems currently share the word “resume”. Handle them separately.

1. **After an in-process incident**, keep the current job and its ledger. Revalidate the original target, worker settlement, approval, approved plan digest, consumer state, generation and host evidence backing. Recompute exactly what is left. Resume automatically when allowed. Never require reselecting the disk to get past a recovery branch.
2. **After pause or a stopped foreground worker**, distinguish a still-running worker from a reaped worker and an autonomous firmware test. Continue a suspended worker only under the existing supervisor. Never start a replacement while the old actor might act. A settled interruption permits exact remaining work only where a reviewed resume contract exists. A partial progress line is insufficient.
3. **After process death, reboot, unplug or a new invocation**, preserve the existing settings-only default. Add an explicit reconciliation path as a separate project slice. Identify the candidate job by more than path or serial, obtain fresh binding and review, verify journal integrity, examine possible outstanding operations and prove continuity. If continuity is unprovable, show why exact historical coverage cannot be reused. Offer the smallest safe fresh verification. No automatic continuation of historical writes, token reuse or hidden authority in a preferences file.

### Durable sequence

Record a versioned header with parent job references, policy and plan identity. Track one-way sequence numbers and link each transition to its cause and receipt. Flush necessary intent to verified off-target storage before any relevant effect. Preserve dispatch, actor settlement, native result, accepted proof, invalidation, incident transition, checkpoint and final commit as distinct records. Synchronize required records and directory changes at publication boundaries. Checksums detect accidental corruption. The same writer's checksum alone does not establish trustworthy external history.

| Last durable observation after a crash | Recovery action |
| --- | --- |
| Intent exists, dispatch unknown | Treat the effect as possible. Reconcile actors and actual state. Do not issue a duplicate. |
| Started, no terminal receipt | Reacquire appropriate exclusive custody, observe possible old actors and autonomous work. Until settled, no new effects or safe-removal claim. |
| Worker settled, disputed or absent transfer evidence | Reparse the owned sources. Reprove permissible reads. Keep possible mutations and the affected generation uncertain. |
| Write accepted, persistence absent | Preserve the exact receipt. Inspect whether the original barrier can still be proved or legitimately completed. A fresh barrier cannot erase an earlier explicit writeback error. |
| Proof received, later invalidation possible | Reconstruct generation order and all overlapping effects. Recheck uncertain intervals. Never count the same proof twice. |
| Terminal record and completion receipt both valid | Open read-only job history and offer export. A new test is a new job. |
| Truncation, missing sequence, wrong owner or unknown schema | Quarantine disputed state, preserve the verified prefix as historical context and show the specific refusal. No elevation of authority or progress. |

Use the [single durable decision](README.md#durable-evidence-and-one-decision). A stage summary, job close or serialized assessment is provisional until every required close succeeds and the decision commits. Reconcile interrupted publication independently of device recovery. Report optional copy failures without repeating hardware.

## 8. Operator experience

Replace “Progression stopped” and premature drive-failure banners with the current phase, observation, evidence gap and proposed next action. Say what has changed since the prior update. Preserve precise details in Debug. Avoid repeating the entire plan on every probe.

**Example of the proposed live status after the third error**

> **INVESTIGATING · Full read · Incident 1**
>
> Three reads failed near 1,536 MiB. The cause is still open.
>
> All but 4 MiB of the required read has been verified.
>
> Next, check the path and revisit this gap after independent testing.
>
> No corrective write is authorized for this incident.

**Example after a path recovers**

> **VERIFYING · Same target confirmed**
>
> The link is stable again. The previous connection error remains in the record.
>
> Two of three exact checks passed. A later verification is still required.
>
> The drive has no final result yet.

- Show current phase, target, attempt, actual worker state, last meaningful progress, verified versus requested bytes by proof kind, open intervals, next wake time or blocking condition and whether a mutation is permitted. Distinguish remaining scan time from unbounded external waiting. Show an ETA only when observations support it.
- Ctrl+C opens controls. State whether the worker is running, genuinely suspended, settling or independently active in firmware. Preserve the pending question. Continue after fresh checks. Quit requires deliberate confirmation with a safe default. Handle repeated Enter, second interrupt, EOF, lost terminal and signals without launching duplicate work.
- The final result must answer what was proved, what failed and why, what changed, what remains unproved and whether any external action is genuinely necessary. For recovered PASS include the original incident and how it closed. For FAIL explain evidence and attribution. For DISKTEST ERROR show the actual cause, retained results, and any external requirement. Show the exhaustion record in Details. For STOP name the rule and any permitted work already completed.
- Retain the one event stream across plain, colour, narrow and Unicode displays. Keep optional activity recording independent of mandatory private Debug and job state. Preserve settings and host-path selection. Do not introduce an extra service, shell alias requirement, log destination or download format.

## 9. Parallel jobs and shared paths

Use the existing host-wide ownership rules. Permit separate jobs on distinct safe targets. Prevent a second writer through aliases, children, paths or user accounts. A shared order number or model cannot merge jobs. Revalidate after a path vanishes and returns, a new mount or consumer, a reopened descriptor or a controller event. Never transfer proof to a new physical instance just because its path was reused.

Correlate shared-controller evidence by explicit topology, boot, clock domain and incident window. Raw events and authority still belong to each job. Throttle simultaneous diagnostic bursts and avoid starvation. A controller issue may cause several jobs to suspend conflicting work. Safe jobs on an unaffected controller should continue. Start with per-job kernel correlation and shared test fixtures. Require evidence of need and a separate trust review before adding a cross-process broker.

## 10. Primary technical references

These references constrain interpretation. They do not set DiskTest's acceptance policy or authorize device operations.

- The [smartctl manual](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html#EXIT_STATUS) defines status bits. Decode them alongside the command role and returned evidence.
- The [fio documentation](https://fio.readthedocs.io/en/latest/fio_doc.html#cmdoption-status-interval) describes cumulative status output. The [fio 3.36 statistics writer](https://github.com/axboe/fio/blob/fio-3.36/stat.c) supplies the implementation context for the retained secondary counters.
- The [Linux fsync manual](https://man7.org/linux/man-pages/man2/fsync.2.html) distinguishes file synchronization from directory-entry persistence. Test actual storage failures separately.
- The [Linux dm-dust documentation](https://www.kernel.org/doc/html/latest/admin-guide/device-mapper/dm-dust.html) describes injected read errors and removal of a simulated fault on write. This is useful for a disposable lab control and cannot establish physical remapping.
