# DiskTest architecture and maintenance guide

**Implementation and target design.** This guide describes the current source. The [RC10 specification](0.9.0/rc10/README.md) governs the proposed overhaul. The [execution ownership table](0.9.0/rc10/README.md#one-procedure-and-one-evidence-trail), [baseline reproductions](0.9.0/rc10/CONTINUATION-AUDIT.md#final-health-and-shared-load) and [qualification status](0.9.0/QUALIFICATION-STATUS.md) separate intended changes from verified behaviour.

This guide describes the authored [disktest_core package](../disktest_core), with [engine.py](../disktest_core/engine.py) as the workflow composition root. It uses searchable class and function names rather than line numbers, so ordinary edits do not invalidate navigation. The [diagnostics guide](DIAGNOSTICS_AND_LIMITS.md) explains what the evidence can establish; this document explains where those decisions happen and how to change them safely.

The application has one parent-owned event/journal and separate settings, observed capability, target/authority and execution owners. `ProcedureContext` projects four disjoint owners (ProcedureSelections, TargetExpectations, ObservedCapabilityContext and ReviewedScopeContext); the mutable invocation Config adds presentation, provider and destination selections that do not enter the immutable operation view. The advisory provider owner defaults to native stock lsblk with a bounded kernel fallback; explicit legacy adaptive/custom and none retain their reviewed custody behavior. Status projection and retained observations share source-owned semantics. The [release review](0.9.0/QUALIFICATION-STATUS.md) identifies executed evidence and separate external limits.

**RC10 changes to verify.** [Settings](../disktest_core/settings.py) resolves current intent and historical suggestions before planning. [Health observation](../disktest_core/health_observation.py) retains raw evidence and [disk health](../disktest_core/disk_health.py) classifies advisories, restrictions and independent faults. The [selector](0.9.0/rc10/CONTINUATION-PLAN.md#2-proposed-control-flow) chooses eligible work. The ledger independently reconstructs completion and [engine](../disktest_core/engine.py) coordinates the [durable decision](0.9.0/rc10/README.md#durable-evidence-and-one-decision). These are design changes. The [observed conflicts](0.9.0/rc10/CONTINUATION-AUDIT.md#revision-2-baseline) remain in the current source.

## 1. What runs and what is separate

The deployed runtime is an ordinary Python 3.8+ package using the Python standard library and Linux interfaces. It invokes installed native utilities through argument vectors. It does not require the test corpus, a Python package installation, a database, a daemon, an external service, or network access for normal execution.

Optional JSON preferences, policy and settings-recovery files are data inputs, not executable extensions. The supplied examples and prior selections are starting points to review, not implicit permission or company approval. Test fixtures, replay tools, preview generators, rendered terminal images, and release reports remain outside the runtime. Built-in synthetic scenarios are the exception: `SimRunner`, `SimProbe`, and their scenario data are embedded so the same core can demonstrate its planner, executor, and presentation without device I/O.

| File area | Purpose | Loaded during an ordinary live run? |
| --- | --- | --- |
| `disktest.py` and `disktest_core/bootstrap.py` | Isolated source, portable and installed startup | Yes |
| `disktest_core/engine.py` | Composition, target-session workflow and lifecycle, not tool implementation | Yes |
| `disktest_core/cli_schema.py`, `requests.py`, `models.py`, `settings.py` | Defined CLI, canonical request, data and typed settings contracts | Yes; simple version/help avoid the execution stack |
| `disktest_core/linux_discovery.py`, `storage_state.py`, `disk_health.py`, `admission.py` | Linux observations, parsed evidence and scoped admission | Yes |
| `disktest_core/operation_catalog.py`, `plan_model.py`, `execution_flow.py`, `command_runner.py` | Operations, reviewed plans, execution, native dispatch | Yes |
| `disktest_core/evidence_ledger.py`, `result_model.py`, `journal.py`, `terminal_ui.py` | Independent evidence/assessment, journal and terminal delivery | Yes |
| `disktest_core/events.py`, `usage.py` and `requests.py` | Ordered events, observed usage/layout and normalized workflow choices | Yes |
| `disktest_core/inventory_entry.py`, `startup_inventory.py`, `journal_setup.py` | Canonical lightweight advisory request, bounded provider/selector and protected journal opening/segments | On the applicable invocation route |
| `disktest_core/observation_store.py` | Canonical retained observations and detached on-demand report snapshots | Yes; no permanently duplicated report history |
| `tools/disktest_launcher.py` | Optional installed entry point and bounded advisory inventory | Only through that entry point; direct engine invocation remains supported |
| `install.py` and `companions/` | Explicit staged product installation and independently frozen optional renderer | Installer only when requested; no startup installation or update |
| An explicitly selected preferences file | Display, recovery, timing, temperature safeguards, and read-performance defaults | Only when requested |
| An explicitly selected policy file | Source-labelled restrictions, obligations, and specialist routes | Only when requested |
| A matching `.recovery.json` beside enabled logs, or selected with `--recover` | Validated settings and historical stage context for a new run | Only through bounded discovery and an interactive restoration decision; no imported coverage or authority |
| `tests/` and `tests/fixtures/` | Unit, process, integration, recorded-response, and synthetic tests | No |
| `tools/replay_field08.py` | Produce the field-replay validation report | No |
| `tests/generate_previews_08.py` and `previews/` | Execute synthetic sessions and show actual captured terminal output | No |
| `docs/` and `evidence/` | Instructions, provenance, limits, and validation records | No |

## 2. The main flow

`main()` installs orderly termination handling. `_main()` owns the display and optional evidence-log lifetime, including final synchronization. `_run_main()` handles arguments, preferences, policy, discovery, the interactive review loop, approval, and entry into `Execution`.

```mermaid
flowchart TD
    A["CLI, preferences and policy"] --> B["Probe identity and current state"]
    B --> C["Evaluate permissions and requirements"]
    C --> D["Review and edit concrete plan"]
    D --> E["Bind deliberate approval"]
    E --> F["Execution: fresh gates"]
    F --> G["Runner: supervised operation"]
    G --> H["Validate and retain evidence"]
    H --> I["Next step or final assessment"]
    I -->|"Permitted next step"| F
    H -->|"Bounded permitted investigation"| F
    I --> J["Disposition and next action"]
```

The diagram describes decision flow, not automatic permission to repeat a command. Every recovery branch has its own permitted effects and evidence conditions. Unknown write effects, changed identity, active consumers, or surviving workers do not take the normal continuation route.

Interactive and argument-based invocations enter the same planner and executor. Public users do not choose an internal `hdd`, `ssd`, `metadata`, or `inventory` profile. Those names describe an automatically derived procedure family inside the code. Editing a step changes the proposed plan; it does not rewrite the facts about the disk or prove a skipped requirement.

## 3. The objects and their authority

| Object | What it holds | What it does not grant |
| --- | --- | --- |
| `Device`, `Child` | Observed identity, geometry, endpoints, children, current use, health, PI and security facts | Permission to write merely because a path exists |
| `AdmissionFinding` | A stable code, category, explanation, affected operations, source, and hard/waivable scope | A generic override or a pass for missing evidence |
| `Config` | Operator selections, expected identity, defaults, tool snapshot, reviewed parameters, and session attestations | Persistent authority from a preferences file |
| `Policy` | Permitted family, blocked operations, fixed requirements, acceptance gaps, and explanatory notes | Hardware capability or completed test evidence |
| `OperationSpec` | Code-owned operation identity, effect, dependencies, editable parameters, and executor handler | Arbitrary commands supplied by policy |
| `Step` | One evaluated operation with its state, reason, dependencies, and required status | Successful completion before execution |
| `CommandResult` | Exact requested arguments, status, output, timing, interruption and truncation facts | Success inferred from a zero return code alone |
| `CommandProvenance` | Frozen argument vector, resolved executable identity, observed/unknown/synthetic version and UTC boundaries | Cryptographic executable attestation or a guessed version |
| `Outcome` | Completed stages, coverage, findings, health deltas, disposition flags, limitations, and final state | A warranty about future reliability or unobserved media |
| `EvidenceLedger`, `OutcomeAssessment` | Finding/coverage transitions and a frozen assessment snapshot | Permission to mutate a different invocation's finding or credit incomplete evidence |
| `TargetContext`, `Runner.observations` | Target epoch and captured command identity, times, state, completeness and raw reference | A fresh measurement merely because retained data is displayed again |
| `RecoveryController`, `RecoveryRoute` | One invocation's declared optional routes, decisions, deadlines and shared additional-command allowance | New or widened write scope, missing evidence or automatic unattended Ask consent |
| `UIAction`, `UIPanel`, `ControlInput` | Shared semantic choices, focus and bounded decision input | Approval from a queued response belonging to a previous question |
| `QualificationFile` | Explicit guarded JSON export of the retained assessment and observations | A complete raw log when earlier data was not retained, or authority for a future run |
| `RecoveryJournal` | Validated settings, stable identity/policy binding and historical stage context beside an enabled log | Prior approval, imported coverage, a resumable write offset or an old PASS |

`Device.identity()` binds more than a serial: it includes observed capacity, logical/physical geometry, device number, Linux instance number, controller/namespace, known PI configuration, and known security fields. Fresh validation additionally checks protocol, transport, firmware, and relevant endpoint continuity. A short `/dev/sdX` name is never the lasting identity by itself.

Three decisions deliberately remain separate:

1. **Permission:** can this operation safely and legitimately be attempted now? `admission_findings()`, `hardware_policy()`, `derive_policy()`, and `operation_gate_reasons()` answer this.
2. **Selection:** is the operation included in the reviewed procedure, and are its tools and prerequisites available? `operation_states()` and `build_plan()` answer this.
3. **Acceptance:** was the original required evidence actually obtained? `plan_requirements()`, exact coverage checks, open findings, and `Execution.conclude()` answer this.

A missing write tool may leave a useful read in the selected plan. It does not convert a required write into a completed read-equivalent test. A specialist intended-system requirement can remain an acceptance gap even where safe local observations are available.

### Session exceptions are a separate, narrow permission record

`exception_candidates()` exposes eligible inactive, non-encrypted layout (`H-INACTIVE-LAYOUT`) and bounded missing-health evidence (`H-DIAGNOSTIC-EVIDENCE`). The latter requires independent identity, geometry, ownership, required security observations and current activity, and authorizes only the listed host operations while preserving missing qualification evidence. It cannot authorize a firmware self-test, discard or removal without their required observations. Active use, actual media/path faults, unreliable/contradictory observations, OEM restrictions and preservation conflicts remain outside this exception. Interactive approval records one explicit Yes decision for the displayed target, scope and consequences, and starts only that reviewed plan. It does not manufacture a typed confirmation. Argument-mode `grant_exception()` inputs retain the explicit reference/reason, acknowledgement and exact target/reference contract. Both routes use the same binding and eligibility checks. The record is an operator attestation; the tool does not authenticate a company approval service.

The attestation must still be valid when a new plan starts. `approve_plan()` activates it only for the same process/user, target, material settings, record, and approved plan. A diagnostic record also binds its underlying cause and missing-evidence state, so an old acknowledgement cannot cover a later changed fault. This allows an already authorized long write to finish without its start-time expiry interrupting the tail or flush. `Execution.execute()` clears activation on exit. Plan/evidence changes and new invocations need valid fresh review; no acceptance requirement is waived by the exception.

## 4. Source navigation

The owners below replace the old global namespace. Relative runtime dependencies are acyclic; tests exercise actual owners. Immutable input data, side-effecting processes and evidence projections are separate. An effect registry does not by itself authorize a command; the independent admission, command grammar, ownership and completion checks remain separate.

| Work area | Module owners | Important contracts |
| --- | --- | --- |
| Entry and request | [bootstrap.py](../disktest_core/bootstrap.py), [cli_schema.py](../disktest_core/cli_schema.py), [requests.py](../disktest_core/requests.py), [engine.py](../disktest_core/engine.py) | Isolated entry, lightweight help/version, normalized verbs, invalid-scope rejection, target-session lifecycle |
| Configuration | [models.py](../disktest_core/models.py), [settings.py](../disktest_core/settings.py), [value_parsing.py](../disktest_core/value_parsing.py) | Config, SettingSpec, typed validation, detached effective operation settings |
| Discovery | [linux_discovery.py](../disktest_core/linux_discovery.py), [storage_state.py](../disktest_core/storage_state.py), [host.py](../disktest_core/host.py), [usage.py](../disktest_core/usage.py) | Kernel/native identity, geometry, current use and layout, target-free host inspection |
| Health and security | [disk_health.py](../disktest_core/disk_health.py), [security.py](../disktest_core/security.py) | SMART and sense parsing, continuity, protection, geometry, security |
| Admission and policy | [admission_codes.py](../disktest_core/admission_codes.py), [admission.py](../disktest_core/admission.py), [policy_rules.py](../disktest_core/policy_rules.py) | Stable typed finding producers, unknown restrictive findings, narrow exception scope, restrictive policy |
| Capability observation | [capabilities.py](../disktest_core/capabilities.py), [host.py](../disktest_core/host.py) | Observed utilities/versions/features, advertised engines and selected backend; no capability report grants execution or coverage |
| Operation/plan | [operation_catalog.py](../disktest_core/operation_catalog.py), [plan_model.py](../disktest_core/plan_model.py), [command_builders.py](../disktest_core/command_builders.py), [command_contracts.py](../disktest_core/command_contracts.py) | Named operation effect and dependencies, selection, approval fingerprint, exact argv and independent syntax/effects |
| Execution/recovery | [execution_flow.py](../disktest_core/execution_flow.py), [recovery_control.py](../disktest_core/recovery_control.py), [dispatch.py](../disktest_core/dispatch.py), [completion_checks.py](../disktest_core/completion_checks.py) | Execute only reviewed work, bounded alternatives, owned command dispatch and exact completion |
| Process custody | [command_runner.py](../disktest_core/command_runner.py), [command_output.py](../disktest_core/command_output.py), [process_supervision.py](../disktest_core/process_supervision.py), [ownership_locks.py](../disktest_core/ownership_locks.py), [control_state.py](../disktest_core/control_state.py) | Actor tracking, supervision, byte capture, incremental frame parsing, local leases and safe interruption |
| Evidence/result | [evidence_ledger.py](../disktest_core/evidence_ledger.py), [result_model.py](../disktest_core/result_model.py), [provenance.py](../disktest_core/provenance.py), [reporting.py](../disktest_core/reporting.py) | Finding/coverage history and indexes, owned terminal observations, disposition, immutable assessment and guarded report |
| UI and output | [terminal_ui.py](../disktest_core/terminal_ui.py), [operator_review.py](../disktest_core/operator_review.py), [text_formatting.py](../disktest_core/text_formatting.py), [events.py](../disktest_core/events.py) | Semantic choices, layout, one render projection per event, complete or explicitly filtered streams |
| Journal/recovery | [journal.py](../disktest_core/journal.py), [journal_setup.py](../disktest_core/journal_setup.py), [log_backing.py](../disktest_core/log_backing.py), [saved_settings.py](../disktest_core/saved_settings.py) | Protected log lifetime, destination checks, synchronized activity recording and reviewed saved selections |
| Simulation | [scenario_catalog.py](../disktest_core/scenario_catalog.py), [simulation.py](../disktest_core/simulation.py) | Data-only scenario catalog and synthetic backend observing the common boundaries |

## 5. How a reviewed operation becomes a command

`OPERATIONS` and `OPERATION_BY_KEY` describe named operations. `operation_states()` combines the applicable family, operator selections, restrictions, required evidence, available tools, and dependencies. It retains the reasons for OFF, BLOCKED, PROHIBITED, or UNSUPPORTED operations. `build_plan()` selects the ON rows. `command_plan()` and `step_command_rows()` produce the reviewable command descriptions using the same command builders used by execution.

`plan_fingerprint()` hashes the material facts and plan: identity, geometry, policy digest, exceptions, acceptance obligations, selected effects, parameters, backend choices, and generated command arguments. `approve_plan()` binds that review. `validate_approved_plan()` detects material changes before continued work. `step_config()` creates operation-local settings without changing the approved base configuration's authority.

`Execution.preflight()` checks authorization and actual dependencies, obtains or retains ownership, establishes current autonomous-test state, and opens the permitted target. `Execution.execute()` dispatches through `run_operation()` to the registry's named handler. It tracks completion separately from whether a command merely ran.

At each relevant boundary, `Execution.gate()` checks the approved plan, fresh device binding, use, operation-specific permission, health and explicitly enabled temperature safeguards. Temperature controls remain off by default; normal health reports still provide observations. Long work also calls `watch_target()` through the runner's monitoring hook. `pin()` verifies the opened block-device descriptor and passes its `/proc/self/fd/...` path to supported native operations; the implementation still rechecks identity because tools may reopen that path.

`Runner.run()` checks the built-in command preservation contract, resolves the program through `SAFE_PATH`, records an argument vector, and starts a private process session with a constrained environment. It does not use shell evaluation. The command contract has explicit grammars for configuration-capable storage utilities; it is an additional guard, not a security sandbox for arbitrary Python code. The workflow constructs commands only through trusted code-owned builders.

`CommandOutputCapture` owns byte-bounded stream capture, incremental UTF-8 decoding and fio terminal-document framing. A malformed final frame cannot promote an earlier progress snapshot to completion. Each command receives a frozen `CommandProvenance` record and an observation identity. Successful version/capability observations are bound to the resolved executable's stat identity; later replacement or path shadowing invalidates that observation before process launch. A version that was not observed remains explicitly unknown, and a synthetic backend is labelled synthetic. Replaying a captured observation retains its original target epoch, times, status and completeness and issues no new command. These records improve auditability without adding repeated version commands to every execution boundary.

`reconcile_native_identity()` and `reconcile_native_geometry()` separate native observations from the discovery I/O loop. They perform no native or sysfs reads themselves. Shared exact-integer validation keeps malformed, Boolean or out-of-range quantities from becoming usable geometry while retaining explicit conflicts between sources.

The completion validators use `dd_transfer_count()` for the transfer count. `dd_completion_text()` only selects lines for display. For fio, `validate_fio_job()` matches the reported name and options against the command. `fio_job_counts()` checks completed bytes, whole KiB, operation counts and errors. Both the initial engine fallback and subsequent reads use these checks. A failed read may have issued a request without returning any data. A pre-transfer fallback must show no issued I/O.

`fio_coverage()` checks the exact read and write obligations for the selected mode. The ledger verifies the range and command against the stage. `merge_ranges()` unions verified intervals, so overlapping work cannot inflate coverage. Device-specific persistence barriers remain separate from bytes accepted by a writer.

## 6. Concurrency, interruption, and evidence

Separate invocations may work on independent eligible devices. `OwnershipSet` acquires nonblocking leases progressively: kernel endpoint, physical path, controller where applicable, canonical unit identity, and the compatible legacy physical key. Aliases contend for the same relevant identity; NVMe namespaces share controller ownership. The legacy `/run/drivecheck` lock namespace is intentional so renamed releases still coordinate.

Leases are local cooperative controls. They cannot stop an unrelated privileged program or another host from accessing shared storage. `Probe.revalidate()` and `collect_target_state()` add current mount, holder, swap, management-endpoint, and process-consumer checks. These observations narrow the race window; they are not an external reservation system. No global disk roster is assumed stable while other devices appear or disappear.

`Runner` supervises commands and `supervised_io()` isolates potentially blocking local operations in child processes. Each supported native backend has a finite actor contract; fio uses explicit single-job thread mode. Unsupported topologies are refused before effects. Ownership descriptors are inherited deliberately, and retained leader/task identities and the supported actor contract govern settlement. Leader exit or closed output pipes alone do not establish quiescence. An uninterruptible kernel task may remain alive after signals; the tool must preserve containment and ownership rather than claim it stopped. Typed target/observation causes cross helper boundaries, and a stalled required observer forwards control to the active workload before settling itself.

The optional inventory launcher has a separate child-adoption contract: subreaper custody, pidfd open/signal/child-wait support, an overall inventory budget and no overlap between fallback attempts. Current-shell Bash/Zsh providers run under the user in a gated child; an already elevated launcher skips user convenience providers. Work delegated by a provider to unrelated services or other hosts is outside this local contract. The launcher does not supply engine target authority.

Interactive Ctrl+C opens or retains a status/pause decision; repeated Ctrl+C must retain the controls. Resume defaults to No, which opens a separate quit question. No/Enter at that quit question returns to Resume without restarting work. Approval questions use the same confirmed-quit path without turning refusal into permission. A stoppable transfer worker can be suspended and resumed as the same worker, preserving progress; a boundary-only metadata operation may finish its current command before presenting the decision. Firmware self-tests are autonomous and cannot be truthfully described as paused merely because host polling pauses. Skip/quit wait for the required worker state, retain missing coverage, and do not roll back partially applied changes. Noninteractive operator interruption cancels without waiting for an impossible prompt. A settled pure native interruption (distinct from operator cancellation) can replay an exact admitted checkpoint through the surface-recovery route. The evidence ledger owns accepted prefix and unique-interval coverage; diagnostic range retests remain observations without qualification credit.

`UI` owns terminal rendering. `EvidenceLog` owns supervised private file I/O. A single EventStream feeds an independently selected optional operator projection and a mandatory internal Debug journal. The shared progress-retention policy controls the human append or settled-display history; the hidden journal never omits a sampled state. Evidence location is checked against target and backing storage; a failed requested audit sink blocks later native work. `_main()` only reports successful log synchronization after close completes. Truncated or malformed machine responses cannot establish the facts that require their complete contents.

`RecoveryJournal` adds optional private snapshots only beside an enabled log. Its bounded schema contains selected settings and historical stage context, tied to stable observed identity/geometry/protection/security and the current policy digest. Supervised reads reject malformed, linked, changed or unsafe files. Supervised atomic publication uses the held off-target parent and follows primary-log synchronization. Auxiliary snapshot errors disable saved recovery without inventing a disk fault; existing log/supervisor failures retain their restrictions. Automatic discovery is limited to the selected directory and recent unfinished records; explicit `--recover PATH` still requires an interactive review. Restoration validates selections into a new `Config`, clears authority and backend observations, preserves current required coverage, and creates no completed-stage ledger. See [run recovery](RUN_RECOVERY.md).

`EvidenceLedger` owns finding, coverage and assessment transitions behind the existing `Execution` entry points. It copies original and closure evidence, rejects closure of another invocation's finding, and rejects unknown coverage categories or nonintegral/invalid bounds. `OutcomeAssessment` captures a frozen decision snapshot. `Execution.finding()`, `resolve_finding()`, `open_findings()`, and `open_notices()` retain their tested call interfaces. `record_thermal_health()` separates a recorded firmware thermal event from an enabled guard interruption; only complete explicit final health can close the former. `runtime_smart_issues_allowed()` recognizes only the exact thermal-only status allowed by the chosen setting. `conclude()` applies safety/media/thermal/path dispositions and then checks requirements and remaining unresolved evidence. `summary()` explains coverage, stages, health changes, final state, disposition, and next action. A normal policy restriction is context, not a repaired fault. Typed admission codes and dispositions control decisions; display text does not grant scope or success. Unknown/untyped findings are conservatively restrictive.

## 7. Extending the tool without adding another decision system

### A display or performance preference

Extend `SETTING_SPECS` for reusable non-authority preferences so CLI defaults/parsing, simple interactive editing, help and the persistence allowlist share the same definition. Keep operation-local effects and conditional multi-field choices explicit. Preferences must remain unable to persist a target, destructive consent, a procedure skip, or an exception. Validate the candidate configuration, including effective step-local settings, before changing the live configuration. Add a test that an invalid combination is rejected before device work and a test that changing a presentation-only value does not grant new effects.

### A company rule or specialist destination

Use the policy schema when the change is a fact or restriction: source and revision, match criteria, required checks, a more restrictive scope, deallocation/removal prohibition, or a manual destination. `validate_policy_document()` rejects unknown fields, executable expressions, and permissive route changes. Policy files can restrict or require evidence; they cannot introduce new native commands, override hard preservation rules, or turn a manual route into generic Linux permission.

Changing a built-in procedure default, EMC/Sun route, protection or security rule needs an explicit source review and code/tests where the current implementation owns that rule. The accepted HP/HPE full-read choice is an operator-supplied workshop default within the common procedure, not a brand-level payload/discard admission ban. Under that contract, metadata and sample effects, an explicit HDD full zero write and eligible SSD opt-in discard pass the same ordinary gates. The erroneous RC5 brand-only full-zero dd hold was corrected at d500212 with focused positive and negative regressions; exact-source and physical qualification remain distinct. See [policy reconciliation](0.9.0/rc5/POLICY-RECONCILIATION.md). SSDs retain the common sample-and-read procedure without a full zero stage. Explicit restrictive policies remain binding. A source-labelled business preference or restriction should not be presented as a universal physical property of every product carrying that brand.

### A newly understood response or diagnostic alternative

Keep the original captured response and its provenance. Add a parser test that preserves units, missing values, exact status, identity, and malformed/contradictory cases. Put classification in the health/diagnostic layer. Add a narrow alternative only when its effects, target binding, command syntax, completion evidence, timeout, and failure handling are established. Preserve the first failure and prove the exact condition the alternative resolves. A generic healthy follow-up must not clear an unrelated problem.

### A new operation or backend

1. Define the operation's effect, prerequisites, parameters, and required evidence in code. Add an `OperationSpec` only for a genuinely new operation; use a backend for an equivalent implementation of an existing one.
2. Implement the exact argument builder and extend `validate_command_contract()` only for those reviewed forms. Explicitly reject dangerous adjacent forms.
3. Add capability checks, tool identity/features, exact bounds/alignment, and the command preview. Do not use an actual write as a capability probe.
4. Implement completion validation, partial-effect handling, target gates, persistence where required, and bounded recovery. Unknown effects must not launch another writer.
5. Update operation tool requirements, selection/dependency logic, approval fingerprint inputs, dispatch, and summaries where applicable. Check preview and execution agree.
6. Add both positive and negative tests: an eligible case really runs, prohibited effects do not reach process launch, missing evidence cannot pass, target replacement and interruption retain containment, and recorded fixtures are not repurposed into invented responses.
7. Run the release suite and actual synthetic previews. Add native disposable-file checks where meaningful. Any new physical transport/protection behavior needs representative hardware qualification before being advertised as supported.

Do not add a model to a broad success allowlist to make a failing case pass. Fix the smallest evidenced observation, capability, or permission rule. If the required operation remains unsupported, improve the diagnostic result and handoff instead.

### Tracing one read fault

1. Start at the approved stage and the exact submitted command. `command_output.py` decodes a bounded transfer count or a single terminal fio job. A zero exit code alone cannot prove an entire range.
2. `surface_recovery.py` binds the fault to the requested endpoint, direction and range. `execution_flow.py` can schedule a bounded recheck only after the original worker settles. A conflicting observation leaves the incident open.
3. `command_builders.recovery_health_query` recognizes the read-only SMART request that produced the health evidence. A matching command only establishes the source. The current observations, identity, activity, health and evidence order still need independent checks.
4. `evidence_ledger.py` checks the original command, replacement reads, accepted intervals and stability evidence. `result_model.py` assesses remaining obligations. Earlier samples and saved settings cannot fill a gap.

[Field geometry and recovery tests](../tests/test_rc10_recovery.py) and [disposable worker tests](../tests/test_rc10_disposable_faults.py) exercise both recovered and unresolved outcomes. Preserve the independent final check when sharing new command parsers.

### Routing commands without a target

`requests.normalize_request` chooses the command. `engine._run_main` validates the arguments and dispatches doctor, job inspection, configuration, step and scenario catalogs to `_run_helper`. A job needs exactly one nonblank ID or path. The systems catalog and policy validator use the policy loader before returning. Neither path starts a device procedure. Keep configuration events and the normal private journal on these paths.

## 8. Structural debt that remains

**RC10 priority.** [Execution](../disktest_core/execution_flow.py) can leave the forward stage loop on an exception, collect terminal diagnostics and still never schedule `post`. Its `post()` can also initiate new investigative reads after sampling health. A late diagnostic gate can then change `outcome.final_health` while the ledger cites the earlier observation. Execution currently requests a summary before [the caller](../disktest_core/engine.py) closes mandatory history. Separate work selection, evidence collection, closure validation and publication in that order. Retain a single command issuer. See the [reproducible counterexample](0.9.0/rc10/CONTINUATION-AUDIT.md#final-health-and-shared-load) and [new completion rules](0.9.0/rc10/README.md#final-health-is-a-completion-requirement).

The former monolithic engine namespace was decomposed into explicit module owners; storage qualification remains inherently complex. A structural test rejects cyclic relative imports and duplicated core owners. A shared runtime remains more important than arbitrary target file lengths.

| Remaining design pressure | Current contract and why it remains |
| --- | --- |
| Execution, Probe, Runner and protocol parsers remain substantial coordinators | They now have separate module ownership. Further extraction needs a concrete responsibility or measured correctness benefit; do not split one operation's custody and evidence across competing coordinators. |
| Mutable aggregate configuration and mixed producer records | Effective operation snapshots are detached and immutable; persistence and approval are explicit projections. Several live aggregate data records still use checked dictionaries. A stricter typed payload must preserve original evidence, units, provenance and reviewed permission. |
| Some backend-specific command preview and independent completion validation remain distinct | Code-owned operation metadata and builders reduce drift, but the second validation of actual effects and observed completion is intentional defense in depth. Do not remove it as duplication. |
| Long-running complete journals and retained command/evidence histories grow with observations | Indexed identity lookup, incremental coverage and detached record publication remove demonstrated repeated history scans/copies. Byte-bounded parsers, queue and excerpt contracts remain. This is not a global constant-memory claim; do not silently truncate a requested complete journal. |
| Explicit compatibility | Known saved settings and documented CLI spellings migrate at external boundaries. The local historical lease name is intentional cross-version coordination. Keep old receipts and unchanged companion bytes. Test and tool filenames carrying a historical release number are evidence identities, not alternate runtime engines. |
| Restart and backend extensions | A saved record prepares a fresh reviewed run; it never resumes an old write or transfers old permission or coverage. Native extensions remain governed by the conditional-scope and physical evidence plan. |

The [RC4 residual audit](0.9.0/rc4/REPORT-AND-PLAN.md) records concrete changes, evidence and remaining qualifications.

## 9. Features deliberately not claimed in 0.9

- **Native unusual-format surface I/O:** native identity/capacity diagnostics can be useful where the ordinary block path is unavailable. A validated `sg` surface reader for unusual formats is not provided. A numeric sector-size match alone does not prove a usable Linux path.
- **Native deallocation alternatives:** no automatic SCSI UNMAP or NVMe DSM fallback after a failed `blkdiscard`; no speculative second mutation after ambiguous effects.
- **Complete PI and encryption qualification:** known observed configuration is bound and preservation is enforced. The script does not verify every end-to-end protection tag path or decode every vendor's security/encryption mechanism.
- **Segmented multi-worker reads:** fio queue depth and supported asynchronous read engines are implemented. Splitting one disk into concurrently managed worker sections is deferred; the fio contract uses one job.
- **Unlimited parallel throughput:** independent jobs coordinate local ownership, but there is no global HBA bandwidth, power, thermal, queue, or admission scheduler. Queue-depth limits do not prove arbitrary numbers of disks are safe for a particular host.
- **External ownership and remote orchestration:** no cross-host persistent reservation manager, automated array lifecycle, SSH execution, or controller reset. Handoff routes are instructions.
- **Automatic crash resume or rollback:** session approvals and exceptions are not reusable across a restart. The settings-recovery sidecar supports a fresh reviewed procedure only; interrupted mutations require new observations and approval, with no imported byte coverage.
- **Universal vintage/media coverage:** optical, tape, SD/MMC, opaque RAID volumes, and all historic transport/tool combinations are not certified by the ordinary local disk procedure.

The [conditional-scope record](0.9.0/CONDITIONAL-SCOPE.md) names the 0.9 decisions for optional new adapters, block-node locking, scheduling and physical automation. The release reports distinguish software validation from the remaining physical/operator/company acceptance work. This distinction is part of the architecture: unsupported facts remain unknown, and useful safe diagnostics do not become an invented qualification pass.

## 10. Release evidence is an explicit interface

`tests/run_suite_08.py` records every executed method, including skips and failed subtests, together with runtime/test/tool/fixture/configuration/template hashes. The release consumes this exact receipt rather than inferring success from a count. The historical harness filename is retained because earlier receipts and workflow tooling identify it; it is not a legacy application entry point. `tools/qualify_software083.py` connects passed method IDs to every physical checklist item and explicitly keeps all physical results unexecuted. The package manifest and extracted-package verifier bind delivered bytes to the committed tree. `tools/assemble_validation.py` combines the required interpreter, CLI, native, profile and package receipts; product publishers preserve exact source/asset identity and immutable releases. Candidate publication remains separate from automatic stable publication on main. See [current qualification status](0.9.0/QUALIFICATION-STATUS.md), the [live requirement map](0.9.0/REQUIREMENT-STATUS.md) and [support scope](SUPPORT_MATRIX.md).


### Canonical event and activity projection

The application parent assigns event IDs (session plus sequence), UTC and monotonic timing. events.EventStream retains the canonical native command lifecycle and byte chunks; transcript.NativeProjection assembles bounded human observations from those same events without changing admission or completion. Both terminal and file consume the same permanent projection. Concise is the procedure timeline; Normal selects relevant command/results by effect and intent; Verbose normalizes every native attempt/result and selected disk evidence facts into readable text; Debug alone preserves exact raw bytes and internal fields. Dialogue presentation and canonical resolution share a decision ID; internal local-I/O attempts and terminal status share an activity ID. A result before the journal closes is distinct from actual journal delivery. Internal actor/evidence outcomes are not authorization or completed operation credit. Schema 1 additions are backward-compatible additive fields; consumers must not assume an exhaustive event kind list.
