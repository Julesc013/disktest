# RC3 follow-up decision record and architecture contract

**Historical record — [amendment 02](../amendment-02/README.md) is active.**
Resume from its [handoff](../amendment-02/HANDOFF.md) and
[plan](../amendment-02/PLAN.md), beginning **A-WP-00/A-WP-01**.
The current contract is default-on logging with **none, concise, normal, verbose,
debug** choices: debug in 0.9, verbose in 1.0, independent of display.
**0.9 and 1.0 are Linux-only; non-Linux work is deferred to 2.0.** Retain
**Python 3.8** unless a necessary change has a specific, justified compatibility
cost. Earlier conflicting recommendations below, including opt-in logs,
mandatory Windows work and F00/F01 entry, are historical. Source findings,
measurements and immutable identities retain their original scope.

**Date:** 5 December 2026 AEDT. **Historical state:** reviewed design at the first
follow-up checkpoint; no runtime implementation. This document records the
direction at that stage relative to the [first design](../DESIGN.md).

**Requirement** means the owner specified it or it preserves an established
correctness invariant. **Recommendation** means the design selected for planning,
subject to its listed proof gate. **Open gate** means a decision needs identified
evidence; it is not permission to silently take a weaker path.

## 1. Decisions and precedence

The table is a historical decision record. In particular, FD03's opt-in logging,
FD07's mandatory Windows scope and FD09's modern-floor proposal are superseded by
[amendment 02](../amendment-02/AMENDMENT.md). Its plan owns current gates; an old
requirement/open-gate label below does not restore the superseded scope.

| ID | Status | Contract |
| --- | --- | --- |
| FD01 | Requirement | Necessary breaking CLI, schema, internal, compatibility and deployment changes are authorized for RC3. Preserve target identity, fresh approval, actual worker custody, exact evidence and guarded finalization. |
| FD02 | Requirement + recommendation | Normal, complete human verbose and complete machine debug are required directions. Recommend concise as the only additional display preset; prototype its durable-summary contract. No minimal/intermediate mode. |
| FD03 | Requirement | Logging stays opt-in and independent. An enabled unspecified log format defaults to debug in 0.9 and verbose in 1.0. Explicit saved choices survive that default change. |
| FD04 | Requirement | Selected complete verbose/debug logs have no intentional lifetime size/count cap or silent history deletion. Bounded memory, per-record, parser and presentation budgets remain mandatory. |
| FD05 | Recommendation | One immutable event/byte publication boundary, shared human and JSONL renderers, one representation of each event/body per selected sink. Capture raw bytes before transformations. |
| FD06 | Recommendation | Explicit verb-based CLI and wizard share one typed request/planning path. Remove ambiguous old names through a closed migration; do not retain two execution engines. |
| FD07 | Requirement + recommendation | Debian/HBAs remain the reference; native Windows including Windows 10 is a required target. Recommend Arch as the first additional Linux qualification lane; investigate Intel macOS and FreeBSD; Windows 7 remains desirable, conditional. |
| FD08 | Recommendation | Separate host platform/native services from intended-system acceptance policy. One shared domain core; narrowly scoped platform adapters and capability-selected operation implementations. |
| FD09 | Open gate | Resolve workshop runtime inventory and Windows 7 viability before raising syntax/API baseline. Prefer one modern core with provisional Python 3.11 minimum if Debian 12 support is needed and Win7 is deferred; do not impose a second application fork. |
| FD10 | Recommendation + proof gate | Canonical source is an ordinary Python package. Prefer standard executable ZIP packaging (`.pyz`) if a single deployable file is useful and proven. Retire the custom source-flattening design unless a concrete requirement later justifies it. |
| FD11 | Requirement | Logs, reports and saved preferences are data; they cannot restore approvals, custody, coverage or execution authority. Read-only replay cannot execute recorded actions. |
| FD12 | Requirement | Support is recorded per operation/environment/evidence layer. Missing native or HBA proof stays unverified/unavailable. Simulator, import and tool-availability success cannot close physical qualification. |
| FD13 | Recommendation | Preserve one owner for each rule and transition. Merge genuinely duplicated facts, keep independent validators and distinct native lifecycle mechanisms. Exceptions and OS callbacks remain where appropriate behind typed boundaries. |
| FD14 | Requirement | Retain source-bound tests, explicit failing/skipped gates, coherent detailed dev commits and a fresh recovery checkpoint. Final screenshots/tutorials describe the implemented candidate, not this proposed CLI. |

The following sections make these decisions concrete. The detailed source and
platform citations are in [REPORT.md](REPORT.md) and the three specialist audits.

## 2. Exact changes to the first review

| Earlier item | Follow-up disposition |
| --- | --- |
| ADR-01: preserve single directly executable `.py`, stdlib and Python 3.8 floor | Baseline description remains true for RC2. FD09/FD10 reopen the runtime/deployment contract; dependency changes need an explicit small justification. |
| ADR-02 and DESIGN §7: deterministic source assembly/line map | Replace with ordinary modules and package/archive provenance proof. No custom compiler/import rewriting is the default plan. Source-line mapping becomes normal module paths and pinned source identities. |
| ADR-03/04: settings ownership and code-owned registries | Retain; add distinct `HostPlatform` versus intended-system profile and typed native action implementations. |
| ADR-05/06: synchronous supervision and failure taxonomy | Retain core ownership semantics. Native implementations may use platform-appropriate bounded I/O; they cannot weaken custody or import arbitrary callbacks into the core. |
| ADR-07 / DESIGN §5: bounded diagnostic projection | Replace full-output semantics with raw capture and complete selected sinks. Bounds apply to working memory, parsers and optional UI caches, never intentional deletion of a complete journal's accepted history. |
| DESIGN §5 old readable/normal/native/debug and normal/native log equivalence | Supersede with concise/normal/verbose/debug display and verbose/debug complete log formats. No silent mapping of old human debug to machine stdout. |
| WP-06: populate projections from retained provenance; ring eviction/coalescing | Expand to original-byte capture at every normal/cleanup drain, all application events and supervised sinks. UI cache retirement is separate and occurs only after complete-sink acceptance. |
| ADR-08 / WP-09: compatibility preservation | Keep deliberate schema/native/interprocess obligations; authorized removals now need a finite migration record, not permanent historical branches. Live lock coexistence remains a correctness issue. |
| WP-10: custom one-file generation | Replace with portable package/worker entrypoints, deterministic `.pyz` proof and updated source inventory/install verification. |
| WP-11 / V10: old mode captures | Replace with four new display presets, independent complete logs, no-log/plain/redirected/TTY cases and strict machine channel tests. Regenerate only after runtime/version behavior freezes. |
| V04/V09/V13/V16/P03/P05: event/output/resource tests | Extend to raw byte fidelity, complete retention, early/late capture, stream/sink backpressure and native platform actions. Keep bounded parser/state gates; no total journal budget that silently discards data. |
| Interpreter matrix 3.8/3.12/3.15 | Retained historical evidence, not automatic future support policy. F00 records the maintained runtime matrix and any explicit legacy lane before baseline changes. |
| First plan's immediate WP-01-only entry and later decomposition | Use F00/F01 below: close new contracts and low-risk platform/package proof slices alongside reproduced regressions; actual extraction still follows stable ownership/tests. |
| First report/findings/probe receipts | Preserve as RC2 evidence. References to superseded proposals are historical; do not edit measured outcomes to imply new implementation. |

The [new plan](PLAN.md) maps every original work package and adds explicit output,
native-platform and release gates. No first-review correctness finding is closed
merely because its implementation path changes.

## 3. Portable domain and native ownership

### 3.1 Shared types and their authority

| Type / owner | Contents | Must not contain |
| --- | --- | --- |
| `SessionRequest` | CLI/wizard inputs with origin, intended actions, display/log/report requests | Prior approvals or precredited completion |
| `EffectiveSettings` | Deeply immutable validated scalar/structured settings and policy revision | Mutable target/worker/resource state |
| `HostSnapshot` / `CapabilitySnapshot` | OS/runtime/tool identities, capability observations, reason/scope/invalidation metadata | A blanket OS-wide permission to execute |
| `TargetContext` | Observed identity, attachment epoch, topology, geometry and an owned native binding | A remembered path treated as durable identity |
| `EvaluatedPlan` | Concrete operation implementations, parameters, effects, requirements and current target/policy binding | Unevaluated command strings used later as authority |
| `ApprovalState` / `DispatchReceipt` | Current reviewed decision, generation, reservations, launch/settlement ownership | Permission reconstructed from logs/preferences |
| `Observation` / evidence ledger | Validated measurements, exact intervals, causes, persistence and provenance | UI progress used as proof of completed work |
| `SessionEvent` | Detached immutable observation of application activity | Mutable authority, arbitrary executable values, an alternative assessment engine |
| `SinkState` | Received/queued/written/synced positions, delivery/coverage reason and final state | A drive-health conclusion |

Use small records and closed enums/IDs where they make invalid states explicit.
Do not introduce an inheritance tree for every row or repeatedly copy the same
large state graph. Each mutable resource has one owner and an explicit lifetime.

### 3.2 Native ports

| Port | Native responsibility | Shared postcondition |
| --- | --- | --- |
| `StorageTopology` / `DeviceAccess` | Enumerate identity, consumers, geometry; open and retain target; exclusion and attachment changes | The approved actual object is identified, current and safely available for the declared effect |
| `ProcessSupervisor` | Prepare/launch/observe/stop/reap worker trees; pipe/handle ownership | Actual settlement is witnessed; unknown activity retains custody and prevents replacement work |
| `OperationBackend` | Typed command or native API implementation, outputs and barriers | Declared effects and evidence contract, exact ranges and validated results |
| `ToolResolver` | Trusted executable paths, versions, feature probes and native argument handling | Reviewed tool identity/capability is bound to the evaluated action |
| `EvidenceDestination` | Safe path/backing analysis, private creation, bounded writer, synchronization and atomic metadata | Positively established backing independence from the approved target for program-owned destinations; unresolved/changed backing blocks affected work; truthful written/durable coverage |
| `TerminalInput` / `TerminalOutput` | Console/TTY/plain control, resize, prompt generation, nonblocking delivery | Same semantic choices and required warnings; no stale approval or output-dependent permission |

The composition root chooses native providers once. Capability evaluation then
selects only applicable, code-owned operation implementations. Avoid per-operation
scattered OS checks and a generic `run_shell(template)` backend. Linux uses one
provider across distributions; distro recipes are installation guidance data.

Keep worker requests serializable as closed typed data with handler IDs, bounded
payloads and explicit inherited resources. No arbitrary callable serialization,
untrusted pickle or import-time device access. A native process, local I/O worker,
firmware operation and launcher may share records but retain distinct lifecycle
mechanisms. Do not collapse their settlement proofs into a single boolean.

The alternative-command catalog becomes a catalog of equivalent implementations
only where effects, target binding and evidence are equivalent. A fallback that
changes coverage, cache semantics, persistence or filesystem state requires an
explicit different evaluated action and fresh approval where applicable.

### 3.3 Suggested package boundaries

Author modules around `cli`, `domain`, `planning`, `evidence`, `events`,
`presentation`, `operations` and `platforms/{linux,windows,macos,freebsd}`. Add
modules when there is a coherent owned responsibility, not a line-count quota.
Core imports no platform provider. Platform packages import common contracts;
the composition root assembles them. Presentation may read domain observations
but cannot call a native mutation directly. Tests retain independent fixture
builders/validators rather than importing a runtime serializer as their oracle.

## 4. Output schema, delivery and failure rules

The schema needs an explicit name/revision, session/event sequence, UTC timestamp,
monotonic observation time, event kind and typed payload. Correlation uses target
epoch, plan/operation/action/dispatch/command/prompt IDs where relevant. Record
units; define integer interoperability and nonfinite-number rejection. Freeze
payloads at publication and append corrections/transitions instead of rewriting
old events. Unknown future major schema revisions fail clearly in readers.

For command streams, use binary reads and bounded reversible base64 chunks with
stream name and byte offset. Do not attach a redundant decoded copy. Stream close
records give total bytes, capture status and a rolling digest; result records
reference streams without repeating bodies. For native APIs, record the actual
typed request/result, native error and effects rather than fabricating a command.
Progress animation is renderer state; observed progress and actual tool bytes
are events. Menu repaint does not create another semantic prompt.

The producer must remain responsive to custody/control while sinks consume output.
Every selected sink gets bounded queues, explicit completion acknowledgments and
a declared failure policy. The primary display/control channel and selected log
are required by default. Failure of any required sink stops new admission
and begins controlled settlement; it never releases a live worker merely to meet
a timeout. A mirror declared optional before work may detach with a visible recorded
reason. There is no silent dropping from a complete journal. An unretained tail
is incomplete, even if emergency diagnostics have to use a bounded fallback.

The log opt-in decision occurs before bulk discovery. Logging off creates no
hidden persistent file. Capture enabled late declares its start sequence/time;
it cannot reconstruct earlier bytes. Chosen logs and reports validate backing
storage and revalidate on target/topology changes. Caller-owned stdout/stderr are
different: reject detectable tested-target destinations, but do not certify an
unknown pipe consumer as safe storage or as a durable evidence log.

Strict debug stdout is JSONL without ANSI or prose. Default to noninteractive
debug display. Explicit interactive control uses a separate validated terminal
channel and records semantic input events; merged terminal buffers and redirected
stderr are outside the JSONL contract. All application-controlled errors after
initialization use structured records; earlier interpreter/bootstrap failures
remain visible on stderr. Complete human verbose uses the same event set.

Result assessment, execution completion, journal coverage, output delivery and
export availability are separate state dimensions. Internal/projection errors
retain cause context and affect session status without inventing evidence.
Publish each safely observed failure at its owner; a bounded final exception or
finalization summary references those events rather than substituting for the
history. Per-record bounds and safe introspection remain necessary; any resulting
diagnostic loss is explicit incompleteness. Do not dump arbitrary object state,
locals or environments. Private opt-in byte capture and a shareable redacted copy
are distinct artifacts; a derivative identifies its redactions rather than
claiming byte-exact native evidence.
Complete records can be recovered from an interrupted journal; no footer means
unfinished capture, not successful completion. Logs are not a tamper-proof audit
system, and ordinary flush is not a promise of power-loss durability.

## 5. Proposed public interface and migration

This grammar is proposed, not currently executable:

| Entry | Meaning |
| --- | --- |
| `disktest` | Interactive wizard using the same typed requests and plans |
| `disktest doctor` | Host/tool/native capability inventory, no implicit target effects |
| `disktest inspect TARGET` | Nonmutating target/topology/health observations |
| `disktest plan TARGET ...` | Required nonmutating observations and evaluated effects/requirements |
| `disktest run TARGET ...` | Current target/permission/approval/custody gates, then admitted operations |
| `disktest simulate SCENARIO ...` | Synthetic backend through common domain contracts, visibly synthetic |
| `disktest list steps\|systems\|scenarios` | Device-free declarative catalogs |

Use `--display concise|normal|verbose|debug`, `--log PATH`,
`--log-format verbose|debug`, `--no-log` and `--plain`, with separate qualification
report output. Do not add a large public detail/encoding matrix or ambiguous
`-v/-vv` arithmetic. Reject conflicting flags and unknown/inapplicable options
before effects. A JSON summary and JSONL event stream cannot compete for stdout;
require distinct destinations or reject the combination. Freeze exit-status and
schema mappings in F00; renderer changes must not redefine acceptance statuses.

Canonical argv/native API parameters are execution truth. A displayed copyable
command is shell-labelled and quoted by a tested POSIX/PowerShell/CMD adapter.
It is never parsed back into execution. CLI and wizard perform the same validation
and approval checks; noninteractive convenience cannot bypass current review.

| Old input | Migration contract |
| --- | --- |
| Display `normal` | Can map to new normal with new semantics revision |
| Display `native` | Map to verbose; explain its now-complete scope |
| Display `readable` / old shorthand aliases | Explicit replacement guidance; migrate to concise only after the concise contract is accepted |
| Old human display `debug` | Require a new selection or migrate explicitly to verbose; never silently change stdout to machine output |
| Enabled old debug text log | New debug schema in a new `.jsonl` destination; do not append JSONL to an old text file |
| Old partial log levels | Explicit complete-format choice, no claim that an incomplete old log is complete |
| Flat action flags / retired commands | Fail before effects with exact replacement examples; any necessary input adapter is finite and forwards to one new request path |
| Preferences/recovery/export schemas | Separate versioned migrations; no restored approval, offsets, budget authority or completed work |
| Old concurrent lock participants | Retain or explicitly coordinate coexistence until deployment proves the obsolete participant is absent; not a cosmetic alias removal |

## 6. Open gates and the recommendation if evidence is absent

| Gate | Required evidence | Default disposition if unavailable |
| --- | --- | --- |
| Runtime minimum / Windows 7 | Actual workshop Debian/Python inventory; native Win7 portable/custody slice; maintenance owner and accepted legacy cost | Keep current code compatible during the short decision stage; then record Win7 live support deferred and adopt the tested modern floor. Do not assume it has already been raised. |
| `.pyz` and native bindings | Module/archive equivalence, worker relaunch, reproducible bytes, tool/native dependency discovery, installer/source inventory | Use ordinary package deployment first; do not invent a custom source compiler to hide a failed package proof. |
| Windows 10 required operations | Native Jobs/handle/volume/pipe tests and actual HBA capability evidence; an explicit required-operation list | Keep capability unavailable and required scope open; do not publish a claim of completed mandatory Windows support. |
| Intel macOS / FreeBSD range | Named host versions/hardware, native identity/custody/persistence proof by operation | Portable/experimental scope only; no blanket support claim. |
| Concise usefulness | Actual PTY/plain transcripts for repeated workshop decisions, resize/stop/error/recovery and saved-summary review | Keep prototype optional or defer it with a recorded reason; retain normal/verbose/debug. |
| Large-log delivery | Synthetic sustained throughput/RSS/control tests and sink-failure/partial-tail evidence | Do not call retained excerpts a complete log; finish the streaming/delivery boundary first. |

These gates do not block this report or the source-bound regression work. They
make the next implementation choices concrete, recoverable and reviewable.
