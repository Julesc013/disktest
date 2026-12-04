# RC3 audit: control flow, custody, errors and full debug output

**Audit date:** 2026-12-05 AEDT. **Status:** report and executable audit probes; runtime changes are proposed, not implemented. **Scope:** `Runner`, `Execution`, `RecoveryController`, local-I/O supervision, evidence transitions, interaction state and diagnostic projections.

The reviewed development base is `510379f6a7bea72c06e3ef858600e8952b6e4f15`. Its `disktest.py` is byte-identical to the published RC2 source at `78ca6ece36e40464babc7e9bd76958fb7a380866`: version `0.9.0-rc.2`, SHA256 `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`. Source links below pin that released commit, so line references remain meaningful after RC3 edits.

## Decision

Improve RC3 through explicit transition records, typed stop causes and stronger finalization. Keep the existing command supervisor and evidence ledger as the authorities for worker settlement and completion. Their safeguards already cover many of the failure modes that a superficial cleanup could accidentally reintroduce.

The highest-value changes in this scope are:

1. Preserve unexpected Python failures as internal failures, including bounded type/cause/trace information, and do not send them through ordinary device-recovery logic.
2. Make finalization attempt every independent cleanup after actual worker settlement, retaining the original error and secondary cleanup failures.
3. Define a full-debug event contract and render it independently of optional file logging. Connect the existing recovery and observation events to that contract.
4. Replace implicit launch accounting, text-dependent stop classification and mutable callback installation with narrow session-owned interfaces, in successive changes with adversarial regression gates.

No uncontrolled native mutation or worker-custody bypass was demonstrated by this audit. The reproduced weaknesses concern observability, exceptional control flow and finalization. The remaining findings are architectural risks, explicitly marked below.

## Method and limits

[control-debug-probe.py](../measurements/control-debug-probe.py) runs three complete existing CLI simulations and one CLI simulation with a deliberately injected Python exception. It also exercises a nonempty observation-event projection, a diagnostic-queue boundary and a finalization failure using disposable regular files. `subprocess.Popen` is forbidden during CLI probes; all targets use `SimRunner`. The probe neither launches native disk utilities nor accesses physical devices.

[control-debug-receipt.json](../measurements/control-debug-receipt.json) records source and probe hashes, Python version, exact arguments, observed counts, exception/finalization outcomes and hashes of captured output. Private temporary logs and reports are deleted after measurement. Changing timestamps, invocation identifiers and temporary paths mean output hashes are run-specific; the semantic checks and counts are the reproducible evidence. JSON projections are compared after normalizing tuples into arrays.

Run the measurement from the repository root:

```sh
python3 -I -B docs/0.9.0/rc3/measurements/control-debug-probe.py
```

The receipt was produced under Python 3.12.16. It is an audit measurement, not a release qualification receipt. The full suite, Python 3.8/3.15 matrix, native regular-file qualification, physical-media qualification and operator qualification were not rerun for this documentation-only audit. No implementation or release readiness is inferred from these probes.

## Existing mechanisms that the refactor must retain

Several important abstractions already exist. RC3 should complete their interfaces rather than introduce competing state stores.

| Existing mechanism | What is already implemented | Refactor constraint |
|---|---|---|
| `TargetContext`, `CommandProvenance`, `CommandResult` | Target epoch and identity, exact command arguments, executable identity, timestamps, terminal status, interruption/truncation and cleanup details | Preserve provenance and the difference between terminal evidence and mutable presentation. [Source](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L302-L367) |
| `EvidenceLedger` | Finding ownership, cause-specific closure, terminal-source validation, exact ranges and completion publication | Debug events and reports must never grant completion or close findings independently. [Source](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L540-L920) |
| `Runner.record_observation` / `terminal_observation` | Unique command identities, owned terminal sources, copied records and comparisons against later tampering | Keep source identity, target attribution and raw-result validation; do not replace these checks with a convenient dictionary lookup. [Source](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5135-L5231) |
| `RecoveryController` | Code-owned routes, mode/consent, route and shared budgets, time limits, refusal when activity/output is unresolved | A new event renderer must not become a second recovery dispatcher. [Source](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1311-L1538) |
| `supervised_io` and native supervision | Private workers, bounded JSON/descriptor transfer, single-threaded controller requirement, retained ownership until actual exit, error recording during cleanup | Preserve these boundaries through decomposition. Some broad catches are essential containment. [Local I/O](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4710-L5014), [native cleanup](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6167-L6299) |
| `ControlInput` | Fresh input generations, rejection of queued/pasted action submissions and safe defaults | A reusable interaction interface must preserve these rules at every transition, including pause and quit confirmation. [Source](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L3373-L3555) |
| Optional qualification export | Retained observations, observation events and recovery events; separate delivery result | Export is a projection and never new authority. Optional delivery failure remains distinct from the drive assessment. [Projection](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12238-L12323), [delivery](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12325-L12374) |

## Findings

Severity below describes the demonstrated effect, not an inferred worst-case exploit. Priority describes the proposed RC3 implementation order. “High confidence” means the cited behavior is directly read or reproduced; it does not mean an unobserved production trigger has been established.

| ID | Finding | Evidence class | Severity / confidence | Priority |
|---|---|---|---|---|
| CD-01 | Full terminal debug lacks decision/provenance records; some retained events reach neither text sink | Reproduced with ordinary simulations and positive controls | Medium observability / high | RC3 first tranche |
| CD-02 | Unexpected `ValueError` loses type/cause and enters ordinary investigation | Reproduced fault injection | Medium correctness/diagnosability / high | Before large refactor |
| CD-03 | One descriptor-close failure aborts later execution finalization | Reproduced fault injection | Medium resilience / high | Before large refactor |
| CD-04 | Diagnostic queue evicts old excerpts without an eviction count or notice | Reproduced boundary injection | Low to medium observability / high | With debug contract |
| CD-05 | Recovery dispatch infers attempt state from history and dynamic result attributes | Architectural risk; no budget bypass demonstrated | Medium maintainability / high source confidence | With typed outcomes |
| CD-06 | Pause/termination state and callback lifetime cross several mutable owners | Architectural risk; existing controls already defend important races | Medium maintainability / high source confidence | After control characterization |
| CD-07 | Message text and optional global-symbol checks influence important control decisions | Architectural risk; no missing-symbol production path demonstrated | Medium correctness risk / high source confidence | With typed stop/gate contracts |

### CD-01 — Full debug is a collection of output paths, not one complete decision trace

**Source.** `UI.record` returns when no log is selected and otherwise writes only to the file log. It does not render to the terminal: [lines 3726–3752](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L3726-L3752). Record-only producers include `Runner.command_finished` provenance ([5270–5298](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5270-L5298)), `Execution.finding`/`resolve_finding` ([12494–12529](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12494-L12529)), runtime context ([15336–15341](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15336-L15341)) and approval digest ([15534–15535](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15534-L15535)). `RecoveryController.event` only appends to memory ([1348–1356](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1348-L1356)); observation annotation/attribution/recovery events use another retained list ([5147–5158](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5147-L5158), [5228–5240](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5228-L5240)).

**Reproduction.** The ordinary `async-fallback` simulation with `--output debug --no-log --report …` returns 0, retains and exports 67 matching observations, and retains/exports four recovery transitions: proposed, accepted, reserved, attempted. The terminal prints native JSON but zero `Command provenance:`, `Finding:`, `Finding closure:` or approval-digest records, and no recovery route identifier `R001`. With a debug file log, the file contains all 67 provenance records and the finding/closure records; the terminal still does not. Neither text sink prints the route identifier. A separate nonempty `mark_diagnostic_recovered` fixture confirms that its event reaches qualification export but neither debug text sink.

**Consequence and qualification.** A saved debug terminal buffer cannot explain all retained transitions. Even selecting the highest file log does not create a complete recovery-event trace. The current CLI help describes debug as raw JSON/repeated probes ([14774–14775](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14774-L14775)); this is a demonstrated gap against the requested RC3 full-debug contract, not proof that RC2 violates that help text. Evidence is retained in the existing structures and export; it is not all missing.

**Change.** Add a small typed `DiagnosticEvent` envelope and independent sink projections. Emit events from existing decision owners. Connect their existing event data rather than reconstruct decisions from terminal strings. `UI.record` should retain its narrow logging meaning until migrated callers use the event interface; making every record print would duplicate ordinary display/native output.

**Gate.** For real simulator sessions with success, recovery, refusal and failure, compare emitted event identities with retained transitions. Verify terminal debug with logging off, debug terminal with readable log, readable terminal with debug log, and both disabled where permitted. Output selection must not alter command history, approval, budgets or assessment. Native bodies and terminal events must not be duplicated accidentally.

### CD-02 — Internal Python failure is flattened and treated as a device investigation trigger

**Source.** `Execution.execute` catches `CheckError`, `OSError` and `ValueError` together, stores `str(exc)`, then calls `investigate`: [13908–13922](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L13908-L13922). The investigation remains bounded and read-only, with revalidation and existing recovery admission: [13976–14055](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L13976-L14055). Outer boundaries also reduce several exception types to messages ([15563–15573](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15563-L15573), [15633–15645](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15633-L15645)).

**Reproduction.** The probe injects `ValueError("synthetic internal audit failure")` caused by a `KeyError` at the baseline operation. The run returns 3 with `HOLD INCOMPLETE`; its failure message survives. Full debug omits `ValueError` and the cause text; qualification export also omits the cause. After injection, three synthetic read-only commands occur: two `smartctl --json=o -x` observations and one `hdparm -I` identity/information query. No mutation is observed or claimed. The ordinary recovery controller and unknown-worker/output restrictions remain in force.

**Consequence.** A programming defect looks like an ordinary stopped procedure and can trigger device-oriented diagnostics despite there being no classified device fault. The missing chain makes a crash difficult to recover and debug. This injection establishes the handler behavior, not a naturally occurring `ValueError` in normal qualification.

**Change.** Convert expected parse/validation failures into typed domain failures at their actual boundary. Unexpected failures should produce an `InternalFailure` record, stop new optional work, settle existing activity and finalize known evidence. Capture exception type, bounded cause/context chain and bounded stack locations without frame locals, environment dumps or arbitrary object representations. Preserve a clear internal-error hold rather than guessing that the drive failed. Keep the original exception available to development-mode callers without bypassing containment.

**Gate.** Inject unexpected errors before launch, during supervision, after terminal result creation, during assessment and during rendering. Assert no ordinary optional investigation follows an unclassified internal defect, no later mutation is admitted, original/secondary errors remain distinguishable, and active workers are still settled. Include a genuine classified read-only capability failure as a positive control for retained recovery behavior.

### CD-03 — Finalization stops at the first resource-close error

**Source.** In `Execution.execute` the `finally` block removes descriptors from `runner.pass_fds`, closes them in a loop, then releases the lock/probe and checkpoints/summarizes. An exception from `os.close` or lock close exits that sequence: [13923–13959](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L13923-L13959). In comparison, native `Runner` cleanup already accumulates secondary causes and continues custody settlement: [6167–6222](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6167-L6222).

**Reproduction.** For an otherwise empty synthetic execution, the probe supplies two disposable regular-file descriptors and injects an `OSError` on the first close. The second remains open and present in `pass_fds`; the final checkpoint and summary are not attempted. No native worker is active. The probe explicitly closes both real descriptors afterward. This demonstrates exceptional finalization behavior, not a production invalid-descriptor trigger. `_run_main` and `_main` still have outer probe/log finalizers, so the experiment does not establish that all process-level cleanup is skipped.

**Change.** Introduce a narrow `FinalizationReport` collecting independently attempted cleanup actions and their outcomes. After actual worker settlement, attempt each owned resource release and evidence finalizer while preserving the primary failure and secondary failures. Track resource ownership explicitly. Do not blindly retry closing a numeric descriptor after an ambiguous close failure: its number may be reused. Any uncertainty is retained as a failure, not converted into successful cleanup.

**Gate.** Inject a failure in each close/checkpoint/summary position using ordinary files and fake locks. Every independent later finalizer must be attempted where safe. Unknown worker activity must still prevent release. Verify no duplicate close of a potentially reused descriptor and no PASS/incomplete-evidence contradiction.

### CD-04 — Bounded diagnostic retention needs visible accounting

**Source.** `Runner.remember_diagnostic` trims the queue with `self.pending_diagnostics[-16:]`, without a count or event; `show_diagnostics` consumes only that queue: [5388–5422](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5388-L5422).

**Reproduction.** Seventeen distinct synthetic failed observations remain in `runner.observations`, but only sixteen diagnostic excerpts remain queued. The first excerpt is absent when shown, the last is present, and no queue-eviction notice or counter is produced. The experiment is deliberately synthetic; it does not claim that every real run accumulates seventeen pending diagnostics.

**Change.** Keep bounded storage. Add explicit `retained`, `evicted`, `coalesced` and `render_failed` counts, with first/last affected event identifiers where available. A diagnostic ring may evict excerpts; it must not silently delete authoritative completion/closure facts. Differentiate “older excerpt omitted” from “native body not retained” and “capture incomplete.”

**Gate.** Exercise zero, sixteen and seventeen queued diagnostics, repeated updates to the same observation, later target attribution, and diagnostic display failure. Assert accurate counts and no changed evidence/assessment. Preserve existing bounded cleanup-cause and fio-progress omission accounting rather than replacing it with a second inconsistent counter ([5765–5772](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5765-L5772), [6301–6303](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6301-L6303)).

### CD-05 — Recovery attempt ownership is an implicit side-effect protocol

**Source.** `RecoveryController.dispatch` accepts a callback, snapshots `runner.history`, and decides whether an exceptional attempt reached dispatch by history-length change or an attached `command_result`. It attaches `_recovery_route_id` and `_recovery_owner_id` dynamically: [1464–1517](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1464-L1517). History is appended before announcement and before `Popen` ([5683–5692](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5683-L5692)); process creation occurs later ([6002–6008](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6002-L6008)).

**Risk.** A diagnostic history list currently carries part of the accounting protocol. “Dispatch entered,” “spawn attempted” and “native worker launched” are different facts. The current mechanism is conservative in some pre-launch failures; this audit demonstrates no quota bypass or incorrect retry. Future decomposition can break the inferred relationship without a type/signature change.

**Change.** Use an owned `DispatchReservation` and a `DispatchReceipt` returned/settled by `Runner`. Represent refusal, prepared request, spawn attempt, launch and terminal settlement explicitly. Define which boundary charges the recovery budget; preserve conservative charging for ambiguous attempts. Release a reservation only on established pre-dispatch refusal. Put origin/route identity in an explicit result field, validated against its owning invocation. Keep code-owned command validation and existing route ownership checks.

**Gate.** Cover refusal before admission, before-launch guard failure, output failure before spawn, failed spawn, successful launch followed by capture/cleanup failure, nested safety observations, repeated syntax alternatives, and cross-invocation result/route injection. History formatting or storage changes must not alter budget accounting.

### CD-06 — Control state and callback contracts are spread across layers

**Source.** `Execution.__init__` installs `resume_guard` and `watch_target` into mutable `Runner` callback attributes ([12462–12471](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12462-L12471)). `Runner.local_io` delegates through mutable active-observer callbacks ([5321–5359](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5321-L5359)). The deferred pause flag is written/consumed by local supervision, native supervision, pause menus, idle waits and `main` ([4871–4884](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4871-L4884), [5563–5569](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5563-L5569), [5986–6018](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L5986-L6018), [12721–12739](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12721-L12739), [15613–15649](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15613-L15649)).

**Risk.** This is a consciously single-threaded control design, not evidence of a present multithreading race. Its lifecycle is nevertheless difficult to reason about across worker, observer, firmware wait, UI and signal boundaries. Exception-message emptiness also distinguishes resumable `KeyboardInterrupt` from termination in idle waits. Changing message wording or callback lifetime can change control behavior.

**Change.** Introduce one session-owned `ControlMailbox` with typed pause/termination requests and generations. Preserve termination precedence and late-request handoff. Keep the signal adapter minimal and restore handlers centrally. Inject a narrow `InteractionPort` and explicit read-only observer/resume-guard interfaces. Session ownership should bind and retire these interfaces, rather than leaving unrestricted mutable callback slots. A renderer or diagnostic sink must never initiate commands or grant resume approval.

**Gate.** Retain existing repeated Ctrl+C, queued input, fresh-generation and declined-quit behavior. Test a new signal during resume checking, observer timeouts, parent/child custody, unknown activity, terminal EOF and multiple target sessions. No cached response may approve a new target/plan or convert termination into a resumable pause.

### CD-07 — Typed stop reasons are incomplete; fallback availability checks obscure mandatory gates

**Source.** `Execution.execute` uses both typed `stop_kind` and a regex over the exception message to set `stopped_unsafe` ([13914–13922](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L13914-L13922)). `Execution.gate` uses `globals()` membership to conditionally call approval/operation validators, otherwise deriving a legacy profile comparison ([12687–12711](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12687-L12711)). Related fallback sites include required-plan derivation at line 12462 and independent-continuation admission at lines 13772–13775.

**Risk.** English message edits can alter whether optional investigation is considered. Mandatory functions are present during normal execution, so the `globals()` branch is not a demonstrated production bypass. It weakens the apparent contract and accommodates incomplete runtime objects in a way that makes extraction/test stubs harder to audit.

**Change.** Give every authority-relevant failure a typed reason and structured details, retaining all contributing causes. Mandatory validators should be unconditional dependencies validated at construction. Remove legacy fallbacks only after identifying their callers/fixtures. Do not delete `command_failure_kind` merely because it looks like an old adapter: live callers, including `investigate_range`, still use it. Migrate those consumers to explicit multi-cause predicates while preserving rejection rules.

**Gate.** Change user-facing wording without changing decisions. A missing mandatory validator must prevent construction/start, not choose a weaker gate. Exercise simultaneous capability rejection plus transport/media fault, identity change, partial mutation, unknown custody and original-fault retention after successful follow-up.

## Proposed full-debug contract

This should be a small interface over existing owners, not a general event framework, executable policy system or replacement evidence ledger.

### Envelope and event ownership

Use a frozen, versioned envelope with `schema_version`, sequence, event kind, origin component, UTC and monotonic times, session identifier, optional target epoch, command/route/finding identifiers, typed reason, phase and bounded structured details. Nullable fields mean “not established”; never invent identity, timing or custody to fill the schema.

| Event family | Producer and minimum diagnostic content |
|---|---|
| Session / target | Session owner: start/close, target epoch and changed fields, fresh approval required, source/settings/plan digests where applicable |
| Admission / approval | Existing plan/gate owner: operation, relevant requirement, explicit permitted/held decision and reason; approval generation/digest reference, never reusable authorization material |
| Command lifecycle | `Runner`: requested/resolved argv and executable binding, preparation/spawn/launch, process model and custody state, pause/stop/escalation, terminal status, capture completeness, cleanup causes |
| Local observation | Existing supervisor: operation label, active-worker relationship, deadline, descriptor contract, returned/refused/incomplete state, control-notification errors |
| Recovery | `RecoveryController`: origin, route, decision, attempt/reservation state, deadline, route/shared limits and consumption, refusal reason |
| Evidence | `EvidenceLedger` / observation owner: source identity, range/proof reference, coverage accepted/refused, finding created/closed and cause-specific justification; later target attribution remains distinct |
| Interaction | UI/controller: prompt/control generation, action identifier, accepted/rejected/stale/queued-input outcome and reason; no raw keystrokes or free-text work-order data |
| Projection / delivery | Respective sink: active/failed/retired state, delivered sequence, filtered/coalesced/evicted/error counts and bounded failure context |

Domain facts and projection failures must remain separate event kinds. A failed report write is not a media fault. A displayed progress estimate is not credited coverage. A retained event is not permission to launch or evidence that a worker terminated.

Detailed payloads should reference existing immutable provenance and retained raw captures by identifier/hash and retention status. Full debug needs reasons, budgets, paths and generations where relevant; it does not need passwords, environment values, frame locals, unrestricted object representations or unbounded repeated native payloads. Path/serial/work-order handling must follow an explicit export/redaction policy, preserving relationships with consistent aliases when redacted. Terminal control characters remain sanitized.

### Sink behavior and failure semantics

| Sink | Detail / retention | Failure behavior |
|---|---|---|
| Terminal renderer | Independent verbosity; debug includes structured decisions and lifecycle context, ordinary levels retain required warnings and results | Preserve existing fail-closed terminal-output semantics: no new workload after output failure; containment and necessary finalization continue |
| Selected evidence log | Opt-in; its chosen level remains independent of terminal verbosity | Preserve requested-log failure semantics and worker settlement; record bounded failure through an independent fallback without recursively invoking the failed sink |
| Optional qualification export | Existing authoritative facts projected into a versioned document; event projection may be added explicitly | Delivery failure remains separate from drive assessment and grants no new operation; retain failure reason and partial-file status |
| Bounded diagnostic ring | Diagnostic context only, with explicit capacity and omission counters | Eviction is visible; it never evicts or changes evidence authority. A failed optional projection can retire after recording its bounded failure state |

Each sink tracks its own lifecycle, last delivered sequence and counters for filtering, coalescing, omission and errors. Counts must not claim every filtered event was a failure. A sink that retires emits at most a bounded notification through an independent surviving path, avoiding recursive “failure while logging failure” loops. Final summaries expose delivery/retention uncertainty. Required containment must not depend on any diagnostic sink succeeding.

Keep validation errors in event serialization observable. Distinguish a failure of the authoritative transition itself from a failure to serialize a diagnostic projection after that transition already validated. The former cannot earn completion credit and requires containment and an internal hold. The latter must not retroactively rewrite canonical coverage, finding closure or the drive assessment: record delivery/internal-session status separately and block future work only as required by the affected sink's policy. Never claim a complete debug trail after its projection failed. Add a post-completion projection-serialization fault test that preserves the canonical assessment, alongside pre-launch and active-worker failure tests. Set concrete event-size and ring limits from measured workloads, with unit-labelled counts and explicit overflow behavior. High-frequency progress may be coalesced; command terminal state, admission refusal and finding closure must retain identity and reason.

## Exceptions and callbacks: what to keep, what to change

Exceptions are appropriate for unavailable operating-system resources, invalid evidence, safety stops and unwinding to guaranteed containment. `BaseException` catches in worker ownership code are justified when they retain the initial error, settle workers, record secondary failures and re-raise or return an explicit failure. Removing them would mishandle interrupts and exits. `supervised_io` already bounds its JSON channel to 2 MiB and descriptor contract to eight, prohibits a multithreaded controller and forbids child callbacks from calling `Runner`/UI; these are useful constraints, not accidental complexity. [Source](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4710-L4787)

Expected navigation and choice results should gradually become explicit values such as `BackDecision`, `Declined`, `ResumeRequested` or `SkipRequested` at the interaction/controller boundary. This does not justify rewriting every `Back`/`SkipStep` exception immediately; existing callers and ownership-finally paths must move together. Keep deliberate user cancellation distinct from internal failure and device rejection.

Callbacks are appropriate for bounded, code-owned OS work that must run inside the local-I/O worker and for narrow parent-side control notification. Replace undocumented arbitrary callback shape with explicit operation/observer contracts, lifecycle and return types. Do not introduce a plugin mechanism, reflection-based dispatcher or callback chain that can perform hidden disk work. Event consumers are observational only. A callback defect must still leave worker custody intact; the existing control-notification catch/record/settle behavior provides the model.

## Implementation sequence and gates

Keep deployable `disktest.py` single-file and standard-library-only, with Python 3.8 support. These interfaces can be introduced inside that file; a separately reviewed source-generation/decomposition plan can organize development later. The sequence avoids changing classification, control ownership and worker settlement in one large diff.

| Stage | Concrete change | Required evidence before advancing |
|---|---|---|
| 1. Characterize | Turn CD-01–04 reproductions into focused regression cases, keeping positive controls and exact source identity | Current behavior reproduced; expected target behavior separately specified; no hardware claims |
| 2. Internal failures and finalization | Add bounded internal-error records and independent finalization outcomes | No optional device investigation after unexpected defects; original/secondary failures preserved; cleanup attempted safely; no worker released early |
| 3. Events and projections | Add envelope and sink adapter; migrate existing recovery/provenance/finding/observation producers incrementally | Debug/no-log completeness, independent verbosity, omission counts, no extra commands or changed assessment; sink fault injection under active custody |
| 4. Typed reasons and dispatch | Replace message-dependent decisions and implicit recovery receipts; remove audited mandatory-gate fallbacks | Multi-cause negative controls, cross-session forgery rejection, exact shared-budget accounting, unchanged approval and partial-mutation restrictions |
| 5. Session control | Introduce mailbox, narrow interaction/observer ports and explicit lifecycle | PTY/signal/generation matrix, late interrupt during resume, target-session reset, observer-before-worker-settlement cases |
| 6. Decompose after equivalence | Extract cohesive internal components without moving the authority boundary | Full exact-source suite and interpreter matrix, relevant disposable native checks, package/source equivalence and source-bound regenerated outputs |

Existing tests that should remain intact include `tests/test_supervision_071.py` (worker/result/descriptor isolation and blocked-worker settlement), `tests/test_active_observation_090.py` (observer/native control), `tests/test_interrupt_085.py` (quit/pause/termination and late signals), `tests/test_observations_09.py` (capture identity/recovered observations), `tests/test_recovery_085.py` / `tests/test_recovery_09.py` (fresh settings, budgets, custody and authority), and `tests/test_prompts_rc2.py` (choice/prompt behavior). Their existence is source evidence, not a claim that they were rerun in this audit.

Every implementation commit should name the invariant it preserves, the precise failure it changes, the smallest reproduction and positive control, and any unrun gate. Update the recovery checkpoint with the exact current source and next action. Regenerate screenshots/tutorial output only after stable behavioral interfaces pass their gates; native bodies, warnings, partial changes, missing requirements and process custody must remain correctly represented at every verbosity level. Physical/operator qualification and release publication remain separate work with their existing gates.
