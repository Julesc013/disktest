# DiskTest architecture

**3 January 2027 · RC28 candidate.** [Next action](../TODO.md#next-action) · [Decisions](0.9.0/rc14/DECISIONS.md#restart-decisions) · [Procedure](0.9.0/rc14/PROCEDURE.md#restart-procedure) · [Operator experience](0.9.0/rc14/WORKSHOP.md#restart-interface) · [Acceptance](0.9.0/rc14/ACCEPTANCE.md#restart-examples). The [isolated package and tests](https://github.com/Julesc013/disktest/tree/1c25af47d520f7f4fee2e7d3c8d3a974fb8a66c9/direct) contain planning declarations only. The [RC23 implementation](#from-selection-to-closeout) remains available for diagnosis. [RC24](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.24) introduced the direct order. RC27 keeps direct entry separate from software maintenance.

## Design from the finished program backwards

A technician can name any Linux block device or eventually choose it from a table. The program identifies that one target, determines what this order may do, collects the order, obtains one approval and runs the applicable steps. It observes the effects and gives the technician and auditor the same reasons for its assessment. Another workshop can change rules. A different terminal, discovery route or transfer command cannot silently change a grade.

| Finished capability | Last responsible boundary | Smallest 0.9 implementation |
| --- | --- | --- |
| Direct CLI, keyboard table, scripted input, future front ends | Each supplies a device reference, order fields and explicit decisions to the same procedure. | One reference, one preview, one Start. No picker in the direct route. |
| Every bus and new drive model | Linux gives a device and topology. Transfer logic consumes an opened target and aligned byte ranges. Health parses returned fields. | All transports immediately. No bus dispatch for generic I/O, no device catalogue or cable question. |
| Different workshops, return conditions and test choices | Resolve an immutable plan from the job, observations and typed site values. | Ordinary typed defaults in one file. No general rule interpreter. |
| Full, shortened, repeated and interrupted work | One explicit procedure handles a particular operation and its attempts. | One principal extent, explicit gaps, a short pending list and a single foreground worker. |
| Multiple display styles, progress and audit | Emit a fact once. Share the facts and formatter. Reflow the last picker window once for the test log. Record raw results privately. | One screen style, one test log style, automatic private diagnostics and native `dd` progress. |
| Several package formats and optional setup | All packages launch the same application. Installation owns no procedure logic. | Source, PYZ, the same PYZ inside the setup ZIP and a relocatable installed command. |
| Parallel benches and independent review | One process per order, one target claim, one private run directory. | Start two concurrent disposable jobs, then stall one flush while ten peers keep running. Compare with sixteen jobs. |

## Small source tree

[run.py](../run.py) adds the local source directory and calls [the source entry](../source/disktest/__main__.py). Both the source entry and [the installed launcher](../source/disktest/launcher.py) use the same exact maintenance verbs. A device request goes to [cli.main](../source/disktest/cli.py). Exact maintenance verbs go to the separate [setup entry](../source/disktest/setup/cli.py). The [archive builder](../tools/direct_archive.py) packages the same imported modules. The [single earlier design](https://github.com/Julesc013/disktest/blob/775277289acd55e12d0ddec7057c9cb503d3c00e/docs/ARCHITECTURE.md) preserves the function proposals before development.

## Function map

| Boundary | Actual owner | Where to look first |
| --- | --- | --- |
| Entry and selected software | [launcher](../source/disktest/launcher.py) and [source entry](../source/disktest/__main__.py) | `installed`, `main`, `MAINTENANCE` |
| Package contents and local input identity | [payload.py](../source/disktest/setup/payload.py) | `resolve_source`, `identify`, `portable` |
| Prefix inspection and read-only plan | [store.py](../source/disktest/setup/store.py) | `inspect_prefix`, `plan_change` |
| Lock, stage, select, verify and recover | [transaction.py](../source/disktest/setup/transaction.py) | `apply_change`, `change`, `reconcile` |
| Reference, order and health decision | [cli.py](../source/disktest/cli.py) | `read_target`, `intake`, `read_order` |
| Inventory, numbering and exact reference | [picker.py](../source/disktest/picker.py) | `snapshot`, `arrange`, `select`, `choose` |
| Inline input and retained lines | [terminal.py](../source/disktest/terminal.py) | `Panel`, `patch`, `fit` |
| Procedure preview and fresh consent | [review.py](../source/disktest/review.py) | `rows`, `interactive`, `plain`, `review` |
| Live identity, connected storage, current use and claim | [device.py](../source/disktest/device.py) | `resolve`, `related`, `inspect_use`, `prepare`, `recheck` |
| Explicit workshop decisions | [policy.py](../source/disktest/policy.py) | `device_rules`, `use_issues`, `check_intake`, `resolve_order` |
| SMART, protocol fallbacks and contradictions | [health.py](../source/disktest/health.py) | `observe`, `parse_page`, `combine`, `evaluate`, `extra_queries`, `confirm_unit` |
| Current attempt, health checkpoints and remaining interval | [procedure.py](../source/disktest/procedure.py) | `Run.execute_steps`, `Run.layout`, `Run.long_pass`, `Run.receipt`, `execute` |
| Commands, control and settlement | [command.py](../source/disktest/command.py) | `Commands.run`, `blocking`, `poll`, `stop_requested`, `ready` |
| Aligned byte effects | [media.py](../source/disktest/media.py) | `sample`, `read_back`, `transfer`, `persist` |
| Temporary partition, ext4 and cleanup | [filesystem.py](../source/disktest/filesystem.py) | `Layout.parts`, `wait_for_child`, `expected_child`, `exercise_filesystem`, `clean_layout` |
| Independent verdict | [assessment.py](../source/disktest/assessment.py) | `changes`, `assess` |
| One transcript and native diagnostics | [output.py](../source/disktest/output.py) | `Output.say`, `record`, `ask`, `enable_log`, `progress` |

## Data and variable names

[model.py](../source/disktest/model.py) defines the records. A `Device` describes the observed Linux disk, generation, identifiers, controller path and geometry. `Use` separates system and swap membership, held consumers, named ordinary mounts, conflicts and gaps. An `Order` contains the entered facts. A `Plan` binds them to the device, use, baseline health, sample and intended layout. Editing creates another review. A plan alone cannot open the writer.

After Start, `OpenTarget.claim_fd` remains held across the order. `fd` is the exclusive raw descriptor or -1 during the filesystem handoff. The temporary partition, table and filesystem have distinct random identifiers. `backing_ids` starts with the reviewed kernel devices. After deliberate repartitioning, verify the single expected child and both table copies. After cleanup, verify the parent alone. Check for another writer after control prompts and before dispatch. During GPT creation or removal, check both metadata regions against the last state this order left on disk before each change. The two copies can legitimately differ during that transition. Check that the cleared 4 KiB signature area remains blank before either GPT write and before format. Recheck the held device and visible writers as well. Each private mount has its own Linux mount ID. Verify that ID, the child and the mount point before file access and before releasing the mount. Command results arrive as `Completion`. `Health` keeps the queried phase, target, available counters, absent fields and adverse or contradictory findings. `disputed` excludes contradictory values from arithmetic in either arrival order. Evaluate thresholds after combining pages within one checkpoint. Explicit adverse SMART status survives that merge. `Result` separates the drive grade from order completion.

## Algorithms and costs

1. Resolve one kernel object. Walk the connected block graph with a visited map, checking partitions and holders. Compare local stable IDs for possible alternate paths. Read actual mount contents, parse live swap and check current boot evidence. The graph walk is linear in visited devices and edges. Checks for other paths and open writers additionally examine visible kernel entries. Those observations cannot guarantee exclusion of remote writers.
2. Validate a byte range as an aligned half-open interval before touching it. Compare a persisted random midpoint sample using a direct block read. For the long operation pass the already-open descriptor to one dd process. Read its shared offset after exit and acknowledge write coverage only after the scoped flush. The remaining interval is [confirmed, capacity). Progress text is provisional.
3. Store the temporary GPT arrays and headers as fixed-size records. Read both back, refresh the kernel view of this device and check the actual child. Ext4 uses nodiscard, a private mount namespace and one known file. Flush the file and directory, unmount, mount read-only, compare and release. Reacquire raw ownership and verify cleanup. No system-wide sync or guessed device name is required.
4. The main process owns controls. A helper has its own process group. A single blocking native call may run in a worker so status remains responsive. Wait for return before a dependent operation. Recheck health before returning to a deferred range and after failed attempts. Repeated gaps back off. An unresolved transfer error cannot become a limited PASS.
5. Evaluate the observations once for the final assessment. A missing route and a positive adverse finding have different consequences. Emit plain lines to the optional log and screen. Apply terminal effects only at display time. Each order has separate evidence with no shared application queue.

## Tracing an interrupted order

Start with `inspection` in the private session. Before unmount, the program obtains a claim, confirms the approved Linux device and re-reads a SMART serial when one was previously available. It compares the reviewed mount identities with a fresh observation. A refusal at that point can have `approved` followed by `stopped`, without any raw test work. Some earlier unmounts can already have succeeded if a later mount becomes busy.

After preparation, `Run` owns one confirmed prefix and one remaining interval. Layout creation, remounted file comparison and removal each have a separate observation. `Commands` records native launch and return. The assessor consumes facts once. `Run.receipt` shares those facts between the terminal summary and a private `order-outcome` record. A coverage interval describes the long operation only. Unconfirmed bytes might have changed through an earlier sample, a partial operation or temporary metadata. A missing outcome never establishes a safe retry point.

## Review budget

Measure the order code, entry and optional setup separately. Count comments and spacing with `wc -l run.py source/disktest/*.py source/disktest/setup/*.py` and report the exact revision if comparing. Prefer replacing one misleading boundary over enforcing a line count. Inspect [the guest observations](0.9.0/QUALIFICATION-STATUS.md#rc28-software-review) separately from fixture timings.

## Extending the evidence without another logger

**Journal design.** Use the existing event writer. Keep a compact diagnostic schema version, session and build identity where known, wall-clock origin, monotonic offset, sequence and operation or attempt ID. Distinguish the logical tool from the actual executable. Preserve the argument vector, native status, cancellation cause, time, truncation and available raw response privately. Record the reviewed bounds, exact settled extent, required flush and health checkpoint alongside their operation. An event records an observed effect or a specific uncertainty.

Buffer startup evidence until storage is known safe. Always state the actual session directory or why it could not be created. Stop further writes if required diagnostics fail. Report a failed requested test log export on surviving destinations. A sink cannot prove its own successful close by writing a line before closing. Record the assessment, known delivery outcomes and intended status, verify final delivery separately and preserve the actual process result when available. Missing closure stays unknown.

Extend [the offline reader](../tools/order_index.py) independently of the grader. Retain RC25 parsing. Check launch and return pairing, identity continuity, order of settlement and health, missing events, range gaps and overlapping credit. Warn on truncated or future data without inventing a result. Keep diagnostic payloads private. Share only sanitised examples that preserve relationships.

## Growing without replacing the procedure

| Trigger | Proposed addition at that time | What must remain unchanged |
| --- | --- | --- |
| A second input surface | `picker.py` with `rows(snapshot)`, `sort_key(row)`, `resolve_choice(snapshot, token)`. Factor repeated input into `prompt.py` only when two genuine uses agree. | The menu returns the same reference as typed input. Eligibility and control semantics remain external. |
| A real second workshop | `policy.py` gains `read_policy(path)` and `validate_policy(values)`. Add data files for named sites only when necessary. | Site rules may restrict capabilities or select defaults. They cannot change system protection or fabricate proof. |
| Multiple presentations | Consider extracting `render.py` only after field settings or a second renderer justify it. The initial palette lives in `output.py`. Keep the text route. | Facts, operator evidence, tests run, command arguments and result all remain identical. |
| More actual test operations | Add `selftest.py` for start/poll/settle and `verify.py` for pattern comparison when each has its own cases. | The same approval, command loop, effects, checkpoints and assessor. Never add a controller per transport. |
| Another native method | Move a proven variant beside its singular owner. Add `health/` parsers by returned format or `transfer/` implementations only when a measured requirement warrants it. | One explicit method for each approved step. No speculative cascade of commands that might change the disk. |
| Long-lived runs and recovery | Extract `coverage.py` or `recovery.py` when independently measurable. Add durable restart observations only after crash testing. | An old journal grants no permission. No duplicate writer. |
| Setup and companion | Keep [independent offline setup](0.9.0/rc14/ENGINE.md#installation-and-activation) outside the order engine. Use one payload per product. | Local execution and physical operation never import installer logic. Adaptive LSBLK remains independent. |

**Replacement test.** Swapping the renderer must leave identical commands and assessment. A new device protocol should change only observed capability data or its parser. A grading change should require only policy, assessment and cases. If a change needs a new dispatch layer or edits unrelated to the concern, isolate the real reason before building it.

### What to reuse in the next candidate

Use [the direct order](../source/disktest/cli.py) as the reference. In RC28 let `read_target` return the same request from the default interactive picker, the typed fallback or an explicit name. Explicit references always bypass inventory. Attach the expected identity for a picked reference and preserve inspection-only intent. Compare against fresh resolution before intake. Recheck active use at approval and before effects. No dependence on the experimental [screen study](../tools/measure/picker.py) at runtime.

| Concern | Smallest owner | Test that limits its authority |
| --- | --- | --- |
| Table input | A snapshot function in `picker.py` obtains inventory facts. Reuse fact readers in `device.py` for both the snapshot and the selected device. | One snapshot on entry and one per explicit refresh. H, focus and resize require zero reads. No health or write probe for unselected rows. No call at all for an explicit device. |
| Ordering and visibility | Use `arrange` to order and number immutable rows once. Use `select` to resolve a visible number or name. | Shuffle rows, flip visibility, change a generation or corrupt one peer. H adds all observations without renumbering or relaxing protection. Refresh clears partial choices. Verify identity even if a name is unchanged. |
| Navigation | A short function maps (current row, digit buffer, key) to a new selection state or an action. A terminal adapter owns byte decoding and restoration. | No calls to the device layer. Share key decoding, focus movement, layout widths and changed-line output between selection and procedure review. Keep the actions, validation and confirmation with their own callers. |
| Order changes | Keep a draft of reference, brand, mode and export separate from the resolved plan. Call the current resolver again after any change. | A prior override, health decision or Start never survives a revision. Keyboard navigation can never answer Start. |
| Output | Keep durable lines in `Output`. One small terminal helper can patch consecutive owned lines for the list and a single progress row. | Compare final states, interruption and failed delivery on PTY, pipe and file. The test log retains the final picker view and the outcomes of decisions and attempts. Debug keeps evidence independently. |

Avoid building a controller hierarchy or a second order loop. A top-level terminal function may return a value, Back, Refresh or Cancel. The caller alone knows what each action means. Keep free text, ordered choices and destructive confirmation semantically distinct. Keep the current interrupt owner during a running operation.

Keep state local to the input call. Rows are immutable within a snapshot. Store reveal, focus, typed token, window and previous lines. Sort once by observed controller, trustworthy position and stable tie-breakers. Index distinct choices once. Rendering compares at most the visible rows and writes only differences. Keep marks and colour separate from text width. Allocate only as many rows as needed. A short terminal can bound the view. Never take the alternate screen or capture terminal scrollback keys. Discard all terminal state before asking order questions.

First implement the line path and adverse cases with the existing intake. Add a terminal reader only after those pass. Use bounded CSI and SS3 decoding, explicit text entry, one input owner and restoration in `finally`. If the terminal cannot be managed reliably, stay on the direct line path. Require a fresh answer at the destructive prompt. Use [the same study](0.9.0/rc14/WORKSHOP.md#one-inline-surface) and its independent expected outcomes to replace the experiment when shipping. Do not maintain two renderers.

### Why setup stays separate

An operator can use a single download on a machine with no other product installed. Keep one owner for each product’s file writes, receipts and recovery. Match the actions where their effects agree. Use an explicit preview when comparing commands.

| Product | Where to change setup | Preview an upgrade from trusted new media |
| --- | --- | --- |
| [Adaptive LSBLK 2.3](https://github.com/Julesc013/disktest/tree/alsblk-v2.3.0/source/alsblk) | The standalone Python file owns every decision. The ZIP and its shell entry forward arguments. | `python3 -IBS alsblk.py --setup upgrade --user --dry-run` |
| [DiskTwin 0.5](https://github.com/Julesc013/disktest/tree/disktwin-v0.5.0/source/disktwin) and proposed 0.6 | Edit the separate Python module. The builder includes it in the portable script. | `python3 -IBS disktwin.py upgrade --user --dry-run` |
| DiskTest 0.9 | [setup/](../source/disktest/setup/) owns source identity, the CLI, inspection and the transaction. The setup ZIP embeds the same portable application. | `python3 -IBS run.py upgrade --user --dry-run` |

Adaptive LSBLK passes ordinary operands to native `lsblk`. Keep its explicit `--setup` and the older `--auto-setup` spelling. The extracted `sh setup.sh upgrade --user` applies immediately for compatibility. Include `--dry-run` for a preview. DiskTwin and DiskTest can select an application and a setup provider independently. ALSBLK retains a previous program. A common uninstall or rollback implementation would need to distinguish those models.

**DiskTest layout.** [The builder](../tools/direct_archive.py) and [inventory](../source/disktest/setup/payload.py) use the same product-owned `disktest/` package for the checkout, source ZIP and PYZ. The setup ZIP embeds that PYZ. Explicitly reject mixed or prior layouts before writing. Setup imports remain independent of order code.

| Alternative | Immediate effect | Long-term decision |
| --- | --- | --- |
| Another shell or Python entry beside every download | Adds a file to locate, verify and keep in sync. A forwarding wrapper can help a specific shell. | Keep the ALSBLK compatibility entry. Add another wrapper only for a demonstrated workflow and route every change through the existing provider. |
| A shared `source/setup/` with product adapters | Introduces three packaging changes, new import paths and a cross-product upgrade matrix before the first shared fix. | Revisit after repeated fixes to the same operation. Bundle any proven helper into each product and verify it independently. Avoid a machine-wide shared provider. |
| Three forks of DiskTest setup | Copies DiskTest’s lock, launcher, roles and recovery obligations into smaller products. | Keep separate implementations and share test scenarios first. Record different consent, ownership and recovery rules explicitly. |

When adding a module, update the explicit inventory, rebuild all formats, check origin and invoke the changed feature through each entry. Unknown inventory must fail visibly before a change. Keep product releases independent.

### The installed command and the package

[launcher.py](../source/disktest/launcher.py) contains the small verb router and installed prefix lookup. It lives in the package and setup copies these same bytes to `PREFIX/bin/disktest`. The installed command verifies one recorded application or setup selection and holds the application lock during an order. A failed application import must leave maintenance available. Use trusted external media if the setup provider itself is damaged.

| Entry | First action |
| --- | --- |
| Source or curated source ZIP | `run.py` finds the adjacent package. `__main__.py` uses the product router. |
| Portable | The archive entry calls that router with no installed prefix. |
| Setup ZIP | [The setup entry](../tools/setup_entry.py) checks the enclosed program and delegates to its setup. |
| Installed | The command finds its prefix, checks the selected bytes and dispatches by the first verb. |

### Launcher proposal for RC27

**Adopted on 2 January 2027.** The maintainer requested a fresh installation boundary. Remove the standalone source router and private setup remapping. Setup 2.0 selects only schema 2 records. Preserve old files on conflict, skip migration and make the [fresh installation instructions](INSTALLATION.md) explicit. This supersedes the earlier proposal to maintain RC26 upgrade compatibility. Test repair, rollback, interruption, removal and independent provider changes within the supported layout.

## Released implementation through RC23

The sections below explain the former implementation. Use them to reproduce failures. The restart has its own requirements.

An order has one session owner, one resolved policy and one assessment. The [operator procedure](WORKSHOP_PROCEDURE.md) describes the visible steps. The [application reference](../source/disktest/README.md) gives reproducible examples.

## From selection to closeout

| Boundary | Responsibility |
| --- | --- |
| [Entry](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/bootstrap.py) and [workflow](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/workflow.py) | Select the authorised interface. Keep rehearsal, inventory and the installed workshop entry distinct. |
| [Discovery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/discovery.py) and [station](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/linux_station.py) | Identify the actual attachment, exclusions, use and ownership. Keep the descriptors and access guard through review. |
| [Intake](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/intake.py) and [policy](../source/disktest/policy.py) | Bind current observations, requested operations, write limits and the proposed end state to a preview. Require explicit approval of its effects. |
| [Session](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/session.py) and [agenda](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/agenda.py) | Select work from outstanding obligations and the state of submitted effects. Skip removes the named method. Independent work can still run. |
| [Execution](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/execution.py) and [coverage](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/coverage.py) | Record the request and settle only confirmed ranges. Track reads, writes, persistence and comparison separately. |
| [Health](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/health_provider.py) and [assessment](../source/disktest/assessment.py) | Keep observations attributable to the held target. Reassess the current evidence and identify gaps. No earlier grade grants permission for another effect. |
| [Report](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/report.py) and [files](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/operator_files.py) | Present the condition and unfinished work independently. Keep private evidence separate from delivery of an operator copy. |

## Which observation can a command use?

| Decision | Evidence and lifetime | What invalidates it |
| --- | --- | --- |
| Show the picker | The latest [inventory](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/discovery.py) can explain missing and excluded drives. A row alone cannot authorise a command. | Refresh or a changed selection requires a new inspection. |
| Hold the device | [Custody](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/linux_owner.py) checks every visible thread, including its own mount view and open descriptors. Each directory handle lives for one walk. The opening and closing inventories must agree. | A retired peer discards a partial view. A live unreadable entry, changed scope, competing owner or expired observation stops admission. |
| Inspect health | An isolated group of observation-only queries can use the host survey immediately after the guard starts. Each request still checks guard and handles. A closing survey confirms the group. | No group extends to an effect, a replacement or a later rescan. |
| Pin outputs | The [binding](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/binding.py) returns the graph just checked against this target and lease. The same operation uses it to verify output storage. | Changed identity, use, ownership or output directory prevents proceeding. |
| Submit and settle work | The [session](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/session.py) accounts separately for a short read, a failed comparison, a missing persistence barrier and an unresolved effect. See the [transition comparison](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/measure_transitions.py). | An unsettled writer prevents dependent work. A host refusal cannot supply a media failure. Final assessment needs current evidence. |

For a slow launch, compare discovery and inspection times in the private trace. The [synthetic load measurement](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/measure_startup.py) separates selection from acquisition and output checks. Its processes use independent mock stations. It cannot measure simultaneous physical throughput.

## Why the distinctions matter

A short write establishes only a prefix. A complete write can still need persistence. A fresh health reading may confirm a stable count without identifying which defect changed. A rejected disk can finish its remaining checks. A sound disk may have a valid sample assessment and an outstanding long operation. The [regression examples](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_order_obligations.py) test these decisions at the session boundary.

The [SAS capture](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/sas_capture.py) can record a missing history observation while continuing to track a previously accepted test. The original command remains authoritative. Losing the attachment or observing contradictory identity is a different event. The [SAT path](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/sat_capture.py) supplies protocol-specific observations to the same order.

[Design and acceptance examples](0.9.0/rc14/README.md) · [Qualification](PERFORMANCE.md) · [Engineering record](WORK_0.9.0.md)
