# DiskTest RC11 | One procedure with evidence-based grades

The [published release and verification records](receipts/publication-0af9947/README.md) apply to the controlled workshop candidate. Stable promotion requires field evaluation.

## Revision 3 · Operator choices and qualification boundary

The [operator guide](../../SURFACE.md) governs the current action names and overrides earlier proposals below. Requested duration and logging cadence are independent. A full traversal can exceed an hour. Only distributed reads estimate a window length from verified sample speed. An explicit SMART Long substitution may earn FAST, including when proven unavailable before launch. Failed or uncertain firmware remains adverse. A pressed key cannot clear it. A linked retry starts a newly reviewed attempt after custody ends. Exact cross-attempt interval reuse and arbitrary external pattern manifests remain outside this implementation.

Use the [current checkpoint](../../WORK_0.9.0.md) for evidence. The following design history does not constitute a release decision.

**Approved engineering direction · 14 December 2026 AEDT · baseline [RC10, 4b18af7c](https://github.com/Julesc013/disktest/tree/4b18af7caac9975563cf6ab84566b8ef85ec42b9)**

The operator requests a workload. The approved work order establishes the minimum acceptable evidence. DiskTest gives the strongest grade the actual evidence supports. The operator can shorten the workload without changing what was observed.

## Revision 2 · Controls, grading and regression contract

The following clarifications govern the proposed behaviour below. Use the [checkpoint](../../WORK_0.9.0.md) for implementation status. These requirements do not confer device authority or publication approval.

| ID | Acceptance condition |
| --- | --- |
| R11-01 | Keep the RC10 default full traversal. Record requested cycles, completed cycles and effective minimum independently. A proved first cycle earns its applicable coverage even with repeats remaining. The dashboard distinguishes earned coverage from a final decision pending fresh health and delivery. Later unresolved issues block release. |
| R11-02 | Ctrl+C reports the operation, current cycle and goal, completed cycles, timing, coverage, issues and worker custody. Finish now stops at a safe boundary. Finish after cycle binds to the cycle in progress, naming its number. Between cycles it means the next cycle. A request may never extend the original budget. |
| R11-03 | A cycle is defined by work. Normal retains at most ten grouped summaries per surface step. Verbose groups short cycles at roughly ten minutes. Debug retains every receipt. Keep issues and decisions immediate. Use one live and historical projection. |
| R11-04 | One reviewed procedure resolves permitted actions, area selection and budget. Test shortened coverage, explicit order constraints, optional firmware fallback, held workers, partial writes, persistent effects, samples and post freshness. |
| R11-05 | Review outstanding work and create linked attempts. Never accept unknown effects, regenerate authorisation from settings, or erase a fault with a skip. Offer a fresh test independently. |
| R11-06 | Retain every RC10 method or document its exact successor. Share fixtures and replay inputs without copying runtime decisions into expected answers. Repeat native, installation, transcript, failure, timing and end-to-end qualification before release. |

## 1. The bench experience

Start with the existing identity, ownership, activity, safety and order checks. Keep one Review screen. Show the resolved action beside Auto, why it was selected, the affected drive, what will be changed, the maximum planned writes, expected duration if measurable, and the best possible result. An option unavailable on this target has a visible reason and a safe alternative where one exists.

| Review control | Choices | Proposed default |
| --- | --- | --- |
| Extended surface test | Auto, Read, Write, Write and compare, Compare known data, Skip | Auto |
| Areas | Full disk, Key areas, Distributed sweep, Custom ranges | Full disk |
| Stop after | Cycles, Active test time, Whichever comes first | One cycle |
| Cycles | Positive whole number | 1 |
| Active test time | Positive duration in hours, minutes or seconds | Off |
| Sample coverage | Automatic or advanced window and region settings | Automatic |
| On deliberate early finish | Offer FAST if eligible, Require FULL | Offer FAST when allowed |
| Extended firmware test | Auto, Always when permitted, Off if optional | Auto |
| Recovery | Auto, Ask, Stop at a fault | Auto within approved limits |
| After completion | Done, Review outstanding work, New test, Details, Save report | Done |

**Keep the first screen short.** Initially show only the resolved surface action, area, stopping rule and eligible grade. Reveal dependent controls when selected. Show mandatory requirements separately, with their origin. Never silently ignore an explicit choice. If the operator selects Skip, disable irrelevant area and duration controls for this run and explain what will still run.

For the ordinary HPE example, the first review might say **Auto → Read · Full disk · 1 cycle**. Below it, show **Temporary partition and sample writes will change data. Full read may be ended early for FAST if all remaining conditions pass.** A read-only preservation route must never acquire sample writes through these settings.

**Default behaviour.** Retain RC10's ordinary HP/HPE HDD and SSD full-read preference, and eligible ordinary HDD full zero-write preference. A complete persisted write establishes write coverage. Only an actual comparison proves readback of the expected content. Explicit work-order read, write, verification, duration and cycle requirements always remain binding. Specialist, preservation and unsupported-format restrictions remain separate.

**Settings precedence.** Resolve physical restrictions and evidence requirements first. Intersect these with permissible site and order settings. Apply explicit run choices over saved preferences, then device defaults. Auto chooses inside the allowed set. A saved destructive preference never grants permission. Show affected operations and ask for fresh review if the target, effect, scope or budget changes. Existing RC10 settings retain their historical meaning. A legacy disabled stage is never migrated into permission to accept FAST.

## 2. One operation registry, one plan, one assessment

Keep the [existing 14 operations](https://github.com/Julesc013/disktest/blob/4b18af7caac9975563cf6ab84566b8ef85ec42b9/source/disktest/operation_catalog.py). Attach requirements, applicability, dependencies, permitted alternatives and proof rules to each. A single user-facing surface selection can expand to multiple existing operations. Keep the individual operations visible in Details, Debug and reports.

| Concern | One owner and responsibility |
| --- | --- |
| Requested settings | Settings and CLI schema hold explicit choices and origins. The wizard, CLI and restored settings use the same validation. |
| Resolved work | [Plan model](https://github.com/Julesc013/disktest/blob/4b18af7caac9975563cf6ab84566b8ef85ec42b9/source/disktest/plan_model.py#L455-L575) compiles the target, order, controls, possible early finishes and effects once. Every amendment receives a new revision linked to its predecessor. |
| Ranges | One pure iterator supplies aligned logical intervals, cycle, operation, expected pattern and dependencies to every backend. It never executes commands. |
| Next action | [Pending work](https://github.com/Julesc013/disktest/blob/4b18af7caac9975563cf6ab84566b8ef85ec42b9/source/disktest/pending_work.py) selects the next useful authorised unit, including unfinished ranges, prerequisites, reconciliation, cleanup and fresh post. |
| Execution | The existing runner retains worker ownership, target gates and barriers. Stage handlers report observations. They cannot award grades. |
| Proof | [Evidence ledger](https://github.com/Julesc013/disktest/blob/4b18af7caac9975563cf6ab84566b8ef85ec42b9/source/disktest/evidence_ledger.py#L998-L1109) determines which obligations are proved now. Independent completion checks challenge omissions, ordering and byte arithmetic. |
| Decision and delivery | Preserve one committed decision per attempt. The terminal, JSON, job reader, optional report and exit mapping all consume that decision. |

Model five distinct facts for each obligation. Was it applicable, requested, mandatory, attempted and proved? For example, a deliberately skipped full read may be applicable and requested but optional for the order. A blocked mandatory read remains owed. Keep the reason, user choice, stage, cycle, affected intervals and related incident IDs.

**The important distinction is between the target and the minimum.** The target defaults to FULL. For a generic order that explicitly permits FAST, a shorter finish may satisfy the minimum. If the minimum is unclear, ask during review or withhold stock eligibility. Never infer acceptance from the HP label alone.

## 3. Coverage and test duration

| Choice | Meaning and evidence |
| --- | --- |
| Read | Observe readable logical bytes. Preserve the distinction between readability and correctness against known data. |
| Write | Write the approved pattern and establish persistence over those exact intervals. Display the data-loss warning and resulting content. |
| Write and compare | Write, establish persistence, then independently read and compare to the expected pattern. Keep each completed obligation separate. |
| Compare known data | Require a trustworthy expected pattern or manifest for the same target, generation and intervals. Where absent, explain why comparison is unavailable. Never turn Compare into an implicit write. |
| Skip | Omit the extended workload only. Keep the applicable functional, sample, cleanup and final checks. |

**Full disk.** Cover exactly the exposed logical interval from zero to capacity, including the last valid sector. Reject invalid sizes and overflows. Keep reads, writes, persisted bytes and comparisons separate. A percentage always names the operation, cycle and denominator. A complete read says nothing about whether every byte was written.

**Key areas.** Use aligned head and tail windows, representative interior positions, the verified scratch boundaries, relevant known logical transitions and any previously disputed ranges with neighbours. Deduplicate overlaps and disclose any exclusions. Do not infer internal platter tracks, heads, flash layout or physical coverage from a logical address. Never add writes to discovered user metadata or specialist areas merely because they are interesting to read.

**Distributed sweep.** Divide the logical range into bands. Select one aligned window per band, rotate offsets between cycles and retain the sequence for replay. Revisit suspect areas separately. Count unique bytes and repeat traffic separately. Prefer a reproducible order that samples across the whole device early when time is limited. Provide estimated write volume before approval, especially for repeated SSD workloads. The companion model's 64 bands and 4 MiB windows are examples for testing arithmetic, not a validated sampling policy.

**Custom ranges.** Accept explicit units and start plus length, preview resolved byte boundaries, and reject ambiguous, out-of-bounds or incompatible geometry. Never round a destructive request outward. Merge redundant intervals within one cycle without eliminating intentional work in later cycles.

**Stopping rules.** One cycle means one complete traversal of the selected areas using the selected action. In time-only mode continue rotating through cycles until the active budget expires, subject to any separate write cap. In combined mode stop on the first limit. Keep a separate wall clock. Active surface time includes actual surface activity and associated recovery. Exclude confirmed pauses, initial setup and final health. A worker still running behind a menu consumes active time. Avoid starting a large new extent near the deadline. Report any overrun while settling workers, persisting data, finishing mandatory verification or gathering final health. Never promise an exact shutdown at the duration boundary.

Record cycle counts independently. Two half-finished cycles cannot complete a two-cycle requirement. If one full pass was proved before an optional repeat was stopped, retain the completed proof if still valid. Display the incomplete repeat explicitly. Rewrites invalidate overlapping earlier comparisons. Repeated reads of one window cannot inflate unique coverage. A sparse result can meet a full requirement only if the evidence independently proves every required byte, action, order and cycle.

## 4. Ending the long step after it has started

Use Ctrl+C to expose **Resume**, **Finish surface test now**, **Change remaining work**, **Details** and **Quit job**. Keep the alternatives distinct. The confirmation previews the likely grade, remaining checks, data already changed and unresolved effects. If FAST cannot be earned, state exactly why before the operator decides.

1. Stop issuing new surface requests. Retain ownership of any outstanding command and observe its actual state. A requested stop is not a settled stop.
2. Verify the same target, geometry and ownership. Keep exact proven ranges. Reconcile any in-flight change and establish required persistence. Leave uncertain effects uncredited. Never repeat a write simply because the process stopped reporting.
3. Preserve every recorded error and recovery challenge. A skip after a timeout, failed comparison or medium error cannot remove that finding. Resolve the original cause under the existing recovery rules before considering a grade.
4. Complete any outstanding FAST evidence under the approved plan. Ordinary HDD zero-write plans may lack a tail sample. Pre-authorise a conditional sample when compatible, use a valid equivalent observation, or request a separate decision. Do not overwrite a required final zero pattern to obtain a sample.
5. Suppress an optional automatic extended firmware fallback after deliberate shortening. Continue explicitly required firmware work. Distinguish a deliberate early finish from a genuine failure needing investigation.
6. Settle cleanup, obtain fresh final health after the last material effect, verify mandatory records and commit one decision. Update the predicted result live but never publish it as final before evidence closure.

**Partial writes.** A deliberate early finish can earn FAST after a write only when the modified footprint is known, effects are settled, all required sample and comparison obligations hold, the resulting content state is admissible and no incident remains unresolved. Report partial overwrite conspicuously. If the work order requires a fully zeroed drive, the minimum remains unmet. A partially written disk cannot receive a complete write or sanitisation claim.

## 5. Decision rules and compatibility

| Evidence at closure | Result |
| --- | --- |
| All applicable core and full obligations proved, with current final health | PASS · FULL, naming read, persisted write or verified write |
| All core obligations proved and shorter completion explicitly permitted, no unresolved faults or effects | PASS · FAST, with the omitted work and actual coverage |
| Full work required but incomplete, a required sample missing, unresolved fault or unknown effect | HOLD, with a specific outstanding action |
| Confirmed disqualifying device failure | FAIL, retaining the supporting evidence across retries |
| Access or continued work prohibited | STOP, preserving any known device failure separately |
| Program invariant violated or durable evidence cannot be established | Explicit execution or recording fault, with last verified checkpoint and no unsupported PASS |

Keep drive findings, permission to continue, delivery status, coverage grade and order acceptance independent in the record. Multiple facts can coexist. An optional export failure after a durable decision should offer export retry without repeating drive I/O. A failed mandatory journal cannot produce a trusted new decision.

RC10 has four public outcomes. Adding HOLD and a grade requires a versioned interface change. Keep FAST visible in the first result line, JSON, saved reports and batch output. A legacy consumer that accepts any PASS or zero exit must not silently admit FAST as FULL. Default to a distinct machine outcome for FAST until the caller explicitly opts into the new contract. Test old consumers and migration before selecting numeric codes.

## 6. Completion menu and recovery

[RC10's completion menu](https://github.com/Julesc013/disktest/blob/4b18af7caac9975563cf6ab84566b8ef85ec42b9/source/disktest/engine.py#L44-L75) offers Done, Details and Save report. Add **Retry outstanding work**, **Finish full coverage** and **Start a new test**. Show the count of actionable items and reasons for unavailable choices. Done remains the safe default. A new test always returns to target selection.

Retry opens a proposed difference against the last decision. Preselect all eligible missing, interrupted, failed, skipped and invalidated checks. List blocked items separately. A verified targeted retest may investigate a confirmed failure but cannot delete it. Rebuild the smallest dependency set. Successful unrelated work remains intact where continuity is proved.

| Last durable observation | Next useful action |
| --- | --- |
| Read proved on a prefix, then skipped | Offer missing intervals and any required challenges. Recheck current final health afterwards. |
| Write persisted, compare missing | Compare against the retained expected data without rewriting. |
| Write may have occurred, receipt missing | Reconcile the effect first. Never assume the interval is untouched. |
| Scratch area removed before a failed filesystem check can be repeated | Preview any necessary recreation, its effects and required new approval. |
| Failed optional report export after a committed decision | Re-export the same decision. No drive work. |
| Detached, replaced, changed geometry or unproved ownership | Block carry-over, preserve history and explain the required rediscovery or fresh test. |

Place the loop outside the closed execution. A retry creates a linked attempt with its own approval and decision, referring to previous proof by immutable IDs. A prior FAST decision remains historically true even if the later attempt fails. Show the newest disposition for the job and retain the earlier history. Offer continuation before optional irreversible finishing operations where possible. Honour an already completed detach or discard. Never reuse content proof invalidated by those effects.

For same-session continuation retain exclusive custody through the decision where possible. After a process restart, loss of custody or reboot require a separate continuity assessment. [RC10 history](https://github.com/Julesc013/disktest/blob/4b18af7caac9975563cf6ab84566b8ef85ec42b9/source/disktest/job_history.py#L121-L150) explicitly forbids reusing approval or coverage. Keep that interpretation for old records. For new records retain a protected chain linking intent, dispatch, observed termination, exact effect, barrier and verification. Check identity, namespace, geometry, policy, evidence integrity, content continuity and external writers. A matching serial alone cannot prove unchanged data. Preserve historical effort even when fresh proof is required.

## 7. Implementation and release order

| Commit group | Deliverable and acceptance test |
| --- | --- |
| 1. Freeze RC10 | Preserve the 12 observations in the companion packet. Add reduced regressions for deliberate mid-read and mid-write stops, false upgrades and unexpected extended self-tests. |
| 2. Requirements and grading | Implement a pure decision function with explicit minimum, target, evidence and exit compatibility. Demonstrate no PASS from unresolved incidents, unknown effects, stale health or incomplete mandatory evidence. |
| 3. Shared planning | Compile settings into one operation graph and expose resolved choices across CLI, wizard, saved preferences and report. Test that identical intent gives identical effects. |
| 4. Interval progress | Establish versioned checkpoints, interval subtraction and invalidation before enabling interruption and retry. Compare against a small independent block map. |
| 5. Surface execution | Implement Full, Key areas, Distributed and Custom with cycle and time limits. Reuse existing command builders, validators and admission checks. |
| 6. End early and retry | Implement the bounded stop, conditional sample completion, linked attempts, final health refresh and retry preview. Prove no duplicate mutation or retrospective grade change. |
| 7. Fault qualification | Inject failures at every intent, dispatch, exit, barrier, comparison, journal close and decision boundary. Exercise simultaneous jobs, full storage, disconnects, reboot, repeated Ctrl+C, reduced permissions and changed devices. |
| 8. Delivery | Reconcile RC10 test IDs, replay workshop logs as sanitised fixtures, review terminal captures, build and install all four formats, repeat native and concurrency checks, review independent evidence and seal a separate candidate. Preserve RC10. |

**Reliability target.** Require zero uncaught exceptions, false passes, lost confirmed failures, duplicate unauthorised effects and unexplained missing jobs in the declared test matrix. Every reachable decision must have a visible reason and next action. For an impossible combination, explain the conflict before execution. Under real power loss or storage failure, protect committed evidence and mark uncertain work. Neither perfect recovery nor zero possible crashes can be guaranteed.

## 8. What was actually checked for this proposal

The companion archive contains source and output for three distinct experiments. No physical device was used.

- **Existing RC10 behaviour.** Twelve controlled simulations across HPE HDD, ordinary SATA HDD and SATA SSD. All three defaults passed. Injecting a skip at stage entry or disabling the default full operation left a required gap. Disabling all extended work also left that gap. All nine incomplete runs returned exit 3 with current final health. Stage-entry injection does not represent an actual in-flight cancellation.
- **Checkpoint boundary.** Six additional simulations used a 32 GiB plus 512-byte target. For reads, zero writes and comparisons, the three clean controls reached capacity. When a skip was injected immediately before the second checkpoint, all three retained exactly 16 GiB of the relevant evidence, including persistence for zero writes. All reached fresh final health and reported incomplete. The skipped read and write triggered the optional long firmware fallback. The skipped comparison did not, because the full persisted write had already completed. No actual worker was interrupted.
- **Proposed rules.** A separate Python model checked 5,376 combinations of abstract evidence facts, 40 single-range retry states, 3,096 small synthetic geometries and six large capacity and sector-size combinations. These include artificial and unreachable combinations. They test the internal consistency of the proposed rules, not the RC11 implementation or real hardware. They do not estimate the probability of detecting a bad disk.

**Pilot priority.** Collect paired observations on the same authorised bench drives. Record what the FAST checkpoint would have concluded and then let the full procedure finish. Count every case in which later work discovers a fault or prevents release. Keep the original status and cause, including controller problems. This directly measures the risk of relying on FAST for the workshop's actual workload.
