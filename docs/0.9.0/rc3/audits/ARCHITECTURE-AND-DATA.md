# RC3 architecture, data and reuse audit

Status: **audit and proposed design; no runtime changes implemented by this document**.
Audit date: **5 December 2026, AEDT**.

## 1. Scope and evidence identity

This audit examined `dev` commit `510379f6a7bea72c06e3ef858600e8952b6e4f15`. Its `disktest.py` is byte-identical to the published RC2 runtime at `78ca6ece36e40464babc7e9bd76958fb7a380866`: SHA-256 `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`. Source links below deliberately use that immutable release commit. The recommendations do not change the RC2 release, validate a physical device, or establish an RC3 release result.

**FACT** means directly observed source or a reproduced result. **INFERENCE** means an architectural consequence supported by those facts, with its limit stated. **PROPOSAL** means work to implement and validate. Priority is implementation order, not a vulnerability severity rating: **P1** should be resolved before an RC3 architecture migration is considered complete; **P2** follows the initial correctness and contract work.

The audit covers data ownership, registries, duplicated responsibility, compatibility boundaries and authoring layout. The companion control/debug audit owns detailed Runner, recovery, exception propagation, custody and event findings. The recommendations here preserve its two authorities: Runner controls launches and worker custody; EvidenceLedger controls evidence completion, closure and assessment. An event stream is a projection of those transitions, not an additional authority.

The existing [architecture guide, section 8](../../../ARCHITECTURE.md#8-structural-debt-that-remains) already acknowledges substantial parts of this debt. RC3 should close concrete instances and add enforceable boundaries, rather than rename that debt or introduce parallel registries.

## 2. Executive assessment

**FACT:** RC2 already centralizes substantial behavior. `OperationSpec` defines 14 operations; `SettingSpec` defines 20 shared settings; seven operation parameters have common parsers. Frozen `TargetContext`, `CommandProvenance` and `OutcomeAssessment` records exist. `RecoveryRoute`/`RecoveryController`, the evidence ledger, bounded command contracts and a strict external policy schema already establish useful separation. The problem is incomplete ownership around these facilities, not an absence of architecture. [Operation registry](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L395-L427); [settings](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10769-L10842); [target/provenance](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L301-L367).

**FACT:** Two small probes demonstrate current inconsistencies without accessing devices: invalid `color` and `self_test` values are rejected by `setting_value()` but accepted by `validate_config()`; `step_config()` returns either the original mutable `Config` or a shallow mutable copy despite describing an immutable view. A separate source inconsistency remains in the HPE platform text: it describes an obsolete blanket payload prohibition. These are useful first RC3 regressions because they are specific and bounded, rather than speculative advantages of a rewrite. Reproduction and limits appear below.

**INFERENCE:** The highest architectural risk is state and contract drift. A setting can be represented in defaults, scalar parsing, cross-field checks, menu application, recovery persistence, approval binding and work-order binding. An operation can be represented in its registry, tool requirements, preview dispatch, execution dispatch and evidence requirements. Those representations have different purposes, but some repeat the same facts without a completeness check. A new field or operation therefore requires a developer to remember several lists.

**PROPOSAL:** Make RC3 a sequence of bounded contract migrations: repair demonstrated inconsistencies; classify all settings and compatibility paths; separate settings from session authority; complete operation/backend interfaces; migrate remaining prose-derived findings; then introduce deterministic modular authoring while retaining a single standard-library Python 3.8 runtime. Do not begin by relocating all 15,653 lines or replacing tested supervision.

### Structural measurements

These measurements were produced with `ast.parse()` and byte/line counts of the exact runtime above. Function counts include explicitly stated scopes; inclusive spans include comments and blank lines. They measure review surface, not complexity, safety, speed or defect count.

| Measurement | Observed value |
| --- | ---: |
| Runtime bytes / physical lines | 921,125 / 15,653 |
| Top-level classes / top-level functions | 49 / 266 |
| All `FunctionDef` nodes, including methods and nested functions | 601 |
| Annotated `Config` / `Device` fields | 76 / 46 |
| `Execution` span / methods | 1,815 lines / 64 |
| `Runner` span / methods | 1,293 lines / 28 |
| `Probe` span / methods | 829 lines / 13 |
| `Runner._run` / `Probe._discover` spans | 682 / 369 lines |

## 3. Existing boundaries to preserve

| Existing facility | What it already provides | RC3 constraint |
| --- | --- | --- |
| `OPERATIONS` and `OPERATION_BY_KEY` | Stable operation keys, effect labels, dependencies, editable parameter names and handler identifiers | Extend this catalog; do not add a competing operation registry. |
| `SETTING_SPECS`, `setting_value`, `add_setting_argument` | Shared CLI/editor/preferences parsing, choices and an explicit persistence allowlist; CLI defaults come from `Config()` | Extend scalar metadata and completeness checks; do not claim every default/choice is presently duplicated. |
| `_default_operation_keys`, `plan_requirements`, `operation_states` | Required evidence remains distinct from selection and tool availability | Shared metadata must not let a skipped/unavailable step erase a requirement. |
| `validate_command_contract` and recovery admission | Code-owned argv/effect restrictions and bounded alternatives | Keep an independently exercised negative boundary even when builders share vocabulary. |
| `TargetContext`, provenance and ledger copying | Target attribution and retained evidence are separated from mutable input objects | Preserve raw evidence, unknown states, target epochs and terminal ownership while strengthening types. |
| `validate_policy_document` | External policy is strict data with restrictive effects, not arbitrary executable commands | Authoring catalogs may move; user-loaded policy cannot acquire Python, shell, callback or command-builder authority. |
| Preferences / recovery settings / qualification reports | Different schemas and meanings | Do not collapse them into one generic “save state” serializer. Saved settings confer no coverage or approval. |

Source: [required/selected operations](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10134-L10283), [command contracts](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L922-L1110), [policy validation](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9274-L9376), [preferences boundary](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10984-L11022). The repository's [development contract](../../../../CONTRIBUTING.md) and [agent instructions](../../../../AGENTS.md) require the deployment and authority boundaries above.

## 4. Prioritized findings

### ARCH-01 — P1: complete scalar validation from the existing setting schema

**FACT.** `SettingSpec` carries name, label, kind, choices, help and persistence. `setting_value()` and `parameter_value()` enforce scalar constraints, while `validate_config()` independently repeats several choices and bounds. Repeated examples include retries 0–5, watcher interval 1–60 seconds, read depth 0–64 and scratch minimum 32 MiB. `self_test` and `color` are absent from `validate_config()`'s choice checks. Defaults in `add_setting_argument()` already come from `Config()`; another default registry would worsen the design. [Schema/parser](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10771-L10897); [parameter parser](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L11025-L11046); [configuration validation](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14794-L14865).

**FACT, reproduced:**

| Candidate | `setting_value(name, value)` | `validate_config(replace(Config(), ...))` |
| --- | --- | --- |
| `color="invalid"` | Rejects | Accepts |
| `self_test="invalid"` | Rejects | Accepts |
| `input_mode="invalid"` | Rejects | Rejects |
| `retries=6` | Rejects | Rejects |

**INFERENCE.** Programmatic/internal construction has a weaker scalar boundary than CLI/editor/preferences input. This is not evidence that the public CLI accepts these invalid choices: its shared parser rejects them. The present mismatch makes later internal callers and migrations easier to implement incorrectly.

**PROPOSAL.** Introduce a code-owned `ValueSpec` used by both settings and operation parameters. It defines canonical type, accepted input forms, numeric bounds/units, choices and zero/automatic meaning. Retain a single canonical default source. Distinguish `parse_input()` from `validate_canonical()` so JSON booleans, numeric strings, exact integer byte counts and `None`/zero thermal meanings are not accidentally normalized into the wrong state. `validate_config()` should invoke scalar validation for every registered setting, then perform the genuinely relational checks: psync/depth, device-sector sample size, effective step parameters and mutually exclusive destinations/options.

Do not try to encode all cross-field behavior in an expression language. Keep relational checks as named ordinary functions. Help text may format the code-owned limits rather than repeat literal values. Apply a setting through one service that returns the new settings and invalidation effects; keep UI synchronization explicit, rather than installing arbitrary callbacks in a data file.

**Acceptance:** invalid canonical values are rejected through every supported constructor/loader/editor path; valid boundaries remain accepted; boolean-as-number, infinity/NaN, integer precision, automatic/off distinctions, psync constraints and inherited per-step scratch settings retain their current meaning. Adding a setting without an owner, persistence classification and approval/work-order materiality classification must fail a completeness test.

### ARCH-02 — P1: separate operator settings from runtime authority and discovered state

**FACT.** `Config` mixes operator selections, expected identity, approval flags/digests, exception activation, mutable tool/backend snapshots, output options and lifecycle state. It also receives undeclared attributes such as `_report_preflight`, `_target_session_id` and `_next_log_directory`. `step_config()` describes an immutable preference view but returns the same object when no override exists, and a shallow `dataclasses.replace()` otherwise. Its copies share mutable backend and exception-activation dictionaries. [Config](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L215-L298); [step view](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L11049-L11057); [report state](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12189-L12202); [session state](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15177-L15234).

**FACT.** Approval, exception binding and work-order scope separately enumerate material fields. Their differences are partly intentional: a display preference need not reauthorize a workload, and a changed work-order confirmation is not the same as a changed exact command. The relevant lists are nevertheless manually maintained in `_exception_binding()`, `plan_fingerprint()` and `job_scope()`. [Exception binding](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8927-L8944); [plan binding](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10290-L10339); [work-order scope](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10759-L10766).

**INFERENCE.** The broad record and shallow “views” make ownership implicit. A future backend could accidentally mutate a session field through an operation config. This audit did not demonstrate an authorization bypass. Freezing only the outer dataclass would also be insufficient because nested lists/dicts remain mutable.

**PROPOSAL.** Migrate toward these distinct records, preserving current public construction temporarily through a narrow adapter:

| Proposed record | Owns | Explicitly excludes |
| --- | --- | --- |
| `RunSettings` | Validated operator choices and immutable per-step overrides | Approval, evidence, live tools and output handles |
| `TargetSelection` | Requested device and expected identity assertions | Observed identity or proof that a target is safe |
| `ToolSnapshot` | Captured availability, executable identity, versions, features and selected backends | User authorization |
| `SessionAuthority` | Reviewed plan binding, current attestations and exception activation | Persistence into preferences/recovery |
| `SessionState` | Session ID, report/log destination state and current phase | Qualification evidence authority |
| `EffectiveOperationSettings` | Only the settings a named operation needs, with inherited values already resolved | A writable reference to the whole `Config` |

Use immutable tuples/frozen nested records where identity or approval relies on them. A mutable coordinator can own handles and transitions explicitly. Define named projections for plan binding, work-order binding and preference/recovery serialization; share field classification, but retain different projection semantics. Changing an unclassified setting must fail construction/development validation rather than silently omit it from approval material.

**Acceptance:** modifying an effective operation's nested values cannot change its parent settings or authority; no override and override paths have the same immutability contract; every material edit invalidates the correct approval/attestation; display-only edits preserve their documented behavior; a new target starts with fresh authority; saving/restoring settings cannot reconstruct an approval capability.

### ARCH-03 — P1: complete operation contracts without combining permission and completion

**FACT.** `OPERATIONS` already owns operation identity, effect, dependencies and parameter names. The same keys also appear in `operation_tools()`, `step_command_rows()`, `stage_description()`, profile selection and execution methods. `operation_tools()` silently returns an empty set for an unknown key; `stage_description()` falls back to `step.title`. Those defaults are useful only if unknown/virtual operations are explicit. The registry does not include the virtual `preflight` and `inventory` preview stages. [Registry](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L395-L427); [preview dispatch](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10014-L10131); [tools/states](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10185-L10283); [descriptions](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10436-L10458).

**INFERENCE.** Adding a registry row alone does not establish a complete executable operation. Missing metadata can be hidden by fallback behavior. This is a development completeness risk, not proof of a currently missing operation or different executed argv.

**PROPOSAL.** Evolve the existing registry into a validated `OperationDefinition`: metadata plus code-owned identifiers for its parameter set, tool resolver, preview builder, runtime handler and evidence contract. The identifiers resolve through a closed set of ordinary functions/interfaces, never external executable expressions. Use a separate explicit `PreviewStageDefinition` for virtual stages rather than pretending inventory collection is a destructive backend.

Define `OperationPlan` as the immutable evaluated operation: selected state, independently computed requirements, effect, dependencies, effective settings and reviewed command templates/conditions. The same plan feeds rendering and execution. Exact runtime targets may only exist after scratch discovery or descriptor pinning, so distinguish a reviewed `CommandTemplate` and binding rule from a `BoundCommand`; do not claim a placeholder path is already the final argv. Runner must validate the bound target, command contract and approval immediately before launch. Keep the independently tested argv/effect validator even if it shares a vocabulary table with builders.

The existing NVMe compatibility vocabulary appears both in the recovery syntax adapter and command validation. It may become one declarative spelling table, but allowed-option/effect checks must remain independently tested. Deduplicating a string table must not make the safety validator approve whatever the builder happens to emit. [Adapter](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4403-L4440); [NVMe contract](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L980-L1039).

There is also a smaller concrete duplication to remove first: `snapshot_tool_availability()` names preferred/alternative pairs for read, mkfs, refresh and kernel collection, and `backend_notes()` repeats those same pairs to explain them. One code-owned `BackendChoiceSpec` can hold those names and their descriptive metadata, while selection and capability validation remain explicit functions. This is a justified reuse opportunity, unlike combining materially different worker custody models. [Selection pairs](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8264-L8274); [explanation pairs](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8330-L8341).

**Acceptance:** each executable operation has exactly one complete definition; unresolved handler/tool/evidence IDs and dependency cycles fail startup/build validation; virtual stages are classified explicitly; selected, required, blocked and unsupported states remain distinguishable; preview-versus-execution golden tests preserve argv, effects, conditions and exact byte ranges; adversarial malformed commands remain rejected independently of builder tests.

### ARCH-04 — P1: repair stale policy text and give policy data a reviewable owner

**FACT.** `POLICY_SOURCES["project"]` says HP/HPE full read is the default and zeroing is optional unless required. `PLATFORMS["hp-proliant"]` still states, “The project no-payload-write restriction is not bypassed by selecting this route.” `_default_operation_keys()` permits HPE payload sampling and deliberate full-write selection. The retained workload regression explicitly explains that 0.8.5 removed the mistaken HPE payload prohibition. This is a current contradictory message, not merely a hypothetical data drift. [Catalog](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L9163-L9195); [selection](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L10134-L10163); [frozen workload test](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tests/test_ux_audit.py#L205-L225).

**PROPOSAL.** Repair that text in a focused behavior/documentation commit with a routing-output regression. Then give built-in platform entries typed fields for source references, local permission constraints, acceptance requirements and station guidance. Generate generic constraint wording from the evaluated rule where possible. Preserve specialist procedural text as reviewed prose; do not parse it to grant permission or pretend historical vendor sources form a current compatibility database.

Catalog authoring may move into validated development data that is embedded in the generated file. Ordinary execution must not load an editable catalog from an installation directory or network. A built-in rule update remains a reviewed release unless it belongs to the existing restrictive external-policy schema.

**Acceptance:** every catalog source reference resolves; catalog records have valid shape and bounded text; policy output agrees with evaluated permission/required coverage for HPE and the existing restricted routes; historical/unverified source status remains visible; a changed advisory string never changes command authority.

### ARCH-05 — P1/P2: replace accidental compatibility with explicit contracts

**FACT.** `_validated_recovery_settings()` ties an RC1-to-RC2 exception to the exact program `VERSION`, while accepting the current version and a separately enumerated 0.8.5 settings shape. `offer_session_recovery()` repeats the version-specific presentation branch. A plain VERSION bump to RC3 will therefore stop admitting RC2 settings unless migration/rejection is deliberately reviewed. That is safe rejection, but it is also a release requirement easy to overlook. [Loader](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L2264-L2311); [migration message](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15020-L15037).

**PROPOSAL.** Use a closed, reviewed migration table keyed by document schema, settings semantics revision and producing-version range/exact versions where necessary. A schema number alone is insufficient when retry or safety semantics change. Each entry returns canonical selections plus a human explanation; it cannot return authority, coverage or resumed offsets. Preserve existing known-version decisions in characterization tests, explicitly decide RC2-to-RC3 behavior, and reject unknown future inputs. Do not silently broaden acceptance to every `0.9.*` string.

| Compatibility path | Recommended disposition | Evidence and deletion condition |
| --- | --- | --- |
| `/run/drivecheck` and compatible legacy lock key | **Retain** | Old and renamed processes must contend for ownership. Removing it can create independent locks on one physical device. [Ownership](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6333-L6389). |
| Proven NVMe syntax / lsblk column alternatives and native response aliases | **Retain supported, evidence-triggered cases** | These support host/device heterogeneity, not an obsolete Python API. Remove only with a stated native-tool support decision and fixtures showing the lost capability. [NVMe adapter](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L4403-L4453); [lsblk](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L7615-L7714). |
| `--audit-output full/compact` | **Explicit public alias policy** | Current CLI advertises it and normalizes to debug/readable. Either retain one input-only adapter or document its removal in RC3; do not keep legacy labels throughout domain logic. [CLI](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14773-L14785); [normalization](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L15280-L15298). |
| `legacy_outcome_disposition()` | **Migrate internal callers, then isolate/delete** | Live procedures set canonical assessment, but fallback still interprets old text. Constructors/fixtures must provide canonical disposition first; unknown state must remain failure/incomplete, never inferred PASS. [Outcome adapter](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L490-L537). |
| `_scoped_legacy_reason()` | **Migrate producer by producer** | It currently scopes exact historical prose and keeps unknown hazards restrictive. Replace each producer with `AdmissionFinding`; deleting the adapter first could lose or alter required restrictions. [Admission migration](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8850-L8924). |
| `command_failure_kind()` | **Keep until live consumers migrate** | Despite its compatibility description, production callers still use its primary category, including `investigate_range()`. Move eligibility to typed multi-cause evidence before removing it. [Helper](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1155-L1186); [live use](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14056-L14067). |
| `globals()` existence tests around mandatory functions | **Remove through explicit dependency contracts** | `Device.identity`, optional SMART security comparison and `Execution` gates have definition-presence fallbacks. Ordinary import completes definitions before running the application. Determine fixture dependencies, require interfaces directly, and fail closed on missing dependencies; do not retain silent weaker modes for partially constructed objects. [Identity](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L195-L205); [security comparison](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L6868-L6880); [Execution](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12460-L12471). |
| Python 3.8 compatibility | **Retain** | It is a documented product contract. Actual execution under 3.8 is the gate; a newer interpreter or grammar parser does not substitute. [Contributing](../../../../CONTRIBUTING.md#run-the-software-suite). |

**Limit:** this audit does not establish that every compatibility helper is unused. The table explicitly avoids equating the word “legacy” with dead code. Dependency-presence fallbacks are an architectural risk; no production bypass is claimed from their existence alone.

### ARCH-06 — P2: finish typed observations and producer-owned finding codes

**FACT.** `Device` contains mutable nested health, geometry, capacity, protection and security dictionaries alongside typed admission findings; `Outcome` still exposes lists/dicts. The evidence ledger already copies retained evidence and frozen provenance exists. `scope_admission_findings()` and `admission_findings()` still derive some semantics from prose and synthesize a hash-based restrictive code for unknown reasons. [Device](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L148-L212); [Outcome/ledger](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L430-L459); [admission](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8882-L8924).

**PROPOSAL.** Introduce protocol-specific validated observation records incrementally: exact units, source command/provenance, observation time, target epoch and availability state. Use explicit unknown/unavailable/malformed states; do not flatten them into false or zero. Give each new finding a stable code/category/scope at its producer. Keep original source text/raw records separately for audit, and retain cause-specific ledger transitions. A shared interface can expose common health facts without pretending ATA, SCSI and NVMe have identical semantics.

**Acceptance:** changed display wording cannot alter gating or closure; missing/invalid numeric fields retain their restrictive semantics; observations from different target epochs or intervals cannot merge merely because their text matches; old raw records and command identity survive conversion; every migrated finding has both an eligible control and a disqualifying control.

## 5. What belongs in data, constants and ordinary code

“Avoid hardcoding” should mean removing repeated or unowned policy facts, not replacing readable code with a general configuration language.

| Item | Current example | Proposed owner |
| --- | --- | --- |
| Unit/protocol invariants | `MIB`, `GIB`, exact byte/integer constraints, native field/option spellings | Named code constants and protocol adapters; not operator-editable defaults. |
| Scalar setting contract | Retry, queue depth, polling and scratch bounds | `ValueSpec`, shared by parsing, canonical validation and explanatory labels. |
| Product policy with units | Automatic self-test minimum 14,400 s, ceiling 604,800 s, 1.5× estimate plus 1,800 s | Named `SelfTestWaitPolicy` constants/record, preserving exact integer rounding and explicit overrides. |
| Workshop guard policy | Automatic HDD 55 °C / SSD 70 °C, tightened by lower device trip threshold | Reviewed `TemperaturePolicy` record with source/meaning; maintain off/auto/explicit distinction. |
| Safety/resource bound | Recovery `min(16, 8 × retries)`, parser/document/capture maxima | Named, versioned code-owned policy; a change requires explicit semantic review and tests. |
| Route/advisory catalog | `PLATFORMS`, source references and station guidance | Validated authoring data embedded in the artifact; external updates remain restricted to the existing policy schema. |
| Execution and containment | Identity revalidation, approval, ownership, argv validation, cleanup and ledger transitions | Ordinary typed functions/classes with explicit effects and tests. |
| Synthetic scenarios | `SCENARIOS`, `SimRunner`, `SimProbe` | Separate authoring module, still embedded where the self-contained simulator contract requires it. |

Source examples: [wait policy](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8227-L8235), [thermal policy](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L8351-L8379), [recovery budget](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L1320-L1342), [simulation boundary](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L14245-L14363).

No performance improvement is claimed from moving these literals or splitting files. Any optimization must identify repeated parsing, copying, rendering or observation work in a measured path and retain safety-required revalidation. Caching a target/permission check merely because it is expensive is not an acceptable refactor.

## 6. Proposed target decomposition and interfaces

There are no existing Python import cycles to report: the runtime is one file. There are behavioral back-references. `Execution` installs `resume_guard` and `watch_target` methods into Runner; those callbacks carry orchestration dependencies into supervision. The control audit proposes a typed `ControlMailbox`/`InteractionPort` and owned launch receipt, while retaining custody/evidence checks together until their adversarial tests pass. [Current wiring](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/disktest.py#L12455-L12471).

The following are proposed **authoring modules**, not runtime package-install requirements. Group by responsibility; avoid one file per dataclass or a generic `utils.py` full of unrelated policy.

| Authoring unit | Owns | Dependency rule |
| --- | --- | --- |
| `model.py` | Immutable IDs, target/provenance, canonical settings and observation value types | Standard library only; no UI, process launching or file I/O |
| `settings.py` | Value/setting specs, input normalization, named materiality/serialization projections | Model; no authority creation |
| `catalog.py` | Validated built-in route/source/operation descriptors | Model; no arbitrary executable extensions |
| `policy.py` | Admission, restrictive site policy and required evidence derivation | Model/settings/catalog; no renderer or subprocess |
| `commands.py` | Code-owned argv builders, binding and independent command/effect contracts | Model/settings; no launch authority |
| `planning.py` | Evaluated operation states, dependencies, immutable plans and approval material | Policy/commands/model; no UI |
| `observations/` | ATA/SCSI/NVMe and kernel decoding, typed observation conversion | Model; I/O through an explicit executor port |
| `evidence.py` | Ledger and canonical assessment; qualification projection | Model and owned observation/provenance contracts |
| `supervision.py` | Runner, worker custody, guarded I/O and process accounting | Commands/model; typed control/observation ports |
| `recovery.py` | Recovery route admission, reservations, dispatch receipts and bounded alternatives | Model/commands/executor port; no independent launch path |
| `operations.py` | Existing Execution coordinator and bounded operation backends during migration | Plans, authority, Runner/ports and ledger |
| `presentation.py` | UI, prompts, detail filtering and event presentation | Read-only views; no interpretation of prose into approval/outcome |
| `persistence.py` | Separate preferences/recovery/qualification schemas and guarded destinations | Model and guarded-I/O port; no restored authority |
| `simulation.py` / `cli.py` | Synthetic adapters / composition root and entrypoint | Composition wires concrete implementations; domain modules do not import CLI |

### Interface rules

1. `evaluate_plan(target, settings, tools, policy)` returns a validated immutable `OperationPlan` collection plus separately derived evidence requirements. It has no side effects.
2. `review_plan(...)` may create a session-only approval binding; a data loader never can. Every effect rechecks that binding against the current target/session.
3. `bind_command(template, target_context, pinned_resources)` returns a `BoundCommand` whose effect and argv are independently validated by Runner before launch. Binding cannot add an unreviewed operation or loosen a target constraint.
4. `Runner.dispatch(bound_command, context)` returns the control audit's owned `LaunchReceipt`/`DispatchTicket` and eventually a terminal result. Recovery accounting uses that receipt instead of inferring dispatch from history length.
5. `EvidenceLedger.record_terminal(...)` consumes owned results and typed evidence; operation return values, preview text or event messages cannot grant coverage.
6. `EventSink.emit(event)` receives an immutable versioned envelope with session/target epoch, command/route IDs, phase/reason, bounded payload and time. It reports drop/write errors explicitly. Rendering/logging is a projection and cannot trigger commands or close findings.
7. Ports are code-owned interfaces, not a plugin callback API. Typed callbacks may remain where they express a legitimate observer/interaction dependency. Remove hidden mutation and ambiguous ownership, not callbacks or exceptions as language features.

### Deterministic one-file build

**PROPOSAL, after contract extraction:** author normal development modules and generate the supported `disktest.py` from a fixed reviewed manifest using standard-library tooling. The generated runtime must execute directly with Python 3.8, find all built-in data and simulation support inside itself, and require no source package, installer, database, daemon or network. Preserve the existing distribution contract and independent Adaptive LSBLK bytes.

The build needs explicit constraints, not a concatenation script that happens to work: a topological module order; a small supported internal-import form; rejection of wildcards, unresolved internal references and duplicate top-level names; deliberate consolidation of `__future__`/standard-library imports; a single final entrypoint; and no nontrivial module-import effects. If modules use a flattened generated namespace, reject unhandled aliases/qualified internal references rather than silently rewriting semantics. Keep readable source boundaries and a sidecar source map for traceback/source review. A build receipt binds all authored inputs, manifest and generator to the artifact hash; do not embed a self-referential final hash.

Run the same contract tests against imported authored modules and the generated artifact. Compare plans, canonical assessments, migration results and representative terminal outputs exactly, apart from declared source-location differences. Rebuild twice in separate directories and compare bytes. The generated artifact, not just its authoring package, receives the real Python 3.8 and release-package gates.

This build design needs its own ADR and proof before becoming the development default. Start with coherent components inside the current file if that lets ownership and regression work land sooner. File splitting is not a prerequisite for repairing ARCH-01 through ARCH-05.

## 7. Migration sequence, tests and stop conditions

| Increment | Deliverable | Focused acceptance evidence | Stop condition |
| --- | --- | --- | --- |
| A: characterize defects | Regression cases for scalar drift, mutable step views, stale HPE output and current migration decisions | Exact RC2 failing witnesses plus valid controls; synthetic/import-only | Any test needs a physical target to show these architectural facts |
| B: unify scalar contracts | `ValueSpec`, complete canonical scalar validation, one default source, explicit field classification | CLI/editor/preferences/recovery/internal parity; boundary values and cross-field controls | Changed default, unit, automatic/off meaning or persisted authority |
| C: separate state ownership | New records and explicit adapters; immutable effective settings; declared session fields | Mutation-isolation tests, all material edits invalidating correct bindings, target-change tests | Loss of approval invalidation or a loader constructing authority |
| D: complete operation interfaces | Existing registry extended; explicit virtual stages; plan/binding contracts | Registry coverage and DAG checks, exact preview/execute workloads, malicious argv negatives | Required coverage disappears when selection/tools change |
| E: migrate compatibility/findings | Reviewed schema migration table; typed producers; staged shim deletion | Historical shape/unknown-version matrix; text changes do not change outcomes; all-causes controls | Unknown becomes safe, old coverage/authority restored, or live consumer still needs removed shim |
| F: extract/build | Stable modules, deterministic artifact/source map and updated tooling | Module/artifact differential tests, reproducible bytes, real Python 3.8, extracted-package validation | Artifact depends on source checkout or differs semantically from tested modules |
| G: qualify candidate | Exact new source, current docs/captures and release receipts | Required source-bound suites and UI/native-file/package gates; separately retained hardware/operator status | Historical RC2 receipts presented as RC3 evidence or an unperformed gate represented as passed |

Each increment should contain small commits stating the concrete problem, invariant preserved, behavior changed, tests and remaining uncertainty. Do not mix a module move, a new policy default and a cleanup semantics change in one commit. Keep adapters short-lived with a named consumer list and removal test; do not remove a test solely because it exposes an inconvenient boundary. Maintain the live recovery checkpoint after integration so a new chat can identify the exact source, unfinished increment and failing gates.

## 8. Audit probes and limitations

The following import-only reproduction uses no device, native command, network access or privileged operation. It was run against the exact hash in section 1. It is an audit observation, not a full-suite receipt or a substitute for a committed regression during implementation.

```python
import dataclasses
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("rc3_architecture_audit", "disktest.py")
dc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = dc
spec.loader.exec_module(dc)

for name, value in (("color", "invalid"), ("self_test", "invalid"),
                    ("input_mode", "invalid"), ("retries", 6)):
    candidate = dataclasses.replace(dc.Config(), **{name: value})
    for check in (lambda: dc.setting_value(name, value),
                  lambda: dc.validate_config(candidate)):
        try:
            check()
            print(name, "accepted")
        except dc.CheckError:
            print(name, "rejected")

base = dc.Config(step_parameters={"read": {"read_depth": 1}},
                 command_backends={"read": "dd"})
view = dc.step_config(base, "read")
assert view is not base
assert not view.__dataclass_params__.frozen
assert dc.step_config(base, "zero") is base
assert view.command_backends is base.command_backends
assert view._exception_activation is base._exception_activation
```

Observed printed results, in parser/whole-config order: color rejected/accepted; self_test rejected/accepted; input_mode rejected/rejected; retries rejected/rejected. All five view assertions completed. The paired rejected cases verify that the probe actually traverses validation rather than bypassing it wholesale.

This audit did not benchmark runtime performance, prove an exploitable authorization bypass, establish every helper's external callers, execute physical media, or replace the existing software qualification. Those limits do not prevent the demonstrated fixes or the proposed interface work. They do prevent claiming that a large rewrite is inherently safer, faster, or ready to release.
