# DiskTest architecture

**30 December 2026 · Target design for the 0.9 restart.** [Next action](../TODO.md#next-action) · [Decisions](0.9.0/rc14/DECISIONS.md#restart-decisions) · [Procedure](0.9.0/rc14/PROCEDURE.md#restart-procedure) · [Operator experience](0.9.0/rc14/WORKSHOP.md#restart-interface) · [Acceptance](0.9.0/rc14/ACCEPTANCE.md#restart-examples). The [isolated package and tests](https://github.com/Julesc013/disktest/tree/1c25af47d520f7f4fee2e7d3c8d3a974fb8a66c9/direct) contain planning declarations only. The [RC23 implementation](#from-selection-to-closeout) remains available for diagnosis. No new runtime has shipped.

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

The tree below is relative to `direct/` on `work/0.9/direct-order`. This is the temporary project root while the old release stays independently reproducible. The new package has its own ordinary `source/disktest/` path. At cutover replace the root application, tests and packaging together, remove temporary nesting and verify the same source path in each delivery format. Never import or select the old controller. Keep only the repository-root queue.

```text
run.py                           source entry
source/disktest/
    __init__.py                  package identity
    __main__.py                  package and archive entry
    cli.py                       ordinary questions, preview and Start
    model.py                     shared records and type aliases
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
    fixtures/                    intake, grades, menu and GPT observation
    test_fixtures.py             consistency of hand-authored cases
    test_scaffold.py             temporary disabled-entry checks
    test_journey.py              actual entry point to summary
    test_device.py               mounts, graph, identity and concurrency
    test_command.py              real subprocess and PTY boundaries
    test_media.py                temporary files and independent byte oracle
    test_filesystem.py           owned mounts, persistence and independent comparison
    test_health.py               actual response shapes and counter deltas
    test_policy.py               order resolution and conditional overrides
    test_procedure.py            sequencing, controls and checkpoints
    test_assessment.py           status and independent disclosures
    test_output.py               retained screen, operator and private records
    test_package.py              clean disconnected launch from real artefacts
    test_picker.py               future menu witness only
tools/build.py                   deterministic PYZ from the same package
README.md                        local scope and test command
tests/README.md                  evidence levels and first test
```

The planning scaffold records the proposed boundaries at the owner’s request. Implement only the functions the next verified journey uses. Keep unneeded picker, settings and setup code out. Remove unused declarations as the route becomes clear. A small single-purpose function can stay next to its only caller. A second use or distinct, independently testable reason to change justifies moving it. Do not make a class for each step or a file for each bus. Keep the released documentation, historical evidence and independent companion outside the new runtime.

## Function map

These are the [actual planning outlines](https://github.com/Julesc013/disktest/tree/1c25af47d520f7f4fee2e7d3c8d3a974fb8a66c9/direct/source/disktest). Their type annotations describe the proposed inputs and outputs. Their operational bodies are deliberately unavailable. Use the current checkout for exact signatures.

| Owner | Functions or records | Check here first |
| --- | --- | --- |
| `run.py`, `__main__.py`, `cli.py` | `main`, `read_target`, `read_order`, `resolve_restrictions`, `review`, `ask_control`, `show_result` | Wrong reference, unclear question, stale answer or multiple confirmations. No changes to media. |
| `model.py` | Shared value types below. Use a reason code and disposition for each `Restriction`. | Confused identity, scope, unit, attempt or meaning of an unknown value. |
| `device.py` | `resolve`, `related`, `protect`, `inspect_use`, `same_target`, `claim`, `prepare`, `recheck` | Unexpected exclusion, incorrect ancestry, unresolved boot member, busy mount, stale identity or access conflict. |
| `command.py` | `Commands.run`, `drain`, `request_stop`, `settle` | Actual argv, pipes, worker lifetime, OS errors, signals or pending settlement. |
| `health.py` | `observe`, `next_query`, `parse_health`, `compare_health`, `missing_indicators` | Missing fields, source association, status interpretation, native units or stale observations. |
| `policy.py` | `defaults`, `check_intake`, `resolve_order`, `allowed_effect` | Order brand, site decision, overridable rule, approved scope and required evidence. No OS probes. |
| `media.py` | `sample`, `transfer`, `persist`, `compare`, `observe_layout`, `create_partition`, `clean_layout` | Identity of the controlled extent, alignment, tail, byte coverage, flush, actual GPT or remaining signatures. |
| `filesystem.py` | `exercise_filesystem`, `create_ext4`, `mount_private`, `write_known_file`, `flush_file`, `unmount_owned`, `compare_file` | Wrong child, wrong mount, short file, flush error, remount, comparison or release failure. |
| `procedure.py` | `Run`, `execute`, `attempt`, `apply_control`, `checkpoint`, `revisit`, `finish` | Step order, retry, late input, missing health, unresolved effect or early assessment. |
| `assessment.py` | `assess`, `outstanding`, `covered`, `disclosures` | Unjustified verdict, wrong interval union, missing warning or conflation of device and delivery. |
| `output.py` | `Style`, `Output`, `open_run`, `emit`, `human_line`, `terminal_style`, `progress`, `enable_log`, `close_run` | Layout, command line, redaction, private trace, late transcript or retained progress summary. |
| `tools/build.py` | `build` | Distribution contains the wrong files, uses another interpreter environment or imports from a prior installation. |

One `Commands` object carries the control callback and evidence emitter for one order. Only this boundary starts external tools. The procedure decides what may run next. Long native calls such as a file flush run in a controlled worker so the parent can acknowledge input. Acknowledgement leaves outstanding effects open. Never dispatch another conflicting operation until settlement is established. Simple in-process actions emit observations directly. Test code supplies a device boundary to the same program. It must never maintain a second procedure.

### Where settings belong

Keep one named source for values that a technician might want changed. A repeated literal in two unrelated files is a design review prompt. A documented protocol constant stays beside the decoder. Exposing a setting requires an identified use and a test. Avoid a universal settings registry.

| Change | First owner | Later extension |
| --- | --- | --- |
| Palette, heading style, field alignment and colour detection | `output.Style` and `terminal_style` | Resolve saved choices with terminal capability and plain output. Keep field labels readable without colour. |
| Timestamps, command presentation, measurements and routine detail | One `human_line` yielding logical lines | Later allow per-field selection for terminal or human export from the same fact. Never hide approval, faults or assessment limitations. Keep raw evidence separate. |
| Sample spans, file size, partition extent, return state and limits | Typed policy defaults and the reviewed `Plan` | Add validated workshop data only when needed. Never treat an example file size in documentation as a physical default. |
| Critical health indicators and thresholds | Workshop policy for rules, native parser for meaning and units | New health fields do not require a new procedure. An unknown value never becomes zero. |
| Time budgets, progress refresh and retry delay | Local named values at the single loop that uses them | Use monotonic durations. Expose a knob only after measuring the normal and stalled cases. |
| Hardware geometry, identities and current system protection | Fresh evidence at the device boundary | Never a user preference. No stored approval or menu position can disable it. |

**Output invariant.** Form one durable sequence with real commands and meaningful internal operations. The terminal decorates it and owns transient progress. The file receives those same logical lines. The private stream stores original observations. Test with and without colour, delayed export and redirected output. Capture the operation list as well as text to prove the renderer cannot drive the procedure.

## Data and variable names

Prefer frozen dataclasses, small enums, ordinary lists, sets and dictionaries. Fields describe concepts and need not all become public classes. Seconds are monotonic durations, bytes are non-negative integers, addresses are zero-based and ranges exclude the end. Native counters always carry source and units. `None` means unknown. Never use it as a synonym for zero.

| Value | Fields and ownership |
| --- | --- |
| `TargetRequest` | Keep `reference` and `inspect_only` together for argument and prompted input. Inspection always returns before order entry, even for eligible drives. |
| `Device` | `path`, `dev_id` as major/minor, `generation` where supplied, `stable_id`, `model`, `serial`, `capacity_bytes`, `logical_bytes`, `physical_bytes`, `medium`, `transport`, `controller`. A name or serial alone never authorises reuse. |
| `Graph`, `Use` | Adjacency sets keyed by kernel device ID, `backing_ids`, `mounts`, `system_ids`, `holders`, `swap_ids`, `conflicts`, `unknowns`. Attach an observation time. Keep a snapshot per relevant check. |
| `Order`, `Policy` | `reference`, `brand`, `requested_mode`, `return_state`, `save_log`, `accepted_exceptions`, `continued_without_health`. Explicit site values such as `discard_enabled`, `sample_spans`, `wear_warn_used`, `wear_reject_used` and approved substitutes. No field can disable system protection. |
| `Plan` | `revision`, `device`, `order`, resolved `mode`, `steps`, `effects`, `mounts_to_release`, `required_proof`, `initial_health`, `required_end_state`, `file_test_bytes` and `policy_snapshot`. Review returns that same plan after an explicit Start, otherwise `None`. Never reuse a Yes with another revision. Revalidate the live binding, mounts and effects before acting. |
| `OpenTarget` | Owned descriptor, validated identity, claim and allowed byte extent. Close exactly once after all related workers settle. Never put a live fd or reusable approval into a saved order. |
| `Step`, `Attempt` | Unique `step_id`, `kind`, optional `span`, `attempt_no`, `started_ns`, `finished_ns`, `outcome`, `reason`, `retry_at_ns`. Two attempts can belong to one step. A skip names one step, never an index into a changing display. |
| `Completion` | `argv`, `launched`, `exit_code` or `signal`, `errno`, `output_refs`, `bytes_reported`, `settled`. Preserve original exception and attempted phase even when no child ran. |
| `Health` | `observed_id`, `sequence`, `effect_epoch`, `phase`, `fields`, `status_bits`, `gaps` and `adverse_evidence`. Keep source and units inside the observed fields. Record later resolutions as additional facts. A later clean page cannot erase a previous finding. |
| `Run` | Local `active`, `pending`, `latest_attempt` by step, summary `facts`, `effect_epoch`, `last_health`, `long_skip_count`, `end_requested`, `stop_pending`. Stream previous attempts to the private evidence file. Keep only necessary assessment facts in memory, including unresolved faults. Track open effects separately from ordinary outstanding steps. No process-global current drive. |
| `Mount`, `FileProof` | Per-order `mount_id`, `dev_id`, `path`, `namespace`, `child_id`, `first_mount`, `second_mount`, `expected_bytes`, `bytes_written`, `flush_confirmed`, `bytes_compared`, `matched`, `released`. Preserve exact failure phase. |
| `Fact`, `Result` | Sequence, timing, stage, operation, detail, reason, original argv and typed observation. Result carries `grade`, `basis`, `limited_coverage`, `missing_critical`, `missing_optional`, `remaining`, `content`, `procedure_status` and `delivery_status`. A delivery problem cannot change the drive verdict. |

## Algorithms and costs

- **Identity and use.** Resolve the exact reference directly. Build the necessary block-device relationships once per relevant observation. Walk parents and backing devices with a visited set. Traversal costs O(V + E) time and O(V + E) storage for the observed graph. Include partitions, mapped stacks, disk aliases and multi-device backing. Never equate a convenient display tree with proved ownership.
- **Later table.** Apply [visibility](0.9.0/rc14/PROCEDURE.md#system-backing-and-mounted-data) before numbering. Sort by actual controller group, controller identity, verified location where available and natural-order kernel name, with device ID as the final tie-break. Use [the connector rules](0.9.0/rc14/WORKSHOP.md#sas-connector-order). O(N log N). Cache numbers against the current identity snapshot. H changes visibility only. Explicit refresh detects substitutions and invalidates stale input.
- **Coverage.** Keep sorted disjoint half-open intervals per target, operation and written-data generation. An ordinary uninterrupted traversal has one confirmed prefix. Split around failed intervals. Merge only matching adjacent or overlapping proof. Compute the complement inside the approved extent by one forward sweep. Start with O(K) insertion and gap scan for K fragments and no per-sector object. If fragmentation becomes material, batch adjacent updates and measure before changing structure. No list proportional to drive capacity.
- **Retry.** Keep a small ordered list of incomplete steps with reason and next useful check. At each boundary run the first safe, due step. If none can proceed, wait for input, child state or the nearest deadline. O(S) for S outstanding steps. No scheduler framework, repeated full-disk rescans or timer verdicts.
- **Tools.** One owned child at a time. Monitor control input and output pipes with `selectors` or an equivalent small Linux loop. Bound progress buffering, stream debug records and raw bodies to off-target files and hold only summaries and unresolved evidence in memory. Never accumulate a disk-sized payload or replay every historic record on every tick.
- **Concurrency.** One application instance per job. Distinct targets do not share a queue. Reject overlapping claims through aliases. No in-process lock is evidence that another host has relinquished a LUN.

## Review budget

Estimate for the first implementation on 30 December 2026. The source entry and CLI use roughly 120–180 lines, model 80–130, device relations and access 210–340, command and controls 150–250, health 100–190, policy 80–130, media 160–300, procedure 150–260, assessment 80–150 and output 100–190. Total **1,230–2,120 readable runtime lines** for that core. The confirmed mount, file persistence, second mount, comparison and release sequence adds an estimated 140–260 lines. The revised target is **1,370–2,380 runtime lines**. Tests, fixtures, packaging and documentation are separate. Use this estimate for review and measure the actual code separately. Revisit the allocation if unusual ownership or a measured edge case requires more code. Never compress logic to hit a number.

**Measured scaffold.** At [1c25af47](https://github.com/Julesc013/disktest/tree/1c25af47d520f7f4fee2e7d3c8d3a974fb8a66c9/direct) the package has 605 source lines including declarations, comments, spacing and disabled operations. The source entry adds 10. The model alone occupies 197 lines, above the first estimate. The previous overall range remains an aspiration. Assess actual executed responsibilities, code size, calls before first useful I/O and adverse cases at each checkpoint. Remove unused structures before adding another layer. Do not interpret scaffold size as percentage complete.

## Growing without replacing the procedure

| Trigger | Proposed addition at that time | What must remain unchanged |
| --- | --- | --- |
| A second input surface | `picker.py` with `rows(snapshot)`, `sort_key(row)`, `resolve_choice(snapshot, token)`. Factor repeated input into `prompt.py` only when two genuine uses agree. | The menu returns the same reference as typed input. Eligibility and control semantics remain external. |
| A real second workshop | `policy.py` gains `read_policy(path)` and `validate_policy(values)`. Add data files for named sites only when necessary. | Site rules may restrict capabilities or select defaults. They cannot change system protection or fabricate proof. |
| Multiple presentations | Consider extracting `render.py` only after field settings or a second renderer justify it. The initial palette lives in `output.py`. Keep the text route. | Facts, operator evidence, tests run, command arguments and result all remain identical. |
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
