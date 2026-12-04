# RC3 design: explicit contracts, bounded work and one deployable file

Status: **proposed design, 5 December 2026 AEDT**. This document specifies the
implementation target; it does not claim that these changes are present in RC2.
The [report](REPORT.md) establishes the evidence and the
[implementation plan](IMPLEMENTATION-PLAN.md) orders the work. Existing
[architecture](../../ARCHITECTURE.md), [contribution rules](../../../CONTRIBUTING.md)
and the 0.9 requirements remain applicable unless a decision here explicitly
changes a contract and that change is implemented, tested and documented.

## 1. Design objective and decision boundaries

RC3 should make it possible to answer five questions from the code and its
receipts without reconstructing hidden state: what was requested; what was
permitted; what was actually dispatched; what completed; and why the final
assessment follows. A smaller review surface and faster processing are useful
when they make those answers more reliable.

The existing operation registry, command contracts, Runner, recovery controller
and evidence ledger provide the starting boundaries. This design extends them.
It does not replace them with a plugin system, general workflow language,
dependency-injection framework, new asynchronous runtime or another execution
authority. Proposed type names are interface vocabulary; implementation may
choose clearer names while preserving the ownership contracts.

### Architecture decisions

| Decision | Proposed RC3 disposition | Rationale / completion evidence |
| --- | --- | --- |
| ADR-01: deployment | Retain one directly executable, standard-library Python file and the currently supported Python 3.8 minimum | Current product contract; actual generated artifact executes under every supported interpreter |
| ADR-02: authoring | Introduce coherent development modules only after their contracts are stable; prove deterministic generation before adopting it | Extraction should expose ownership, preserve semantics and produce reproducible artifact/source-map bytes |
| ADR-03: configuration | Separate immutable settings and observed inputs from session authority and mutable resource ownership | Fix shallow operation views and undeclared state; explicit invalidation and mutation-isolation tests |
| ADR-04: definitions | Extend existing setting/operation registries; use closed code-owned descriptors | Eliminate repeated facts and missing-case defaults without executable configuration |
| ADR-05: control | Keep synchronous supervision; introduce explicit state, typed control requests and owned dispatch receipts | Remove hidden callback/history/global coupling while preserving actual process custody |
| ADR-06: failures | Separate navigation, expected operational failure, containment failure and internal defect | Preserve exception identity; unexpected defects stop ordinary progression after containment |
| ADR-07: observations | One versioned diagnostic event contract, projected to terminal/log/export | Complete debug without mandatory persistent logging; events cannot authorize or certify work |
| ADR-08: compatibility | Retain deliberate host/interprocess compatibility; migrate or remove adapters only against an enumerated consumer contract | Prevent deletion of active protection and avoid an expanding chain of release-string exceptions |
| ADR-09: performance | Enforce bounded incremental parsing/rendering and measured regression budgets | Address reproduced superlinear paths; no optimization may skip a required fresh guard |

These are reviewable design decisions. ADR-02 is conditional on its proof gate;
the correctness work can land within the existing file first. A failed bundling
experiment must not hold the independent correctness fixes hostage.

## 2. Data ownership: five categories, explicit authority

The architecture audit shows that some shared parsers and defaults already
exist. RC3 must avoid creating a second registry while completing the missing
connections. See [ARCH-01 through ARCH-04](audits/ARCHITECTURE-AND-DATA.md#4-prioritized-findings).

| Category | Examples | Owner and edit boundary |
| --- | --- | --- |
| Fixed protocol/ABI facts | Byte units, native option spellings, pidfd ABI values, exact geometry units | Named constants inside the relevant code adapter; operators cannot edit them into a different protocol |
| Product policy | Recovery caps, parser limits, automatic thermal/wait policy, default workload choices | Reviewed versioned records with units, provenance/meaning and boundary tests; embedded in a release |
| Restrictive site policy | Existing policy-document constraints and required acceptance checks | Strict existing external schema; may restrict permitted work, never create arbitrary commands or erase hard constraints |
| Operator preferences | Output level, input mode, selected steps, requested limits and operation overrides | Parsed and validated through shared scalar contracts; changes have classified invalidation effects |
| Derived facts and live authority | Discovered device identity, tool features, command provenance, approval and custody | Constructed by the responsible runtime owner; never restored from preferences as trusted state |

Not every literal needs a named constant. A one-off local formatting value can
remain local. Give a value a named owner when it is shared, expresses policy,
has units, affects a resource/safety boundary, or requires an independent update.
Do not externalize code merely to remove visible numbers.

### Settings contract

Extend `SettingSpec` and the operation-parameter definitions with a shared
`ValueSpec`. It describes canonical type, accepted input forms, units, choices,
minimum/maximum, and the meaning of automatic/off/zero values. Keep one default
source. Separate input parsing from validation of an already canonical object:
the latter must not quietly accept a boolean as an integer or stringify a
malformed object into a valid preference.

Every setting must declare its storage owner and participation in distinct
projections: preferences, recovery selections, reviewed-plan material,
exception attestation and work-order confirmation. These projections intentionally
have different meanings. A shared classification prevents accidental omission;
it must not make all fingerprints identical.

Cross-field rules remain named, ordinary functions. Examples include compatible
I/O engine and depth, sample bytes versus sector geometry, inherited per-step
scratch sizing and mutually exclusive destinations. Data must not become an
expression interpreter. A catalog completeness check rejects an unclassified
new setting and unresolved operation parameter reference.

`apply_setting()` returns validated new settings plus explicit invalidation
information. UI redraw, approval clearing and tool refresh happen at their
owning coordinator. A descriptor must not carry a callable loaded from a user
file or silently mutate several services.

### Split the current broad configuration object

| Proposed record | Contents | Mutability and owner |
| --- | --- | --- |
| `RunSettings` | Validated choices and immutable per-operation overrides | Frozen values; settings service creates replacements |
| `TargetSelection` | Requested path and expected identity assertions | Frozen input; not proof of an observed device |
| `ToolSnapshot` | Tool identities, versions, capability evidence and backend choices | Immutable snapshot bound to the discovery context; refresh creates a new identity |
| `PolicySnapshot` | Effective restrictive policy, sources, digest and semantics revision | Immutable evaluated input; code-owned constraints remain independent |
| `SessionAuthority` | Current reviewed plan, attestations and approved exception scope | Session-local owner; never serialized as reusable permission |
| `SessionState` | Phase, target epoch, output destinations, stop status and active resource references | Explicit mutable coordinator; no undeclared attributes |
| `EffectiveOperationSettings` | Only resolved values needed by a particular operation | Deeply immutable projection; no reference to parent authority or mutable dictionaries |

Frozen dataclasses alone do not freeze nested dictionaries. Use immutable nested
records/tuples and controlled conversion at the boundary. Resource handles stay
in an owner with explicit lifetime; do not copy them into frozen records.

Migrate existing `Config` callers through a narrow temporary adapter. Track its
remaining consumers and delete it when the last production consumer migrates.
Do not create a permanent “old config/new config” dual runtime. Both no-override
and override operation paths must obey the same isolation contract.

## 3. Planning, execution and evidence

The architecture audit identifies separate operation/tool/description/preview
lists and duplicated backend pairs. Their shared facts should have one owner,
while their validation responsibilities remain distinct.

### Operation definitions and plans

Extend the existing operation catalog into complete `OperationDefinition`
records. A record owns stable identity, parameter references, effect class,
dependencies, tool/capability resolver identifier, preview builder identifier,
handler identifier and evidence-contract identifier. Resolve these identifiers
only through a closed set of code-owned implementations. Validate missing
handlers, duplicate keys, undefined dependencies and dependency cycles.

Represent virtual preview stages explicitly. `preflight` and `inventory` need
not masquerade as native destructive operations merely to satisfy a registry.
Unknown executable operation keys must fail clearly; an empty tool set or
generic title must not conceal an incomplete definition.

`evaluate_plan(target, settings, tools, policy)` produces immutable evaluated
operations and separately derived required evidence. Selection, requirement,
availability, permission and completion remain different fields/states. Removing
a selected step does not remove the acceptance requirement it would have met.

Plans contain reviewed command templates and binding rules where exact pinned
descriptors or newly discovered scratch partitions do not yet exist. Immediately
before launch, binding resolves the template against the current target and
owned resources. The resulting `BoundCommand` includes exact argv, effect,
target context, range, process model and completion contract. Binding cannot add
an unreviewed operation, broaden a byte range or silently change a backend.

Preview and execution consume the same evaluated values. Runner still checks
the exact bound command against independently exercised effect/argv contracts.
Builder and validator may share vocabulary constants; the validator must not
simply approve the builder's own self-description.

### Authority and evidence flow

```mermaid
flowchart TD
    I["Validated inputs and observations"] --> P["Reviewed plan and current approval"]
    P --> R["Runner admission and owned dispatch"]
    R --> T["Owned terminal result"]
    T --> E["Evidence ledger and assessment"]
    R -.-> D["Diagnostic projections"]
    E -.-> D
```

The dotted edges report transitions; they do not authorize them. Fresh target
identity, ownership, approval and command checks remain prerequisites at their
current effect boundaries. An event, cached observation, successful preview or
operation return value cannot grant coverage.

Each operation backend receives a narrow context: its effective settings,
reviewed plan/binding capability, command executor, typed observation access
and ledger interface. Split broad `Execution` by complete responsibilities:
procedure coordination; firmware self-test; host read/write/compare; temporary
layout lifecycle; and final assessment/presentation. Extract one boundary at a
time. Avoid a hierarchy in which every backend inherits the entire coordinator.

ATA, SCSI and NVMe adapters may expose common typed facts, but retain distinct
protocol semantics and original bounded raw evidence. Unknown, unavailable,
malformed, historic and current values are explicit states. Stable finding codes
are created at their producer. Rendering wording must not control admission,
recovery eligibility, finding closure or verdicts.

## 4. Supervision, callbacks, recovery and cleanup

The control audit supplies the concrete current coupling and fault-injection
evidence: [CONTROL-AND-DEBUG.md](audits/CONTROL-AND-DEBUG.md). This section defines
the replacement contracts without assuming a state diagram proves OS custody.

### One owner per state transition

Keep distinct native-process, local-I/O worker, firmware-operation and launcher
custody models. They have different completion and containment evidence. Share
small identity, monotonic-clock, event and bounded-buffer primitives where their
semantics really agree. Do not consolidate all four behind a generic “run task”
function that hides their differences.

Introduce explicit supervisor state and typed requests. The state must retain
command/session/target identity, worker identity, admitted effects, activity and
pause/stop status, terminal ownership and unresolved containment. A
`ControlMailbox` carries monotonically identified pause/resume/stop requests;
requesting pause is different from observing that new submission has stopped.
Requests cannot be lost through a process-global flag reset by another concern.
Terminal stop requests latch and take precedence over pause/resume. Resume binds
fresh input, target and approval generations; stale or queued input cannot grant
it. SIGTERM, SIGHUP, noninteractive SIGINT and terminal EOF cannot be converted
into a resumable pause.
Late pause requests survive handoff between active supervision and idle
boundaries. Requested pause, userspace suspension, drained I/O and firmware
inactivity remain distinct observations.

Use a pure transition function where it removes complex branching: it maps
current state plus an observation/request to a next state and explicit required
actions. The OS adapter performs those actions and reports their results.
Keep actual process identity/custody checks in the trusted supervision boundary;
do not certify quiescence merely because a model reached a state named STOPPED.

Callbacks remain acceptable for a small typed interaction or observation port.
Each port specifies allowed effects, return type, reentrancy, maximum work,
failure propagation and whether a worker can be active. UI interactions enqueue
requests rather than mutate arbitrary Runner/Execution fields. Missing mandatory
ports fail construction; no silent `getattr`/`globals` fallback to a weaker mode.

### Dispatch receipts and recovery accounting

`dispatch()` returns an owned receipt/ticket with command identity and an
explicit admission/launch/terminal state. Attach the same ticket to every failure
after reservation, including failures before successful launch. Recovery consumes
this receipt instead
of inferring whether launch occurred from a history-list length or arbitrary
callback result.

Reserve optional-recovery budget before attempting dispatch. Release it only
when the owning boundary proves refusal before the declared dispatch boundary.
Preserve current conservative charging for an entered dispatch, including output
failure before spawn and failed spawn, until an explicit separately reviewed
accounting change establishes a different rule. Absence of a PID is not proof
that a reservation may be refunded. Unknown dispatch remains
charged and cannot justify a replacement mutation. A route retains original
cause, command, target epoch, attempted argv, mode/decision, deadline and shared
allowance. Safety observations remain explicitly classified; renaming an
optional retry must not exempt it from the budget.

### Failure taxonomy

| Failure/outcome | Intended handling |
| --- | --- |
| Navigation: back, edit, decline, skip | Typed interaction outcome at UI/procedure boundary; preserve the pending decision and required evidence |
| Operator interruption | Explicit control request; contain active work, retain uncertainty and report interruption |
| Expected native/protocol/I/O failure | Typed operational failure with command/target/cause evidence; only declared bounded recovery is eligible |
| Identity, ownership or custody uncertainty | Hold further effects; retain owned resources as required; never infer completion from missing activity |
| Unexpected program defect | Capture type/cause/context, contain/finalize, produce internal-failure HOLD; no generic device-failure investigation by default |
| Presentation/export delivery failure | Record a separate delivery failure; preserve required output-failure stop behavior and core evidence semantics |

Exceptions remain appropriate for error propagation and unwinding. Remove use
of exceptions as undocumented ordinary navigation only when a typed outcome
clarifies the boundary. A `BaseException` cleanup guard may be necessary to
contain a worker during `KeyboardInterrupt` or `SystemExit`; it must preserve the
control signal and original failure rather than convert everything into success.

Internal error records retain exception class, bounded message, explicit cause
chain and bounded traceback/source location, plus command and phase context.
Do not dump locals, environment variables or arbitrary object representations.
Use an aggregate result record compatible with Python 3.8; do not require
`ExceptionGroup` or a new runtime dependency merely to retain secondary errors.

### Finalization protocol

Finalization has a prerequisite and independent activities. First establish the
actual supervision/containment state. Then attempt each eligible independent
resource/output finalizer, collecting outcomes without losing the original
failure. Do not let the first close failure suppress every subsequent cleanup,
checkpoint and summary. Preserve dependency order where one action depends on
another; “best effort” does not authorize cleanup mutation on an uncertain target.

Represent results in a `FinalizationReport`: containment state, resource outcomes,
primary failure, secondary failures, evidence-delivery state and final assessment
availability. A failed `close(fd)` may be ambiguous; never blindly retry that
integer after it could have been reused. Mark the ownership state explicitly.
Bound secondary-error details, retain an exact omitted-error count and distinguish
completed, failed, deferred and unresolved finalizers. An unattempted or unresolved
resource must not look successfully settled in the report.
Exactly-once terminal accounting and target-scoped lock retention remain
non-negotiable acceptance conditions.

## 5. Full debug as a defined product contract

RC2 help currently describes debug as raw JSON/repeated probes. The requested
RC3 contract is broader: every meaningful state, admission, control, dispatch,
recovery and evidence transition must be explainable in debug mode even without
a log file. This is an intentional contract expansion.

### Event envelope and ownership

A compact versioned `DiagnosticEvent` contains a session-local sequence number,
event code, UTC timestamp and monotonic offset, session/target epoch, phase,
command/operation/route IDs where applicable, reason code, bounded typed payload
and truncation/redaction metadata. Create events at the owner of a transition;
do not reconstruct them afterward by parsing terminal text.
Freeze or detach nested payload values at publication. Later mutation or target
attribution cannot rewrite an earlier event; corrections are subsequent linked
events with their own sequence identity.

Required families are settings validation and invalidation; discovery and source
freshness; policy admission; plan/approval changes; command admission, launch and
owned terminal result; control requests and achieved pause/stop; recovery
proposed/accepted/declined/reserved/released/attempted/exhausted; finding creation
and cause-specific closure; coverage/persistence; internal faults; finalization;
and output delivery health. No periodic event is required for every byte or I/O
request. Repeated progress can be coalesced with counts and time bounds.

The evidence ledger and worker owner remain authoritative. Event delivery is
observability. If the ledger cannot preserve a required fact, the procedure is
incomplete. If a diagnostic subscriber drops records, show that delivery failure
and follow the existing output safety contract; it must not fabricate a ledger
transition or automatically grant replacement work. A serialization/delivery
failure after a validated terminal/ledger transition must not retroactively
change canonical coverage, finding closure or drive assessment. Record the
delivery/internal-session status separately and apply the affected sink's
future-work restriction without rewriting completed facts.

### Projections by output mode

| Mode | Projection |
| --- | --- |
| `readable` | Concise summaries, essential warnings, required choices, phase/state progress and final Result / Why / Next; missing required evidence remains visible |
| `normal` | Readable content plus bounded human-readable native excerpts and test results; this remains the default |
| `native` | Required summaries/decisions plus complete retained human native reports, subject to explicit capture bounds; do not repeat a body as both excerpt and full report |
| `debug` | Required summaries/decisions plus correlated event records, provenance, bounded raw JSON/repeated probes and internal-error cause context; render each native body once |
| Optional file log | Independent `readable`/`normal`/`native`/`debug` selection; preserve current normal/native log equivalence unless deliberately changed and tested; terminal choice never selects log detail implicitly |
| Optional qualification export | Explicitly enabled durable projection with its own schema and delivery status; never required merely to see debug events |

The renderer owns ordering and width, including the RC2 choice-before-short-prompt
rule. Commands retain exact
copyable quoting/arguments even when an unbreakable token exceeds prose width.

Terminal or selected-log failure blocks new workload under the existing output
safety contract while necessary containment/finalization continues. Optional
qualification-export failure remains a delivery result separate from the drive
assessment. A diagnostic ring may retire with visible counts; none of these
failures permits early worker release or recursive unbounded error reporting.

Choose named limits for per-record payloads, raw excerpts and retained diagnostic
history. Report first/last retained sequence, dropped/coalesced count and reason.
Do not silently show the last sixteen failures as though they were the whole
history. Keep event publication bounded and non-reentrant. Failure reporting must
not recursively emit into the same broken sink without a guard.

Redaction is field-aware: no credentials, environment or locals dumps; sanitize
public fixtures; preserve target relationships with synthetic stable IDs.
User-selected on-screen technical identity remains subject to the documented
debug behavior. “Full” means complete transition coverage with explicit payload
bounds, not unlimited private/raw data or an unbounded in-memory log.

## 6. Bounded parsing, rendering and release tooling

The performance audit retains measured source-bound probes. Its measurements
motivate the following algorithms; speedups are acceptance targets until a new
implementation is measured. See [PERFORMANCE-AND-VALIDATION.md](audits/PERFORMANCE-AND-VALIDATION.md).

For `FioJSONStream`, maintain incremental framing state across chunks: buffer
fragments, current length, nesting depth, string/escape state and frame boundaries.
Inspect each incoming character a bounded number of times. On a complete frame,
join once and perform strict JSON parsing/duplicate-key/numeric validation once.
Retain the existing 2 MiB UTF-8-byte document limit, depth, malformed-input and
owned terminal-result semantics. Count encoded bytes incrementally rather than
substituting Python character counts; include multibyte limit-boundary tests.
EOF with an incomplete frame is explicit. Check bounds as input arrives;
deferring strict parsing must not allow unbounded nesting or memory growth.

Do not keep a suffix copy after every fragment or parse an entire growing prefix
to discover that it remains incomplete. Bound work per supervisor iteration and
check control deadlines between batches. Frame detection itself must remain
correct across escaped quotes, braces in strings, Unicode chunk boundaries,
multiple frames, leading/trailing noise and malformed documents. Duplicate keys
and invalid terminal counters remain disqualifying.

For wrapping, scan each token/cell sequence once with an index and accumulated
display width; collect output slices without repeatedly measuring the remaining
suffix. Preserve combining/wide-character behavior, indentation, exact-copy
command paths and existing line-width semantics. Rendering limits need explicit
overflow/truncation indicators, never invisible data loss.

For package construction, evaluate `git cat-file --batch` or another bounded
single-process blob reader while preserving exact committed bytes, sorted paths,
modes, timestamps and manifest coverage. Reading worktree files is not an
acceptable speed shortcut for a source-bound release. The verifier must exclude
only the archive-root integrity manifest, not every nested file with the same
basename. Retain the independent rebuilt-archive/coverage oracle.

Cache only derived work whose validity key is explicit: tool executable identity,
version/capabilities; immutable settings/policy digest; terminal width; or a
specific target epoch and observation interval. Fresh identity, mount/ownership,
approval and pre-effect checks cannot become optional cached work. Record cache
hit/source age in debug where it changes interpretation.

## 7. Authoring modules and deterministic artifact

The detailed candidate responsibility map is in
[architecture audit section 6](audits/ARCHITECTURE-AND-DATA.md#6-proposed-target-decomposition-and-interfaces).
The dependency direction is model/definitions → policy/planning/decoders →
supervision/evidence/recovery → procedure coordination → presentation/composition.
Dependency injection occurs explicitly at the composition root. Domain code must
not import CLI or call presentation to determine permission or evidence.

Separate coherent units such as settings, policy, command contracts, protocol
observations, evidence, supervision, recovery, operations, persistence,
presentation and simulation. Do not create one module per tiny class or a broad
`utils` module that hides ownership again. Control ports and immutable value types
belong low enough in the graph to avoid coordinator/supervisor cycles.

The build proof must specify a closed, reviewed ordered manifest. If using
flattened normal source modules, support only a deliberately small internal
import form, require unique emitted top-level names, reject wildcard imports and
unhandled aliases/qualified internal imports, and consolidate future/standard
library imports with explicit rules. Reject unsupported syntax/dependencies
instead of attempting a general Python bundler. No runtime `exec`, dynamic import
loader, extracted temporary package or network fetch is needed.

Keep generated sections readable. Produce a sidecar map from artifact line spans
to authored file/symbol/line plus a build receipt containing source, manifest and
generator hashes. Do not embed the artifact's own final hash in itself. Avoid
nontrivial import-time effects; composition validates catalogs and constructs
live services at the entrypoint. Prove decorator/default evaluation order and
forward-reference behavior under the supported import and generated forms.

Test both forms against the same contract fixtures. Normalize only declared
source-location/module-name differences, not changed workload, state, errors or
assessment. Build twice in separate directories and require identical bytes.
CI rejects a hand-edited/stale generated file. Extend suite/release input
inventories and the complete source-package allowlist to include every authored
module, build manifest, source map and generator; adding a new source directory
does not make existing hash inventories discover it automatically. Changed or
missing inputs must invalidate provenance. The extracted single file must
still provide its built-in data and supported simulation without the authoring
tree or a third-party package. Preserve existing launcher, installer and package
entrypoints until an explicitly tested migration changes them.

## 8. Compatibility and continuing maintenance

Maintain an inventory with consumer, reason, owner, test, support boundary and
removal condition. Keep cooperative legacy locks, supported native syntax and
Python 3.8 fallback behavior until their respective product/host decisions
change. ABI constants are not configurable policy. Do not infer that a fallback
is unnecessary merely because the review host never exercises it.

For saved settings, replace release-specific conditionals with a closed migration
registry keyed by document schema, settings semantics revision and producer
version constraints. Unknown future formats remain rejected. Explicitly decide
RC2-to-RC3 migration; no wildcard `0.9.*` acceptance. Each migration returns
validated selections and explanation only. It cannot restore target authority,
coverage, completed offsets, locks or a recovery budget.

Migrate prose-derived admission/outcome adapters producer by producer. Keep
unknown findings restrictive throughout. Retire aliases at the input boundary
only with a documented support decision; do not propagate legacy spellings into
domain objects. Remove test-only compatibility from production after tests use
canonical constructors and an inventory proves no production consumer remains.

Maintainability gates should check catalog completeness, dependency rules,
source/artifact reproducibility, typed event coverage and prohibited new fallback
patterns in the migrated scope. They should not enforce arbitrary maximum line
counts or require every literal to be a constant. A refactor is complete when its
old state path is removed and ownership is enforced, not when files were renamed.

Update the recovery checkpoint at each coherent integration: exact source,
completed and unfinished work packages, actual tests, failures/skips, compatibility
decisions and the next executable action. Keep fixtures and receipts sanitized
and source-bound. Every future behavior change must identify the relevant owner,
invariant and validation boundary.
