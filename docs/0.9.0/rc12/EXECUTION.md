# RC12 execution contract

[Design index](README.md) · R12-01–10, R12-12–15, R12-17 · Proposed behaviour

## One decision point

Each job has exactly one writer of scheduling state. A small deterministic transition consumes a validated observation and prior state. A selector takes a bounded snapshot, an explicit monotonic time and any control intent. It returns an action with prerequisites, evidence references, allowed effects, blocked alternatives and a wake condition where relevant. It never reads the clock, terminal, OS, drive or filesystem itself. The shell around it acquires real observations, durably records them and dispatches admitted effects. It serialises replies and control events per job. Parallelism across independent jobs remains supported.

| Existing owner | Contract after cutover | Decision removed |
| --- | --- | --- |
| [Plan](../../../source/disktest/plan_model.py) and [catalogue](../../../source/disktest/operation_catalog.py) | Compile the effective request into versioned obligations, order constraints, authorities, predicates and invalidation rules. Recompile on a material amendment only. | Rebuilding the full procedure to implement Retry |
| [Pending work](../../../source/disktest/pending_work.py) | Own one pure next-action policy for first execution, retry, review preview, recovery, post and delivery. | Treating every recorded terminal stage as permanently resolved |
| [Execution](../../../source/disktest/execution_flow.py) and [surface traversal](../../../source/disktest/surface_session.py) | Run a bounded action with typed inputs. Yield control at every material effect, verification or externally visible wait. Retain local parsing and interval algorithms. | One-shot stage guards, stage-wide uncertain I/O, nested terminal recovery and a separate post-only scheduler |
| [Supervisor](../../../source/disktest/command_runner.py), [dispatch](../../../source/disktest/dispatch.py) and [discovery](../../../source/disktest/linux_discovery.py) | Own last-moment admission, worker groups, target probes and command receipts. Return causes and settlement. Enforce hard denials even if the selector is wrong. | Inferring operator intent from a signal or making a job verdict |
| [Recovery](../../../source/disktest/recovery_control.py) and [incidents](../../../source/disktest/incidents.py) | Offer bounded diagnostic or corrective actions with scope, alternatives, enabling evidence and cost. | Executing a private recovery programme after the ordinary loop has exited |
| [Evidence](../../../source/disktest/evidence_ledger.py) and [completion checks](../../../source/disktest/completion_checks.py) | Record typed proof, validate effects and independently check omissions and final conditions. A disputed receipt cannot confer credit. | Turning a missing proof into a global scheduling prohibition |
| [Job history](../../../source/disktest/job_history.py) and [decision](../../../source/disktest/decision_record.py) | Append, checkpoint, recover, verify and commit an immutable decision. | Closing before live review or accepting restored settings as authority |
| [Engine](../../../source/disktest/engine.py), [completion actions](../../../source/disktest/completion_actions.py) and UI | Present the current state, issue typed intents and project results. Setup is entered only on explicit new work. | Reconstructing interactive arguments from outstanding row names or deciding eligibility a second time |

A single coordinator does not mean a single giant class. Keep plans, command builders, diagnostics, proof verification, recording and terminal projections replaceable. Handlers report what happened. The selector decides what to propose. The independent guard decides whether that proposal can run. The independent checker can reject a conclusion and identify omitted work. No component has a shortcut around the guard.

## State and identity

| Record | Minimum content and lifetime |
| --- | --- |
| Job | Stable ID, source and schema, approved order, identity history, event sequence, owner generation, active revision, state and last durable boundary. One open job per owned target. |
| Plan revision | Parent digest, requested settings with origins, effective values, method, ranges, budgets, prerequisites, policy and tool fingerprints, effects, explicit approval and limits. Immutable once used. |
| Obligation | Stable operation key, applicability, proof predicate, material dependencies, order barriers, approved domain, attempts, gaps, unresolved incidents and next useful action. Conditional exclusion requires a recorded reason. |
| Attempt | Unique ID within the job, obligation, revision, operation phase, exact target binding and ranges, input generation, command or local actor ID, dispatch token and causal observations. At most one launch per token. |
| Evidence | Native source, target epoch, parent mapping, kind, interval, content generation, time, predicate and dependants. Preserve historical successes after invalidation with the reason. |
| Incident | Independent cause hypotheses, affected scope, failing observations, contradiction, challenges, authorised remedies, actual effect spend, next observation and closure evidence. One native failure quoted by three logs counts once. |
| Control and review | Request ID, input generation, state revision, selected action, deadline or cycle endpoint, prior progress and visible change list. One confirmed choice can be consumed once. |
| Decision | Job and final revision, evidence root and final health source, missing work with reasons, incidents, coverage by kind, automation result, technical assessment, order status, schema and receipt IDs. |

A target epoch covers the verified physical identity, kernel instance, endpoint, controller path, namespace, geometry and relevant configuration. An expected child appearance changes the layout generation. It must be checked against the planned parent and exact extent. A parent replacement invalidates the binding. A content generation changes only where an effect could have changed the data. A new plan revision does not by itself erase valid prior evidence.

Separate the following dimensions. One flag cannot describe them all.

- Job state moves through setup, approved, running, waiting, paused, review, closing and closed. Containment is an override while a worker may still act. A recoverable external dependency can park the job with a specific wake or operator action.
- An obligation can be inapplicable, pending, active, awaiting evidence, blocked, satisfied, omitted by choice or conclusively rejected. Satisfaction can be invalidated. A rejected drive may still have independent work owed.
- An attempt moves through proposed, admitted, durable intent, possibly launched, launched, termination observed and settled. A proven pre-launch refusal records never launched. Settlement closes the actor, not its proof obligation.
- Effects are independently absent, possible, observed, verified or disputed. A terminated process can leave a changed disk. The absence of a launch receipt after a crash cannot establish that a command never ran.

## Scheduling and progress

At each boundary apply the following order. Compute the full eligible set before choosing, so an early blocked operation cannot starve its siblings.

1. Consume the next durable input once. Validate sequence and binding. Deduplicate repeated receipts. Reject stale control generations, mixed targets, incompatible versions and conflicting duplicate contents.
2. Resolve existing actors, evidence-delivery faults and hard safety conflicts. Preserve custody until settlement is proved. Allow only compatible monitoring, containment and recovery of recording while affected work is fenced. No operator decision can manufacture settlement.
3. Apply any pending stop or pause before dispatch. Re-evaluate remaining coverage after effects settle. Recompute required proof invalidations, open incidents, deadlines and optional conditions. Do not let a new command slip between a control action and its acknowledgement.
4. For each unmet obligation consider the next ordinary operation, exact remaining interval, compatible alternate, reconciliation, delayed challenge or safe final observation. For each excluded candidate record the missing premise and what would change it. Distinguish order barriers from dependencies requiring proof.
5. Prefer settlement and time-critical observations, then an eligible overdue revisit, then independent forward work. Rotate ties deterministically by last served sequence, catalogue order and range. During repeated recovery, give eligible forward work a turn between revisits unless a safety deadline requires otherwise. A permanently blocked front item cannot consume a turn. Yield to independent jobs while waiting.
6. Before effectful dispatch, check the exact action against the current revision, generation, approved bytes, effect budget, identity, usage, worker and recording state. A changed premise returns a new observation. A changed effect requires an amended review. Persist intent and recheck volatile facts at the launch boundary. Never trust a preview token after its assumptions change.
7. If nothing can run, distinguish a justified timer, an external dependency, a user decision, a terminal disposition and an internal contradiction. A wait must name a question, a wake condition, a clock and the consequence of each answer. No tight loop on the same evidence. An unchanged state and repeatedly rejected assessment is a coordinator defect to diagnose, never permission to settle by fiat.
8. Before final review, independently enumerate uncovered obligations, applicable alternatives and due challenges from recorded facts. Compare with the proposed omissions. Return an overlooked authorised action to selection. Complete safe useful work even after a disqualifying finding. Capture final health after the last material action when permitted.

**Liveness criterion.** A transition must add a fact, advance a range, settle an actor, change an incident or control state, consume an explicitly bounded probe, or schedule a meaningful wake. Repeating the same unanswered question requires new information or an eligible observation interval. Expiry of one route does not expire a useful job. Conversely, inventing another retry cannot justify indefinite churn. Show the blocked cause, next eligible check and accumulated wait. Measure the longest delay of every eligible peer.

**Clocks and limits.** Track elapsed job time, active surface time, human decision time, worker wall time, acknowledged suspension, firmware elapsed time, controller queue delay, evidence waits and test-harness deadlines separately. User-space suspension does not freeze device activity. Charge active work until its actual boundary, then exclude menu-only waiting from the surface budget. Firmware continues ageing during a pause. Never relax a hard worker or custody deadline because a menu is open. Persist elapsed amounts and boot IDs. Do not compare absolute monotonic timestamps across boots.

**Automatic recovery.** Auto may run only reviewed feasible alternatives. Ask requests the particular unresolved choice. Stop suppresses optional remedies. All modes retain mandatory containment and truthful evidence. A smaller explicit limit is binding. Do not silently refill per-incident or per-order budgets by selecting Retry, changing methods or restarting. A delayed observation, alternate read-only probe and destructive correction have separate authorisations. No additional write follows from a diagnostic delay.

## Crash and recording protocol

Use a versioned append-only job history with verified segment links and a durable decision sidecar. Reuse the existing [history format readers](../../../source/disktest/job_history.py) for their declared input versions. A checkpoint accelerates replay only when its input sequence and digest match a verified prefix. Unknown versions, duplicate JSON keys, length violations and broken chains cannot restore authority. Append new records to a verified continuation segment. Never repair history by dropping inconvenient observations.

| Last trustworthy boundary | Allowed next action | Forbidden assumption |
| --- | --- | --- |
| Before durable intent | Revalidate and propose the action again if no earlier actor can exist. | A stale proposal grants authority. |
| Intent durable, launch uncertain | Search for owned actors and reconcile exact potential effects. Preserve uncertainty after a reboot even if the process disappeared. | No launch record means no write. |
| Actor started or leader exited | Settle group, children, outputs, local helpers and any firmware activity. Retain locks, escalate containment visibly if necessary. | EOF, a signal, timeout or leader exit settles every actor. |
| Worker settled, effect or receipt missing | Obtain independent, compatible layout, persistence, generation or content evidence. Carry the precise unknown extent conservatively. | Repeat a writer to make the result easier to prove. |
| Proof accepted, later event invalidates part | Subtract affected intervals from applicable current evidence. Keep unaffected pieces and completed historical test evidence where the predicate allows. | A historical success proves current data after a rewrite. |
| Review recorded, no final decision | Rebuild the pending list from the verified prefix. Validate the current owner generation and any in-flight change. | A preview authorises work or releases stock. |
| Prepared result, mandatory close incomplete | Settle writers, verify all references and recovery inputs. Retry delivery only if trustworthy. | A prepared result is a published PASS. |
| Decision committed, acknowledgement or export lost | Verify the existing decision ID. Redeliver or re-export it idempotently. | Start device operations or publish another verdict for the same job. |

Each operation with side effects, including firmware commands, finalisation and local evidence replacement, needs a stable identity, causal parent, reviewed intent and durable preparation **before** the possible effect. At most one actor may hold the dispatch token. A process crash between effect and acknowledgement makes exact-once execution unprovable. Do not promise it. Resolve ambiguous outcomes by observation. Never use a fresh token to repeat the same uncertain effect.

**Stored continuity.** A live session retains exclusive ownership through Retry review. A deliberate close never silently reopens. Process loss, missing lease, external writer, changed instance, restart, controller reset or reboot suspends authority. After re-acquisition rebind identity, aliases, namespaces, geometry, policy, layout and effects. Explicitly account for the interruption window. Use only predicates with independent continuity proof. Content-sensitive proof that cannot be re-established remains historical. Grant new effect scope only by the required review. RC11 and earlier settings and job files retain their historical meaning. They cannot authorise RC12 writes or import interval credit. The reported workshop jobs are diagnostic examples, not live resumable jobs.

### Where Retry ends

Apply the [three continuity cases](../rc10/CONTINUATION-PLAN.md#7-resume-without-losing-work-or-reusing-stale-authority) and [R10-07](../rc10/POSTMORTEM-AND-PLAN.md) alongside the deferred DT090-038 entry in the [original register](../requirement-status.csv). R12-01 and R12-02 apply to a live approved job. A restart cannot be the implementation of Retry.

| Boundary | Required behaviour | Acceptance control |
| --- | --- | --- |
| Live supervisor and continuous custody | Resume or Retry in the same job with revalidated obligations. Never re-enter setup. A stopped child may still own an effect. | A12-01, 05 and 13. Keep selection and prior proof. Refuse a second worker. |
| Same process, continuity disputed | Keep the job and facts visible. Restore only what revalidation proves. Stop incompatible new effects. A changed physical target needs a separate explicit job. | A12-02 and 12. Neither the same path nor a retained menu grants continuity. |
| New process, restart, unplug or reboot | Inspect and reconcile the recovered history. Preserve disputed effects, prior spend and the reason for interruption. The ordinary fresh invocation restores settings only. Permit verified report recovery without accessing the device. | A12-14 and 15. Kill the controller with the worker alive. Reopen after it exits. Both observations must preserve the uncertainty until resolved. |
| Committed job | Verify or redeliver the record. New work requires a separate job. No second verdict or inherited authority. | A12-14, 15 and 22. Lose the final acknowledgement and observe zero drive commands on redelivery. |

**Separate feature boundary.** Durable evidence, containment, inspection and safe redelivery are required now. Carrying media proof into a new process to authorise further device work remains disabled by default and outside the live Retry change. It requires a separately reviewed continuity contract, fresh custody and approval, and its own positive and adversarial qualification. A green replay test alone cannot enable it. Where continuity cannot be proved, preserve the history and identify the smallest fresh verification needed. A fresh settings screen cannot clear a disputed write.

### Recording and concurrency

**Storage.** Independently prove held file, directory, mount, owner, aliases, underlying disks, external journals and persistence for each required destination. Treat a missing entry during enumeration as a possibly inconsistent snapshot. Retry a bounded fresh observation at the same pre-effect boundary, checking both mount and dependency set for stability. Disregard unrelated churn only when every possible dependency has positive proof. If unknown, stop admitting effects and explain the unresolved relationship. Never bypass a failed writer by switching to a silent sink. Preserve its verified prefix. Reserve closure capacity for all outstanding work. If a replacement segment is allowed, verify the new destination, link the last durable digest, expose any missing interval and reconcile it before proceeding. A trustworthy writer cannot retroactively create missing evidence.

**Parallel jobs.** Keep per-target leases across aliases, parents and children independent of users and logging directories. Avoid holding a controller permit or a writer queue while waiting for human input. Queue diagnostic or topology-heavy work on the verified shared controller when contention is measured. Stagger wakes. Avoid global serialisation of healthy transfers. A reset invalidates affected bindings, an unrelated controller keeps working. A shared storage failure can affect several jobs. Attribute it to storage, never to all their drives. No automatic device reset, capability escalation or host configuration change.

## Review and delivery

1. Persist the current evidence and proposed assessment. Interactive review is a recoverable checkpoint with a visible reservation. It may show earned coverage and unresolved work. A final grade remains pending until close. Do not require input merely to keep an approved unattended procedure advancing.
2. A live Retry, Change or Go is a recorded control event against that checkpoint. Retain the old checkpoint and show exactly which proofs the new action may invalidate. Only start an amended revision once required approval is recorded. Cancel and Back leave the previous revision intact.
3. For noninteractive completion, bypass the interactive review. A fully automatic run must not park at an unexpected prompt. In interactive mode with no operator present, finish all safe approved work, including selected automatic finishing actions. Do not auto-approve new ones. Leave the review visible and the job recoverable. Never silently release or undo an existing tested result on idle timeout. A control-terminal loss follows the settlement protocol.
4. Before irreversible discard or detach, settle pending retries and explicit requests. If further review is needed, defer incompatible final effects. Inform the operator in the initial preview that an already approved automatic discard or detach can prevent later continuation. Never add a new stop for a healthy unattended run solely to offer an optional retry.
5. On Done, re-evaluate any stale final evidence, settle all actors, reserve and sync the prepared result and mandatory histories, verify the declared inputs and atomically commit one decision. The commit references closed digests. Its receipt and optional later export cannot be inside their own hashed inputs. Support re-delivery without target access. If a mandatory sink is irrecoverable, return a single explicit delivery failure with the verified prefix and no success code. Avoid duplicate emergency banners.

**Independent end check.** The checker reads accepted observations and the approved contract, recomputes interval partitions, unmet obligations, blocker scope, due wakes, current health and open findings independently of the selector. A surviving unknown actor requires containment. An available safe path prevents a terminal unresolved result. A true prohibition may justify STOP. An unresolved, exhausted assessment may justify HOLD. Only a failure to run, trust or deliver the automation after applicable alternatives are exhausted permits DISKTEST ERROR. A binding rejection is retained even alongside a delivery fault. Do not downgrade an established failure to a clean skip or discard independent adverse evidence.
