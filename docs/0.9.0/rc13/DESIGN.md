# RC13 controller replacement and delivery plan

**Field amendment · 16 December 2026 AEDT.** Use the [workshop implementation order](WORKSHOP-PLAN.md) for the next candidate. [Observed failures](FIELD-REVIEW.md) bring cleanup reconciliation, SCSI evidence independence, surface controls, live rendering and installation into the immediate scope. Keep the existing controller ownership and deletion criteria. Later cross-process authority and unattended use remain separate decisions.

**Decision on 16 December 2026 AEDT. Replace the controller in place.** Retain the tested command adapters, identity and custody checks, proof ledger, current user choices and terminal presentations. Replace exception-driven routing in slices, beginning with the cases that can change a grade or the target of a write. The first implemented slice is [62d938c4](https://github.com/Julesc013/disktest/tree/62d938c4e55f08a8aaaf0c077c8f5f8870fae5cc). This is engineering evidence. RC12 acceptance is suspended. RC13 is unreleased.

## 1. What the workshop is buying

An operator checks the order and the actual target, reviews one procedure and authorises its effects once. The program should finish everything still possible, wait intelligently for transient problems, and account for every effect. The last screen tells the operator what was proved, what remains, whether cleanup is verified and what action is safe. A trial with eight specified drives on the intended controller is physical qualification on that bench. A short run tests its actual scope. It cannot by itself establish overnight reliability, coverage of other drive families or permission to transfer stock.

The operator should be able to answer four questions without reading Debug. Which drive is this and can it still be acted on? What is the current step and what evidence is missing? What is going to happen next and when? Can this drive be used, and was the agreed final state achieved? If answering any of these takes a source-code search, record it as an interface failure.

The normal acceptance order is the same across ordinary generic media. Configurations change required facts, mechanism and allowed effects. HP/HPE generic means the ordinary full-read default. It does not imply a blanket prohibition on all writes. A specialist, unsupported geometry, conflicting identity, prior contents to preserve or mandatory external acceptance limits what can be attempted and claimed. A capability is never authority. A surface selection of Read, SMART Long or Skip can still include partitioning, sample writes, formatting and cleanup.

### Seven operator checkpoints

| Checkpoint | Current operation keys | What advances the order |
| --- | --- | --- |
| Identify and approve | Intake and preflight | Bind target, epoch, geometry, work order, protection, effect scope, acceptance minimum and host evidence location. |
| Establish health | `baseline`, `short` | Keep comparable initial health and determine whether the required firmware test was newly completed. |
| Establish scratch | `prepare` | Reconcile exact partition geometry, both tables, persistence, kernel view and custody. |
| Exercise scratch | `front`, `filesystem` | Account for sample comparison, format, persistence and read-only filesystem verification separately. |
| Leave scratch | `teardown` | Settle both users, verify ownership, clean the approved child and parent, confirm final topology and signatures. |
| Fulfil coverage | `zero`, `compare`, `tail`, `read`, `long`, `discard` | Do only the selected operations. Bind exact ranges, order, verification and any approved deallocation to their current content generation. |
| Verify and close | `post`, `remove` and decision | Review all observations since baseline. Obtain fresh health after material work. Reopen eligible gaps before committing. Treat optional detach as a separate acknowledged effect. |

These seven checkpoints are a presentation model. The fourteen keys are the independently testable obligations. Expanding a checkbox into several commands does not create a new drive procedure. The [existing per-operation proof contracts](../rc12/OPERATIONS.md) remain the detailed specification. The [source register](../rc12/TRACEABILITY.csv) has 623 rows, including historic and review entries. Those rows are a provenance index, not a claim that 623 independent requirements were satisfied.

## 2. What actually went wrong

1. The final identity refresh performs a real health query. It was treated as a route to another report. The next query replaced the first snapshot. A single job could print a failed health status and approve FAST, offer Retry and approve FULL. Output, export and decision ID agreement only proved that consumers shared the same erroneous conclusion.
2. A weak reference indexed the first timed-out health result. The retry loop replaced its last strong reference. Garbage collection could change how many reads the approved budget allowed. The original must remain owned until that question is closed.
3. The program had a pure scheduler and a catalogue, yet exceptions could leave the normal loop and enter an alternative final-observation path. The two paths had different custody tests. After an exhausted read-only check, an approved and still provable cleanup was sometimes never considered.
4. A successful process exit does not settle contradictory current report text. Conversely, changing a non-zero status to a generic error before binding the contemporaneous device response can discard a real failure. A historical error-log row and current failed health are different observations.
5. Successful barriers from another step can have identical arguments. Time and source order matter. The check must prove persistence after this format on this child, followed by these observations. A second live check belongs after a potentially slow flush and immediately before wiping.

### What the first slice changes

| Concern | Implementation and direct falsification |
| --- | --- |
| Retain current evidence | `Execution.retain_health_delta` accumulates attributable changes. `retain_post_report` keeps final status facts. The latest report still has its own identity. Reverse the adverse and healthy reports and inject a changed serial. |
| Current native contradictions | Explicit current failure text, command I/O diagnostics and structured errors prevent a clean decision. Inject each at discovery, final read and on replacement. Historical self-test rows remain a separate control. |
| Bounded recovery | A settled silent missing health report may repeat under the existing authority, deadline and count. Hold the original handle locally. Re-evaluate time at dispatch. Force collection between reads, then exhaust, disable and interrupt recovery. The command runner also caps actual launch time. |
| Cleanup | After the approved repeat count is consumed by pure silent read-only filesystem deadlines, Auto may enter a cleanup and post restriction. Verify the accepted child, format effect ID, ordered current barriers, exact checks and open findings. Revalidate after the flush. Supply a changed child, a foreign result, previously valid barriers, missing progress or a failed signature inspection. None may grant cleanup credit. |
| One operation runner | Both ordinary dispatch and a restricted post-stop observation use `Execution.attempt`. A local helper, firmware task or active command blocks entry. The scheduler and independent admission check both enforce restricted scope. |
| Presentation | An attempted incomplete read is described as incomplete. Unselected work, current partial proof and a complete logical read remain distinguishable. |
| Delivery | The RC13 development identity binds the public RC12 predecessor. One reviewed settings history replaces a growing compatibility matrix. Preserve the RC7/RC8 exception and reject unknown writers. All nine gates start open. |

These changes cover specific cases. The error boundary still owns some decisions. The live Retry offer still has prerequisite restrictions. No session journal grants a new process authority to resume a write.

## 3. Source accountability

Scope is the 73 Python modules under `source/disktest`. Counts include blanks, comments, docstrings and simulation. They exclude tests, documentation, installer, launcher, build tools, wheels and the independent LSBLK application. Each module is assigned to one primary responsibility. The groupings are design judgments. Physical counts are reproducible. An `if` statement is a syntax node, often an indispensable guard. It does not correspond to a unique operator route.

| Responsibility | RC12 lines | First RC13 slice | Engineering action |
| --- | ---: | ---: | --- |
| Procedure, admission, model and proof | 8,261 | 8,379 | Remove routing from exceptions and duplicate work selection from presentation. Keep a separate negative verifier. |
| Interface, reports and launch | 7,055 | 7,058 | Derive status, preview and final outputs from one typed snapshot with independent detail levels. |
| Journals, settings and delivery | 5,851 | 5,842 | Store evidence once and refer to it by typed identifier. Preserve durable, off-target recovery records. |
| Device, health and topology | 5,756 | 5,760 | Normalise reports into scoped observations. Keep raw protocol facts and attribution. |
| Commands, workers and ownership | 5,005 | 5,044 | Separate supervision from decoding and terminal presentation without losing actual child custody. |
| Recovery and surface work | 2,417 | 2,421 | Use one question and one budget per missing fact. Preserve interval and generation accounting. |
| Simulation and scenarios | 561 | 561 | Generate stateful sequences and keep independent expected results. |
| **Total** | **34,906** | **35,065** | **Net +159 lines. This slice has not reduced product size.** |

RC12 had 29,868 lines after dropping blank, comment-only and docstring lines. The first slice has 29,993. Function definitions including nested definitions went from 1,319 to 1,334. Both trees have 457 distinct internal module import pairs. The published RC12 runtime included 33 byte-identical modules and 1,100 same-module function bodies with the same parsed structure as RC11. Untouched code is in scope. Those counts alone establish neither quality nor duplication.

| Owner under review | Measured issue | Replacement boundary and deletion test |
| --- | --- | --- |
| `execution_flow.py` | RC12 had 3,498 lines. The first slice has 3,570. The main execution method went from 249 lines to 105. | One selector, one attempt, one closure. Remove the separate exception decision about when to investigate or finish after the same inputs produce a valid proposal. |
| `command_runner.py` | 1,886 lines including an 880-line `_run`. | Keep one worker owner. Extract immutable launch requirements, stream observation and settlement facts. Verify cancellation with actual subprocesses and open descriptors before removal of each old path. |
| `disk_health.py`, `health_observation.py`, `linux_discovery.py` | Discovery, decoding, route selection and health interpretation cross several modules. | One receipt per response. Preserve route, target, validity, counters and diagnostics regardless of caller. Remove dependence on mutable last-response fields. |
| `plan_model.py`, `completion_actions.py`, `settings.py` | Recompute approved descriptions under multiple callers. | Compile a reviewed immutable command specification per revision and instantiate only explicitly permitted ranges and endpoints at launch. Drop repeated command construction only after equivalence and stale-input rejection. |
| `evidence_ledger.py`, `job_history.py`, `decision_record.py` | Evidence, durability and grading are related but distinct responsibilities. | One writer owns journal order, one reducer owns accepted facts and one assessment owns outcome. Read-only reconstruction must agree before a summary can be trusted. |
| `engine.py`, `operator_review.py`, `terminal_ui.py`, `reporting.py` | Menus, live state, final cards and reports can diverge in wording or eligibility. | Views display the same decision and reason values. Preserve the existing CLI, keyboard and display contracts until explicit usability trials warrant a change. |

On a simulated SATA SSD with Skip, measuring only `Execution.execute`, the release executed 8 operations, selected 9 times and assessed once. It rebuilt the command plan 19 times and generated 171 command rows. The corrected development input rebuilt it 20 times and generated 180 rows, with 62 simulated commands compared with 61. The extra gate protects a real boundary. Separate immutable construction from fresh checks before trying to reduce work. Counts are not elapsed-time measurements. Do not memoise the current mutable configuration or skip identity revalidation to improve them.

### What the wider sweep changed

The [second correction](ACCEPTANCE.md#position-by-position-health-test) adds another 26 physical lines to the application, bringing it to 35,091. The first controller replacement reduced the main method but has increased the size of its host module. The stronger conclusion is that each observer needs to deliver facts before any caller applies progression policy. Moving the loss from the last two reads to a topology refresh would still fail that requirement. Recheck every observed position after each new query route. The goal for the next slice is deletion of duplicated decision code while holding this complete set of controls fixed.

The [preflight correction](ACCEPTANCE.md#initial-health-disputes) brings the runtime to 35,149 lines. A read-only call trace at [ff12a45a](https://github.com/Julesc013/disktest/tree/ff12a45af09ad59d7aab3e3dfd0ac0e6b78cd534) measured 221 command-plan builds within twelve simulated executions. The six profiles were SATA SSD, SATA HDD, HPE HDD, SAS HDD, NVMe SSD and an unsupported 520-byte specialist. Each used Skip and Auto. For each individual execution all builds gave identical command arguments and the same complete approval digest. The diagnostic-only controls required three builds each. The ordinary controls required 20 to 24. This measures repeated computation. It establishes neither an elapsed-time saving nor permission to cache a changing target.

For increment B, shadow a compiled procedure while the current checks still execute. Compare actual arguments, identity, backend, scope and generation on every dispatch. Force a changed path, tool, logical size, child, layout, work-order revision, settings digest and consumer separately. Reject any obsolete proposal. Keep live observations and the veto at the operation boundary. Delete repeated structural construction only when all differences are explained. The measurement to repeat is the number of structural compilations per approved revision, alongside the number of real admission checks preserved.

The Linux warning, presentation and scoped approval fixes brought the runtime to 35,185 physical lines, up 279 from the public RC12. The scope remains the same 73 modules. The controller file is 3,638 lines. This is the cost of the corrective work, and a reason to require code deletion as part of the replacement. Run the Linux gate over synthetic observations alongside the ordinary simulated probe. The two can disagree about whether any subsequent observation is admissible.

## 4. Target architecture

The design below describes the intended end state. It is deliberately smaller than a workflow framework. The current catalogue remains the only list of operations. A procedure revision contains selected obligations, effects, predicates, constraints and ordered evidence dependencies. A job contains stable identity, current device instance, effect history, accepted proof, unresolved questions, cleanup obligations and a decision slot. Every transition returns to the same decision point. Display and exports have no authority to schedule or grade.

```mermaid
flowchart TD
  A["Approve ordered obligations"] --> B["Select next missing fact"]
  B --> C{"What can advance?"}
  C -->|Work| D["Recheck live authority"]
  D --> E["Run one bounded action"]
  E --> F["Record outcome and effects"]
  C -->|Uncertain| G["Settle or observe"]
  G --> F
  F --> B
  C -->|Nothing further| H["Assess evidence"]
  H -->|Reviewed change| A
  H -->|Close| I["Commit one decision"]
```

### Information ownership

| Component | Sole responsibility | Cannot do |
| --- | --- | --- |
| Approved procedure | Translate order, capabilities, site policy and consent into one immutable revision. | Convert a saved configuration into permission. |
| Fact ledger | Accept or reject observations including source, chronology, target and range. Reduce effects into current proof. | Dispatch a command or infer success from elapsed time. |
| Selector | Choose one legal next question, operation, wait, review or assessment from explicit state. | Read the clock, poll devices, perform I/O, mutate facts or award a grade. |
| Admission checker | Reject a proposal independently against reviewed scope and current custody. | Choose a different operation or implicitly widen scope. |
| Worker owner | Start, supervise, pause and settle an approved process or local helper. Return typed receipts. | Grade the drive or restart a job. |
| Assessment | Evaluate policy and claims using accepted evidence. Produce one coherent decision including cause and next action. | Repair, re-query, suppress earlier material findings or own UI. |
| Presentation and records | Project the same state and decision into interactive, concise, normal, verbose, Debug and export views. | Change state by formatting it or silently re-grade an old job. |

One method of deciding what happens next is essential. Two independent ways to reject an invalid action are valuable. The negative checker tests invariants with a different implementation. It may veto a write or a pass. It never selects an alternative. There must be no second live dispatcher, generic event bus, plug-in language, database server, additional daemon or separate execution tree per device family in this replacement.

### Required transition inputs

- **Approval.** Revision, operation key, required or optional status, effect ceiling, exact endpoint class and byte domain, alternatives, permitted command shapes, backend identity, policy digest, minimum coverage, user decisions and configuration version.
- **Facts.** Ordered receipt IDs and target epoch, comparable health baselines, active actors, verified and disputed intervals by content generation, unresolved effects, scratch child and owed cleanup, open findings, latest attributable health, time and remaining budgets. No mutable probe snapshot may serve as the whole history.
- **Attempt.** One unique ID within job and revision, purpose, parent question, capture completeness, launch evidence, terminal status and cause set, monotonic timestamps, output references, scope, barriers and actual effects. A question may have several attempts. Each attempt settles once. Only an independently accepted proof satisfies a requirement.
- **Decision.** Job ID, revision, event frontier, actor state, missing facts, completion scope, confirmed findings, current health reference, cleanup status, next action and one durable decision ID. Reopening before commitment creates an amendment. Viewing a closed job cannot execute anything.

A proposal immediately loses authority if the target, topology, live use, scope, actor, required journal, command identity or approval changes. Planning, receipt replay and rendering must work without access to devices. Any transition can be replayed offline given explicit observations, clock ticks, operator events and the initial approved revision.

### How an ordinary setback returns to the procedure

| Observed event | Next legal action | Retained evidence and stopping rule |
| --- | --- | --- |
| Empty, settled, read-only report | Recheck the target and repeat the identical observation while admissible. | Retain original and all repeats. Stop or ask settings and the earliest applicable deadline win. No blank or partial output earns credit. |
| Busy device or controller | Observe useful progress, state and ownership with bounded backoff. | Never fight an external consumer. End if identity changes, actor settlement is unknown, progress expires or policy requires intervention. |
| Read fails or returns an unproved count | Retain independently proved intervals. Split or re-probe the smallest relevant range plus controls under the reviewed incident budget. | A timeout or single transport error does not condemn media. Retain independent evidence of drive failure. |
| Write, format, discard or partition result unknown | Settle the command group and reconcile the actual state. Do not schedule another mutating attempt until identity, scope and state are explained. | A missing barrier is a missing barrier. A missing comparison is a missing comparison. Neither justifies repeating an entire multi-terabyte write. |
| Firmware start ambiguous | Read activity, scope, progress and suitable result history. Wait on known work. | A second start may overwrite the only useful result. Do not infer completion from old records or issue a conflicting command. |
| Successful format, exhausted read-only check | Revalidate creation and both barriers, then only the previously authorised cleanup and final health where safe. | The failed check stays missing. No permission for a repeat format, host traversal, discard, detach or PASS. |
| Confirmed attributable rejection | Preserve the first bad observation and finish only still-authorised independent checks. | A later healthy snapshot cannot erase a verified failure. Record whether any cleanup or final assessment was prohibited. |
| Ctrl+C, explicit finish, power loss | Ctrl+C requests controlled inspection. Stop, skip, finish, quit and process loss have different effects. | Settle or explicitly retain uncertainty. A process restart first inspects evidence, reacquires scope and seeks fresh authority. Never assume ownership of old workers or absence of writes. |

A delay of two minutes is an operator observation to investigate, not a universal timeout. A successful retry must answer the original question. A useful additional probe must eliminate a hypothesis. A wait must have a wake condition, next update and limit. Use a monotonic clock for budgets, close the original question at its existing limit and avoid resetting the timer by changing routes. A wall-clock shift cannot create extra work authority. Record measured controller wait separately from time transferring data. Longer unattended availability is valuable for actual evidence, never an excuse for endless retries.

### Health and outcome rules

- Keep drive health, test completeness and work-order disposition separate. Show the strongest justified action first. A drive can have a confirmed fault and still need independent cleanup. A station can be broken without the drive being defective.
- A complete pass requires every mandatory fact at the agreed scope. FAST is a smaller explicitly permitted claim. It still requires the applicable baseline, sample, filesystem, cleanup, mandatory firmware and current health proofs. A permitted shortening never waives unrelated work. Sparse samples do not prove complete read coverage. A full zero traversal does not prove independent readback.
- A genuine media finding must identify source, target, field, baseline and change or an independently qualifying absolute failure. Historical non-zero values, counter resets, CRC changes, protocol semantics, thermal-only warnings and unfamiliar vendor attributes need their own interpretations. Never write to a growth site just to obtain a clean final snapshot. A limited local remedy requires pre-existing explicit authority and the documented matched-window evidence. No such authority is inferred from time available or a request to finish.
- If only evidence is missing, show the missing fact, attempts, remaining permitted action and reason for stopping. An actual invariant violation, crash or lost required record is still a software failure. An arbitrary missing proof cannot be converted to a routine restriction. Every unexpected error requires a retained minimal replay. Report both drive and station evidence when both were affected.
- Successful work should usually end in PASS or a demonstrated FAIL. Use a separate operational decision such as keep out of stock when qualification is incomplete. Conflating this with drive failure rewards broken equipment. Track unresolved jobs per eligible order so the team cannot improve the software error rate by relabelling errors as HOLD.

## 5. Replacement sequence and exit criteria

| Increment | Implement and delete | Evidence before enabling |
| --- | --- | --- |
| A · landed first slice | One guarded attempt, paired evidence retention, bounded silent rechecks and one limited cleanup recovery. Remove the alternative begin/run/accept sequence. | Original failing witnesses, opposite order, command counts, current-scope controls, independent replay and rollback by individual commits. |
| B · next | Compile immutable requirements and command specifications once. Move the remainder of exception control into one pure selector. Retire the duplicate terminal and restricted observation decisions. | Replay healthy Skip, automatic HDD traversal, changed target, exhausted check, operator stop, mandatory FULL and second-revision Retry. Count compiler calls and actions. Require equivalent commands and an explicit justification for each change. |
| C | Introduce attempt IDs separate from an operation's eventual settlement. Support any eligible missing prerequisite in the existing job. Delete the once-per-stage retry approximation and the need for a successful post before every useful observation. | A transient failure at each of fourteen operation boundaries can only repeat the missing fact. An unavailable prerequisite blocks its dependants while unrelated work or safe cleanup still runs. Prove both zero repeats of successful effects and zero lost failures. |
| D | Replace ad hoc uncertain-effect routes with reconciliation by effect kind. Record which setup, partition, write, persistence, comparison, discard and cleanup facts remain due. | Terminate just before launch, after launch, at partial transfer, between the two barriers, before proof acceptance and after it. Rebind exact epoch and geometry. Demonstrate that uncertain or changed identity never receives a replacement write. |
| E | Build offline replay and interrupted-job inspection over existing journals. Enable resumption separately only after proving writer exclusion and amendment. Remove duplicate long-lived raw report copies. | Crash at every journal and decision boundary. Reject torn, reordered or foreign records. A crash after decision commitment must redisplay the same decision. Measure peak resident memory, journal growth per hour and free-space behaviour under real elapsed load. |
| F | Split worker supervision, typed response decoding and UI projection at the established boundaries. Remove presentation-derived state and duplicate grading text. | Real PTY tests with Ctrl+C before dispatch, mid-I/O, during wait, menu, settlement and final assessment. Test logging and display levels independently. Compare the actual screen, export and decision against an independent expected outcome. |
| G | Freeze exact runtime, repeat independent reviews, build and verify all public formats, then seek a separate candidate release decision. | All nine software gates bound to the frozen input. Physical, operator and endurance outcomes recorded separately. No inherited RC12 approval and no unattended or stable claim from synthetic evidence. |

### When to abandon this implementation

Compare three approaches on the same independent command traces, evidence completeness, ability to replay, code responsibility, effect safety and operator effort. A tactical patch is appropriate for a bounded parser defect. It is inadequate when new work requires adding an alternative way to dispatch. A replacement controller is preferred while the catalogue, adapters, ledger and worker owner can be exercised through narrow seams. A full rewrite becomes justified only if representative slices cannot be separated while preserving the safety evidence, or a smaller independently tested design demonstrates better results on the same adversarial traces.

The first experiment is a non-dispatching replay. Feed one healthy FAST, one recoverable observation, one disputed write, one changed target, one denied cleanup and one amended FULL job through the proposed selector. Compare each next action against an independently written expected trace. Any unsupported write, stale health credit or duplicate terminal is disqualifying. If the decision requires hidden state, expose that input or replace the responsible component. If the replacement still needs to call the old decision code to choose an action, it has failed the separation test. If a future rewrite is warranted, archive immutable evidence, keep the operator contract and drive adapters that pass the same checks, and introduce one replacement owner at a time.

### Prevent the next rewrite

For every behavioural change, require a short statement of the operator problem, one existing owner, an example with a successful continuation and one realistic refusal, the exact evidence used, work that must never repeat, the previous code removed and a rollback boundary. Prove the first divergence before touching the handler. Review test expectations independently of production constants. Avoid tests that merely compare two projections of the same result. Preserve real operator wording and private evidence outside source control. No requirement is silently retired by a test rewrite.

Judge progress using first-attempt completion among eligible healthy controls, false passes, false failures, unresolved eligible orders, crashes, unexplained errors, duplicate effects, missing required observations, cleanup left due, operator interventions, elapsed time after the last useful evidence, terminal clarity, peak memory and retained bytes. Record order count, tested scope and denominator. A safety stop is valuable when justified. A higher pass count by itself proves very little.
