# RC5 execution plan — from candidate to 1.0-ready foundation

> **Historical status — 9 December 2026 (AEDT).** [RC5 is published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.5) at `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`.
> The original content below retains its dated review, planning and design scope; pending/current status wording describes that checkpoint.
> Current work: [RC6 status](../rc6/STATUS.md) and [RC6 plan](../rc6/PLAN.md).

**Current closeout — 8 December 2026:** See the [integrated RC5 review](RC5-CLOSEOUT-20261208.md)
and [retained exact evidence](receipts/qualification-7e0b6d4/README.md).
Integrated software, screen/requirement/delivery review is complete within
its declared scope. Current actions are reviewed register seal, exact
sealed-source validation and immutable candidate publication/verification.
The following earlier stage/status text retains historical source and
accepted design/qualification contracts; its earlier open software items
are superseded by the current [completion register](completion-register.csv).
Stable hardware/operator/company/design acceptance remains external.

---

**Current scope (7 December 2026 AEDT):** this is the accepted work-package and
gate contract. Implementation has begun and the intake-era first steps are
historical. Use [COMPLETION-PLAN.md](COMPLETION-PLAN.md),
[completion-register.csv](completion-register.csv) and [TEST-PLAN.md](TEST-PLAN.md)
for actual progress, remaining work and finite execution order. Passing software
CI does not close unimplemented acceptance; all release-readiness gates remain
open pending explicit gate-specific review.

**Current first M1 slice:** [policy reconciliation](POLICY-RECONCILIATION.md)
corrects the earlier HP/HPE permission classification. The accepted default
full read and gated selected/required HDD zero were already clarified on
4 December; the later RC5 brand-only veto is an uncorrected software regression
under R5-FIO-24/DT090-013. Its tests/catalog/captures need correction before
broader refactoring. Actual target approval and physical acceptance stay open.

~~~mermaid
flowchart TD
    A["WP00 baseline and contracts"] --> B["WP01 proven event / output defects"]
    B --> C["WP02 request and data ownership"]
    C --> D["WP03 common startup"]
    C --> E["WP04 execution / custody owners"]
    D --> F["WP05 UX and view contracts"]
    E --> F
    C --> G["WP06 delivery / installer"]
    F --> H["WP07 compatibility matrix"]
    G --> H
    E --> I["WP08 correctness and performance"]
    H --> I
    I --> J["WP09 tutorials and full capture"]
    J --> K["WP10 freeze and publish RC5"]
    K --> L["WP11 external / stable readiness"]
~~~

WP07 availability/provisioning and fixture/matrix catalogs can start early. Keep one coherent source owner per increment. Do not expand mutation features or support a new backend while reproduced output/authority/custody contracts are red. Every work package has a concrete test/receipt, bounded status, explanation of changed behavior and migration, and a committed checkpoint with next action.

Use [work-items.csv](work-items.csv), [fio-capabilities.csv](fio-capabilities.csv), [FIXTURE-MATRIX.md](FIXTURE-MATRIX.md) and [traceability.csv](traceability.csv) as the acceptance ledger. The fio amendment adds 24 explicit backend controls and reproduced F19 without replacing the original 51 work items. The fixture checkpoint adds 11 related acceptance items and runnable synthetic cases; the separate partition-specific disclosure must be demonstrated, not inferred from the generic erase warning. These registers overlap and are not additive measures of independent features. Preserve all 129 original requirements, 22 historical RC3 findings, 14 amendment decisions and seven RC4 work packages. Their historical states describe prior source, not newly passed RC5 requirements. The intentional amendments supersede conflicting defaults/portability requirements without erasing earlier work. Add new issues by stable ID with source, closure and evidence.

## Work packages

### WP00 — Freeze and recover the development baseline

- Verify actual dev head/tree/status, candidate tag/branch/assets, CI runs, receipts, companion identity and automatic main stable route. Start with the clean intake and this plan's remote commits; preserve intervening user changes.
- Carry the 6e165a4 lifecycle fix forward, retain the immutable RC4 baseline and corrected dev runtime binding. Keep the red first-label/sequence/machine-output observations.
- In the **implementation session**, deliberately introduce 0.9.0-rc.5 (single version authority), known reader/migration semantics and release skeleton. Preserve RC4 versioned evidence; do not reuse its tag. Do not create a publication branch until frozen source is ready.
- Read [AGENTS](../../../AGENTS.md) and [CONTRIBUTING](../../../CONTRIBUTING.md); compare requirement map and ledger. Establish one repository-owned acceptance record per new requirement and source-bound checkpoints. Keep earlier failing receipts.

**Acceptance R5-G0:** exact initial Git/source identities, planned version/schema/aliases/scope and all traceability IDs verified. No runtime work implied by planning commit. Start WP01 next.

### WP01 — Repair observed event, log and machine-output contracts (first coding gate)

Implement these narrowly before broader restructuring:

1. Red/positive F01: actual protected isolated journal open with debug stdout and debug file. Assert exact common event IDs/payload/sequence, one open event in both sinks, no replay duplication, declared post-close receipt. Repeat each log level, none, segment changes, open/close/sink failure and multiple target epochs. Child writer has no application sequencing authority. Backing/owner guard and sync precede work.
2. F02/F03: one owned invocation context/early output selection; invalid preferences/flag/path, missing control TTY, contradictory options, EOF/Ctrl+C/rejected target, bootstrap/permission failures. Explicit valid JSONL never emits prose to stdout; machine errors parseable or documented empty stdout/nonzero stderr. Freeze representation; test human setting/recovery change to debug, initial valid separate foreground TTY, no-control refusal and continued human prompt visibility.
3. F04: one typed doctor report event regardless of destination/level; fix stale internal readable alias. Actual doctor JSON document parses in concise/normal/verbose with/without file, same host facts; incompatible --json/--output debug rejects before work. No target access or automatic installation.
4. F05/F08: declare command/event schema with exact fields, native bytes once (non-UTF-8/control/fragmented output, separate streams and reconstruction), typed dialogue/decision/operation/assessment/internal I/O, structured stop and cleanup. Resolved executable/version/argv/input as applicable, timestamps/flags and material fields in complete human/debug. Fix redundant manual message producers incrementally; preserve RC4's one command-start/terminal fix. Test quiet/summary decisions independently of event capture.
5. Default log for meaningful operations, demonstration/helper policy, safe none/path/selection and migrations as in [design §4](DESIGN.md#43-default-recording-and-segments). Protected invocation across early rejection, target reselection, settled segments and optional report. Required sink failure holds later work, settles actors and reports retained scope.

**Acceptance R5-G1:** red probes converted to independent positive regressions with actual protected file and processes; all 40 baseline mode cases plus error/dialogue paths; strict JSONL/document parsing, exact native hash/closure, meaningful verbose semantic equality, no missing/repeated lifecycle or dishonest completeness, unchanged storage outcomes. Existing custody/result positive and negative controls remain.

### WP02 — Canonical data, request, settings and ownership

- Introduce explicit invocation/preferences/procedure/target/observed-state/attestation/session types behind existing callers. Replace the 81-field copied effective view with narrow immutable selections; separate live resources and authority. Verify material fields, units, fingerprints, exception scope and independent validation. No parallel Config authority.
- Consolidate aliases and parsing in one request boundary; reuse typed setting/operation definitions for defaults, choices, validation, UI/help/CLI/schema, persistence/migration and material effect identification. Distinguish site restrictions, code-owned effects, preferences and observations.
- Record deliberate breaking changes and migrations. Remove proven dead state/helpers/obsolete internal modes and duplicate adapters after moving actual consumers; keep legitimate old settings readers, useful public aliases and local lease interoperability.
- Extract host/platform capability interface distinct from intended-site system. Preserve acyclic pure components; no unqualified native operations.
- Add target-free config show/validate and supported configuration/template discovery. Verify path/ownership and selection origin/precedence; preserve absent vs unknown, explicit log none/level. No executable config.

**Acceptance R5-G2:** one request/settings owner through CLI, preferences/recovery and UI; roundtrip selections, material fingerprints, prior defaults/results except reviewed changes; no scope mismatch, known old migrations and unknown-version rejection. Acyclic imports; legacy removals documented; unsupported OS/feature explicit.

### WP03 — Common startup/advisory inventory and device selection

- Implement [inventory contract](DESIGN.md#5-startup-advisory-inventory-and-authoritative-selection) through common bootstrap/context. Auto human bare wizard, adaptive if qualified available → trusted stock → bounded basic, explicit custom/none. Default 5-second route deadline and shared total/cleanup contract. Installed/source/pyz/venv/shell routes share options; migrate old explicit-only config, distinguish explicit opt-out.
- Keep companion byte-exact; external/current-shell config retained only in deliberate ordinary-user route. No arbitrary elevated provider or implicit install. Require actual settled activity before fallback, skip helpers/script routes by default, preserve stdin/exit/streams. Output/attempt/trust/custody/cancel facts in same invocation evidence.
- Maintain authoritative selector and fresh target comparison. Filter/paging (>12 rows), refresh/reselection and missing/older lsblk capability. Bounded list; no default physical target, including representative simulation. Existing partition/data/layout warnings and active/system/unknown hard holds remain distinct.

**Acceptance R5-G3:** adaptive→stock→basic and custom→settled fallback, none launches no advisory command, missing/unavailable, 5 s default/custom boundaries, actual settlement/cancellation/TERM/HUP/EOF/terminal loss, recursive/missing config and user/system trust. No next provider with unknown activity, machine stdout pollution or consumed wizard input; no authority from advisory table. Independent safe helper/fixture processes and stock inventory observation.

### WP04 — Decompose command execution, discovery, ledger and operation ownership

**First backend correction:** after F01–F04, implement the narrowly proven F19 false hold for actual fio diagnostic-prefix-plus-JSON engine initialization rejection, under the unchanged complete zero-I/O, no-conflicting-cause, target/actor/evidence and authorized read-only recovery gates. Red and positive real regular-file controls plus mixed-fault/partial/unknown-actor negative controls are mandatory. See [fio/backend audit](FIO-AND-CAPABILITY-STRATEGY.md#3-new-f19-a-real-fallback-opportunity-is-currently-missed).


Apply the [owner map](DESIGN.md#2-proposed-dependency-and-ownership-model) incrementally. Narrow 698-line Runner._run, 410-line engine._run_main, 376-line Probe._discover, 300-line supervised_io mixed-phase functions. Decompose Execution and health/protocol parsing. Share native/sim lifecycle, capture, capability identity, internal I/O, typed errors and session state; preserve distinct platform actor strategies, descriptor closure and independent effect/admission/completion checks.

- Move large command validation switch toward closed per-role/backend contracts without editable executable policy. Keep exact argv, effects, prerequisites, ranges and completion independent. Extend existing registries. Apply all 24 [fio and capability acceptance items](fio-capabilities.csv): per-operation candidate semantics, backend/engine provenance, independent effects/evidence, missing-tool outcomes and no ambiguous mutation retry. Fio-first HDD full read is a reviewed proposal conditional on proven equal scope and measured benefit; retain the dd zero writer until a distinct alternative earns its own evidence.
- Review every broad catch, callback, mutable global and finalizer: typed expected error, custody/cleanup boundary or unintended catch-all. Fix normal fallback on unexpected errors, preserve original causes and independent finalizers. Necessary broad settlement remains.
- Replace repeated history/observation copies, stable capability probes, parser/width rescans and serialized intermediates with indexed typed references and counters. Cache only immutable identity-bound facts. Keep bounded parsing and complete raw retention distinct.
- Explicit long-run budgets and no silent raw truncation/body duplication. Test evidence retention, stream backpressure, writer failure, stalled events, capture saturation, wrong-source/cause-specific closure, actor/control/cleanup boundaries on synthetic/disposable files.

**Acceptance R5-G4:** original effect/identity/coverage/recovery/assessment tests and independent controls remain green; native/synthetic normalized semantics agree, one terminal lifecycle or explicit unresolved actor; no concurrent replacement. Owner/call graph and before/after function spans/hot-path measurements, no unreviewed duplicate code paths.

### WP05 — Rework UI, UX, controls and guidance

- One typed view/action/dialogue model; separate semantic event from local redraw/ANSI/copyable command. Keep normal default, make concise a useful compact menu/scrollback mode, verbose human full, debug machine stream. No minimal; independent file level.
- Reassess entire first-use path with actual frames: default log/destination, advisory provider, blank selection, identity/layout/system hold, work order, plan/settings, deliberate Start, progress/stop, result and optional report/recovery. Coherent visible details/advanced groups, no hidden accepted actions or repeated prompts.
- Preserve exact terminal/plain modes, safe default, focus, Ctrl+C, protected quit, planned/executed/retained commands. Show selected/effective value and reason; invalid edits preserve previous state. Result/Why/Next and delivery from canonical assessment.
- Implement [screen register](screens.csv), stable screen/decision IDs, reachable per-setting/per-step states and important fallback conditions. Test 40/60/80/100/120/160-column variants, narrower supported boundary, resize and terminal modes. Measure startup density excluding intentional advisory/setup; preserve target/effect/warning/default visibility.

**Acceptance R5-G5:** full synthetic task journeys and per-screen semantic capture assertions; mode/failure/output parity, no lost warnings, approval, navigation/typeahead/resize errors; all registered screens reached and representative human captures inspected. Actual novice pilot is WP11.

### WP06 — Distribution, installer, discoverability and customization

- Preserve four coherent formats/common bootstrap. Consolidate source inventory, version/metadata/defaults/packaging receipts. Active version binds exact runtime; correct source-vs-all-format build guides; independent verifier checks actual packaged members.
- Improve managed install/upgrade/status/recover/rollback/uninstall with user/system/custom/portable prefix and ownership/transaction/conflict preservation. Discover actual version/path/config; explicit preview, no changes with read-only operations; preserve external provider/companion, unrelated files, shell config, logs/preferences.
- Make source/pyz, user PATH, system workshop, optional shells, wheel/venv/local sdist build understandable. No automatic network/setup/elevation at launch. Test literal argv/status, root trust/relocated interpreter; wheel remains ordinary user scope unless another route independently proven.
- Qualify actual RC4→RC5 upgrades/rollback/downgrade/uninstall on named combinations per [delivery plan](DELIVERY-AND-COMPATIBILITY.md#3-proposed-rc5-installation-and-discovery-experience). Conditional native deb/rpm only if same runtime/ownership/dependency/lifecycle and actual distro tests pass. No default apt/dnf/PyPI hosting.

**Acceptance R5-G6:** four reproducible formats and exact source/hash agreement; actual install/recovery/relocation/lifecycle across declared scopes, shell/plain/privilege combinations, explicit config/discovery; unrelated/modified/external data retained. The 78 actual RC3/RC4 controls are baseline evidence only.

### WP07 — Actual interpreter and OS qualification

- Provision all stable CPython minors 3.8–3.15 and latest 3.16 preview pinned versions/hashes. Provision pip/venv/ensurepip/fio as declared test prerequisites. Actual full suite each stable interpreter, oldest-supported floor smoke, packaging/CLI/native/control boundaries, latest preview separately experimental. No waived checks for convenience.
- Retain seven Linux userspaces and expand [matrix](DELIVERY-AND-COMPATIBILITY.md#6-proposed-expanded-named-linux-matrix); Debian first; official UBI and actual RHEL guest distinct, Arch/Fedora/Alpine, rescue/minimal/tool negative lanes and real boot/SELinux where available. Record exact OS/kernel/arch/libc/tools/feature/asset identities.
- Investigate/attempt FreeBSD and Intel macOS target-free compatibility, other BSD/Unix/Windows inexpensive safe smoke on actual hosts only. Split pure imports, explicit unavailable backend; only qualify actually tested target-free surfaces. Full ports later independently qualified.

**Acceptance R5-G7:** exact required interpreter/distro/route receipts, mandatory stable software lanes green; preview attempted and explicit result, project-controlled failures fixed. Native non-Linux exploratory pass/blocked/unavailable per surface; inaccessible guest/hardware explicitly limited. No blanket support claim or Debian regression.

### WP08 — Hardening, regression, performance and reproducibility

- Preserve existing 1,874 intake test methods, 43 scenario corpus and fault/positive controls. Extend for each F01–F19: typed malformed/truncated/unknown input, supported version/missing dependency, interrupted output/actor/install, independent vs conflicting targets, geometry/range/ownership, restrictive policy and cause-specific closure. No real target operations in CI; safe fixture/synthetic/disposable files and guest-only test media.
- Independently verify every event schema/projection/stream, actual lifecycle, registry/setting/CLI/dialogue; all 4×5 combinations on PASS/HOLD/restriction/interrupt; actual PTY/shell/target-free machine output and explicit guards; emitted argv, assessment and exit.
- Apply paired software performance gates against **immutable RC4 complete runtime** and compare corrected dev. Update reviewed baseline allowlist. Existing ≥10 measured samples per case, one warmup each, alternating matched order/environment/scenario/config, full range. Existing failure criterion: >15% and >25 ms median wall increase; or >10% and >8,192 KiB median peak-RSS increase (both absolute and relative condition per metric). Measure same-scope modes, pre-start inventory separately, help/version/import startup. Additional intended evidence costs need explicit distinct budget/review; no silent threshold change or discarded samples.
- Stress streaming/retained state with bounded generated workload (e.g. 1k/10k/100k events/observations as applicable), varied chunk sizes and long synthetic/disposable file sessions. Record CPU/RSS/wall, memory versus raw bytes, event/file sizes, commands, retained evidence and sync/ack costs; identify quadratic work, compare 2× workload with variability. Raw log can grow on disk, bounded working/parser memory and explicit retained-evidence budget hold. No universal constant-memory claim without proof.
- Unify CI lane/format catalog, artifact names, required set and receipt assembly. Reject wrong-source, stale/missing/duplicate, skipped/failed mandatory records, unverifiable output. Distinguish routine dev checks from final gallery/release checks without waiving the latter.

**Acceptance R5-G8:** complete cross-layer and native disposable-file gates, positive/negative controls, applied paired/stress measurements and independent source/asset/receipt validation. Requirement-to-test traceability rather than total-count inflation.

### WP09 — Current docs, complete gallery and source map

- Update README/quickstart, installation/lifecycle/ownership, launcher/inventory, CLI reference, settings/policy/config, procedure/authority, diagnostic/evidence/exit/log/JSONL schema/examples, report/recovery, support/qualification, architecture/source, tests/build/release, roadmap/changelog from actual final source. Verify published commands on intended routes; no unimplemented feature described as working.
- Regenerate whole source-bound actual gallery at immutable RC5 candidate using [UX contract](UX-AND-DOCUMENTATION.md#31-actual-capture-contract) and [screen register](screens.csv). Every reachable screen/setting/important transition, representative modes/terminals and sample buffers/logs. Fix first-match mislabel; verify state/decision context against actual raw bytes and manifest. Check links and offline packaged examples.
- Update current 129-requirement map plus RC5 ledger and reviewed conditional exclusions with actual module owner/test/evidence. Preserve immutable historical source and receipts; current checkpoint and version-neutral landing page.

**Acceptance R5-G9:** exact-source registered gallery/terminal/PNG/state-context verification, all guide commands checked, correct support and examples, no stale/missing/mislabeled screen; visual inspection at common widths. Synthetic review is not human/physical certification.

### WP10 — Freeze, qualify, publish and verify RC5

- Finalize 0.9.0-rc.5 exact immutable source, clean tree, independent product routing, accurate notes. Build four reproducible formats/manifests/checksums/validation from same commit. Create precise release/disktest-0.9.0-rc.5 branch only when frozen software/capture/package/named matrix gates ready.
- Execute candidate workflow, independently validate actual receipts and rebuild. Retain successful and earlier failing outcomes; no tag/asset replacement. Confirm prerelease=true, make_latest=false, exact tag/branch/source tree, stable pointer unchanged. Download all public assets and verify hashes/rebuild/version/extracted safe smoke; commit postpublication record on dev.
- If material defect after publication, fix dev and use another immutable candidate with fresh evidence.

**Acceptance R5-G10:** R5-G1–R5-G9 complete at actual candidate source; public assets verified, explicit external/conditional scope and stable route unaffected. Software prerelease, no physical certification.

### WP11 — External qualification, 1.0 design freeze and conditional projects

- Historical G5 physical/controller and unassisted operator qualification using [procedure](../../PHYSICAL_QUALIFICATION.md) and [template](../../PHYSICAL_QUALIFICATION_TEMPLATE.json): named explicitly authorized expendable drives, actual HBA/controller/driver/firmware, media/protocol and geometry, actual effects/persistence/health/interruption/reselection/ownership. Boot real rescue/RHEL/SELinux systems for claims. No host boot disk use or simulated physical pass.
- Conduct [unassisted task pilot](UX-AND-DOCUMENTATION.md#32-measurable-ux-acceptance), record confusion, failed/assisted tasks and fixes. Workshop/company acceptance separate from drive algorithm verdict.
- Before stable 0.9, freeze CLI, settings/event/report/recovery schemas, operation/evidence/approval, platform/delivery contracts and accepted UX. Exercise distinct **1.0 default dry build/test**: unset log verbose, explicit none/debug and prior choices retained, same display/procedures, migration/upgrade/rollback. No actual 1.0 release implied. Another RC for unresolved major design gaps.
- Conditional projects: native NVMe state/vendor HBA topology adapters, unusual sector/PI/TCG security, alternate discard, parallel/global HBA scheduling, automated physical recovery, cross-process ambiguous write resume, remote fencing, broader ports and optional native packages/repositories. Review feasibility/benefit now; enable changed effects only with full independently reviewed operation/authority and native evidence. Current opt-in discard and reviewed procedure stay until new effect contract and approval. Record why excluded.
- Distinct stable 0.9 exact-source validation and publication only after applicable external gates. Separate 1.0 qualification even if design differences small. Full native non-Linux device backends later scoped work.

**Acceptance R5-G11:** applicable external records complete, operator and authorized scope accepted, 1.0 default/migration exercised, no known unresolved required safety/semantic/UX/design debt, stable-source validation and separate release decision. “Perfect” is a tested contract, not a guarantee of no future defects.

## Release gates at a glance

The RC5 gate namespace uses R5-G0 through R5-G11; these are not the older R3/RC1 G0–G6 identifiers. The historical external hardware/operator G5 remains mandatory for stable through R5-G11.

| Gate | Necessary evidence | Current reviewed disposition |
| --- | --- | --- |
| R5-G0 intake | Exact baseline and retained prior requirements/evidence | Recorded; current recovery docs supersede intake instructions |
| R5-G1 event/projection | Complete typed events, segments, machine/log semantics | Partial; F01–F04 and default-log fixes exist |
| R5-G2 request/settings/data | Narrow owners, metadata, migrations, capability boundary | Open contracts; stable reader gap confirmed |
| R5-G3 startup/selection | Common adaptive/stock/kernel/custom/none with accounted custody | Partial; adaptive/custom common route absent |
| R5-G4 operation/custody | Explicit phase owners, normalized outcomes and backend/evidence map | Partial existing controls; decomposition/acceptance remains |
| R5-G5 interface | Every registered view/control and effective setting state | Partial; 82-state executable coverage mapping absent |
| R5-G6 delivery | Four formats and declared full lifecycle/status/scope coverage | Partial; status implemented, system/remaining lifecycle open |
| R5-G7 compatibility | Required actual interpreter/userspace lanes and accurate claim limits | Baseline passes; final inputs and external dispositions pending |
| R5-G8 cross-layer/performance | Exact complete suite/native/paired/stress and requirement coverage | Baseline passes; coverage closure/final rerun pending |
| R5-G9 docs/captures | Current docs, registered exact-source gallery and traceability | Current plan reconciled; remaining screen/requirement closure open |
| R5-G10 immutable candidate | G1–G9 then actual publication/download verification | Not published; postpublication gate, not prepublication prerequisite |
| R5-G11 stable/1.0 readiness | Hardware, operators, company, design and 1.0 rehearsal | Open; distinct stable-source qualification required |

No conditional or unavailable mandatory lane becomes a passing gate. If an external environment is inaccessible, finish independent work and report exact blocker/narrowed claim. Preserve all failing evidence. Use RC6 if necessary rather than another architectural experiment in stable.

## Next implementation action

Read actual source/remote and [handoff](IMPLEMENTATION-HANDOFF.md). Complete M1
canonical ownership/capability contracts and explicit stable reader regressions,
then M2–M5 in the [current completion plan](COMPLETION-PLAN.md). Retain already
implemented F01–F04/F19 controls. Provision isolated environment prerequisites
in parallel and run the full final matrix after required source/capture freeze.
