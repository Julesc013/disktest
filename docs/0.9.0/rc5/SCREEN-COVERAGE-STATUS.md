# RC5 screen coverage: implementation, evidence and next actions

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

**Current finishing checkpoint:** see [final local qualification](receipts/final-local-qualification-20261207.json) and [finishing status](FINISHING-STATUS-20261207.md). At regenerated runtime source `07a9cda` / capture `dc8fff3`, all 82 IDs have 213 actual semantic bindings, 34 closed scoped contracts and 48 explicit remaining variants. The following earlier assessment is retained as historical context. The executable screen register remains the release authority.

Assessed 7 December 2026 (AEDT), against canonical dev source
`4a884f32de3f7ff62762ad3b9c027e06822fcfbd`, tree
`da10095097ca4968d8a62a7637fa6d220b36f24b` (the same reviewed file tree as local
`f9b60dfe47daa5d07bb88a5639f1dd1029a65216` before Git metadata normalization).
Its runtime is unchanged from `40cd378323a3cb9f316043469b94c16ba60486b4`, with
runtime tree SHA256 `3be638b48af45ffbf8e5f7dfafb8710134df0e646f95975753993563b9c9a0e7`.
The later source includes the supplemental capture-wait correction. Replacement
capture commit `120d3a125cac4eba8c552395d60cf89d85708ba5` has parent `4a884f3` and
adds generated artifacts without changing those runtime/source anchors. This
document is an implementation and evidence map, not a screen-acceptance receipt.


The executable [screen-evidence register](screen-evidence.json) now accounts
for all 82 IDs. The first mapping has 36 screen states with actual representative
frames, 57 semantic frame bindings and five closed screen contracts; remaining
rows are explicit, not inferred from gallery size. The verifier binds both
viewports and the corresponding exact transcript prefix to manifest membership
and current runtime bytes. The RC5 publication workflow requires zero open
screen contracts; ordinary CI can measure progress without claiming completion.
The new preservation, strict engine, inventory and reviewed classification
journeys have 13 actual frames and 56 prompts. Physical/operator acceptance is
separate.


## 1. Current decision

**All 82 rows in [screens.csv](screens.csv) remain `planned`.** Existing behavior,
a visited prompt, a retained picture and an accepted screen contract are different
claims. Neither capture generator currently maps its cases to the registered
screen IDs. The canonical generator's `complete_matrix` means it was invoked
without a case filter; it does not establish coverage of this register.

Replacement hosted run `47719205594` completed successfully: **78 canonical
sessions, 184 images and 555 prompts**, plus **six separate supplemental native
sessions and fourteen images**. Both automated gallery verifiers passed, and both
manifests bind runtime tree `3be638b48af45ffbf8e5f7dfafb8710134df0e646f95975753993563b9c9a0e7`.
Generation and source-bound verification are complete for their declared cases.
Visual review and the executable S01–S82 acceptance mapping remain open; these
results do not establish full registered-screen or release acceptance.

The earlier run `47717936855` remains failed. Its canonical phase reported the
same 78/184/555 totals before the supplemental phase failed. The
[retained failure and correction receipt](receipts/capture-timeout-20261207.json)
records the first supplemental case
`native-dd-80x40`, and the premature eight-second result wait while the same worker
was still progressing within its thirty-second command deadline. The corrected
capture waits up to forty seconds after its final control decision, retains the
original product deadline and outcome assertions, and still fails if no final
result arrives. The successful replacement does not relabel that earlier attempt
as passing.

This map does not add release scope. It makes the existing
[test plan](TEST-PLAN.md), [adaptive decisions](ADAPTIVE-PROCEDURE-DECISIONS.md)
and registered screens actionable. Unimplemented routes remain implementation
work; capturing another menu cannot close them.

## 2. Evidence that may be used, with its limits

| Evidence key | What actually exists or is declared | Permitted use and remaining limit |
|---|---|---|
| **H** — retained canonical history | [Historical startup manifest at 8f0cf6d](https://github.com/Julesc013/disktest/blob/8f0cf6da9f4a52ce1d08f90a270a924baef3242e/docs/images/startup-manifest.json), captured `2026-12-06T13:13:46.768512+00:00`, records 75 sessions and 181 images, runtime tree `739987880816e8fd652a59c488f542714b17f1c5710313b0a57ba95f816e8410`. Its case names and frame labels are used below. | The pinned URL preserves the original evidence when current `docs/images` is replaced. These historical examples do not validate corrected HP/specialist/request/status behavior. |
| **C** — current canonical captures | [Replacement startup manifest at 120d3a1](https://github.com/Julesc013/disktest/blob/120d3a125cac4eba8c552395d60cf89d85708ba5/docs/images/startup-manifest.json), captured `2026-12-06T23:57:22.045316+00:00`, records 78 sessions, 184 images and 555 prompts. [capture_startup.py](../../../tools/capture_startup.py) declares 77 current cases; `--baseline` adds pinned historical `baseline-081-hdd-80x50`. New cases are `3par`, `3par-read` and `emc-read`. | The successful replacement and automated verification bind the current runtime/generator. Visual and per-screen semantic acceptance remain pending. The baseline remains historical comparison, never current acceptance. |
| **N** — current supplemental native captures | [Replacement control manifest at 120d3a1](https://github.com/Julesc013/disktest/blob/120d3a125cac4eba8c552395d60cf89d85708ba5/docs/0.9.0/rc5/control-gallery/control-manifest.json), captured `2026-12-06T23:59:38.133590+00:00`, records six sessions and fourteen images. [capture_control_rc5.py](../../../tools/capture_control_rc5.py) produces `native-dd`, `native-stalled-dd` and `continuing-boundary`, each at `80x40` and `100x40`, from actual GNU dd/Python activity on disposable fixtures. | Automated verification passed with current runtime binding. These existing artifacts cover a subset of native controls; visual review and registered-state acceptance remain separate, and firmware/every actor/every stop cause remain uncovered. |
| **T** — focused behavioral evidence | Source-owned tests and the [runner-status](receipts/runner-status-20261207.json), [specialist-read](receipts/specialist-local-read-20261207.json), [self-test request](receipts/selftest-request-20261207.json) and [control verifier](receipts/control-gallery-gate-20261207.json) receipts. | Establish their named synthetic/disposable-file behavior at their recorded inputs. Test success does not prove an unretained screen or a later source. Historical development control captures remain historical. |
| **P** — actual package rehearsal | [Stable rehearsal receipt](receipts/stable-rehearsal-20261207.json) and its [retained bundle](receipts/stable-rehearsal-20261207.zip): 710 audit checks over five phases using actual RC5/0.9.0/1.0.0 packages at base `40cd378`; two failed harness attempts are retained. | Actual ordinary-user installation, entrypoint, settings, recovery and lifecycle command streams can seed installation mappings. The rehearsal did not produce S74–S82 screen mappings or installer screenshots, and does not cover system installation or every shell. |

In the tables, `H case:frame` identifies a frame suffix in the pinned historical
manifest, not a newly accepted image. `C case:frame` identifies a frame in the
current canonical replacement. `N prefix-{80,100}x40:frame` denotes both current
supplemental native cases. A row saying **buffer only** was visited or produced text but has no
dedicated retained frame for that state. A dash means no dedicated capture was
identified in these generators. Historical representatives below retain their
original attribution. Where a matching C frame now exists, use its actual current
buffer/occurrence and semantic assertions before acceptance; do not regenerate an
already matching case merely because its historical representative is listed.
Additional generation is needed for missing variants or changed source inputs.

The subsequent [control-presentation correction](receipts/runner-control-presentation-20261207.json)
adds the existing attempt ID and known recording path and distinguishes observed
suspension, continued work and an exited leader with settlement pending. Its
focused PTY controls pass; both galleries require new binding before representing
those changed bytes. It does not implement the wider all-actor registry.

## 3. Source owners for the work below

| Owner key | Existing implementation boundary |
|---|---|
| Entry | [bootstrap.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/bootstrap.py), [cli_schema.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/cli_schema.py), [dispatch.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/dispatch.py) and [usage.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/usage.py): route parsing, help, catalog, config and doctor. |
| Inventory | [startup_inventory.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/startup_inventory.py), especially `show_advisory()` / `selector_inventory()`, and [constants.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/constants.py): common modes are `auto`, `adaptive`, `stock`, `kernel`, `custom`, `none`; external custody shares [inventory_custody.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/inventory_custody.py) with the explicit legacy launcher. |
| Target | [operator_review.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/operator_review.py), [disk_health.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/disk_health.py), [admission.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/admission.py) and [engine.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/engine.py): selector, identity, health, current use and fresh target epochs. |
| Plan/editor | [plan_model.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/plan_model.py), [policy_rules.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/policy_rules.py), [settings.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/settings.py) and `operator_review.py`: policy, requirements, typed values, effective steps, decisions and navigation. |
| Recording | [journal_setup.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/journal_setup.py), [journal.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/journal.py), [saved_settings.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/saved_settings.py) and [events.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/events.py): independent projections, safe destinations, segments and recovery selections. |
| Run/control | [command_runner.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/command_runner.py), [process_supervision.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/process_supervision.py), [control_state.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/control_state.py) and [execution_flow.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py): actual observations, custody, progress, pause and settlement. |
| Result/export | [result_model.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/result_model.py), [reporting.py](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/reporting.py) and engine delivery finalization: assessment, result actions and opt-in reports. |
| Installation | [install.py](../../../install.py), [build_formats.py](../../../tools/build_formats.py) and the delivery/lifecycle contracts exercised in P. Use actual disposable installations; do not synthesize installer output. |

## 4. Exact register mapping and next actions

**Implemented** below means the named path exists in source. **Partial** means
some of that row's adopted behavior remains absent or its coverage is narrower
than the row. **Unimplemented** means a new runtime route is needed. These labels
do not replace `rc5_capture_status` and do not assert full behavioral validation.

### Entry and target-free utilities

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S01 | Implemented; Entry | P entrypoint streams; H procedure banners, no dedicated help/version frame | Capture target-free no-argument/help/version output from source, pyz, managed and wheel entries; bind each to the actual running route and confirm no target work. |
| S02 | Implemented refusals; Entry | — | Capture unsupported host and missing/too-old interpreter launch failures with exact available scope/remedy; retain evidence that refusal precedes target access. |
| S03 | Implemented guards; Entry | — | Capture incomplete source, invalid/incomplete pyz, untrusted entry and insufficient privilege separately; assert the specific remedy and absence of device work. |
| S04 | Implemented; Entry | T doctor tests, no dedicated frame | Capture human doctor with available, absent and unverified utility facts; assert no target is selected or tested. |
| S05 | Implemented; Entry | T doctor JSON tests, no dedicated frame | Retain exact stdout/stderr for success and failure; parse stdout according to the declared single-document/error contract and capture the human error route separately. |
| S06 | Implemented config/catalog; canonical origin work remains partial | T config/recording tests; — | Capture catalog, config show, valid config and rejected config using actual commands. Assert only origins/providers the implementation actually records; do not imply complete canonical provenance. |

### Recording establishment and inventory

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S07 | Implemented; Recording | H `logging-opt-in:startup-log-level`; H `settings-output:startup-log-level` | Bind the initial occurrence before inventory. Add explicit none/summary/full choices, help and cancel; show the RC5 default separately from an explicitly selected value. |
| S08 | Implemented; Recording | H `logging-opt-in:log-destination` | Bind the proposed path and decision before creation; add an eligible changed destination and verify ownership/backing/file-type facts with the same fixture. |
| S09 | Implemented; Recording | H startup/conclusion buffers, no dedicated state frame | Add distinct none and active-summary frames. Assert none creates no activity file/recovery companion; active shows the real level and path without claiming a complete transcript. |
| S10 | Implemented guards; Recording | T log-destination tests; — | Capture invalid path, existing object, race, target-backed/ineligible and volatile destination branches with change/none/cancel outcomes; preserve the original object and exact delivery limitation. |
| S11 | Implemented settled segment change; wider status incomplete | H `settings-output` visits a same-level selection; no changed-segment proof | Exercise none→file, file→none and summary→full at settled boundaries; retain old/new paths, close outcome and unrecoverable earlier scope. Add failed-close refusal without starting a replacement segment. |
| S12 | Implemented common Auto Adaptive→stock→kernel; native capture pending | H simulation has a synthetic inventory banner, not native Adaptive evidence | Capture automatic provider selection and byte-exact output before the independent selector. Also capture current stock auto behavior honestly. |
| S13 | Implemented common stock/kernel fallback | T `test_rc5_startup_inventory.py`; no native inventory frame | Capture explicit stock, explicit kernel, missing stock, settled stock failure and settled timeout→kernel. Assert provider labels and no fallback while the previous actor is unresolved. |
| S14 | Partial: common none exists; common custom missing | Separate launcher tests; no common custom frame | Capture explicit none with independent target discovery still required. Implement the adopted common custom-provider contract before capturing its choice/origin/budget and privilege boundary. |
| S15 | Implemented common settlement and unresolved holds; capture and remaining controls pending | T inventory/custody tests; — | Capture ordinary deadline settlement, user cancel and unresolved-actor hold separately. Preserve the adopted five-second **per-route** default and bounded stop accounting; do not describe it as a global five-second budget or a proof of exit. |

### Selection and classification

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S16 | Implemented independent selector; Target | H `hdd-80x50` / `ssd-80x50` Device prompt buffers only | Retain a dedicated initial selector frame before the scripted answer; assert blank target entry, visible identity/use context and no preselected `/dev/sda`. |
| S17 | Implemented selector controls | T selector tests; — | Add one finite journey covering filter, next/previous page, refresh and exact direct reference; bind each response to the visible snapshot and invalidate stale row indices. |
| S18 | Implemented conservative fallbacks | T selector tests; — | Capture empty inventory, unavailable route and malformed/truncated inventory separately; show a safe exact-reference route without treating unknown current use as eligible. |
| S19 | Implemented validation/retry | T target tests; — | Capture invalid reference, identity changed since snapshot and wrong-label rejection; show retry/Back with no work or retained approval. |
| S20 | Implemented identity review | H `hdd-80x50:identity`; H `ssd-80x50:identity` | Rebind path, serial/WWN, model, capacity and geometry to the synthetic observation. Add an unknown field and a label mismatch; unknown must remain explicit. |
| S21 | Implemented typed layout evidence | T layout tests; — | Capture known signatures/data and unknown/unreadable layout before approval. Assert the actual metadata/sample effects and avoid presenting an unreadable layout as empty. |
| S22 | Implemented hard current-use holds | T admission tests; — | Capture mounted, system, active-member and unresolved-use holds using safe fixtures; assert why/next and that an override is unavailable. |
| S23 | Implemented restricted/preserved routes and exact reviewed classification; captures pending | H `emc`, `sun`, `locked`, `native-format` and C `3par` / `3par-read` / `emc-read` retain **conclusions only** | Add pre-start standard-geometry HP, specialist-readable, specialist-ineligible, PI/unknown-geometry and locked classification frames. Show observed facts versus selected labels. Capture the actual reviewed classification and capacity states; conclusions cannot prove pre-start review. |
| S24 | Implemented diagnostic-gap decisions | H `diagnostic-gap-default:exception`; H `diagnostic-exception:exception` | Add a retained health/SMART observation frame and successful/unsuccessful bounded recheck. Keep missing evidence and the resulting assessment limit visible. |
| S25 | Implemented fresh target epoch | T target-epoch tests; — | Add change-drive journey through previous-target closure and new selection. Assert old approval, report destination and target-specific decisions do not carry forward; show retained preference scope. |

### Work order, review and details

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S26 | Implemented recovery offer and new current self-test adoption | H `recovery-settings-accepted:recovery`; H `recovery-settings-declined:recovery`; current counterparts are in C | Verify the C pre-Yes disclosure of restored selections and unavailable earlier origin. Assert accept creates a fresh current request, decline preserves current choices, and neither imports authority/coverage or changes output/log mode. |
| S27 | Implemented work-order review | H `hdd-80x50:work-order`; H `ssd-80x50:work-order` | Add part/system/order mismatch and default-No cases; bind every displayed coverage requirement to the same reviewed target and plan. |
| S28 | Implemented refusal/return | T work-order tests; — | Retain a dedicated incomplete/declined work-order frame and retry/return journey; assert no start and no cached confirmation after material edits. |
| S29 | Implemented adaptive plan; broader canonical ownership incomplete | H HDD/SSD `plan`; H `hpe:plan`; H `hpe-required-full-write:plan`; current counterparts are in C | Bind C's HP read default with applicable metadata/sample writes, generic HDD zero default and required zero plus independent comparison. Add the missing preserved-specialist pre-start plan and explicit unsupported-obligation/operation-state assertions. |
| S30 | Implemented default-No review | H `keyboard-80x24:start`; H narrow/wide HDD/SSD starts | Bind target, effects and available actions at the first Start occurrence. Add preserved-read and diagnostic-only starts so a content-preserving route cannot inherit the destructive summary. |
| S31 | Implemented help/retry/return | H `review-routes:help`; H `prompt-retries-line` / `prompt-retries-keyboard:start-retry` | Assert exact pending decision after help, invalid input and return; distinguish first and returned Start occurrences and ensure no response grants authority implicitly. |
| S32 | Implemented bounded exception decisions | H `scoped-exception:exception`; H `diagnostic-exception`, `diagnostic-safe-limited`, declined/cancelled/EOF and narrow exception cases | Rebind each distinct offered effect and assessment limit; assert one explicit Yes and default-No/limited/decline behavior. None of these is a specialist→generic reclassification screen. |
| S33 | Implemented unavailable exception and diagnostic recheck | H `locked-exception-unavailable:exceptions-unavailable`; `review-routes` investigates without a dedicated recheck frame | Capture completed and failed recheck plus unavailable explanation. Assert only supported independent evidence can change the finding; no edit clears observed restrictions. |
| S34 | Implemented protected quit/return | H `quit-enter-default:quit,returned-start`; H `quit-interrupt-return:quit,returned-start` | Assert repeated Enter and Ctrl+C preserve the pending decision and default-No quit; retain the same target/plan fingerprint through a declined quit. |
| S35 | Implemented details root | H `keyboard-80x24:details` | Bind the actual Details prompt and Back to the same review; capture every distinct detail route listed in this root through its own child mapping. |
| S36 | Implemented plan detail | `review-routes` visits plan; **no dedicated plan-detail frame** | Add an exact frame after the plan-detail action, before the next command/help action. Assert required scope, conditional work and dependency reasons. The initial `plan` frame is a different state. |
| S37 | Implemented command preview | H `review-routes:commands` | Bind preview to the same plan and retain exact argv/quoting. Add restricted/unsupported commands and a long unbreakable argument; preview must remain proposed, not executed. |
| S38 | Implemented retained/fresh diagnostic views | T diagnostics tests; — | Capture observations, health and explicit read-only recheck as separate states; show provenance/freshness and any remaining finding without authorizing a new effect. |

### Options and generated editors

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S39 | Implemented options root | H `keyboard-80x24:options`; H `settings-coverage:options` | Bind coverage, behavior, display/recording, Advanced and Back actions to the exact displayed rows; verify Back cannot approve. |
| S40 | Implemented coverage group | H `settings-coverage:settings` | Add HDD/HP/SSD/specialist effective states; assert requested versus effective values, fixed required read and unavailable operations. Use the generated editor obligations below. |
| S41 | Implemented self-test editor and explicit origin | `settings-coverage` visits the editor with a blank answer; no dedicated value/origin frame | Capture short/long/both/none, same-value accept versus Back, unsupported explicit requirement and individual-step-off retention. Assert changed origin invalidates approval and default unsupported remains optional. |
| S42 | Implemented typed size editors | `settings-coverage` visits sample/scratch prompts with defaults; no dedicated editor frames | Add valid unit, zero/boundary as applicable, invalid input and Back for both fields; show destructive layout effects despite a small requested partition/sample. |
| S43 | Implemented read/compare/performance controls | H `settings-ssd-performance:performance`; HDD prompts in `settings-coverage` buffer | Add fixed HP full-read explanation, optional generic HDD read/comparison, SSD engine/depth success, preferred/strict selection and incompatible `psync` depth rejection. Preserve required scope after edits. |
| S44 | Implemented eligibility/off default | T settings tests; — | Capture eligible off/on and unavailable/prohibited discard; show its current final-deallocation position and effect. RC5 now deliberately retains this optional-final order; bind the recorded rationale and its prerequisite/ending-state semantics, not preparation-stage discard. |
| S45 | Implemented generated step list | H `settings-coverage:edit`; H `review-routes:edit` | Enumerate all fourteen operation IDs against the generated list, including locked/prohibited/unsupported states. One list image cannot prove every child editor or effective requirement. |
| S46 | Implemented step/parameter editors | H `settings-coverage:step-options` covers **short only** | Generate the operation/parameter cases listed below, including required-off→HOLD, locked cleanup and unbound detach refusal. Retain invalid typed value/Back behavior and dependency changes. |
| S47 | Implemented behavior group | `settings-controls` buffer visits the group; no dedicated group frame | Retain the group before entering timing; assert the visible pause, timing, recovery and temperature controls and correct return focus. |
| S48 | Implemented timing editors | H `settings-controls:timing` | Map all seven timing/retry fields, not just the submenu. Add legal boundary, invalid input, help and Back controls; show automatic deadlines separately from explicit seconds. |
| S49 | Implemented recovery mode/retries | `settings-controls` visits the default recovery choice; no dedicated choice frame | Capture auto/ask/stop and retries 0/5 plus rejected bounds. Bind effects to read-only investigation; an ambiguous partial mutation must not restart automatically. |
| S50 | Implemented temperature/cooling | H `settings-controls:temperature` | Add off/auto/explicit Celsius and zero/nonzero cooling-budget decisions, invalid input and Back. Assert zero waiting does not disable an enabled temperature limit. |
| S51 | Implemented independent display/recording group | `settings-output` visits the group; its `options` frame is the parent root | Retain the actual group frame showing screen, active log level/path, progress/color/input and report separately. Add none and summary/full recording variants. |
| S52 | Implemented display editor and debug-route boundary | H `settings-output:display-help` | Add concise/normal/verbose accepted selections and prohibited mid-session debug-route change; capture separate terminal control guidance for an invocation that starts in debug mode. |
| S53 | Implemented nested activity-file editor | H `settings-output:logging-detail`, selected after the display-group `Setting=2` occurrence | The generator now distinguishes this from startup; do not retain the old first-match-label diagnosis as a current defect. Add actual changed-level/path, none, cancel and failed-close cases from S11. |
| S54 | Implemented progress/color/input editors | `settings-output` sets plain; H `keyboard-no-color-80x24`, `dumb-40x25`, `resize` demonstrate selected outcomes | Capture the editor states for every declared choice and keyboard→line fallback; retain narrow/plain/no-color/resize behavior without multiplying unrelated hardware combinations. |
| S55 | Implemented report-destination editor | T report tests; — | Capture opt-in path, clear, existing-file conflict, ineligible backing and Back. Bind the final path approval and its clearing on target change. |
| S56 | Implemented common UI editor, CLI/preferences and literal argv | T `test_rc5_startup_inventory.py`; actual editor frames pending | Capture choices and provider origins, verify future-selection scope and no automatic target authorization. |
| S57 | Implemented generic navigation/validation; full generated matrix missing | H `prompt-retries-line` / `prompt-retries-keyboard:options-retry,settings-retry` | Generate invalid/disabled/help/Back/material-change cases from each distinct editor family below. Assert rejected edits preserve value, material changes revoke approval and row numbers use the current visible snapshot. |

### Running procedure and control states

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S58 | Implemented native count/status retention; all-actor view incomplete | H normal/verbose procedure buffers; N `native-dd-{80,100}x40:running`; N `native-stalled-dd-{80,100}x40:stalled` | Review N's actual partial native count/ETA and separate output/progress ages against the registered assertions. Add plain/live and unavailable-ETA states; retained counts remain provisional, never accepted coverage or hardware quiescence. |
| S59 | Implemented completed-stage pause | H `step-pauses:step-pause` | Bind completed-stage status, Enter resume and protected quit/Back. Keep this separate from a running command's pause and from any expansion of approved work. |
| S60 | Implemented observed native pause/control; all-actor scope incomplete | N `native-dd-{80,100}x40:paused`; N `native-stalled-dd-{80,100}x40:paused,quit`; N `continuing-boundary-{80,100}x40:continuing,refreshed` | Verify current task census, same worker/custody and observed suspension versus continuing boundary. Add permitted skip and unknown/D-state display using closed fixtures; implement broader actor visibility before claiming it. |
| S61 | Implemented distinct stop/delivery paths; capture coverage partial | H `cancelled:conclusion`; N protected quit, no actual timeout/EOF/sink-failure frames | Capture real controlled deadline, EOF, rejected/accepted quit and sink failure individually. Assert cause-specific settlement and no next work under unresolved custody; simulation cancellation is not a timeout proof. |
| S62 | Implemented conservative custody holds; unified actor panel absent | N continuing boundary demonstrates a live worker, **not every unresolved hold** | Add unknown/native nonsettlement, autonomous firmware and blocked local-I/O/journal-writer observations with closed fixtures. Implement the common actor snapshot and keep leases/no-replacement rules visible. |
| S63 | Implemented bounded fallback/recovery | H `missing-host-tools:plan,conclusion`; H `read-backend-unavailable:plan,conclusion`; H `missing-tools:conclusion` | Add explicit recovery choice, same-effect equivalent fallback and exhausted-attempt frames. Bind original cause, final requirement gap and proof that no wider effect was introduced. |

### Results, exports and machine projections

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S64 | Implemented qualification assessment | H `hdd-80x50:conclusion`; H `ssd-80x50:conclusion` | Rebind current Result/Why/Next, exact target and completed required evidence; distinguish simulation from physical qualification and log delivery from drive verdict. |
| S65 | Implemented failure/hold precedence | H `persistence-error`, `path-error`, `media-error`, `hot-guard:conclusion` | Add explicit unavailable self-test and required-step-off HOLD controls beside absent optional-test PASS. Assert precedence when multiple findings coexist and no missing requirement becomes PASS. |
| S66 | Implemented preserved local-read transfer and restricted/no-work results | C `3par-read`, `emc-read:conclusion` (exit 4); C `3par:conclusion` (exit 3 with required write missing); H `emc`, `sun`, `locked:conclusion` | Bind eligible baseline/read/post completion to `transfer-local` and pending intended-system acceptance. Keep ineligible native geometry/locked diagnostic results separate; explicit extra requirements remain HOLD and faults retain precedence. |
| S67 | Implemented identity/safety/interruption disposition | H `identity-change:conclusion`; H `cancelled:conclusion` | Add same-worker nonsettlement and partial/unknown mutation outcomes; assert exact stop cause, retained obligations and usable next action without declaring cleanup complete. |
| S68 | Implemented inspect/plan routes | T CLI tests; — | Capture actual inspect and plan-only conclusions with no test, firmware start, metadata/payload write or detach; retain machine and human route distinctions. |
| S69 | Implemented completed-run actions | H completed-run prompt in session buffers; no dedicated action/detail frame | Capture Details, Save and Done from the completed-run prompt with exact parent context; revisiting details must not recreate old execution authority. |
| S70 | Implemented guarded report delivery | T report tests; — | Capture successful save, existing-file conflict and unavailable destination with exact path and no overwrite. Show report outcome separately from qualification verdict. |
| S71 | Implemented close/delivery assessment; complete actor/segment presentation missing | H `logging-opt-in:conclusion`, no multi-segment or failed-close frame | Add successful multi-segment close, failed close/sync and screen-only limitation. Preserve segment history and the true delivery boundary; an active writer needs the broader actor-status work. |
| S72 | Implemented strict debug projection and separate human control; exit coverage partial | H `output-debug:conclusion`; H `output-debug-persistence:conclusion` | Parse raw JSONL and ordered event/stream records on each distinct exit family, including startup/doctor errors, cancellation and delivery failure. Capture actual separate-TTY control; a JSON screenshot alone is insufficient. |
| S73 | Implemented independent screen/file projection choices; matrix mapping incomplete | H four `output-*` families; historical forty-case event-route intake is separate | Bind the four display levels × five file levels for success and held results to actual event/sink assertions. Add segment transitions and missing/control-TTY boundaries; do not infer all pairs from four display screenshots. |

### Installation and delivery

| ID | Implementation | Available representative | Remaining variants and next action |
|---|---|---|---|
| S74 | Implemented delivery routes/managed preview | P command streams; no screen-ID frames | Map source/pyz/user/system/custom/portable/wheel choice and managed preview to actual entry/version/prefix. Capture preview separately and verify it does not apply changes. Unexercised system scope remains external. |
| S75 | Implemented install/status | P actual ordinary-user installed entry/PATH/version/status streams | Capture apply output and final status from disposable installs, preserving selected flags and actual PATH/entry identity. Add separately authorized system-scope evidence where required. |
| S76 | Implemented upgrade/repeat | P actual RC5→0.9→1.0 lifecycle and idempotence streams | Retain before/after version, transaction and repeat/no-change frames; bind each to its package bytes. Version-only rehearsal does not assert stable release qualification. |
| S77 | Implemented recovery/rollback | P normal rollback and deliberately edited-shell rollback-pending streams | Map preview, apply, active-version confirmation and preserved later-edit conflict into separate frames. Assert actual changed/journaled objects before injecting a conflict. |
| S78 | Implemented owned uninstall | P actual uninstall preserving notes/preferences/logs/external provider | Capture preview and apply plus preserved-object status; assert the named product's ownership boundary and absence of unrelated removal. |
| S79 | Implemented installer error handling; untested environments remain open | T installer tests; P bounded conflict fixture | Capture invalid prefix, missing tool/interpreter, conflicting ownership and permission failure using disposable fixtures; show remedy and transaction state without inventing successful rollback. |
| S80 | Implemented explicit shell/independent companion routes; breadth incomplete | P Bash activation and external-provider preservation; T companion tests | Capture selected hook/provider status and separate lifecycle. Add each adopted shell/companion route with actual evidence; Bash alone does not qualify other shells. |
| S81 | Implemented offline wheel/sdist lifecycle | P actual wheel, sdist-derived wheel and ordinary-user virtual-environment streams | Map help/version, upgrade/downgrade/uninstall and missing-venv prerequisite to exact packages. Retain offline and non-root scope in each receipt. |
| S82 | Implemented portable/direct routes | P source/pyz/package entry streams; historical delivery controls | Capture actual portable relocation and direct source/pyz paths plus missing-interpreter failure. Assert the relocated entry is the one executed, rather than a different installed command. |

## 5. Finite generated settings and step obligations

The case catalog currently visits only some editor states. Generate the remaining
cases from the existing registries rather than copying display labels into a
second authority. The register covers editor families; its 82 IDs are not a count
of every typed value, conditional row or operation parameter.

### Registered settings

`settings.SETTING_SPECS` currently has **24 fields**. The following list accounts
for all of them. Every implemented editor needs one accepted value, one rejected
value where meaningful, Help/Back, and an assertion about whether the edit changes
the reviewed scope. Enumerated choices require coverage of each semantic branch;
numeric ranges require boundary representatives, not every number. Same-value
self-test acceptance is a distinct material change because it creates an explicit
request. Other same-value edits must retain their actual declared behavior.

| Registered field(s) | Screen mapping | Exact additional semantic coverage |
|---|---|---|
| `self_test` | S41/S57 | short/long/both/none; default versus invocation/editor/restored; same-value accept versus Back; explicit unsupported/prohibited/step-off requirement; none withdraws only the global request. |
| `sample_bytes`, `scratch_bytes` | S42/S57 | Accepted unit conversion and canonical integer size; invalid/boundary values; geometry-bounded sample; small scratch still destroys the existing layout. |
| `read_engine`, `read_depth`, `read_engine_policy` | S43/S57 | auto/psync/libaio/io_uring applicability; automatic depth; positive/boundary depth; psync incompatibility; effective per-step override versus global preference. |
| `timeout`, `selftest_timeout`, `poll_seconds`, `heartbeat`, `watch_seconds`, `stall_seconds`, `retries` | S48/S49/S57 | Automatic/explicit workload and self-test waits; positive polling/status intervals; target-watch bounds; stall disabled/enabled with paused time excluded; retries 0–5 and rejected bounds. A deadline is not settlement. |
| `recovery` | S49/S57 | auto/ask/stop at a bounded eligible diagnostic failure, with original evidence retained and no ambiguous write retry. |
| `max_temperature`, `cooldown_seconds` | S50/S57 | off/auto/explicit Celsius; zero/nonzero cooling; rejected values; disabled waiting versus disabled temperature safeguard. |
| `audit_output`, `log_level` | S51–S53/S57/S72/S73 | Screen concise/normal/verbose/debug versus file none/concise/normal/verbose/debug; immutable debug route after startup; independent projections; summary/full scope and settled segment changes. |
| `progress`, `color`, `input_mode` | S54/S57 | auto/plain; auto/always/never; auto/keyboard/line; actual fallback, narrow terminal and resize without making color the navigation authority. |
| `inventory_mode`, `inventory_timeout`, `inventory_argv` | S56/S12–S15 | Six modes, 0.1–30 seconds per route, bounded JSON argv. Common editor and Adaptive/custom route implemented; capture current choices and actual provider outcomes. |

Additional displayed controls are not separate `SettingSpec` fields:
`full_read_required`, `full_compare`, `discard`, `step`, report destination and
step overrides/parameters. Their S43–S46/S47/S55 contracts must also be mapped.
`self_test_origin` is code-owned request provenance, not an arbitrary preference
or an operator-supplied origin string. Complete canonical request/origin ownership
remains a separate open M1 obligation.

### Generated operations and parameters

[`operation_catalog.OPERATIONS`](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/operation_catalog.py)
currently declares **14 operations**. `edit_steps()` derives the list and its
parameters from that catalog. The current `settings-coverage:step-options` frame
edits only `short` to `auto` and returns without changing a parameter. The following
finite obligations complete the missing child semantics under S45/S46/S57:

| Operation | Parameter prompts owned by the catalog | Required case distinction |
|---|---|---|
| `baseline` | None | Locked evidence operation; cannot disable independently. |
| `short` | `selftest_timeout`, `poll_seconds` | auto/on/off; explicit global requirement survives off; default unsupported differs from explicit unsupported. |
| `prepare` | `scratch_bytes` | Metadata effect and dependency; on/off cannot leave required dependent work falsely complete. |
| `front` | `sample_bytes` | Prepared-layout dependency, actual bounded sample and retained comparison requirement. |
| `filesystem` | None | Metadata effect, required prepare dependency and absent-tool state. |
| `teardown` | None | Locked required cleanup when its dependency was introduced; no independent off override. |
| `zero` | `timeout` | Generic HDD default; ordinary HP explicitly selected/required zero permitted through normal gates; specialist mutation prohibited. |
| `compare` | `timeout` | Dependency on zero; explicit comparison and required full-write evidence; independent comparison does not appear solely because HP zero is selected. |
| `tail` | `sample_bytes` | Payload/sample/comparison semantics and geometry; no specialist-preservation mutation. |
| `read` | `timeout`, `read_engine`, `read_depth` | HP/SSD required read, optional extra generic HDD read and eligible specialist preservation cap; disabled required work remains a gap. |
| `long` | `selftest_timeout`, `poll_seconds` | Conditional default fallback versus explicit required result; unsupported/prohibited distinction. |
| `discard` | `timeout` | Eligible SSD opt-in, final current ordering/dependencies, ineligible/prohibited state and no secure-erase claim. |
| `post` | None | Locked final evidence/assessment; no independent off override. |
| `remove` | None | Cannot enable as an unbound step; approved SCSI detach needs its own slot/hotplug conditions, and remains prohibited on the specialist preservation route. |

For each operation, the executable map must cover the applicable ON/OFF,
BLOCKED/UNSUPPORTED/PROHIBITED and required/conditional distinctions generated by
the plan. It need not force impossible state combinations. Every parameter listed
above needs a witnessed typed parse, rejected input and Back path; shared parser
tests may be referenced, but each operation must still be bound to the correct
parameter owner and effective plan. Do not infer all parameters from one generic
`Parameter to adjust` screenshot.

## 6. Implementation blockers that additional pictures cannot fix

| Priority | Registered states | Required implementation or explicit remaining decision |
|---|---|---|
| P0 | S12–S15/S56 | Capture the implemented common Adaptive/custom provider integration and inventory editor; finish route-specific delivery, cancellation and sink controls. Preserve independent selection, bounded settlement and provider trust. |
| P0 | S23/S29/S32/S33 | Capture the implemented exact site-reviewed specialist→generic classification with observed-restriction precedence, new effect review and invalidated old approval. Current `--brand` cannot remove observed restrictions. Existing diagnostic exceptions are not this override. |
| P0 | S58/S60–S62/S71 | Extend the native-command panel to the adopted simultaneous actor/status contract, including firmware, local I/O and journal writer during blocked waits. Current count retention/task census is useful but does not show every actor or establish hardware quiescence. |
| P0 | S09–S11/S51–S53/S71–S73 | Finish the adopted current-attempt/log-segment status and transition presentation where absent, then capture segment start/change/none/close/failure. Existing settled segment machinery is implemented; a same-level editor visit does not establish these transitions. |
| P0 | S23/S29/S63/S66 | Capture the implemented structured sg_readcap(16) and SMART consistency observations; binary CDB decoding and a qualified native reader remain distinct. Unknown/inconsistent/unsupported geometry retains its hold/transfer; no formatting conversion or universal PI support is implied. |
| P1 | S21/S23/S29/S30/S40/S43 | Preserve the decided distinction between HP's full-read default and a content-preserving procedure. Applicable partition/filesystem/sample writes still occur. The unified Preserve data action and CLI selection are implemented and tested; capture the default-No review, changed plan and missing ordinary evidence. |
| P1 | S06/S26/S29/S41/S45–S57 | Finish remaining canonical settings/request/effective/origin ownership. Narrow self-test provenance is implemented and must be captured, but does not close the broader M1 contract. |
| P1 | S44/S46 | The [ordering decision](receipts/discard-order-decision-20261207.json) now retains optional final SSD discard, off by default. Capture its eligible/prohibited editor states and completed-prerequisite dependencies; preparation-stage discard is not implemented. |

These priorities describe dependencies already in the adopted completion work.
They do not authorize physical tests, new backends or new override powers.

## 7. Executable map and finite completion batches

The next implementer should add an executable map consumed by capture generation
and verification. This document is its input, not that implementation. One entry
must identify:

1. `screen_id`, a stable variant ID and the relevant semantic acceptance clauses.
2. The exact case and route, target/decision context, prompt occurrence or typed
   event boundary, and the scripted actions needed to reach it.
3. The raw byte range/prefix and retained viewport/frame, terminal size/input mode,
   plus stdout/stderr/event-stream files where the assertion is machine-facing.
4. Expected operation/effect/requirement state, default action, allowed return,
   exit/disposition and any deliberately absent capability. A visited label is not
   an assertion.
5. Runtime and generator hashes, artifact hashes, verification result and reviewer
   receipt. A missing/unimplemented variant must remain explicit and open.

Do not assign a frame by the first generic label alone. `Setting`, `Step`,
`Log level` and returned Start prompts recur. `logging-detail` already uses the
nested parent/answer context; preserve that fix and generalize occurrence binding
where the new map requires it. A conclusion-only frame cannot stand for an earlier
classification, exception or editor decision. For JSON routes, acceptance must
inspect the raw document/event stream; a readable image is supplementary.

| Batch | Exact work | Completion evidence |
|---|---|---|
| A | Bind every S01–S82 row and the generated fields/operations above to implemented, partial or unimplemented variants; add executable selectors/assertions without changing runtime authority. | Machine-checkable map with no missing/duplicate IDs, explicit unresolved variants and verified case/frame references. Register statuses remain planned until each accepted scope is real. |
| B | Close the adopted implementation dependencies in section 6 in reviewed slices, retaining existing positive/negative tests and meaningful source/output observations. | Source-bound behavioral tests plus actual emitted output for each completed contract. No blanket closure of M1–M5 from a narrow slice. |
| C | Rebind existing review/navigation/options/results representatives; add missing pre-start specialist/geometry/HP effects, self-test origin, generated editor and dedicated detail/group frames. | Current buffers and exact prompt occurrences, per-row semantic assertions and visual review at the relevant narrow/plain/keyboard boundaries. |
| D | Add entry/doctor/config, inventory/selector, report/completed-run and log-segment journeys that the current canonical generator omits. | Actual route-specific frames/streams for S01–S25 and S55/S68–S73 as mapped above; no fabricated UI or silently skipped unavailable route. |
| E | Finish visual/semantic review of the six successfully regenerated supplemental native sessions, then add the distinct skip/timeout/EOF/sink/nonsettlement/actor variants required by the implemented contracts. | Existing exact-source native manifest and passing automated verifier plus completed visual review; successful six-case generation alone leaves those additional variants open. |
| F | Reuse actual package rehearsal streams where their recorded scope matches, and capture the remaining installation/delivery variants. | S74–S82 route/package/transaction binding, actual frames and explicit external system/shell/platform gaps. Preserve both failed rehearsal attempts and their reasons. |
| G | Reconcile the executable map with independent screen/file projections, final source/generator identities and all retained artifact hashes; then review screen acceptance and readiness separately. | Per-variant acceptance receipts and remaining-gap report. Only reviewed, complete row scope can change `rc5_capture_status`; totals or `complete_matrix` cannot seal the interface/release gate. |

Use synthetic devices, recorded observations, disposable regular files and
ordinary-user disposable installations for these software captures. Physical
device behavior and workshop/operator acceptance remain separate evidence under
the [stable acceptance protocol](../STABLE-ACCEPTANCE.md). A final complete screen
map can substantiate the interface contract; it cannot convert software examples
into physical qualification or publish RC5/0.9/1.0 by itself.
