# Engine design · choose work, preserve proof, keep going

[Work queue](../../../TODO.md) · [Procedure](PROCEDURE.md) · [Bench and logs](WORKSHOP.md) · [Tests](ACCEPTANCE.md) · [Decision register](DECISIONS.md)

**Current application, 21 December 2026.** The single active package is [source/disktest](../../../source/disktest). The [launcher](../../../run.py) enters the new engine. [The work agenda](../../../source/disktest/agenda.py) proposes safe actions and [the assessor](../../../source/disktest/assessment.py) derives condition separately. A verified sample can support a grade under an expressly approved profile for an omitted Read or Zero. The gap still appears and can be retried. [Current tests](../../../tests/engine) exercise the authored application. The older comparisons below describe their named inputs. No hardware writer is enabled.

## The smallest design that handles this workshop

Use a small deterministic Python state machine for session lifecycle and a short ordered table of objectives, prerequisites and alternatives within it. Scan the table after a meaningful event. Recovery can revisit any useful objective. Keep the hard dependency graph acyclic. Time, changed facts and explicit operator instructions enable retries. There is no recursive interpreter, AI decision maker, generated command language, general graph database or global drive daemon.

RC13 already has a catalogue and a selector. [The phase expansion](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/operation_catalog.py) makes all earlier phases settlement predecessors. [The selector](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/pending_work.py#L15-L57) can return at the first blocked method. [The outer exception handler](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/execution_flow.py#L3225-L3302) can leave the loop on an ordinary review condition. Adding another retry to that command still leaves these three decisions intact.

**Central rule.** An attempt is over when its worker and effects are accounted for. The objective can remain open. Failure to prove the objective does not imply a drive fault. A worker that might still be writing is a genuine exclusion for conflicting work, even if the UI has given up waiting.

## Ownership and interfaces

| Boundary | Owns | Does not own |
| --- | --- | --- |
| Domain model | Typed facts, target, plan, claim, attempt, interval and incident records. Integer units and explicit unknowns. | Environment access or command strings |
| Policy and planning | Validate data once, resolve applicability, build immutable ordered methods, required claims, end state and approved effect limits | Worker execution or self-awarded coverage |
| Session | Reduce one event, choose one action and record the reason. Sole owner of retry, completion, order and review flow. | Parsing utility output or presentation |
| Device methods | Discover, parse and normalise protocol responses. Declare exact requirements, effects, result checks and possible failure kinds. | Invoking the next unrelated method or issuing a grade |
| Host executor | Open and pin the target, enforce independent exclusions, hold leases, supervise children, stream output, settle effects and return observations | Business rules or hidden procedural retries |
| Qualification | Pure evaluation of claims and attributable incidents for a plan revision. Explain proof, contradiction or missing facts. | Choosing commands, timing or prompting |
| Persistence and views | Transactional facts, optional diagnostics and derived status, terminal, file and export views | Scheduling or deriving facts from displayed text |

Start with one module per changing responsibility, co-locating small pure types and functions. Put Linux operations and ATA, SCSI and NVMe decoding behind explicit call signatures. Keep the core importable in an isolated test without a terminal, Linux device files, privileges, configuration or live clock. Use ordinary functions for single implementations. Introduce a shared interface when a second method or fake needs it. Avoid wrappers duplicated solely for module naming.

| Pure transformation | Contract |
| --- | --- |
| `plan(intake, order, policy, capabilities)` | Ordered alternatives and blocked reasons, required claims, effect envelope and desired state, or intake transfer |
| `reduce(state, observation)` | Changed facts, range edits, incident transitions, next due times and invalidations. No launch. |
| `choose(state, monotonic_now)` | One of settle, observe, attempt, wait with wake condition, reconcile or review, plus explanation |
| `evaluate(plan, facts)` | For each required claim list proof IDs, incident IDs or a precise gap. Return a grade only when justified. |
| `perform(action, binding)` | The single impure boundary. Independently verify proposed effects and runtime conditions. Emit start, observations and settled or uncertain outcome. |
| `present(snapshot, event, options)` | Derive a bounded view. Identical decisions with no screen, narrow ASCII, Unicode and redirected output. |

Use a single writer to mutate the compact session model. Pure transformation describes observable behaviour. It does not require copying the entire history on each event. Pass immutable small records and update only changed indexes after commit. Retain chronological IDs for explanation and independently replayable tests.

## Control flow

```mermaid
flowchart TD
  I["Read-only intake"] --> A{"Feasible and approved?"}
  A -->|No local route| T["STOP or transfer"]
  A -->|Revise| I
  A -->|Start| S["Update claims and open work"]
  S --> C{"Next safe action"}
  C -->|Runnable| X["Bind and execute one attempt"]
  X --> O["Settle and observe actual effect"]
  O --> S
  C -->|Nothing ready| W["Wait for change or due probe"]
  W --> S
  C -->|Finish or end now| F["Reconcile and read final health"]
  F --> V{"Review evidence"}
  V -->|New issue while running| S
  V -->|Review| R["Show result and history"]
  R -->|Retry selected work| S
  R -->|Exit| Z["Close session"]
```

**Dispatch order.** Process control requests and completed work first. Reconcile any unsettled actor before another conflicting launch. Apply hard invariants, method prerequisites and resource conflicts before choosing work. Scan all candidates and collect explicit reasons for those that cannot run. A temporary layout constrains overlapping writes. It does not automatically constrain independent read-only observation. Serialise a drive's conflicting tests even when the objective graph has independent branches.

1. Service urgent identity, ownership, activity and unresolved-effect checks. A local timing budget never revokes another process's lease.
2. Give the principal sweep a turn as soon as safe. Prefer a proven compatible method that adds missing coverage over another identical failed attempt. Preserve locality for long sequential work.
3. Between checkpoints give overdue diagnostics and local holes a fair turn. Proposed fairness rule is at most one due challenge before the next forward slice while both remain eligible. Rotate among objectives in stable plan order, with age breaking ties. A job cannot spend the night repeatedly probing the first hole.
4. When nothing is eligible, block on control input, worker completion, a scoped device event or the earliest monotonic deadline. Recompute after waking. Show the precise wait reason. Never busy-poll or spend retry allowance while another job holds a resource.
5. Re-evaluate after every settled effect or changed observation. Before ending, collect missing independent evidence and resolve cleanup. A credible failure is visible during testing. Successful completion automatically ends workload. Failed or unproved work remains live for useful challenges and the operator's common end action.

A small eligible set makes a linear scan appropriate. A stable key orders eligible actions by urgency, age and definition order. The minimum deadline follows from the same scan. If measured scale demands a timer heap, preserve choice equivalence with the scan in tests. Never sort all historical attempts to decide one event.

### Recovery is driven by information

An attempt records its objective, method, range, evidence generation, cause code, launch and settlement, and what could change the answer. Retire or delay a particular method for a particular scope. No global two-attempt rule.

| Observed outcome | Next action | Required evidence to advance |
| --- | --- | --- |
| Unsupported command, option or optional page | Use the next named method or smaller supported page. Cache only the scoped limitation. | Validated current response with adequate semantics. Clear cache on tool, route, capability or instance change. |
| Malformed, missing, stale, truncated or contradictory output | Keep intact fields with provenance. Try structured then documented text alternatives or an independent query. | Explicit required fields, units, scope, identity, command completion and freshness. No missing-as-zero. |
| Busy target, external reader or controller pressure | Yield that resource. Work elsewhere or wait for readiness with backoff. | Fresh, scoped use and readiness evidence. Never debit a disk fault. |
| Deadline after metadata command | Settle the worker, observe on-medium state, persistence and kernel view separately. | If already achieved, credit only proved effects. Refresh only the stale layer. Reissue only if absence or safe replay is established. |
| Ambiguous payload or partial write | Keep possible-change extent separate. Recheck the actual range and compare against expected content where meaningful. | Known intent, settled worker, authority and verified state. Repeated data equality alone does not prove that an ordered write occurred. |
| Error at a known range | Leave a gap, progress the other ranges, then use a targeted read and write challenge. | A validated scoped operation and clean challenge under the incident rule. |
| Sense, SMART or transport counter change without a trustworthy address | Correlate the observation interval, path and relevant commands. Query targeted logs and repeat independent diagnostics. | A resolved cause or a policy-backed failure. Never assign an invented LBA. |
| Drive missing, reset or node reused | Suspend all effects. Continue same-session observation. Rebind only through the identity protocol. | No work on a replacement. See [bench contract](WORKSHOP.md). |
| Method defects or missing utility | Mark the method unavailable with a reproducible reason. Attempt the independent route. | Re-enable on relevant change or controlled retry. A tool failure cannot condemn a disk. |

Use the [quiet observation schedule](#fairness-across-objectives-and-sessions). The unassigned control and assigned transition have different timing. A 30-minute problem interval is a prompt to broaden diagnosis or enter low-frequency observation. It grants no new authority and cannot end the job. Repeated errors, clock ticks and progress-only messages do not reset it.

Track a compact key of target instance, method, region, normalised error, relevant state version and effect certainty. Exclude timestamps, random IDs, counters of retries and progress text. Detect cycles such as A → B → A by exhausted eligible alternatives in that version, plus a bounded recent-key window. Record first, latest and total occurrences. Unchanged unsupported methods sleep until a relevant event. For a persistent failure with no remaining useful work, leave the controller responsive in the session with evidence and a scheduled non-destructive probe or an explicit external wake condition. Do not issue needless writes to demonstrate liveness. Recovery-round count and real launch count must both be visible.

## Range accounting

Use integer logical block addresses with half-open ranges `[start, end)`. Carry bytes per logical block as an immutable geometry property. Convert to bytes only at verified boundaries. Identify units explicitly for Linux 512-byte sector counts, block addresses, tool byte counts and physical alignment. Validate positive length, maximum, divisibility, end-of-device and native integer limits before dispatch. Reject an out-of-domain completion. Avoid floats in coverage and deadlines.

- Per target, pass, claim kind and expected-content generation, store a sequential frontier plus sorted, disjoint exception ranges. Keep outstanding intervals and a cyclic scan cursor. Derive completed amounts from unique interval lengths. Never use a sum of worker reports as proof. Read, written, persisted, compared and discarded are different facts.
- Clean forward work advances a scalar. Resolve sparse exceptions by binary search, split or merge only adjoining ranges with compatible meaning. A Python list has linear insertion cost. When fragmentation grows, partition by address windows and spill cold windows to an indexed table. Keep a bounded hot working set. Never allocate a Python object per sector or a full per-LBA bitmap.
- Proposed first prototype uses 1 GiB windows and a soft threshold of 256 intervals per active window. A dense 512-byte window then costs 256 KiB per single-bit map, or 32 KiB at 4 KiB. Use dense maps only inside affected windows if measurement warrants them. Cap the sum across claim kinds and windows. Store exact spans on disk before eviction. If storage is tight, widen unresolved holes only, never fabricate covered blocks. Log any conservative recheck.
- At 14 TB decimal a single flat one-bit-per-512-byte-block map already costs 3,417,968,750 bytes before indexes. A clean run should need a cursor and a handful of counters. Distinct errors and fragmented holes have a real storage cost. State the limit and spill or coarsen conservatively rather than claim constant space for arbitrary faults.
- Chunk boundaries serve scheduling, cancellation and durability. They are independent of native I/O request size and log sampling. Prototype a long-lived worker with checkpointed completions. Tune stride by latency and overhead tests, not by starting a process for each logical block. Batch barrier-confirmed contiguous extents. After a failed barrier only the confirmed prefix can receive persistence credit.
- Keep historical work as history. Later writes invalidate overlapping content comparisons and stale post-health, not unrelated proven ranges. Mark prior read exercise separately from proof of present contents. A discard invalidates content claims on its range. Retain earlier exercise only if the approved policy calls for pre-discard exercise. A geometry or medium change cannot inherit a previous target's proof.

### A concrete retry trace

For a toy 4,096-block disk, a reliable read result confirms `[0,1024)`. The next command over `[1024,2048)` reports only a trustworthy successful prefix ending at 1536, then a fault. Continue `[2048,4096)` if safe. Outstanding work is `[1536,2048)`. Read smaller aligned parts to isolate a reproducible problem at 1536. If the remaining 511 blocks succeed, the gap is exactly `[1536,1537)`. A second failure at the same address never doubles its size. With no trustworthy prefix the whole attempted interval stays unknown. A progress estimate cannot shrink it.

For a read fault, first retry reading the affected region. For a write fault, determine write certainty, then reattempt the write only within the approved repair scope. Both routes include a known-pattern write where authorised, persistence, independent read-and-compare, and a later stability read plus comparable health. Restore any required zero pattern. If a 512e repair needs a wider aligned region, check authority and adjacent data first. No outward rounding into protected areas. Track bytes written to SSDs. A finite authorised repair range or wear budget may run out even while observation and safe progress continue. Never replay a whole successful pass to repair a known local gap.

## Cost of one decision

W14-02 and W14-05 · A03, A16, A21, A23, A28, A29. [The additional probes](REVIEW.md#additional-paired-checks) isolate a repeated scan, a hidden budget deficit and a disagreement over one result. Fix the decision that owns each problem. Do not introduce a parallel fast path.

| Current path | Replacement and cost target | Test that protects the result |
| --- | --- | --- |
| `Session.choose` filters route and wake twice for ordinary and manual close | Feed all candidates to one eligibility function. Apply operator suppression, required settlement, route availability, due time and deterministic tie breaking once. A single pass over the ready and deferred work should suffice. | Compare normal, skip, Finish, End and reopen with blocked first route, unavailable alternate, stale control and simultaneous wake. A skipped elective method stays skipped. Required settlement remains visible. |
| `Surface.sample_work(only=span)` scans every sample for every disputed span | Look up the exact span directly. Share the stage predicate with ordinary selection. For `n` blocked spans target O(n) aggregate visits per decision, including the follow-up scan. Keep rotation separate from the coverage union. | Count direct probes as well as entries visited. Double the [blocked sample fixture](REVIEW.md#additional-paired-checks) up to 128 and beyond. Require a fixed bound of the form `a + b·n` justified by the loop structure, identical next action, nearest wake, charges and missing claims. Include an affordable last item, touching gaps and a changed budget. |
| `Surface.missing` and `finish_sweep` materialise `Coverage.gaps` to test for any gap | Use a short-circuit coverage query for existence. Stream or page exact gaps on demand. A clean pass keeps one frontier per claim. For `r` sorted runs, seek in O(log(r+1)) and visit only intersecting runs. Account separately for O(r) worst-case list shifts. | Compare against an independent small set after each edit. Exercise partial, overlapping, reverse and alternating writes, invalidation, discard, stale comparisons, empty tails and window spill. No loss of precision under memory pressure. |
| Per-span affordability and per-method attempt counts | Reserve each actual effect once. Compute the cost of a feasible remaining route across mandatory claims. Sum independent work, count an equivalent shared proof once and charge each required repeat, restore and retry. Record a deficit by unit and class. | Check exact fit and one unit short before and after partial work, uncertainty, return and a revised plan. Keep consumed cost separate from proof validity. No reset by changing methods or losing custody. |
| Repeated plan serialisation, complete replay lists and rebuilding a full prefix | Compute identity once per immutable plan. Reduce new events incrementally. Stream verified segments and rebuild indexes from durable evidence. Bound hot state by active work, cached windows and configured buffers. Charge historical storage separately. | Change one approval field, corrupt or remove an index, exhaust a segment, lose a sync response and restart inspection. Compare each trusted prefix to full reduction, including decision evidence. Replay never gives a new process authority. |

Record algorithmic work before timing it. For a fixed open set vary past events and measure entries examined, interval edits, decoded records, peak memory, CPU, evidence bytes and waits. Then hold history fixed and grow live disputes. A normal choice or repaint must not replay the entire job. Keep the simple scan unless measurements justify an index. For each optimisation compare an independent slow reference on small inputs, include adverse orderings and require the same observable decisions and effects. Treat synthetic counts, regular-file costs and real controller measurements separately.

## Data model and transformations

| Data | Representation and lifetime | Reason |
| --- | --- | --- |
| Target and access paths | Immutable record for identity and geometry, separate session generation for a live instance, path map by stable device and scope | Path aliases are not independent disks |
| Definitions | Validated JSON loaded once. Dictionaries by stable ID, tuples of ordered choices, frozen sets for membership | No dynamic code or repeated matching in the transfer loop |
| Plan revision | Immutable, ordered objectives, dependency IDs, permitted method IDs, effect ranges and limits, desired state, policy digest and reasons | A changed preview cannot inherit approval |
| Capability | Keyed by target generation, tool identity, protocol, path and feature. Value supported, unsupported or unknown with reason and evidence ID | Distinguishes optional absence from device or host failure |
| Health | Typed baseline and current map by metric and scope. Changed observations and incident links retained by ID. Explicit units, missing reason and counter width | Retain conflicting facts and avoid copying complete reports |
| Attempt and incident | Integer IDs, result category, target and effect scope, count, monotonic first and last, next wake, resolution rule and evidence links | Distinguishes actual launches, deferred work and independent claims |
| Transfer | Reusable bounded byte buffers, one in-flight extent per starting backend, cursors and sparse ranges | No payload enters the object graph or log |
| Presentation | Immutable small snapshot and bounded recent-event deque per session. Long history paged by indexed sequence | Refresh cost is independent of session age |

Parse once at the edge. Decode tool identity, native status, transport and payload separately. Reject duplicate keys, malformed lengths and mixed units. Normalise into typed facts. Write changed state and references once. Make projections from the same facts. Command strings, translated warnings and the terminal are never inputs to the decision function. The same captured inputs, policy digest, clock events and operator actions must yield the same choices and explanations.

## How to change the procedure without writing a language

Use the Python standard library and versioned UTF-8 JSON. Closed lists of recognised IDs and typed fields express matching, requirements, priorities, budgets, defaults and end states. Use explicit named Python functions for recognition, capability probes, command arguments, parsers, recovery actions, effect bounds and evidence predicates. Data may choose reviewed alternatives. Data cannot supply a command, expression, import path, shell fragment, arbitrary action or weaker executor guard.

### One procedure for every route

Resolve the [order and long step](PROCEDURE.md#long-step-and-end-state) into an immutable set of claims. Use one small catalogue indexed by stable method ID to describe alternatives. Compile and validate once per revision. Restrictive observations always combine. Intersect permissions and budgets, union mandatory obligations and apply preferences only to the choices left. For permitted preferences resolve the device profile, saved user setting, explicit command-line selection and reviewed session edit in that order. Show the source of every override. Bind the order, attachment, rules, selected methods, byte limits, expected contents, end state and capability evidence to the preview. Any material change requires a visible revision and appropriate approval.

| Input | Single owner | Consumer and invariant |
| --- | --- | --- |
| Order restrictions, profile defaults, named claims, dependencies, alternatives and limits with units | Validated versioned data plus fixed exclusions in policy | Intake, return and reopen call the same resolver. Empty or changed aliases cannot remove the mandatory transfers. Manufacturer text alone cannot authorise a workload. |
| Method ID, supported scope, prerequisites, proof IDs, invalidators, possible side effects, cost and settlement requirements | One reviewed method definition bound to a typed Python handler | Preview, selection, execution, recovery, review and packaging use the same definition. A handler reports facts. Only the executor can issue an effect and must independently recheck the actual binding. |
| Receipt, uncertainty, absence, partial extent, observation time, actor and resolution | One typed event validator and reducer | Validate before appending. Apply only the acknowledged transition to credited state. Live operation and replay must agree on every trusted prefix. An in-flight actor still requires protection during storage failure. |
| Open claims, material incidents and current grade | One evaluator over the approved plan and committed facts | The selector, common close, user interface, operator log and export consume the same result. A generic success flag cannot clear a specific incident. Independent test expectations remain separately authored. |

Validate strict types, units, duplicate keys and IDs, missing or unused bindings, unsupported providers, cycles, contradictory equal-priority defaults, impossible final states and profiles with no authorised route before admission. A plan needs a feasible combination of methods for all its claims together. Two individually possible methods can require incompatible final bytes. Do not hot-reload into a running session. Preserve the previous revision and invalidate only what the change affects.

**Worked change.** An ordinary HDD with Write selected needs persisted zero across the requested span. A full read during recovery can diagnose an unknown result. It cannot establish the ordered write. With the same inputs and Verify selected, the required proof becomes the persisted pattern plus independent comparison for that content generation. An explicitly ordered filesystem check remains independent on both routes. A preservation order that excludes a necessary effect cannot start that plan. A transferred order never enters the workload selector.

**Reuse check.** Add a synthetic second provider for one claim. Change its priority in data and retire its capability mid-run. Only eligible dispatch order may change. No new branch in the session, recovery, assessor or renderer should be needed. Remove the proof predicate, remove a required provider or widen a proposed effect beyond approval and require rejection. Test stale completion, same-name methods with different units and reordered definitions. Prove a matching result with different transport evidence and a non-equivalent result with similar wording.

## Retain knowledge, replace ownership

Audit each candidate against the commit above. Start with a failing external example and opposite control. Write the new signature and expected result before looking at an implementation. Import only a small pure routine if it fits, remove global and UI dependencies, document its origin and compare both versions on the same independent corpus. If it brings an old decision owner, reimplement from the format or behavioural contract. A successful old test is evidence about a historical behaviour only.

| RC13 reference | Extract or study | Exclude from the new dependency graph |
| --- | --- | --- |
| `scsi_capacity.py`, `gpt.py`, `health_observation.py` | Bounds, checksums, protocol field decoders and raw fixture shapes | Whole-procedure verdicts, missing-as-healthy assumptions, string-triggered progression |
| `surface_recovery.py`, `read_recovery.py`, `local_remedy.py` | Fault localisation, gap splitting, persistence, contradictory comparison cases | Reconstructing effect scope from formatted command text or unbounded write replay |
| `ownership_locks.py`, `process_supervision.py`, `command_runner.py` | File descriptor and process ownership, signal and child-settlement experiments | Old controller, UI and audit call graph |
| `execution_flow.py`, `pending_work.py`, `operation_catalog.py`, `evidence_ledger.py`, `job_history.py` | Failure transcripts, effect invariants, proof challenges | Phase expansion, terminal-step lockout, cross-module decisions, old grades and historical schema |
| `events.py`, `terminal_ui.py`, `text_formatting.py`, `journal.py` | Width, Unicode, worker and output-failure fixtures | Serialise/decode per view, retaining every repaint and native response by default |
| Installer, build, simulation and tests | Isolated entry points, frozen artifact checks, real utility fixtures and benchmark methods | Product compatibility obligations to 0.8 or earlier candidates, simulator-generated expected answers |

A port is complete only once its replacement tests pass, its obsolete path is absent and an offline maintainer can trace one choice from input to output without walking a second implementation.

### What happened to the fourteen inherited operations

The [historical catalogue](https://github.com/Julesc013/disktest/blob/2b4c1d0379d2501dde83652e4e8967f623e258f6/source/disktest/operation_catalog.py) is the comparison input. The table describes the development engine at [610dfbce](https://github.com/Julesc013/disktest/commit/610dfbcee4c5b71df5944174d6b1df6d4563abf7). Its execution boundary is a new private file. A passing software trial does not qualify a device family. See [the queue](../../../TODO.md#implementation-and-verification) for status.

| Original operation | New owner and retained requirement | Remaining difference |
| --- | --- | --- |
| Baseline | The SAS channel retains separate non-medium, write, read and verify counters from intake, their widths and control fields. | Profile calibration and live attribution remain open. |
| Short | An ordered short test needs positive command acceptance, a scoped active observation, matched completion and independent quiescence. | The fixture supplies acceptance, page bytes and quiescence. No firmware command is submitted to hardware. |
| Prepare | The guarded file order reserves the child number, instance, identity digest and extent. Hold both the slot and normalised identity. Check the first mapping observation and reobserve the parent, child and both GPT windows. | Only cooperative owners in one lease directory share these keys. The [guest fixture](https://github.com/Julesc013/disktest/blob/66a1e6654f8e973e8b54a7a2810c610efbbd81cc/tools/guest/partition.py) checks the original private image through a read-only kernel mapping. Station ownership remains open. |
| Front | A funded sample requires write, persistence and independent comparison. | The trial uses one logical block. Workshop sample sizes are open. |
| Filesystem | The [private order](../../../tests/engine/test_ext4_order.py) can opt into a blank 12 MiB ext4 extent. The checked preview adds two copies of the extent to the write allowance. Record submission, sync, independent verification and cleanup separately from the GPT and endpoint sample. | A separate file receives the creation command. A read-only extraction receives the checker. No mount, block target or public launch option. |
| Teardown | Recheck the exact created image before clearing its extent. Confirm zeros throughout that span before changing the GPT. Verify both windows and child removal again before the sample. | Only an unchanged old mapping may catch up. A live worker retains its own ticket and observation time through the wait. An observed conflict remains unresolved even after restoration. Physical partition refresh and removal remain open. |
| Zero | HDD Auto, including HP and HPE, defaults to a persisted whole zero. | No blanket HP exclusion. Principal and recovery allowances stay separate. |
| Compare | A profile can require zero readback. Verify writes a known pattern and compares it independently. | Verify does not trigger an extra full zero. Device persistence remains unproved. |
| Tail | A separately requested and funded last block uses a distinct marker. | No extra write by default. The two ends must be distinct. |
| Read | SSD Auto uses one host read with actual sparse coverage. | Read alone grants no new write permission. A preservation restriction can stop qualification at intake. |
| Long | Short and extended tests share one owner and carry the earlier result into the next log. Full comparisons have separate write and readback coverage. | Firmware completion supplies no whole-read credit. |
| Discard | Once-only, approved, supported and conditional on applicable claims. | Model only. A settled discard survives custody loss as history and cannot repeat. |
| Post | Revalidate layout, latest health, complete acknowledged evidence and current target before showing PASS. | Real host durability, retention and route freshness still need qualification. |
| Remove | Keep online by default. No implicit detach, reset, conversion or ownership clearing. | No detach provider. Any future explicit removal requires separate scope and tests. |

The old registry's fixed settlement phases, fallback by string matching and command-only completion are excluded from the new engine. The [RC13 reference](https://github.com/Julesc013/disktest/tree/archive/rc13-runtime) is archived. All four development distributions use the same replacement application. Upgrade tests must still exclude concurrent owners across an installation change.

The Linux observer compares the selected block descriptor with its current path, sequence, size, logical unit and read-only state. It checks sysfs parent and holder relationships, each supplied mount namespace, swaps and the complete observed chain behind the evidence directory. See the [kernel block ABI](https://github.com/torvalds/linux/blob/master/Documentation/ABI/stable/sysfs-block), [mountinfo fields](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) and [block device queries](https://man7.org/linux/man-pages/man8/blockdev.8.html). An incomplete scope, unsupported backing or inconsistent second observation stops the trial. The observer cannot prove exclusive ownership. Its lease refuses an executing session.

### Profiled SAS HDD orders

The same owner also handles [profiled SAS SSD orders](https://github.com/Julesc013/disktest/blob/ce5baa5860b475f3c4854dc49797b09fdc695fb7/rc14/README.md#direct-sas-examples). SSD Auto selects Read. An explicit Write or Verify requires independent principal funding. A diagnostic requires a reviewed command, active observation, new matching result and confirmed quiescence. The SSD path needs an independent ticket-bound spare measurement alongside the endurance page. An incomplete page cannot erase a separately observed threshold breach. A changed frozen counter, a counter reset and an unexplained interval remain distinct from an unchanged disabled field.

The internal [workshop selector](../../../source/disktest/workshop.py) creates a profile from current observations. There is no preapproved drive catalogue. [Discovery](../../../source/disktest/discovery.py) binds SCSI identity, model, firmware, driver, capacity and geometry. The [direct attachment](../../../source/disktest/linux_station.py) maps the block device to one host port, one phy and one generic endpoint. The owner holds the exclusive generic descriptor without sending commands through it. It also pins the exclusive block descriptor. Fixed observations use that block descriptor. The [link parser](../../../source/disktest/sas_link.py) compares the addresses and initiator phy seen by both ends. A request-sense result, activity history and current peer must be comparable before dispatch.

[Order acquisition](../../../source/disktest/sas_order.py) separates the disposable image transport from the internal Linux entry. Direct SAS and [translated ATA](../../../source/disktest/sat_capture.py) share one intake, consent, settlement and assessment path. Only the measurement provider and its validation depend on the transport. The held command endpoint must still match the original attachment and requested protection.

The [device access link](../../../source/disktest/device_access.py) requests a cgroup v2 device program for the host hierarchy, covering the selected block number, original partitions and observed generic command aliases. It requests exclusion of new read and write opens by number for the lifetime of the link. The lease checks link, program and cgroup identifiers through review. A second writer already holding an open description, another initiator and independent controller management remain separate problems. Never infer their absence from this hook. [Policy tests](../../../tests/engine/test_device_access.py) interpret instructions and substitute kernel calls. The [isolated guest](https://github.com/Julesc013/disktest/blob/dev/tools/guest/check.py) exercises a live link in Debian 13, a previously opened descriptor, a second policy, a different device number and alias nodes. All new opens of the protected numbers were denied. The prior reader remained usable and correctly prevented admission until closed. The [installation check](https://github.com/Julesc013/disktest/blob/dev/tools/guest/installed.py) runs under an actual guest administrator and an ordinary account. Neither check demonstrates exclusion on a physical controller or a second initiator.

The [internal foreground entry](../../../source/disktest/workshop.py) starts one [operator file process](../../../source/disktest/operator_files.py) before device acquisition. Only that child restores the invoking account and reads preferences or writes operator files. It returns resolved settings and directory references for backing checks. The foreground owner alone reads the terminal, keeps job evidence under `/var/lib/disktest/jobs` and controls effects. The child never receives a device handle. The operator's private evidence setting applies to offline jobs. An elected file is acknowledged after name, inode, length and streaming byte comparison. Replacing it cannot redirect the job or authorise further work.

A disconnected console interrupts only a blocking input. The active owner requests End and settles the original worker. Once in review, loss of the console cannot approve a continuation. A lost screen report still allows the elected file to be produced from the checked source. A source error remains an evidence error. The [terminal regressions](../../../tests/engine/test_held_terminals.py) close real pseudoterminals on substituted hosts. The public launcher has no physical start option.

The direct order accepts a blank layout or recognised prior test content. A matching canonical GPT or supported primary MBR requires [explicit whole-disk replacement](PROCEDURE.md#current-direct-sas-development-route) and verified kernel refresh. Scratch and discard remain unavailable on this route. It repeats identity and layout observations at approval. [Aligned transfers](../../../source/disktest/direct_io.py) share the byte recipes with file execution. The [Linux queue ABI](https://www.kernel.org/doc/Documentation/ABI/stable/sysfs-block) identifies the reported zone model. This provider accepts only a complete `none` response. It cannot issue zone commands. That field alone cannot distinguish a drive-managed layout or prove hardware compatibility. The direct provider rechecks inventory, visible use, reservations and descriptor binding at dispatch. A read verifies the full native archive at entry and before settlement, with descriptor and file checks during the transfer. Changed evidence withholds credit. The write path keeps the full gate. The same rule applies between the two endpoint reads. External exclusion must remain effective through actual completion. A proven absence can release its charge. A short or uncertain effect cannot earn full coverage. A flush failure leaves persistence unproved. An isolated read error leaves a gap and permits work elsewhere. A new non-medium count requires an independent matching event and a stable native vector before resolution.

Task churn alone does not change the drive. Each collection checks visible use and mount namespaces, including the root of the process view. An ambiguous task, newly discovered use, a changed attachment or a compromised reservation revokes the claim. The [direct order](../../../source/disktest/sas_order.py) checks the held descriptors between linked observations and repeats the complete use checks at the data boundary. Check [cost and test scope](BENCH.md#direct-order-recheck) separately.

### Evidence through an interrupted order

**Write receipts.** After a delayed response, validate the exact issuing ticket, the worker’s result and the currently held attachment. Check again after recording the resolution and after the data review. An ordinary write also needs the checks after settlement and review. A change before confirmation leaves the effect open. A change during sync keeps the acknowledged debit, withdraws approval and removes current coverage. A superseding custody review replaces any provisional advice before display. A repeated acknowledgement on an open order still requires continuity. During final confirmation, a conflicting receipt replaces the provisional result. If the dispute cannot be synced, recovery starts from the last acknowledged frame before that provisional result. Neither outcome can display PASS. Exit closes the record.

**Incomplete direct writes.** The [worker](../../../source/disktest/direct_io.py) retains the absolute end of the last full return and the end of the last request admitted at dispatch. Both are byte offsets. The first can equal the start of the checkpoint. Equal ends mean the worker stopped between calls. A prepared but denied request cannot advance either end. Count only fully returned calls before an uncertain request. The checkpoint remains unresolved, including when the worker exits between polls, an error loses its fence, a partial response loses custody or the live owner recovers on a copy. The count cannot authorise a retry or supply coverage. A settled I/O error with a confirmed fence still follows the separate interruption rule.

**Opposing claims.** Validate a repeat against the original method and extent. A partial claim must be a nonempty strict prefix of a principal write. A malformed reply cannot create a conflict. For a valid disagreement, preserve the original charge, both witness digests and the exact opposing claim. Withdraw affected content proofs and stop any waiting child removal. The [report verifier](../../../source/disktest/report.py) accepts a validated dispute only as incomplete evidence. Retrying a failed journal sync records the same dispute, with no new submission. Old records without these optional fields keep their original encoding and limits.

A [direct order](../../../source/disktest/binding.py) binds the evidence store as well as the target. If storage fails, the same live [session](../../../source/disktest/session.py) may copy its exact acknowledged prefix to another private journal and settle a retained response. Preserve an established absence or completed request only while the attachment evidence supports that conclusion. A child substitution before parent settlement leaves the affected span unresolved. The replacement store does not inherit the original reservation, approval, persistence credit or provisional PASS. Record loss of custody before publishing any new review. Ordinary file recovery still depends on its own held owner.

The original event time determines when identification is due. The new custody review uses the recovery time and the action available then. A second failed append cannot give the order a fresh waiting period. The [live cases](../../../tests/engine/test_direct_recovery.py) and [process exits](../../../tests/engine/test_parent_process.py) distinguish retained observations from a saved prefix. A completed write, a returned flush, a witnessed review and a settled partition map are separate facts. A new process cannot infer a missing fact from the resulting bytes.

A direct order initially reserves one [journal](../../../source/disktest/evidence.py) sized for its largest offered clean procedure plus the preview and settlement slack. Each [raw SAS capture](../../../source/disktest/sas_record.py) carries the session, ticket and phase. The journal records the rolling digest before accepting credit. A higher poll count or additional useful work can extend the reservation. The owner checks the file's name, identity, length, allocation and previous bytes at growth. A partial allocation may change the timestamp. Only a fully checked original prefix may fund the reserved withdrawal row after the allocation fails. A torn or altered prefix cannot be promoted.

The native reader requires integer schema and ticket fields on every line. A direct health capture may reach its private file before the owner loses custody or the journal fails to acknowledge the review. The [reader](../../../source/disktest/sas_record.py) may pair that uncredited observation with a loss review for the same session and ticket only if the review binds the exact cumulative bytes. It requires a direct health method, a complete acquisition identifier, no diagnostic phase and no credited reading or PASS. A copied or live report must still pass the separate journal and native checks. Supplying the discarded reading cannot reopen the order.

If an acknowledged firmware settlement is followed immediately by withdrawal on a replacement journal, match the [complete diagnostic stream](../../../source/disktest/sas_record.py) against the original intent. Require the same session, method and ticket, a preflight observation, confirmed submission, at least one active observation and a terminal response. Pending observations may intervene. The custody review must cover the exact cumulative bytes. The order cannot reuse that diagnostic credit or skip identification. A loss before the command settled remains a separate case.

A terminal diagnostic response and the end of ownership are separate facts. If ownership fails after the response, the unresolved settlement binds that response. No further observation is appended after its digest. If storage fails first, the session withdraws the affected claim. A verifiable incomplete export can still be available when the previous bytes are intact. It grants no permission to retry. The [growth cases](../../../tests/engine/test_evidence_growth.py) and [diagnostic interruptions](../../../tests/engine/test_direct_diagnostic.py) exercise these distinctions.

Schema 2 expresses per-class sample, retry and principal write ceilings in bytes and the recovery interval in seconds. Nonintegral block counts cannot be rounded up. The reviewed duration, byte ceilings and principal transfer volume travel with the approval and its revisions. Older retained evidence keeps its original projection. A preview may occupy up to 8 KiB to preserve the full identity. All other payloads remain capped at 1 KiB. Admission uses the actual preview extent and preserves settlement space.

The final boundary reader checks every observed block against the surviving recipe, including zero-filled blocks. A lost pattern or sample withholds closure. A final zero remains valid after an approved zero sweep. Neither an uncertain write nor a late loss of custody can be retried as if it never happened. The incomplete export compares the live session, ticket, method, interval and confirmed failures with the durable history.

### SAS observation boundary

An inspection holds an exclusively opened read-only block descriptor, pins the same open description and checks its existing advisory lock. Each request rechecks the selected SCSI class entry, logical unit, endpoint names and identities, storage topology, observed use and private evidence directory. Two tasks with one mount namespace may expose different views. An equal descriptor number in another task does not identify this owner. Absent facilities, hidden use, a change during observation or a contradictory identity invalidate the inspection. The owner cannot be promoted to a writer. The visible process list alone cannot establish complete host, cluster or controller exclusion.

The [SAS transport](https://github.com/Julesc013/disktest/blob/b2ac8c98b35acb081ba6d1f0ab4f886ee03f9e5e/rc14/sas_wire.py) restricts queries and diagnostic starts to fixed commands. An ordinary transfer also requires a fresh idle observation. A profiled diagnostic history must agree even when the principal step is a host transfer. Each complete health batch brackets its four error pages and, where applicable, endurance with two independent observations of identity and capacity. A diagnostic batch brackets the self-test log the same way. Reserve health collection against the active ticket before sending any query. Retain the original attachment and last monotonic acquisition end across decoder reconstruction. Consume only the corresponding receipt. Do not infer idle firmware from a log.

Compare each error page with its counterpart before adding totals. A decrease in write errors cannot offset an increase in read errors. Preserve adverse information even from an unsuccessful command. Such a command cannot advance the reference counters or earn completion credit. The fixed offline fixture can stop with a witnessed ungraded prefix when it cannot rediscover a device or resolve a changed counter domain. Real rediscovery and renewed approval still need a host provider.

### Calls, checkpoints and worker lifetime

The internal [direct owner](../../../source/disktest/sas_order.py) keeps one opened target for the order. The foreground reuses a helper thread when it can verify shared descriptors. An in-process fallback retains the same target. A checkpoint bounds one durable decision and its byte range. A system call stays inside that range. DiskTest runs no external command per chunk. Linux and the controller may split any submission into multiple operations.

The [HDD profile](../../../source/disktest/workshop.json) uses at most 1 GiB for a zero write. Small disks and tails take only their remaining aligned bytes. The [direct worker](../../../source/disktest/direct_io.py) can point multiple vector entries at one aligned 8 MiB zero mapping. Ordinary reads, pattern writes and comparisons default to 64 MiB per request. Data for different offsets needs distinct backing. Pattern generation, hashing and comparison work on smaller batches for responsiveness. The largest submitted call affects pause latency and the range in doubt after an error. [Measurements and controls](BENCH.md#request-size-and-recovery) include actual device-free transfers.

The [resolver](../../../source/disktest/workshop.py) separates the evidence interval from individual calls. For capacity N and base B, the interval for G groups is B × ceil(N / (B × G)) using integer arithmetic. The [workshop defaults](../../../source/disktest/workshop.json) prefer 1,024 groups per pass up to a 32 GiB interval. Use a larger interval whenever needed to stay within 131,072 clean groups per pass. With a 1 GiB base, the interval stays at 1 GiB through 1 TiB, reaches 19 GiB at 20 TB and 32 GiB at 32 TiB, then grows beyond 32 GiB above 4 PiB. Neither count limits retries, additional evidence or job duration. If rounding a single interval up would cross the signed file offset boundary, use the exact aligned capacity. The resulting value is part of the approved policy digest. A larger interval changes durable progress granularity and time to Finish unit. It grants no larger allocation, retry allowance or count of attempts. Each transfer still checks its own offset and attachment. Only a settled ticket can advance confirmed coverage.

The station initially reserves for the least expensive offered workload with two samples. Intake checks the selected procedure against the actual initial layout and reserves the required additional space before showing an approvable plan. An edit invalidates the preceding approval. Expansion replays and checks the existing prefix. The clean estimate includes room for closeout. Extra recovery can still require more storage. See [actual requests and symbolic coverage](BENCH.md#capacity-and-settlement).

After a returned write I/O error, require the worker and target fence to settle. Retain the known prefix, charge the entire attempted range and continue independent work. Each corrective request gets its own intent, fence and checked readback. When earlier output could have changed, require a fresh comparison before PASS even if neither counter advanced. The comparison can extend beyond the fault. Do not replay earlier writes. A failed fence or an unknown write outcome still requires reconciliation. Read faults narrow toward a block and grow again after progress. A repeated identical outage waits between probes.

The separate supervised regular-file helper streams a prescribed range through bounded 1 MiB transfers. Accounting covers write and readback ranges separately and charges the final short range at its actual size. An unsubmitted suffix cannot supply full coverage. Recalculate remaining evidence costs on a revised order before accepting it. The large-drive trials include actual journal writes and replay for simulated target operations. Only the smaller direct file trials transfer and compare the full target contents.

## Scheduling and control contracts

W14-02 through W14-06 · A03, A04, A09, A14–A29. Use this section to turn the small model into the product. The earlier examples are starting points. Production obligations below are open unless demonstrated in the [offline record](../../../source/disktest/README.md).

### Fastest safe route to a defensible answer

Optimise in this order. First exclude an unauthorised effect or a verdict lacking proof. Then minimise unresolved mandatory work, starvation and unattended intervention. Within those constraints prefer the action that distinguishes competing explanations quickly with the least repeat transfer, disturbance and wear. Never earn speed by reducing an order's coverage. Count elapsed time to a defensible determination independently from elapsed time to settled cleanup and review. An early FAIL can precede the latter.

Use a deterministic ready scan, one owner and a single monotonic clock per session. No uncalibrated probabilities. Keep an ordered table of capabilities and effects. For each event perform these steps.

1. Drain completion and stop events in sequence before admitting another effect. A stop received before dispatch suppresses it. A result already produced still needs attribution and settlement. A cancellation cannot erase it. Apply a bounded drain so a chatty pipe cannot starve keys or deadlines.
2. Reconcile possibly live actors and invalidate only affected permissions or facts. Scope each exclusion to its target, resource, capability, region or evidence dependency. An unsettled writer excludes conflicting work, including apparently harmless layout queries that could interfere with it. Proven independent targets remain eligible.
3. Scan every open objective. Compute blocked predicates, required evidence, earliest eligibility, write cost, relevant state version and what each method would prove. Prefer a direct current observation over a redundant notification, a targeted result over a global scan, and an existing settled witness over repeating its operation. Disallow all known no-effect repetitions until new information can change the response.
4. Give the forward transfer a turn as soon as safe. At each checkpoint allow one due independent challenge before another forward slice. Use least recently served eligible objective then oldest due time and stable definition order. A checkpoint is a bounded opportunity to schedule, not a new subprocess per block. In the tail, walk a rotating set of unresolved extents. Do not hold a ready interval behind the first sleeping one. Preserve separate turns for health, evidence and stability even during a persistent defect.
5. Where several compatible methods remain, rank by the mandatory dependencies unlocked, then additional evidence, lower mutation cost, locality and declared order. A permanent unsupported response retires only that route. A retry becomes useful on changed capability, proven settlement, newly available storage, a later observation window, independent path or another limited challenge. Never use up mutation allowance while queued. Reserve possible changes before dispatch.
6. When no method is eligible, sleep until control, worker completion, relevant event or earliest absolute deadline. Recheck after wake. Suppress repeated notifications on unchanged keys. Retain a periodic read-only safety net for missed device events. Keep the internal timer for status distinct from a native probe. Suspend and resume trigger a freshness check and revalidation, never a synthetic stability interval without exposure.
7. At every decision record what ran, why it won, why alternatives were deferred and what would wake them. A resolved objective cannot make unrelated evidence disappear. Before close perform another complete scan for omitted work, active actors, mandatory claims and stale postconditions.

**Fairness test.** If K independent challenges remain continuously ready and each selected unit settles, every one receives a turn within K challenge opportunities under rotation. Measure opportunities as well as wall time. No such wall-time guarantee exists for a blocked kernel request or shared outage. Demonstrate K = 1, 2, 8, 12 and 16. Inject a permanently readable output pipe, timers firing together, a repeating unsupported method, a deliberately slow writer and an A→B→A change in diagnostic appearances without actual progress. A new event ID is never evidence of progress by itself.

### Runtime boundary at cutover

The authored package now lives in [source/disktest](../../../source/disktest/README.md). The [launcher](../../../run.py) and the managed installer use that package. Its [version](../../../source/disktest/version.py) identifies the authored source. The earlier controller lives in Git history. The application still selects fictional orders or metadata inventory. Keep platform modules isolated so future backends supply their own identity, permissions, transfer, settlement and cleanup evidence. No cross-platform support assertion follows from portability of pure code.

### Control and settlement protocol

Keep desired operator action, actual worker state, drive verdict and closure state orthogonal. The action panel observes the session and sends typed requests carrying the displayed revision and active ticket. An input for a stale ticket cannot affect its successor. A stop boundary can be shortened immediately. A later choice must never silently extend the accepted boundary.

| Request or event | Immediate response | Exit predicate |
| --- | --- | --- |
| Ctrl+C during ordinary I/O | Open one panel, suspend new launches, request pause only if the owned backend supports it. | Display running, pausing, confirmed paused, draining or uncertain according to actual evidence. Repeated interrupt refreshes the same panel. |
| Resume | Validate current plan and ownership. Continue the same paused actor or dispatch the next pending unit when idle. | Never start another writer to simulate resumption. |
| Finish current unit | Bind boundary to the existing unit. With no active unit go straight to reconciliation. | Keep completed prefix, pending range and final health duties. Do not start a new elective unit. |
| Skip method | Set operator suppression for this method and revision. Settle current effects first. | Keep its claim open or list the explicit equivalent. Never automatically retry a deliberate skip. |
| End run now | Suppress elective work, request owned stop, continue drain and account for possible changes. | Perform safe reconciliation and latest possible health. Present missing facts if an actual verdict is impossible. |
| Reopen from review | Show delta, capture material changes and recheck the target. Retain evidence and invalidate affected closing facts. | A reopened attempt is a linked revision. It cannot inherit an out-of-scope permission or a stale PASS. |
| Exit while quiescence is unknown | Preserve the unresolved ticket and exclusion. Explain the owner still in flight. | A live process, descendant or firmware action cannot be declared settled by UI exit. A new process must independently rule it out before conflicting effects. |

Every effect goes through durable reviewed intent, rechecked admission, actual launch, possible change, observed completion, independent verification where required, durable settlement and claim evaluation. At every cut point test both a missing and a duplicate event. If absence is established, retry within the remaining approved scope. If complete, credit only the actual verified effect. If partial, record exact confirmed and possible intervals, inspect the residue and finish only missing work. If unknown, protect the affected scope and keep investigating. Process exit and device settlement are separate. A clean startup cannot assume that yesterday's job stopped.

### Avoiding a second recovery engine

Use the same reducer for a quick utility and a multi-hour sweep. Represent firmware tests as activities with a separate owner, even when the launch command exited. Represent wait causes by dependency IDs and deadlines. Track capability, measurement, incident and proof separately. A failure may be confirmed without granting new permissions. A completed mutation can still lack a persistence witness. A health observation can both identify a fault and fail to supply unrelated fields.

Reconcile data on the medium, persisted writes, observed kernel children and user-space discovery independently. Intervene only at the stale layer. The [worker experiment](BENCH.md#process-isolation-experiment--20-december-2026-aedt) illustrates the distinction between intent and receipt. The [adjudication contract](ADJUDICATION.md) defines the inputs to investigate before changing verdicts.

## Integration decisions after the restart review

20 December 2026 AEDT · engineering targets D18–D23 · [observations R1–R7](REVIEW.md) · [build order](../../../TODO.md). These contracts describe the replacement. The offline source still demonstrates the defects.

Keep the public Session boundary through the next tests. Move the decisions inside it one at a time. Keep Python, the typed immutable inputs, one writer per session and explicit interval arithmetic. Avoid a new workflow language, a central daemon, a second evaluator or storing a second mutable copy of each fact in the UI. The implementation may change names. Each of these responsibilities has one owner.

| Owner | Keep or change | Observable output |
| --- | --- | --- |
| `policy` and `intake` | Keep validated data and separate order identity. Add feasibility checks before initial, returned and revised approval. Require positive route and use evidence. | Plan revision, purpose, non-waivable constraints, named claims, admissible alternatives, expected final bytes and layout, approval delta and effect limits. |
| Session | Serialize externally observed events and controls. Keep one active conflicting actor. Request a durable append where necessary. Remove ad hoc grading and duplicate manual-close routing as the corresponding cases pass. | One transition at a time, outstanding ticket, next eligible action or precise wait, immutable view of the latest state. |
| `records` and `evidence` | Define the event vocabulary once. Validate identities and causal references through one transition rule used live and on replay. The store owns framing, reservation, sync and corruption detection. | Confirmed sequence and evidence references. Preserve the distinction between a visibly written suffix and a witnessed durable prefix. |
| `coverage` and `surface` | Keep sorted sparse half-open ranges and independent set tests. Index by claim, pass and content generation. Track both exact disputes and completed unions. Replace the whole-readback flag before partial comparison support. | Remaining extents, current content and persistence, historical work, bytes charged by class. A later effect invalidates only dependent evidence. |
| `assessment` | Integrate the pure remap rule behind a single evaluator. Replace generic `failures` and `concerns` as verdict inputs once each has positive and adverse witnesses. | For each required claim, evidence IDs, conflicts, exact gaps and invalidators. For each incident, attributed status, next discriminating evidence and rejection rule if established. |
| Selection and closure | Derive eligible work, wake conditions, safe finalisation and review from the same claim results. Keep resource scheduling separate from adjudication. | An explanation of which claim a method would advance, the binding required, cost, current impediment, next check, and any protected resource. |
| Host and providers | Feed observations into Session. Revalidate the opened object and host restrictions immediately before issuing effects. Providers may report uncertainty and capability changes. | Actual operation, interval, response, native association, effect, barrier, custody and clocks. No provider selects the next workload or assigns a drive grade. |

### Order of events for one effect

In the [held Linux observation](../../../source/disktest/linux_owner.py), collect the endpoints and visible users, then read the [device graph](../../../source/disktest/linux_view.py). Collect the endpoints and users again and compare the original graph. Walk the tasks a third time to catch new users during that comparison. Check the original mounts, evidence backing, device numbers, parent and partition identities again on return. All retries share the observation deadline. A vanished task on the last read discards the entire observation. Discovery has two walks and grants no execution rights.

Before a [direct write or original partition removal](../../../source/disktest/direct_io.py), keep the helper parked through the last control callback, journal checks and a fresh owner observation. Check the same running ticket on both sides of that observation. Reconfirm the same journal name, opened file, stamp and allocation after the host walk. An observer may count zero submissions while the last saved prefix still shows an outstanding intent. Preserve that distinction across recovery. A successful disappearance can hide removal of a replacement, so an absent child afterwards cannot prove which partition was removed. These checks detect observed changes. A physical route still needs independent exclusion across the operation, including the interval between the final observation and the actual call.

1. Resolve an immutable approval from the target, attachment generation, order, scope, capabilities, policy, permissions, remaining allowance and end conditions. A process-local object identity or a reusable digest alone cannot carry authority. Log the specific approval revision separately, even when identical content is approved again.
2. Select work from currently eligible claims. Reserve the worst-case approved cost and space to close the record. Append and sync an intent with session, sequence, approval, operation ID, target and attachment, namespace or LUN, pass, content generation, units, extent and charged category. Verify exact logical-to-byte conversion. Reject stale or overflowing geometry. Include layout changes, discard, ordered firmware actions and any other externally consequential operation in the authority model.
3. Check the actual bound object, lease, use, ownership, worker and remaining scope again after the sync and immediately before dispatch. A failed recheck permits no launch. Record proved non-submission or preserve uncertainty. A durable intent is evidence of permission at one point in time, never evidence of execution.
4. Track the independent worker lifecycle. An in-flight native observation may open an incident or establish an attributable rejection while the actor remains active. Receipt arrival, child exit, descendant settlement, activity quiescence, bytes changed and persistence are separate facts. Reject stale or cross-ticket acknowledgements without losing the active owner.
5. Append the observed outcome. An unresolved effect retains the original possible region and freezes overlapping work. Append a linked resolution when evidence becomes available. Apply proof and release protected cost only after sync succeeds. Replaying the witnessed prefix must reconstruct the identical unsettled effects, valid evidence, charges and decision reasons. Failure between sync and state update must never issue the effect again.
6. Derive the next step from the committed facts. Keep the original failure, resolution and authorising revision visible together. Process restart may inspect prior work and reconcile ownership. It never resumes destructive authority or imports coverage automatically.

| Settled evidence | What changes | What stays protected |
| --- | --- | --- |
| Positive absence | Release only disproved effects and eligible cost. Retain the attempt and backoff. | All unrelated uncertainty and actual earlier effects. |
| Complete change | Record exactly the witnessed generation and span. Require a barrier where applicable. | Comparison, durability and final-state claims until proved. |
| Partial change | Credit only exact settled subranges. A prefix permits retry of a suffix only when the suffix is proved untouched. | All other possible effects, including a remainder without reliable boundaries. |
| Unknown effect or worker still active | Keep the ticket, full possible scope and evidence. Observe or drain. | No repeated mutation or proof from elapsed time, an error code or a missing receipt. |
| Later evidence, lost storage or contradictory record | Append resolution against the original ID once. Deduplicate an identical repeat. Preserve contradiction and block affected credit. On sync failure retain the receipt and rebuild only a verified prefix. | No memory-only resolution, automatic refund or success from reopening a file. Never choose between conflicting histories by file length. |

### One closure calculation for every exit route

Maintain a monotone sequence of material work and a separate approval and attachment identity. Advance or invalidate the affected closure evidence on every new relevant action, including a comparison retry, final barrier, firmware completion, repair, layout reconciliation or reopened dispute. A safe observation while other work is deferred remains useful interim evidence. It becomes final only if its acquisition started after the required work settled, its scope still matches and no material event intervened. Validate acquisition order with event IDs when timestamps tie. A late callback cannot make old data fresh.

```mermaid
flowchart TD
  A["Reduce the latest observation"] --> B{"Actor or effect unresolved?"}
  B -->|Yes| C["Protect scope and reconcile"]
  B -->|No| D{"Eligible authorised work?"}
  C --> E["Serve independent work or await a named event"]
  E --> A
  D -->|Yes| F["Record intent and recheck binding"]
  F --> G["Observe dispatch and settlement"]
  G --> A
  D -->|No| H["Settle persistence and temporary layout"]
  H --> I["Confirm end state and acquire fresh health"]
  I --> J{"Claims and incidents assessed?"}
  J -->|Gaps| E
  J -->|Resolved| K["Review the evidence and result"]
  J -->|Operator ended| L["Show partial outcome and missing proof"]
```

The diagram describes control flow. A supported rejection may be visible at any time. Continue useful authorised work and prevent optional destructive disposal of diagnostic evidence. Natural completion, Finish, End and established failure share a single closure calculation. Finish drains the agreed unit, End admits no new elective work and neither implies successful settlement. When a safe final check cannot run, retain the reason, prerequisite and wake condition. Operator review may remain accessible while the worker drains. An administrative end cannot manufacture a verdict.

- PASS requires every claim for this approval, current coverage, settled workers and effects, no material unresolved conflict, verified destination and final state, fresh post and durable decision evidence. No later work may reuse a stale PASS.
- FAIL requires a named and supported rejection. Show its class, such as a wear policy limit or an attributable recurrent medium error, and the strongest contrary observation. Aggregate growth, an unsettled write, missing hardware, a single unverified mismatch or a host failure does not settle the cause.
- Otherwise identify the active investigation, deferred evidence, required new authority or explicit operator end. Avoid an indefinite wait on a fact that only the operator can change. Keep useful safe work and passive observation available without spinning.

### How a late callback gets a turn

Use the dependency order in [agenda](../../../source/disktest/agenda.py) and the single eligibility check in [Session](../../../source/disktest/session.py). Preserve the order of persistence, owner settlement, recovery checks and cleanup. Only after those barriers can final layout and health trade places. Among these independent candidates prefer a first observation, then the oldest due retry, with ordinary layout-first order on ties. The selector still checks the route and deadline. Asking what would run on resume consumes no turn. A health reading taken during an unresolved layout cannot establish completion. A later successful layout check requires fresh health again.

A late wake can make every retry due. Taking the first listed item each time used to starve health indefinitely. After explicit End and a settled layout attempt, a current health observation allows manual review with the gap recorded. During continued testing the gap stays due. Do not generalise this ordering across arbitrary operations. A trial that preferred every new action over every retry displaced a required comparison reread. [Comparison controls](../../../tests/engine/test_comparison_findings.py) and [closeout timings](../../../tests/engine/test_fairness.py) must both pass.

**Remaining unification.** Derive dispatch, Ctrl+C and review from the same current evidence. Keep an objective's obligation, suppression reason, route availability, confirmed intervals and next observation separate. Leave a deadline intact on every repaint. For each non-complete return from the live loop require an explicit control, a documented safety boundary or recorded execution loss. Treat a finite scripted input as a test harness property. Prove the other scheduling groups independently before extending the local ordering rule.

### Fairness across objectives and sessions

Select urgent safety and actor events first. Give every safe independent objective a turn using oldest eligibility and a stable tie break. For each blocked objective store the exact reason, wake source, earliest monotonic eligibility and last material change. Throttle repeated equivalent attempts by objective, disputed range and cause even across route substitution or a proved absence. Reset only on genuinely changed evidence. No backoff timer grants more write authority. An optional method that is permanently unsupported retires until a capability change. A missing mandatory claim survives.

For the pending selector test, preserve the existing schedule for unassigned sessions. Validate optional integer phases in [0,60) with booleans excluded. Apply phases only to quiet observation. The split ramp below supersedes the original late-alignment proposal. It changes no runtime in this planning revision.

**Why aligning after 63 seconds fails the witness.** With ideal one-second ticks and an outage beginning at zero, the control observes at 0, 1, 3, 7, 15, 31 and 63 seconds, then every 60 seconds. Each of twelve sessions makes 845 attempts strictly before second 50,400. Simply rounding the next observation after 63 to the strictly future assigned phase gives 845 for phase zero and 846 each for phases 5 through 55 in steps of five. That totals 10,151. Keeping all seven early checks and exactly 845 attempts would leave the last pre-recovery check between seconds 50,340 and 50,343 inclusive if all gaps through recovery are at most 60 seconds. Four distinct closing seconds cannot serve twelve unique phases.

**Proposed assigned timing.** Use the first failed observation's host monotonic integer second `t` as the origin and `p` as the assigned second of the host minute. Keep observations at offsets 0, 1, 3, 7 and 15. Compute `first = t + 60 + ((p - t) % 60)` using a nonnegative remainder. Insert one observation at `(t + 15 + first) // 2`, then observe at `first` and every 60 seconds on phase. The two transition intervals are each between 22 and 52 seconds. For example, a start at zero and phase five gives 0, 1, 3, 7, 15, 40, 65, 125 and 185. Schedule the next step only while the same impediment persists. Cancel it on resolution. Keep ordinary no-slot, actor control, storage and urgent safety paths separate.

**Independent arithmetic only, 20 December 2026.** For a virtual 14-hour outage, enumerate all 60 origins modulo the minute and all 60 phases. Stop counting failed observations before `t + 50400` and include the next wake in the latency check. All 3,600 pairs yielded 845 observations and a next wake within 0–59 seconds. For each origin, assign `p = (60 * i) // n` for `0 <= i < n` and widths 1, 8, 12, 16 and 60. All 300 groups had a recurring peak of one from offset 180 onward. The fixed twelve-phase case totals 10,140, with recovery lag at most 55 seconds. Twelve identical phases still peak at twelve. Initial aligned probes can still coincide. These calculations do not exercise Session, clocks under load, slot allocation, target I/O or actual contention.

Use the saved absolute due time. On late wakes observe at most once, skip elapsed periods and choose a strictly future due time. Coalesce notifications. Preserve backoff across unchanged evidence, including an effect proven absent. Apply any change in phase coherently to future scheduling without starving a due observation. Add paired delayed-wake, collision, membership-change and clock-jump tests. Keep exact counts for the frozen zero-cost fixture. General tests should assert inter-observation gaps, bounded bursts, independent service, recovery latency and absence of duplicate effects.

Try distinct per-host slots for cooperating terminals using a small, short-lived allocation lock and independently released leases. Measure collisions and startup churn before adopting that implementation. Do not hold an allocation lock during target I/O. Keep per-target exclusion regardless of scheduling. Separately measure controller pressure and reduce optional probing before sacrificing safety checks. A real unresolved loss of custody requires observation, reconciliation and fresh approval. A late response alone does not establish physical removal.
