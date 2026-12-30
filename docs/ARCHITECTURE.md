# DiskTest architecture

**30 December 2026 · Target design for the 0.9 restart.** [Next action](../TODO.md#next-action) · [Decisions](0.9.0/rc14/DECISIONS.md#restart-decisions) · [Procedure](0.9.0/rc14/PROCEDURE.md#restart-procedure) · [Operator experience](0.9.0/rc14/WORKSHOP.md#restart-interface) · [Acceptance](0.9.0/rc14/ACCEPTANCE.md#restart-examples). The proposed files and signatures below are a design for an empty implementation tree. The [RC23 implementation](#from-selection-to-closeout) remains available for diagnosis. No new runtime has shipped.

## Design from the finished program backwards

A technician can name any Linux block device or eventually choose it from a table. The program identifies that one target, determines what this order may do, collects the order, obtains one approval and runs the applicable steps. It observes the effects and gives the technician and auditor the same reasons for its assessment. Another workshop can change rules. A different terminal, discovery route or transfer command cannot silently change a grade.

| Finished capability | Last responsible boundary | Smallest 0.9 implementation |
| --- | --- | --- |
| Direct CLI, keyboard table, scripted input, future front ends | Each supplies a device reference, order fields and explicit decisions to the same procedure. | One argument or one line of input, one preview, one Start. No picker in the direct route. |
| Every bus and new drive model | Linux gives a device and topology. Transfer logic consumes an opened target and aligned byte ranges. Health parses returned fields. | All transports immediately. No bus dispatch for generic I/O, no device catalogue or cable question. |
| Different workshops, return conditions and test choices | Resolve an immutable plan from the job, observations and typed site values. | Ordinary typed defaults in one file. No general rule interpreter. |
| Full, shortened, repeated and interrupted work | One explicit procedure handles a particular operation and its attempts. | One principal extent, explicit gaps, a short pending list and a single foreground worker. |
| Multiple display styles, progress and audit | Emit a fact once. Format once for the human destinations, add native detail privately. | One screen style, one human log style, automatic private diagnostics and native `dd` progress. |
| Several package formats and optional setup | All packages launch the same application. Installation owns no procedure logic. | Extracted source and a standard-library PYZ made from it, local prerequisites only. |
| Parallel benches and independent review | One process per order, one target claim, one private run directory. | Start two concurrent disposable jobs, then stall one flush while ten peers keep running. Compare with sixteen jobs. |

## Small source tree

Keep the canonical package path on an isolated implementation branch. Replace the old package there as a unit. No legacy import path, embedded copy, old state migration or second application selector. Retain the previous tagged tree in Git. The following is the intended authored tree after the first complete slice. Tests and the builder live outside the runtime.

```text
run.py                           source entry
source/disktest/
    __init__.py                  package identity and version
    __main__.py                  package and archive entry
    cli.py                       ordinary questions, preview and Start
    model.py                     shared small records and enums
    device.py                    discovery, identity, active use and claims
    command.py                   one child process and control loop
    health.py                    native health collection and interpretation
    policy.py                    workshop defaults and reviewed plan
    media.py                     concrete sample, transfer and layout operations
    filesystem.py                temporary filesystem and file comparison
    procedure.py                 sequence, control decisions and retries
    assessment.py                pure grading and outstanding claims
    output.py                    human lines, raw debug records and progress
tests/
    fixtures/                    sanitised native replies and topology
    test_journey.py              actual entry point to summary
    test_device.py               mounts, graph, identity and concurrency
    test_command.py              real subprocess and PTY boundaries
    test_media.py                temporary files and independent byte oracle
    test_filesystem.py           owned mounts, persistence and independent comparison
    test_health.py               actual response shapes and counter deltas
    test_procedure.py            sequencing, controls, grades and checkpoints
    test_output.py               retained screen, operator and private records
    test_package.py              clean disconnected launch from real artefacts
tools/build.py                   deterministic PYZ from the same package
README.md                        one launch example and effect warnings
TODO.md                          one active queue
```

Start with the imports actually called by the first journey. Add no empty future files. A small single-purpose function can stay next to its only caller. A second use or distinct, independently testable reason to change justifies moving it. Do not make a class for each step or a file for each bus. Keep the released documentation, historical evidence and independent companion outside the new runtime.

## Function map

Signatures describe inputs and outcomes for review. Names can change when the first case exposes a simpler boundary. Only `procedure` orders work. Only `command` launches an external process. No other module reads keystrokes behind the operator’s back.

| Owner | Proposed functions | What a failure here means |
| --- | --- | --- |
| `run.py`, `__main__.py`, `cli.py` | `main(argv) -> int`, `read_target(args) -> str`, `read_order(device, health) -> Order`, `resolve_restrictions(reasons, choices)`, `review(plan) -> Decision`, `ask_control(status) -> Control`, `show_result(result)` | A bad reference, stale answer, missing field or confusing interaction. Never issue disk changes here. |
| `model.py` | Small immutable value types below. Keep mutable state local to the running order. | An amount, unit, identity or state has no unambiguous representation. |
| `device.py` | `resolve(ref) -> Device`, `related(dev_id) -> Graph`, `inspect_use(device) -> Use`, `protect(graph, mounts) -> set`, `same_target(device, fd)`, `claim(device)`, `prepare(plan, claim) -> OpenTarget`, `recheck(target, effect)` | Wrong backing disk, ambiguous ownership, a mount still busy or target substitution. The claim is scoped to the job. |
| `command.py` | `run(argv, *, streams, control, emit) -> Completion`, `drain(child, events)`, `request_stop(child)`, `settle(child) -> Completion` | Spawn, status, output, signals or settlement. This file knows nothing about SMART fields or grades. |
| `health.py` | `observe(device, phase) -> Health`, `next_query(device, gaps, tried)`, `parse_health(reply) -> Health`, `compare_health(before, after) -> Findings`, `missing_indicators(health, required)` | Device evidence, unsupported data, incompatible units, stale observations or a parser defect. |
| `policy.py` | `defaults() -> Policy`, `check_intake(device, use, health, order, policy)`, `resolve_order(device, use, order, policy) -> Plan`, `allowed_effect(plan, effect) -> Reason or None` | Requested work, workshop restrictions or destination requirements conflict. No hardware access. |
| `media.py` | `sample(target, span)`, `transfer(target, span, mode)`, `persist(target)`, `compare(target, span, expected)`, `observe_layout(target)`, `create_partition(target, plan)`, `clean_layout(target, plan)` | Wrong extent, residual signature, uncertain write, missing barrier or failed comparison. Each helper reports observed facts. |
| `filesystem.py` | `exercise_filesystem(child, plan)`, `mount_private(child, path)`, `write_known_file(fd, expected)`, `flush_file(fd)`, `unmount_owned(mount_id)`, `compare_file(fd, expected)` | Wrong child or mount, a failed file operation or an unresolved owned mount. No global sync. |
| `procedure.py` | `execute(plan, target, control, emit) -> Result`, `attempt(step)`, `apply_control(step_id, choice)`, `revisit(pending)`, `finish(reason)` | Ordering, illegal replay, omitted health, stale operation controls or early close. No parsing or screen layout. |
| `assessment.py` | `assess(plan, facts) -> Result`, `outstanding(plan, facts)`, `covered(required, confirmed)`, `disclosures(coverage, health)` | A conclusion does not follow from the evidence. Re-evaluation with the same input must be deterministic. |
| `output.py` | `open_run(paths)`, `emit(fact)`, `human_line(fact)`, `progress(chunk)`, `enable_log(path)`, `close_run(result)` | Missing evidence, duplication, privacy, formatting or destination failure. No permissions or grade changes. |

`cli` wires the concrete functions together. The procedure may take a few explicit callables for controls, observations and output. A fake replaces a boundary during tests. Never implement a parallel simulation procedure. Command output flows out through callbacks. Health, device and media functions call the same process helper and do their own narrow result interpretation. A child stop request is bound to the current attempt. Moving a function between modules should not change the recorded journey.

## Data and variable names

Prefer frozen dataclasses, small enums, ordinary lists, sets and dictionaries. Fields describe concepts and need not all become public classes. Seconds are monotonic durations, bytes are non-negative integers, addresses are zero-based and ranges exclude the end. Native counters always carry source and units. `None` means unknown. Never use it as a synonym for zero.

| Value | Fields and ownership |
| --- | --- |
| `Device` | `path`, `dev_id` as major/minor, `generation` where supplied, `stable_id`, `model`, `serial`, `capacity_bytes`, `logical_bytes`, `physical_bytes`, `medium`, `transport`, `controller`. A name or serial alone never authorises reuse. |
| `Graph`, `Use` | Adjacency sets keyed by kernel device ID, `backing_ids`, `aliases`, `mounts`, `system_ids`, `holders`, `swap_ids`, `conflicts`, `unknowns`. Attach an observation time. Keep a snapshot per relevant check. |
| `Order`, `Policy` | `reference`, `brand`, `requested_mode`, `return_state`, `save_log`, `accepted_exceptions`, `continued_without_health`. Explicit site values such as `discard_enabled`, `sample_spans`, `wear_warn_used`, `wear_reject_used` and approved substitutes. No field can disable system protection. |
| `Plan` | `revision`, `device`, `order`, resolved `mode`, `steps`, `effects`, `mounts_to_release`, `required_proof`, `critical_indicators`, `required_end_state` and `policy_snapshot`. The decision belongs to this version only. |
| `OpenTarget` | Owned descriptor, validated identity, claim and allowed byte extent. Close exactly once after all related workers settle. Never put a live fd or reusable approval into a saved order. |
| `Step`, `Attempt` | Unique `step_id`, `kind`, optional `span`, `attempt_no`, `started_ns`, `finished_ns`, `outcome`, `reason`, `retry_at`. Two attempts can belong to one step. A skip names one step, never an index into a changing display. |
| `Completion` | `argv`, `launched`, `exit_code` or `signal`, `errno`, `output_refs`, `bytes_reported`, `settled`. Preserve original exception and attempted phase even when no child ran. |
| `Health`, `Finding` | `observed_id`, `sequence`, `effect_epoch`, `phase`, `fields`, `status_bits`, `gaps`, `source`, `adverse_evidence` and `resolved_by`. A later clean page cannot erase a previous finding. |
| `Run` | Local `active`, `pending`, `attempts`, `coverage`, `effect_epoch`, `last_health`, `long_skip_count`, `end_requested`, `stop_pending`. Track open effects separately from ordinary outstanding steps. No process-global current drive. |
| `Mount`, `FileProof` | Per-order `mount_id`, `parent_id`, `child_id`, `path`, `expected_bytes`, `bytes_written`, `flush_status`, `second_mount_id`, `bytes_compared`, `released`. Preserve exact failure phase. |
| `Fact`, `Result` | Sequence, timing, stage, operation, observations, reason, next action. Result carries `grade`, `basis`, `limited_coverage`, `missing_critical`, `missing_optional`, `remaining`, `content`, `procedure_status` and `delivery_status`. A delivery problem cannot change the drive verdict. |

## Algorithms and costs

- **Identity and use.** Resolve the exact reference directly. Build the necessary block-device relationships once per relevant observation. Walk parents and backing devices with a visited set. Traversal costs O(V + E) time and O(V + E) storage for the observed graph. Include partitions, mapped stacks, disk aliases and multi-device backing. Never equate a convenient display tree with proved ownership.
- **Later table.** Sort by controller ancestry group, controller identifier, stable address or slot where available and natural-order kernel name, with device ID as the final tie-break. O(N log N). Cache numbers against the current identity snapshot. H changes visibility only. Explicit refresh detects substitutions and invalidates stale input.
- **Coverage.** Keep sorted disjoint half-open intervals per target, operation and written-data generation. An ordinary uninterrupted traversal has one confirmed prefix. Split around failed intervals. Merge only matching adjacent or overlapping proof. Compute the complement inside the approved extent by one forward sweep. Start with O(K) insertion and gap scan for K fragments and no per-sector object. If fragmentation becomes material, batch adjacent updates and measure before changing structure. No list proportional to drive capacity.
- **Retry.** Keep a small ordered list of incomplete steps with reason and next useful check. At each boundary run the first safe, due step. If none can proceed, wait for input, child state or the nearest deadline. O(S) for S outstanding steps. No scheduler framework, repeated full-disk rescans or timer verdicts.
- **Tools.** One owned child at a time. Monitor control input and output pipes with `selectors` or an equivalent small Linux loop. Bound progress buffering, stream debug records and raw bodies to off-target files and hold only summaries and unresolved evidence in memory. Never accumulate a disk-sized payload or replay every historic record on every tick.
- **Concurrency.** One application instance per job. Distinct targets do not share a queue. Reject overlapping claims through aliases. No in-process lock is evidence that another host has relinquished a LUN.

## Review budget

Estimate for the first implementation on 30 December 2026. The source entry and CLI use roughly 120–180 lines, model 80–130, device relations and access 210–340, command and controls 150–250, health 100–190, policy 80–130, media 160–300, procedure 150–260, assessment 80–150 and output 100–190. Total **1,230–2,120 readable runtime lines** for that core. The confirmed mount, file persistence, second mount, comparison and release sequence adds an estimated 140–260 lines. The revised target is **1,370–2,380 runtime lines**. Tests, fixtures, packaging and documentation are separate. Use this estimate for review and measure the actual code separately. Revisit the allocation if unusual ownership or a measured edge case requires more code. Never compress logic to hit a number.

## Growing without replacing the procedure

| Trigger | Proposed addition at that time | What must remain unchanged |
| --- | --- | --- |
| A second input surface | `picker.py` with `rows(snapshot)`, `sort_key(row)`, `resolve_choice(snapshot, token)`. Factor repeated input into `prompt.py` only when two genuine uses agree. | The menu returns the same reference as typed input. Eligibility and control semantics remain external. |
| A real second workshop | `policy.py` gains `read_policy(path)` and `validate_policy(values)`. Add data files for named sites only when necessary. | Site rules may restrict capabilities or select defaults. They cannot change system protection or fabricate proof. |
| Multiple presentations | Separate `render.py` with `format_event(fact, style)`, a palette and optional live progress. Keep the text route. | Facts, operator evidence, tests run, command arguments and result all remain identical. |
| More actual test operations | Add `selftest.py` for start/poll/settle and `verify.py` for pattern comparison when each has its own cases. | The same approval, command loop, effects, checkpoints and assessor. Never add a controller per transport. |
| Another native method | Move a proven variant beside its singular owner. Add `health/` parsers by returned format or `transfer/` implementations only when a measured requirement warrants it. | One explicit method for each approved step. No speculative cascade of commands that might change the disk. |
| Long-lived runs and recovery | Extract `coverage.py` or `recovery.py` when independently measurable. Add durable restart observations only after crash testing. | An old journal grants no permission. No duplicate writer. |
| Setup and companion | Introduce independent packaging and maintenance code outside `source/disktest/`. Use one payload per product. | Local execution and physical operation never import installer logic. Adaptive LSBLK remains independent. |

**Replacement test.** Swapping the renderer must leave identical commands and assessment. A new device protocol should change only observed capability data or its parser. A grading change should require only policy, assessment and cases. If a change needs a new dispatch layer or edits unrelated to the concern, isolate the real reason before building it.

## Released implementation through RC23

The sections below explain the former implementation. Use them to reproduce failures. The restart has its own requirements.

An order has one session owner, one resolved policy and one assessment. The [operator procedure](WORKSHOP_PROCEDURE.md) describes the visible steps. The [application reference](../source/disktest/README.md) gives reproducible examples.

## From selection to closeout

| Boundary | Responsibility |
| --- | --- |
| [Entry](../source/disktest/bootstrap.py) and [workflow](../source/disktest/workflow.py) | Select the authorised interface. Keep rehearsal, inventory and the installed workshop entry distinct. |
| [Discovery](../source/disktest/discovery.py) and [station](../source/disktest/linux_station.py) | Identify the actual attachment, exclusions, use and ownership. Keep the descriptors and access guard through review. |
| [Intake](../source/disktest/intake.py) and [policy](../source/disktest/policy.py) | Bind current observations, requested operations, write limits and the proposed end state to a preview. Require explicit approval of its effects. |
| [Session](../source/disktest/session.py) and [agenda](../source/disktest/agenda.py) | Select work from outstanding obligations and the state of submitted effects. Skip removes the named method. Independent work can still run. |
| [Execution](../source/disktest/execution.py) and [coverage](../source/disktest/coverage.py) | Record the request and settle only confirmed ranges. Track reads, writes, persistence and comparison separately. |
| [Health](../source/disktest/health_provider.py) and [assessment](../source/disktest/assessment.py) | Keep observations attributable to the held target. Reassess the current evidence and identify gaps. No earlier grade grants permission for another effect. |
| [Report](../source/disktest/report.py) and [files](../source/disktest/operator_files.py) | Present the condition and unfinished work independently. Keep private evidence separate from delivery of an operator copy. |

## Which observation can a command use?

| Decision | Evidence and lifetime | What invalidates it |
| --- | --- | --- |
| Show the picker | The latest [inventory](../source/disktest/discovery.py) can explain missing and excluded drives. A row alone cannot authorise a command. | Refresh or a changed selection requires a new inspection. |
| Hold the device | [Custody](../source/disktest/linux_owner.py) checks every visible thread, including its own mount view and open descriptors. Each directory handle lives for one walk. The opening and closing inventories must agree. | A retired peer discards a partial view. A live unreadable entry, changed scope, competing owner or expired observation stops admission. |
| Inspect health | An isolated group of observation-only queries can use the host survey immediately after the guard starts. Each request still checks guard and handles. A closing survey confirms the group. | No group extends to an effect, a replacement or a later rescan. |
| Pin outputs | The [binding](../source/disktest/binding.py) returns the graph just checked against this target and lease. The same operation uses it to verify output storage. | Changed identity, use, ownership or output directory prevents proceeding. |
| Submit and settle work | The [session](../source/disktest/session.py) accounts separately for a short read, a failed comparison, a missing persistence barrier and an unresolved effect. See the [transition comparison](../tests/engine/measure_transitions.py). | An unsettled writer prevents dependent work. A host refusal cannot supply a media failure. Final assessment needs current evidence. |

For a slow launch, compare discovery and inspection times in the private trace. The [synthetic load measurement](../tests/engine/measure_startup.py) separates selection from acquisition and output checks. Its processes use independent mock stations. It cannot measure simultaneous physical throughput.

## Why the distinctions matter

A short write establishes only a prefix. A complete write can still need persistence. A fresh health reading may confirm a stable count without identifying which defect changed. A rejected disk can finish its remaining checks. A sound disk may have a valid sample assessment and an outstanding long operation. The [regression examples](../tests/engine/test_order_obligations.py) test these decisions at the session boundary.

The [SAS capture](../source/disktest/sas_capture.py) can record a missing history observation while continuing to track a previously accepted test. The original command remains authoritative. Losing the attachment or observing contradictory identity is a different event. The [SAT path](../source/disktest/sat_capture.py) supplies protocol-specific observations to the same order.

[Design and acceptance examples](0.9.0/rc14/README.md) · [Qualification](PERFORMANCE.md) · [Engineering record](WORK_0.9.0.md)
