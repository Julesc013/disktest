# Engine design · choose work, preserve proof, keep going

[Procedure](PROCEDURE.md) · [Bench and logs](WORKSHOP.md) · [Tests](ACCEPTANCE.md) · [Decision register](DECISIONS.md)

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

**Proposed scheduling defaults for simulation.** Retry transient observations at 1, 2, 4, 8, 16, 32 then 60 seconds, with bounded deterministic staggering by session. Prefer a change notification. A 30-minute problem interval is a prompt to broaden diagnosis or enter low-frequency observation, never a disk-failure or auto-quit threshold. Start a new interval only on less outstanding work, an actual change in evidence, a newly enabled route, or an operator request. Repeated identical errors, clock ticks and progress-only messages do not reset it.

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

Illustrative, inert policy fragment, not an accepted production settings file.

```json
{
  "schema": 1,
  "revision": "workshop-draft-1",
  "rules": [
    {"id":"array-only","match":{"brand_any":["EMC","SUN","3PAR"]},"route":"transfer"},
    {"id":"ordinary-hdd","match":{"media":"hdd"},"prefer":["zero.full","read.full"],"end_layout":"absent"},
    {"id":"ordinary-ssd","match":{"media":"ssd"},"prefer":["read.full","sample.compare"],"offer":["discard.final"],"end_layout":"absent"}
  ]
}
```

These rows illustrate selection only. Mandatory claims and named capability and effect contracts live alongside them. Validate schema, strict scalar types and units, recognised keys, name collisions, unknown IDs, missing providers, impossible end states, cycles and contradictory equal-priority defaults before work. Reject ambiguous policy with a precise diagnostic. No implicit last-match-wins. Restrictive evidence is combined across sources including QO brand, inquiry, part, model and destination. Use exact normalised aliases with boundaries, never substring matching such as HP inside unrelated strings.

Hard identity and use guards always apply. Intersect site permissions with method limits and the live approval. Union mandatory requirements. Resolve allowed preferences by scoped device profile, persistent user settings, explicit CLI and reviewed session changes in that order. Explain source and effective value. Matched restrictions dominate preferences. Changing the default HDD method is one rule edit. Adding a new log page is one typed implementation and fixture. Adding a new class of persistent operation is a code and review change. Never hot-reload policy into an approved run.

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

## Implementation order and decisions · 20 December 2026 AEDT

W14-02 through W14-06 · A03, A04, A09, A14–A29. Use this section to turn the small model into the product. The earlier examples are starting points. Production obligations below are open unless demonstrated in the [offline record](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md).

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

### Minimal data and ownership at cutover

| File or responsibility | Stable input and output | Integration rule |
| --- | --- | --- |
| model, policy, intake | Raw facts, submitted order, settings origins and capabilities become a frozen plan with a revision, matched rule IDs, effect envelope and destination. | A plan has a content identity separate from its policy. Validate all units, types, scopes, methods, references and conditional dependencies before Start. |
| session, surface, coverage | A controller receives one event and time, revises the active claims and issues at most one next action. | Only settlement edits the interval ledger. Keep coverage arithmetic independent of queue order. No UI scheduling or native calls. |
| assessment | A pure evaluator consumes the plan and evidence references. It returns per-claim proof, missing reasons, unresolved incidents and any justified grade. | Extract the model's existing assessment in place when adding rules. Delete displaced decision logic. Keep test oracles external to the product. |
| provider definitions and decoders | A method describes applicable scope, prerequisites, proof predicate, permitted effects, cost, alternatives, postconditions, invalidators and evidence schema. | Handlers parse bounded native observations. No handler grades a drive, prompts or recursively calls another procedure. |
| host and supervision | One dispatch boundary validates target, generation, exclusive custody, plan, operation, extent and reserved cost. | Start and observe exactly one owned worker. Bind its process group, descriptor, timestamps, result and possible effects. A real transport may impose stronger guards. |
| records, presentation and installation | Ordered immutable facts feed small indexed snapshots, optional logs, export and the installed interface. | No terminal parser, second grade calculator, cross-session authority or read-modify-write of old approvals. Delivery consumes one explicit runtime inventory. |

Keep the model under rc14 until cutover. Move it once into source/disktest with the host methods and data ready. Keep run.py, install.py and one authoritative version location unless the cutover explicitly migrates every consumer. Remove the temporary model root after switching. Keep platform modules isolated so future backends supply their own identity, permissions, transfer, settlement and cleanup evidence. No cross-platform support assertion follows from portability of pure code.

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
