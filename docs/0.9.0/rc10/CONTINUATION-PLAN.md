# DiskTest RC10 · Finish the investigation before deciding

**Owner direction recorded 13 December 2026 AEDT. Proposed implementation and acceptance contract.** This is the next engineering scope for the unpublished RC10. The existing program does not yet implement this contract. The [reproduced failure traces](CONTINUATION-AUDIT.md) explain the change in direction. The [earlier specification](RECOVERY-AND-VERDICTS.md), [operation review](STAGE-RECOVERY-AUDIT.md) and [delivery procedure](IMPLEMENTATION-AND-DELIVERY.md) remain useful for evidence and safety requirements. This plan supersedes their scheduling and finality assumptions wherever they conflict.

**Release decision.** Keep RC10 in development. A successfully tested incomplete result proves that the program refused false credit. It does not prove that the investigation was complete. Before publication, demonstrate correct continuation as well as safe rejection. Keep the real workshop trial after the candidate and before stable. Preserve main, prior packages and the current open readiness register.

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

| Terminal result | Minimum evidence | What must happen first |
| --- | --- | --- |
| **PASS · clean** | Every required obligation has current, matching evidence. No material unresolved incident, adverse policy finding, coverage gap, unresolved worker or mandatory recording failure. Final state accepted. | Validate each proof against the submitted plan and final health, then synchronize required records. |
| **PASS · recovered** | Same complete predicate, with material incidents resolved by specific equivalent proof or demonstrated nonrecurrence under the declared stability protocol. | Retain the first fault, all unsuccessful attempts, what changed, independent confirmations and any limits on causal attribution. |
| **PASS · remediated** | Same complete predicate, plus a consumed valid correction authorization, proof of the exact change, persistence, independent expected-value comparison, later stability and applicable media acceptance. | Never infer a physical remap from a successful write. No unapproved tolerance for new defects. |
| **FAIL · drive** | Current target-bound evidence meets an explicit failure rule. Examples include a corroborated current disqualifying media condition, confirmed progressing deterioration, or reproducible target-attributed verification failure after excluding competing explanations. | Confirm attribution and apply the policy. Collect remaining safe discriminating evidence, final state and cleanup information. Stop adding stress once it cannot refine a supported decision. Report unperformed work honestly. |
| **STOP · inapplicable or prohibited** | The selected target cannot be tested safely or according to this procedure on this system. Examples include a forbidden format, missing required specialist system, security lock, revoked scope, active use or a proven different target. | Complete permitted identity and diagnostics first where safe. Do not issue another device command to an unbound path. Preserve applicable completed evidence. No drive-failure inference. |
| **HOLD · exhausted** | The procedure applies, but a required fact is still undecidable. Every relevant approved action and wait has a concrete terminal reason and no admissible progress is left. | Record the exact open question, attempted alternatives, reason for each rejection, last safe checkpoint, and the smallest external change that would reopen work. An actionable in-program suggestion on a HOLD card is a defect. |

Cancellation, pause, an unavailable audit sink and a worker that cannot be proven settled have separate session states. An explicit quit is respected even if more tests could be run. Report the job as cancelled or interrupted with coverage and residual risks. A live or possibly live worker keeps the job in containment. Do not display a final disposition or claim safe removal. On unavoidable process loss, mark the job as requiring reconciliation on a later launch.

Keep existing numeric exits during migration. Exit 0 means accepted. Exit 2 currently covers both confirmed failure and unsafe stop. Exit 3 covers incomplete work, 4 covers a restricted route and 130 covers interruption. Version the machine result with separate session, drive, procedure and release fields before changing legacy labels. Require consumers to use the structured result to distinguish identity loss from drive failure. Do not silently map a new condition to a successful status.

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
| [operation_catalog.py](../../../disktest_core/operation_catalog.py), [plan_model.py](../../../disktest_core/plan_model.py), [settings.py](../../../disktest_core/settings.py) | Code-owned operation registry, effect classes, plan validation and explicit selections. | Add typed proof requirements and permitted recovery families by operation. Bind authorized intervals, optional changes and limits into the approved digest. Never interpret configuration as commands. |
| [execution_flow.py](../../../disktest_core/execution_flow.py) | Execution instance, handler implementations, current target pins, live guards and session lifecycle. | Extract a small iterative scheduler. A stage attempt returns evidence and remaining work. Move scheduling decisions out of exception handlers. Maintain only one issuer of native commands. |
| Proposed `procedure_progress.py` | New pure Python component only if it removes decision branches from the executor. | Derive pending actions, prerequisites, due times, priorities and rejected alternatives from immutable state. No device handles, shell strings, UI calls or authority. Support deterministic replay with an injected clock. |
| [incidents.py](../../../disktest_core/incidents.py) and [surface_recovery.py](../../../disktest_core/surface_recovery.py) | Budgets, strict extent parsing, native-mode classification, aligned read builders and validated candidate locations. | Model linked causes, range subdivisions, evidence generations, failed confirmations, deferred returns, next discriminating question and stop reasons. Decouple a cause from the command that happened to reveal it. |
| [recovery_control.py](../../../disktest_core/recovery_control.py) and [dispatch.py](../../../disktest_core/dispatch.py) | Existing route owner, reservations, approval modes and attributable dispatch receipts. | Require an action identity, proof goal, attempted alternatives, change since the last attempt, effective budget and scope. New command IDs cannot reset a logical question's budget. |
| [command_runner.py](../../../disktest_core/command_runner.py), [process_supervision.py](../../../disktest_core/process_supervision.py), [ownership_locks.py](../../../disktest_core/ownership_locks.py) | Exclusive custody, observer settlement, descriptor binding and child supervision. | Expose typed worker states and progress deadlines to the coordinator. Retain the existing supervisor until fault tests protect all transitions. Do not add a second process supervisor. |
| [command_output.py](../../../disktest_core/command_output.py), [command_contracts.py](../../../disktest_core/command_contracts.py) | One native parser and strict command contracts for normal, failed and fallback paths. | Separate incomplete capture, malformed data, a reliable short count, explicit media, path and execution failure. Preserve conflicting signals together. Never credit an untrustworthy receipt. |
| [local_remedy.py](../../../disktest_core/local_remedy.py) | Existing narrow conditional correction and independent closure validation. | Return explicit reasons for ineligibility. A refusal blocks that effect only. Keep all current protections and one attempted correction per eligible incident. |
| [evidence_ledger.py](../../../disktest_core/evidence_ledger.py) and [completion_checks.py](../../../disktest_core/completion_checks.py) | Sole authority to credit ranges and close findings. | Accept individually proved independent subranges without waiting for every other range to succeed. Validate stability, terminal completeness, exhaustion and adverse findings independently of the scheduler. Match closures by IDs, never prose. |
| [job_history.py](../../../disktest_core/job_history.py), [journal.py](../../../disktest_core/journal.py) and [engine.py](../../../disktest_core/engine.py) | Off-target history, mandatory Debug evidence, separate optional output and prior settings recovery. | Persist intent, settlement, proof, invalidation and action eligibility. Reconcile interrupted jobs without inheriting permissions. Delay public results until mandatory close succeeds. |
| [result_model.py](../../../disktest_core/result_model.py), [reporting.py](../../../disktest_core/reporting.py), [terminal_ui.py](../../../disktest_core/terminal_ui.py) and [transcript.py](../../../disktest_core/transcript.py) | One assessment shared with machine output and independent projections of the same event stream. | Show progress, pending work, hypotheses and gaps while active. Render the next action from the coordinator. Render an external request only if the coordinator has actually exhausted that question. |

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

1. **Contain and settle.** Handle operator stop, target loss, new consumers, unsafe temperature, journal integrity and live actors first. Keep observation and cleanup under the appropriate independent guards.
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

An implementation must bound reconciliation as well. If independent checking rejects the same unchanged scheduler state twice, retain the conflict and terminate the execution as a software fault without manufacturing a disk result. This is a consistency check on the application, separate from any drive retry policy.

## 3. Eligibility, termination and evidence of exhaustion

For every mandatory gap, unresolved cause and final-state obligation, enumerate all relevant alternatives from the registry. Each alternative is ready, waiting for a named event, already satisfied, forbidden by scope, blocked by a missing external prerequisite, invalidated by new evidence, already answered without information gain, or exhausted under a specific effective limit. A missing registry entry for a reachable failure is a software defect. An empty list must never be accepted as proof of exhaustive investigation.

**A proposed HOLD must carry a machine-checkable exhaustion record** with the affected obligation IDs and exact ranges, original incident IDs, classification confidence and conflicting evidence, tried action IDs and results, every remaining route and reason code, guards and budget values, pending timers, final health attempt, actor settlement, preserved progress and the minimum outside change needed. Independently recompute that no action remains ready or due. Reject any HOLD with a safe internal “next step”. A failed optional command unrelated to a required fact should remain an advisory unless policy or an actual possible effect makes it material.

An example of a justified HOLD is an authorized generic read where two different available readers repeatedly lose the same controller path, no independent path is present, the target never provides unambiguous media evidence and all safe local diagnostics have finished. Report exactly which intervals are unproved and why another host or controller is needed. The same case with a verified safe alternate reader still untried is an active investigation.

**Prevent loops without giving up early.** Key each question by target epoch, scope and content generation, cause, proof kind, evidence version, route and relevant tool capability. Do not use elapsed time, a fresh timestamp, a new process ID or wording alone as new evidence. Allow a repeat only for a required stability sample, a scheduled independent observation, a changed precondition or an explicitly bounded compatibility question. A retry that fails can open a different question. It cannot grant itself a new budget.

Current [defaults](../../../disktest_core/models.py) are two generic repeats, ten fault rounds, three configured conditional write rounds, 900 seconds per incident, 32 regions and 7,200 seconds of additional investigation per run. [Budget](../../../disktest_core/incidents.py) also limits subrequests to 64 per incident. The configured write count does not override the single-use correction gate. Existing route deadlines, operator choices and stricter local settings still apply.

- Retain current ceilings for initial comparisons. Reserve enough eligible actions for the delayed proof and final checks when possible. Account for diagnostic subdivisions, waits and failed attempts. A declined effect cannot consume an unrelated independent observation's entire opportunity.
- Do not abandon a safe independent part of the approved scan when one incident exhausts its own allowance. A global recovery limit ends additional investigation, not already authorized unrelated normal work or required containment. If time alone prevents resolution, identify the rule and untested work explicitly. Never label timeout as hardware failure.
- Budget by monotonic time, actual dispatch, scope and cumulative spend. Persist elapsed allowances across attempts. Never carry a monotonic timestamp into a new boot as if it were comparable. Cap overlapping-region merges, new-region churn and total diagnostic bytes. Derive byte ceilings from the admitted plan and geometry. Measure before changing defaults.
- Distinguish a responsive long operation from a stalled or wedged process. Track independent native progress, fresh evidence, heartbeat, last change and hard deadline. Do not reset a deadline for repeated identical progress. Bound backoff and output frequency, use interruptible waits and keep the status screen responsive. A stuck OS task may be impossible to reap immediately. Preserve custody and surface that fact.
- Auto performs the already reviewed actions without repetitive questions. Ask and Stop stay deliberate restrictions. Loss of the terminal does not grant approval. Continue safe independent work when one action needs new approval. Present that outstanding decision once, with exact effects and a retained checkpoint.

**Design criterion for performance.** Avoid idle polling, unnecessary whole-drive repeats, excessive ledger growth and unresponsive controls. Track additional bytes, wall time, command count, journal growth and peak memory by recovery type. Do not optimize microseconds by weakening attribution, synchronization or cancellation.
