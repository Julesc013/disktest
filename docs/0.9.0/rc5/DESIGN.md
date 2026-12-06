# RC5 target design — a single product contract

**Status: proposed implementation contract, 6 December 2026 AEDT.** All interfaces in this document marked proposed are future RC5 work; the current operator instructions remain [QUICKSTART](../../QUICKSTART.md) and [INSTALLATION](../../INSTALLATION.md). [Intake findings](REPORT.md), [work order](PLAN.md).

## 1. Design rules for 1.0

Use one owner for each piece of knowledge. A second independent validator may check a producer's claims, but it must not become a second planner or an alternative permission path. The application should have one invocation, one selected target epoch, one evaluated plan and approval, one command lifecycle per actual attempt, one evidence ledger and one final assessment. Projection, export, log retention and installer state are different consumers of those facts.

Keep direct, standard-library Python 3.8 syntax and APIs in the shared runtime. Keep the independent Adaptive LSBLK product byte-exact. Do not make operation code executable configuration. Do not add an application framework, service, database, runtime package dependencies or plugins simply to make code look abstract. Avoid importing the full engine for static help/version.

The invariants that are more valuable than a smaller line count:

- Target identity, geometry, instance, endpoint, topology and current use must be observed and fresh at each required boundary. A path, display row, serial alone, mount not seen, or an operator Yes cannot establish an unknown fact.
- Distinguish authorization, planned effects, actual attempts, settled worker state, completed byte/range coverage, persistence, health and final disposition. Retain required evidence independently. No fallback to a different workload or ambiguous mutation retry.
- Explicit work-order and exception scope, deliberate approval and target ownership remain binding; presentation and saved settings cannot add authority.
- File logging is independent of display. A selected file or machine stream must report incomplete evidence when it cannot be delivered. Required delivery failure blocks later work while existing actors are settled.
- The simulator uses the same intent, plan, lifecycle, evidence and view contracts, with clearly labelled fictional observations and no real target work.
- Service/tool availability, OS version and parser compatibility are capabilities, not authorization or physical qualification.

## 2. Proposed dependency and ownership model

~~~mermaid
flowchart TD
    entry["Source / pyz / installed / wheel"] --> request["Invocation request and settings"]
    request --> session["Invocation context"]
    session --> startup["Journal and advisory startup"]
    startup --> flow["Target review and workflow"]
    flow --> plan["Policy, plan and independent approval"]
    plan --> execute["Operation executor"]
    execute --> actor["Platform command / I/O supervisor"]
    actor --> evidence["Typed observations and evidence ledger"]
    evidence --> assess["Assessment and report"]
    session --> events["One event sequencer"]
    startup --> events
    flow --> events
    actor --> events
    evidence --> events
    assess --> events
    events --> screen["Terminal / JSONL stdout"]
    events --> journal["Independent protected log"]
~~~

The arrows describe ownership/data flow. The view is never on an authority path. Prefer explicit context passed at composition over global mutable variables. A process may use a shared event stream for the entire invocation; do not implement a universal singleton logger coupled to authority or device state.

### Concrete module changes

Names below describe responsibilities; use cohesive existing files/subpackages where they fit. Keep import direction acyclic, avoid facade reexports masking old symbols, and retain single owners. Extract one phase at a time and test against the existing caller; do not maintain old and new engines in parallel.

| Current major owner | Target responsibility and specific extraction |
| --- | --- |
| `disktest.py`, `bootstrap.py`, `engine._run_main` | One lightweight entry and request front end. Begin invocation context before mutable validation. Extract parse/resolve, early delivery, target-session coordinator, review and execution handover, and one finalization owner. Retain the early root-owned source/interpreter trust test and clear unsupported-host result. |
| `requests.py`, `cli_schema.py`, `settings.py`, `models.Config` | Canonical typed command request; settings registry for type/default/flags/validation/UI/persistence/version migration/origin. Separate immutable selection views from session state. Remove duplicate downstream parsing and labels. |
| `operator_review.py`, `terminal_ui.py`, `text_formatting.py` | View models for sections, rows, actions, fields and assessment; pure formatting/projectors; terminal capability/width and input driver; prompt/navigation controller; actual target/work-order review remains workflow state. Replace manually paired record/render logic with one call per semantic item. |
| `events.py`, `journal.py`, `journal_setup.py`, `log_backing.py` | Parent-owned event definitions/sequence, projection policy, protected file/segment delivery, shared backing proof, finalization. Separate serialization from I/O; file helpers must not emit new application sequences from a worker. Reuse protected destination and writer mechanisms for report delivery without treating a report as an activity log. |
| `command_runner.Runner._run` (698 lines), `process_supervision.supervised_io` (300 lines) | Extract explicit command attempt phase: validate and reserve, resolve/pin inputs, start, bounded stream pump/observation, pause/stop, settle and close streams, create/validate one result, record and present. One shared lifecycle contract; platform supervision and internal bounded I/O remain implementation components. Separate event output from actor control. |
| `tools/disktest_launcher.py` and generated shell wrappers | Thin compatibility entry to common startup configuration/context. Reuse qualified child-custody mechanisms for advisory providers in their distinct least-authority route, not the target-mutating allowlist. Eliminate independent competing defaults and output sinks. Keep the companion exact. |
| `simulation.SimRunner` | Same command-attempt producer and result schema as native; inject fake capabilities/actors/bytes. Remove cloned start/finish/message/filter code after positive and interruption/hold controls verify identical semantics. Fixture data stays separate from behavior. |
| `linux_discovery.Probe._discover` (376 lines), `storage_state.py`, `usage.py` | Linux topology/geometry/tool observation, structured parsing and immutable identity snapshot; separate authoritative matching/admission facts from selectable advisory rows. Move read-only inventory and capability probing to narrow host/discovery interfaces. Preserve freshness and bounds. |
| `disk_health.py` (1,264 lines), `security.py` | Split protocol-specific ATA/SCSI/NVMe parsing, normalized health/limits, identity/geometry reconciliation and self-test observations by contract. Reuse pure scalar/units parsing; keep independent binding and evidence validation. Unknown protocol is explicit; avoid generalized guessed values. |
| `execution_flow.Execution` (1,920-line file) | Workflow orchestration, target/observation guards, operation families (self-test/health, metadata/filesystem/cleanup, read/write/compare, persistence, deallocation/detach), recovery and assessment. Extract cohesive functions or services receiving explicit context instead of a huge new class hierarchy. Keep ledger/result/completion checks independent. |
| `operation_catalog.py`, `dispatch.py`, `command_builders.py`, `command_contracts.py`, `plan_model.py` | Extend existing finite OperationSpec with declared effect, dependencies, parameter IDs, required capability IDs, implementation ID and expected evidence kind. Per-backend command construction remains code-owned. Move large validation switch into typed per-operation/role contracts where reusable. The independent validator recomputes restrictions/effect/completion from exact argv/observations; never accept a builder's boolean as proof. |
| `saved_settings.py`, `recovery_control.py`, `evidence_ledger.py`, `result_model.py`, `reporting.py` | Versioned settings migration, bounded read-only remedy transitions, immutable observations and indexed references, independent finding closure and coverage assessment. Let report/terminal/log consume a shared frozen assessment rather than reconstruct disposition from strings. Keep old input migrations at the edge. |
| `install.py`, `disktest_build.py`, `tools/build_release.py`, `build_formats.py`, `source_metadata.py` | Thin installer interface and one reviewed plan/transaction/storage/manifest core. Share authored member inventory and version derivation. Retain independent readback, package hash and publication validation. See delivery plan. |

Review any remaining routine over roughly 150–200 physical lines or module over 800 lines after extraction; justify cohesive long implementations and safety finalizers. Particularly remove the 698/410/376/300 line mixed phase functions rather than just relocating them. These are review thresholds, not a mandate to fragment code. Measure the total runtime bytes, import graph, known hot cases and maintained behaviors before/after.

## 3. Data and settings boundaries

The existing `Config` has 81 declared fields, `Device` 49, and `EffectiveOperationSettings` derives from/copies the full Config. Split ownership while preserving existing values and fingerprints:

| Proposed value type / owner | Content | Lifetime |
| --- | --- | --- |
| InvocationRequest | verb, exact arguments, requested delivery/scope and immutable provenance | once per invocation |
| PreferenceSelections / ResolvedSettings | typed user choices, values and origins (built-in, current version default, file, explicit flag, current UI edit) | invocation, explicit edits only |
| ProcedureSettings / EffectiveOperationSettings | only material parameters and explicit operation override needed by that evaluated operation | fresh immutable view bound to plan |
| TargetReference / IdentitySnapshot | exact requested path/row, fresh device instance, geometry, endpoints, source/time and unique identity | target epoch, refreshed on required boundary |
| ObservedState / Health / Usage | current observations with known/unknown status, source, time, units and raw evidence references | fresh, independent of approval |
| ReviewAttestation / ApprovedPlan | factual operator attestations, exact plan fingerprint/scope, applicable exception record; not persisted as permission | one approved target/stage context |
| SessionRuntime / ActorState | resources, control mailbox, descriptors, custody, budgets, current sink/segment and stage IDs | owner-scoped mutable resources |

Use frozen standard-library dataclasses, exact integers for byte ranges, explicit finite choice values and immutable observation snapshots. Prefer pure conversion/validation functions; callbacks are permitted at native I/O and terminal boundaries where needed, with explicit owner and lifetime. No dynamic config attributes for authority. No generic Observer/Plugin service locator.

One code-owned setting registry should contain canonical name, flags and aliases, kind/choices/unit/range, default resolver, input parser, canonical validator, safe formatter, menu group/order/help/visibility rule, saved schema/allowed scope, effect-on-plan flag and precise migration. Existing settings.py and operation_catalog.py are the preferred owners. The current hard-coded material parameter groups, preferences allowlist, recovery/settings snapshot lists, CLI parser and UI labels must consume the same declared definitions where semantics coincide. Independent safety-required fields and approval validation remain separately checked. A generated help/reference/schema/setting dialog is useful; arbitrary Python expressions, commands, privileges, thresholds weakening hard requirements and eligibility rules must not be supplied by policy/config.

Distinguish user-editable preferences, site restrictions, code-owned safety invariants, observed capability facts and immutable distribution metadata. JSON is suitable for data-only preferences, restricted policy and typed site catalogs. Built-in code constants should be named at the responsible owner, not repeated literal defaults. Shared native tool roles and platform support metadata should use a finite registry with required feature checks; package manager suggestions are help, never implementation authority. Keep user customizations and editable preferences outside version-owned installed files.

Migrate schema-1/2 preferences and known 0.8.5/RC recovery settings explicitly. Old settings may prepare new work, never restore an old Yes, exceptions, actor state, write offset or completed coverage. Preserve selected log level and output contract for the current invocation when offering old target settings. Unknown future schema versions get a clear read/hold outcome. Retain `/run/drivecheck` collision coordination for installed older releases. Add 0.9 RC5, 0.9 stable and later 1.0 reader/producer semantic pairs deliberately with fixtures rather than an unlimited string-prefix match.

## 4. One event stream, one set of projections

### 4.1 Event schema and lifecycle

An invocation context creates the event sequencer, owned streams, resolved output contract, log segment manager and control state. All producers submit typed immutable observations; the parent supplies a nonreused sequence and session/event IDs, UTC timestamp with precision and ordered monotonic timing, target epoch, producer, severity/category, related command/decision/stage ID, and versioned payload. Opaque exact byte records have encoding, stream/offset/count/sha and completeness. A command attempt has distinct proposed/accepted/launched/terminal or unresolved states; never call a preview or declined route executed.

At minimum these event families must be declared and catalogued:

| Family | Required material fields |
| --- | --- |
| invocation, entry, request, configuration | version/source/distribution, host/interpreter/route, original and normalized request, effective selected settings and origins, selection/validation/rejection, capability gaps |
| inventory / target | provider request/attempt/deadline/settlement/fallback, exact observed output reference, target list source/scope, selection/retry/reselect, fresh binding, usage/layout/unknown findings |
| UI view / dialogue | stable screen/action/decision IDs, meaningful labels and facts, available/disabled choices, safe default, submitted and canonical result, validation, cancellation/EOF/back, accepted scope; content needed to understand what was presented |
| command / internal bounded I/O | exact argv and validated resolved identity/version/source, actual supplied input bytes where applicable, effect/scope/attempt ID, deadlines, start/end/exit/stop/cause, stdout and stderr chunks separately with offsets and hashes, actor and cleanup state, structured internal observations |
| operation / progress / safety | approved plan and digest, intent versus completion, ranges/units, provisional vs credited bytes, relevant state changes, admission/ownership/health/recovery decisions, pause/continue/skip/partial result |
| evidence / assessment / report | attributable observations, stable finding codes/linked resolution, exact required/credited ranges, verdict and exit meaning, Result/Why/Next and report delivery |
| journal / delivery / invocation close | selected level, path, scope, backing/ownership verdicts, segment boundaries/gaps, failures/partial/incomplete state, final delivery and termination status |

Do not log terminal escape animation frames or duplicate native data just because they appear in another projection. Record semantic transitions and material sampled progress, plus all actual native bytes, exact inputs/output and decisions. Interactive passwords are not a product feature; future sensitive input must have an explicit non-recording schema, never a raw secret silently written to a shared file. Logs can include paths/serial numbers and are private by default.

The RC4 postpublication fix removed duplicate command-start/terminal messages. Preserve that result while fixing F01–F05. In particular, the child creating the protected log may verify/open/pass descriptors, prepare bounded writes and report acknowledgments; it **must not assign application sequences or emit its own journal.open**. After accepting the actual creation result, the parent owns the journal event and distributes it once to all eligible sinks. The prelude is replayed to the new file in original order without sending a second copy to display. Open and synchronization must finish before workload. On finalization the file records a close-request and retained range; a truthful post-sync receipt may be screen-only after the file is closed. This unavoidable scope is declared, not a hidden hole. Source, log/debug stream, segment and target epoch identifiers allow exact reconciliation.

Represent UI actions once (e.g., a field or decision includes typed value, label, severity, recommended action) then project to a human view or JSONL. Refactor callers away from pairing manual render with a separate message, log=False flags and text parsing of meanings. Include notices about unavailable tools and internal read-only callback observations as typed events even without an external argv. Keep one bounded best-effort emergency stderr path when normal sinks fail; its use records explicit incomplete evidence wherever a functioning sink allows it. Startup interpreter refusal before the Python app can initialize and terminal/OS process death are outside complete capture and must be described. No best-effort output may be confused with required durable evidence.

### 4.2 Display and file contracts

| Level | Human terminal display | Independent activity file |
| --- | --- | --- |
| none | Not a display mode; choose a display | No file or automatic recovery companion; explicitly disabled |
| concise | Compact decision-first, critical warnings and required/effective scope always visible; only useful progress, summary and next action. Redraw the owned menu region where terminal supports it. | Essential decisions, observations summary, effects, finding/coverage outcomes and timestamps; no full native bodies. Clearly labelled summary. |
| normal (screen default) | Readable scrollback, clear headings and bounded relevant excerpts/command results, same required decisions and warnings; details always accessible before approval | Same normal semantic selection; bounded useful excerpts, attributable command/step summaries, no claim of complete raw bytes |
| verbose | Complete human semantic transcript, exact command invocation/outcomes, all retained application events and native output with reversible byte representation; human interaction has dedicated terminal control | Same complete event semantics as debug for the captured segment, rendered as labelled readable records. Timestamp, context, precise numeric values, flags and resolved tool identity, no missing fields or repeated raw bodies. No ANSI. |
| debug | Strict schema-versioned JSON Lines, every application event in captured scope, exact native bytes encoded losslessly, one object per line; separate foreground control TTY for interaction | Strict JSONL with same event IDs, data and scope as debug screen, independent level; explicit closed/incomplete segment metadata and exact streams. No ANSI/prose interleaving. |

A complete human record is more than argv and a rounded status: include actual input if present, resolved executable, provenance, distinct interrupted/timed_out/skipped status, exact timing and cleanup details. Use readable headings/labelled values for structured payloads rather than dumping a second unexplained copy of data; binary/control bytes require a reversible representation. A machine event must retain the same semantic fields; event-native bytes stay only in the raw stream plus digest references. A display shortcut cannot change whether a required decision or command is recorded.

There is one projector policy per event and level; terminal width/style/control interaction changes rendering, not the selected facts. A summary file and screen can differ in line wraps and physical presentation, but their inclusion policy for material facts is governed by the same rules. No “minimal” level proposed. Ordinary non-machine human output remains capped at 100 display cells except explicitly exact copyable command/opaque data or a separately labelled adaptive listing. Machine lines are never wrapped. Non-ANSI terminals use the same action labels/defaults.

### 4.3 Default recording and segments

The owner's default-on direction is extended consistently for all meaningful valid application invocations: wizard, inspect, plan, run, doctor, catalog/policy/config validation, interactive or scripted demonstration. Debug for unset 0.9, verbose for unset 1.0. Pure --help/--version remain side-effect-free by default; explicit machine rendering of them is supported or rejects before any conflicting output. If the user explicitly requests a file for those helpers, support a bounded safe target-free receipt only if that route is documented and tested. Invalid command-line/configuration/unsupported startup requests produce an explicit typed rejection when the requested machine output is known; create a requested file only after verification of its path and selection. Never create files for the sake of logging before validating ownership/backing.

Precedence: explicit invocation level/legacy no-log alias and explicit destination (reject contradictions); explicit saved choice for applicable route; current release default. File path is resolved once with verified intended account and guarded private destination. In simulations automated fixtures can always request none or an explicit scratch log; tests must not create surprise home-directory files. A custom path is not authority to write onto the selected disk. If a required file cannot be safely established, interactive user can explicitly correct destination, select none, or cancel; scripted command must report actionable failure and no work unless explicitly opted out. Keep scope truthful for target-free operations.

Changes of log detail/destination occur at a settled boundary: review new choice/path, finalize old segment, create and attach new sink, record reason/segment ID/first and last sequence and any intentionally uncaptured or filtered prior range. No replay fiction; optional none is an explicit choice. If switching fails, do not continue with ambiguous requested evidence. An invocation journal may cover multiple reviewed target epochs; target change always clears prior authority, settings/identity constraints, report destination and actor resources as appropriate. It cannot replay an earlier target's mutation permission.

Use streaming chunks and incremental hashes/acknowledgments rather than whole-output reserialization and history copying. Existing 4 MiB/4096-record prelude and per-command 16 MiB bounded result parser capture are useful starting controls, not total log size limits. Complete native bytes may be larger in active logs. Deliberately keep raw log files as large as needed while storage safely permits; measure memory/time, cap parsed/diagnostic state and retain references/explicit omissions. Required evidence size or sink failure stops further work once existing custody settles. Never drop evidence while continuing to claim complete debug/verbose. Sampled progress is defined separately from exact command output.

### 4.4 Machine/stdout contract and interactive changes

Select the stdout representation at the earliest validated request boundary, before reading preferences or dispatching helpers. For one invocation, **machine stdout does not change representation**:

- Human concise/normal/verbose can be changed at a settled view. Human UI selecting debug must explain that a JSONL stdout run requires redirection and a separate control terminal; offer changing *file log* to debug, or restart into the explicit machine route, without suppressing its own prompts. Interactive debug is only available on a separate validated foreground control terminal and redirected machine stdout. Once chosen, it remains JSONL; control rendering may be selected separately. Restored settings cannot switch an active stream into another representation.
- `doctor --json` (and a future explicitly machine config/status/report output) is one JSON document, not JSONL. Human diagnostic messages go to stderr or appropriate control; log receives the typed report event regardless of display/filename. Define canonical grammar so --json and --output debug are mutually exclusive choices, with a useful error before work. Machine document failure policy is a documented structured error or empty stdout + nonzero stderr; never mix human lines with the document.
- Explicit `--output debug` on a valid request uses strict JSONL for every success, restriction, early validation error, EOF, interruption, sink failure that can be recorded, and orderly stop. If the requested mode itself is malformed/ambiguous, fail early with usage on stderr. Plain --help and --version retain conventional text and zero exit; explicit machine forms have their own defined schema.
- One Result/Why/Next card is projected from the canonical assessment/terminal event. A later delivery error is a separate delivery fact and cannot rewrite drive condition. Unexpected internal exception code/cause and all cleanup consequences are retained without exposing raw traceback to novice output; developer diagnostics can include bounded internal type/context.

## 5. Startup advisory inventory and authoritative selection

### 5.1 Reconcile the current behavior

RC4 deliberately made optional launcher inventory explicit-only while putting the protected journal before bulk internal discovery. The user's latest requirement reverses the convenience default, not the evidence/identity invariants. Existing AL090-15 is now reactivated and amended in the [traceability table](traceability.csv). No default target from any listing. Do not force the user to run a separate command before DiskTest.

### 5.2 Proposed public options

These are design names to implement, document and test before release:

- `--inventory auto|adaptive|stock|kernel|custom|none` (default auto for an ordinary human bare wizard / interactive target selection; none for redirected/target-free requests and exact noninteractive target commands unless explicitly requested).
- `--inventory-timeout SECONDS`: validated positive finite 0.1–30, default **5.0** per route. One shared budget of at most three route attempts, default ≤15 seconds of route processing; bounded stop observation uses the existing separately bounded 2 s allowance per started route. Record both deadlines and actual settlement times. A genuinely uninterruptible actor is an unresolved HOLD, not a promise to launch by 5 seconds; it cannot permit a concurrent replacement.
- `--inventory-command ABSOLUTE_EXECUTABLE` plus literal repeated `--inventory-arg VALUE`, or a bounded JSON argv in explicitly selected preferences, exclusively for custom. No shell evaluation, interpolation, user alias or mutable user provider under elevation; explicit ordinary-user selection only (trusted admin-managed provider policy separately reviewed). Validate paths and configuration, show effective source. No automated installation, upgrades, network lookups or remote tasks.
- A target-free explicit inventory action may be retained as `disktest-inventory` or a canonical `disktest inventory` route; both forward through the same contract. Legacy installed `--no-inventory` migrates to none; disabling convenience listing does not disable internal target safety/discovery. Do not create a separate inventory config authority for each package.

### 5.3 Order and fallback semantics

~~~mermaid
flowchart TD
    I["Valid request; establish evidence and output"] --> C{"Human advisory listing selected?"}
    C -->|No| S["Internal selector / explicit target"]
    C -->|Yes| P["Resolve selected adaptive / custom / stock route"]
    P --> R["Bounded supervised listing"]
    R -->|Completed| S
    R -->|"Ordinary failure, fully settled"| N["Next permitted stock / basic route"]
    N --> R
    R -->|"No routes remain, settled"| S
    R -->|"Cancelled / unresolved"| H["Explicit stop or fresh safe continuation"]
    S --> V["Fresh identity, layout and current-use review"]
~~~

The startup heading and recording choice establish the protected observation scope; the advisory listing appears above the internal target selection, before any drive workload. To satisfy the initial-buffer expectation, keep the prelude minimal. Inventory is fully included in selected verbose/debug evidence; the human rendered table remains visibly advisory. Never delay or consume the pending wizard input: provider stdin is closed, and stdout/err captured with provenance. If preserving Adaptive LSBLK's actual TTY format requires a supervised PTY with the real width, implement/test it. Use bounded display/terminal control rules for custom output and retain exact raw bytes in complete logs; do not allow external table text to erase or impersonate trusted prompts. No cap on the companion's ordinary table width merely because DiskTest's own prose is capped.

Auto chooses the actual independently installed or explicitly configured Adaptive LSBLK provider first where trusted and available, using existing companion configuration and its original output semantics. A current-shell alias/function is only available via an explicitly selected Bash/Zsh hook under its ordinary user identity; direct executable source/pyz cannot introspect another shell. Prefer a documented explicit executable/config route, no automatic ownership of a local provider. If adaptive is absent, fails or times out after actual settlement, use a separately resolved stock lsblk executable with explicit supported columns and bounded invocation; then a small basic kernel inventory if a bounded safe observation can be established. No provider or unavailable trusted capability may end the advisory list without preventing an otherwise safe exact target workflow. An unbounded in-process sysfs read is not a deadline guarantee. If a launched task's activity cannot be established as ended, do not start the next provider or target work.

Explicit adaptive/custom selects that first route, then allowed stock/basic fallback on ordinary settled failure. Stock skips adaptive; kernel skips native tools; none skips all advisory routes. Root must not run a user's shell/configured arbitrary program with elevated authority. Use an administrator-controlled verified companion or an isolated verified ordinary-operator route if it can be proven; otherwise labelled trusted stock/basic fallback. Preserve old privilege and pidfd/subreaper custody guarantees. Do not try process-tree substitution based solely on numeric PIDs or a signal sent. SIGINT uses a fresh default-No continuation only after settlement; TERM/HUP/EOF or unresolved actor stops. Do not downgrade cancellation into automatic continuation.

### 5.4 Separate internal selector

Keep authoritative target discovery separate from formatted inventory. Use capability-checked native tool JSON with explicit supported columns, exact integer geometry/identity, bounded node/depth/work and status; normalize supported older/minimal column variants (e.g. differing mount field schemas) only through tested adapters. A basic kernel snapshot may populate advisory rows if it has reliable identity information; no list, malformed output or unknown use must remain visible. A directly entered verified device reference can still receive fresh independent discovery under the normal restrictions; no operational fallback if required evidence is missing.

Provide blank selection (including guided simulation unless explicitly set), clear exact path / stable identifier or visible row, filter, refresh and paging for more than 12 entries. Keep identity comparison after selection. Warning for recognized partition/signature or possible data is distinct from proven empty; mounted/system/swap/holder/RAID/active consumers and unresolved topology are hard holds for prohibited effects. Never ask the user to type a name twice as a substitute for resolving an active-use hold. If reselecting, show previous target closed and fresh identity required; no disk defaults to sda.

## 6. Public CLI, discovery and compatibility policy

Keep no-args wizard, explicit inspect (bounded observation only), plan (discover/derive, no test), run (review/execution), doctor, catalog, and a useful config inspection/validation route. Keep common option ordering predictable and one exact request parser instead of new independent CLI parsers per entry. Explain no-log, all levels, inventory, actual route, installed prefix/runtime/version/source and tool dependencies in help and doctor/config show. A suggested command is a proposal or recovery instruction, never a record of launched work. Preserve exact argument vectors, exit statuses and machine output; use stable documented result/exit contracts.

Breaking changes authorized in RC5: remove stale internal display aliases, reconcile ambiguous/no-op options and obsolete profile/context/platform spellings, eliminate old dual-output or direct launcher paths after migrating actual consumers, version event/config schema where necessary. Keep one thin boundary translation for useful public legacy spellings (--plan-only, --doctor[-json], --list-*, --no-log, --device); their meaning must be identical to the canonical form, no duplicate effect authority. For older output spellings (--audit-output, readable/native, compact/full), review actual consumers, document replacement/error/migration and retain a reader for historical settings where appropriate. Do not support arbitrary duplicate/conflicting flags silently. Every deliberate change has an acceptance example and migration table; do not promise backward compatibility with unknown private APIs.

Add target-free config show/validate (and safe preference-template creation as an explicit file operation) and managed installer status so novice and expert can identify current source/version, active configuration path/value/origin, chosen provider, supported display/output/recording choices, paths/scope and actual capability limits without opening a drive. A single clear entry route per product; no hidden recursive aliases, no auto privilege escalation. Reference [delivery strategy](DELIVERY-AND-COMPATIBILITY.md).

## 7. Platform architecture (without a parallel product)

Introduce HostCapabilities/HostBackend distinct from today's Config.platform (intended deployment system/site policy). Isolate Linux-specific identity, topology, handles, lease/activity, process custody, terminal input, private-file/installation trust and persistence mechanisms behind explicit services. A portable CLI/model/assessment/presentation/simulator must import and operate without Linux-specific device imports; do not pretend os.name == posix proves Linux semantics. Make unsupported native effects explicitly unavailable at the earliest boundary. Keep Linux native operation contracts intact and qualified. Only make a non-Linux target-free scope available when actual native interpreter and route tests pass; no optimistic device capability defaults, no simulated hardware claims on the native ports.

## 8. Engineering discipline

- Fix proven red boundaries before expansion. Avoid exception-driven normal flow, generic fallbacks and mutable global callbacks; keep bounded typed expected unavailable outcomes and original diagnostic causes. Remove dead compatibility after migrating active callers and verifying intentional old-input/lease contracts.
- Profile before optimizing (same frozen RC4 and dev baseline, matched environment and cases). Avoid scanning growing histories or serializing bodies repeatedly; use incremental byte counters, indexes and cached immutable capability facts bound to actual executable identity. Fresh mutable safety observations cannot be traded for speed.
- Keep a small set of useful contracts, not dozens of abstract layers. No rewrite of working tested operation logic merely to change syntax, no mandatory giant generic plug-in architecture, no hidden shell command execution or default-on new destructive effect, no claims that a compiled/zipapp artifact embeds Python or all native utilities.
- Cut old branches at clear boundaries after moving their live consumers. Preserve immutable release tags, original receipts, source identities, archived companion bytes and old-input safety. The [work plan](PLAN.md) requires a concrete positive/control failure pair, source-bound regression, documentation and a durable commit for each increment.
