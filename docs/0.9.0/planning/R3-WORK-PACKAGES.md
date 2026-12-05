# DiskTest 0.9.0 — R3 work packages and next-turn handoff

**4 December 2026, AEDT. Planned implementation, not completed work.** Read DiskTest-0.9.0-Master-Specification.md first. This sequence replaces the original 16-step and Rev2 20-step execution instructions. R3 retains the broad Rev2 ordering, incorporates fresh counterexamples and settles interface/release ambiguities. Original IDs remain intact in requirements.csv.

## Entry instruction for the implementation turn

> Implement DiskTest 0.9.0 from this consolidated handoff. Inspect current repository instructions, status, refs and HEAD, preserving intervening work. Use the master specification and all required rows of requirements.csv. Begin with source-bound old/new mixed-fault and worker-control regressions, then close the first correctness gate before broader core features. Preserve the unchanged independently managed Adaptive LSBLK component. Work in frequent coherent commits, with a tracked checkpoint containing actual source and test evidence. Complete the required software scope and record explicit dispositions for conditional work. Run the applicable interpreter, native-command, terminal, installer and exact-package gates. Complete authorised named physical/operator qualification where actually available. Merge and publish the exact validated source within the user's release instruction only when its applicable gates pass; otherwise finish and identify the concrete candidate and the missing external gate. Do not reopen settled routine choices or treat old receipts as new tests.

This opening is a suggested next instruction, not a claim that implementation/publication was authorised or performed during the planning turn. Once requested, routine reversible implementation choices do not need repeated approval. Hardware effects still depend on the identified current target and actual authorised scope.

## Before the first edit

1. Inspect instructions, branch status, remotes, refs, ancestry and current runtime hash. Freshly compare with the recorded baseline; do not reset newer source. Use an isolated branch/worktree where useful.
2. Inspect release.yml and product-routing scripts. A runtime change reaching main currently triggers publication. Do not merge incomplete increments into that path.
3. Verify the handoff manifest and original inputs. Extract the supplied source only into a deliberate working copy. Preserve historical evidence unchanged.
4. Start docs/WORK_0.9.0.md with the actual baseline, accepted scope, requirement dispositions, gate state and next increment.
5. Confirm test prerequisites by actual tool identity. A different program called fio is not Flexible I/O Tester. All initial native experiments use disposable regular files and owned processes.
6. Carry the current red baseline accurately: one long-path UI test failure and the source-bound counterexamples. The two native skips have a separate successful supplement, not a rewritten full-suite receipt.

## Dependency and promotion rules

R3-02 and R3-03 can develop in parallel on isolated work, but G1 needs both plus R3-04 and relevant positive controls. UI/autonomy integration cannot conceal an unresolved G1 failure. Frozen companion packaging/installer foundations can progress independently. Consolidate common semantic records before integrating reports and new UI.

A commit should explain the problem, resulting behaviour, why the boundary is safe, exact validation and remaining limitations. The numbers below describe coherent increments, not a rigid commit count. Split substantial steps into reviewed subcommits or keep inseparable changes together.

A deliberately red regression checkpoint is permitted, labelled and kept out of release. Preserve an exact named failing corpus. Introduce lower-priority feature regressions in their own increments or explicitly list them as still red; do not call all tests green after closing only G1.

## R3-01 — Record the source-bound regressions and positive controls

**Purpose:** Make the actual defects reproducible before changing their expectations.

Carry the two original async access/capability/I/O cases, the correctly classified path/media retry control, pure-capability recovery, four new optional-NVMe fault mixtures and their three controls, native fio ownership/pause/deadline cases, typed-stop accounting, and the constructed detached/closed-pipe overlap with same-group control. Preserve exact inputs and source/tool hashes. Inventory later provenance/recovery/UI regressions without mislabelling them as passed.

**Acceptance:** Every intended injected path has a positive witness. The red cases fail corrected-behaviour expectations for the right reason. Native cases observe the workload, not just UI text. No physical target is accessed. The checkpoint is explicitly unreleasable.

## R3-02 — Correct all mixed causes, remedy admission and finding closure

**Purpose:** Prevent compatibility recovery from erasing faults.

Retain all material original causes. Require the common guard before both required-read and optional-query alternatives. Resolve only a demonstrated compatible cause; later syntax success cannot resolve a path/media cause. Audit other fallback and direct finding-mutation entry points. Keep exact original evidence even when the present summary becomes concise.

**Acceptance:** Both old false-PASS cases and all four new optional cases cannot gain PASS or inappropriate later workload. The correctly classified retry control does not retry. Pure compatibility recovery still runs and satisfies its unchanged requirement. Controls cover permutations, unknown partial effects, capture truncation, timeout, lost ownership and unrelated findings.

## R3-03 — Qualify the actual fio/worker process model

**Purpose:** Align owned-actor detection, pause, deadlines and completion.

Implement the selected bounded backend configuration, with explicit fio thread mode as the measured candidate. Update the command builder, strict validation, preview, fingerprint, capability checks and provenance together. Inventory supported native actor topologies and reject unsupported ones before effects. Do not create name-based exemptions or rely on a periodic ancestry scan as universal containment.

**Acceptance:** Native production-command tests cover pinned descriptors, samples/verification, compare and supported read engines/modes where disposable files can prove them. Actual actors cease new submissions during the claimed pause. Leader loss/closed pipes do not falsely establish quiescence or permit replacement work. Timeouts remain effective and legitimate foreign consumers remain detected. Record lower-layer and hardware limits explicitly.

## R3-04 — Preserve typed stops and terminal command records

**Purpose:** Retain the real cause, actor state, effects and elapsed work.

Carry expected guard types through observation workers, Runner, execution and assessment. Keep unexpected exceptions distinguishable. Record original and cleanup causes, partial evidence and bounded actor identity. Create exactly one truthful terminal command event after termination, or an explicit unresolved/pending state while work may continue. Admission refusal is a separate event.

**Acceptance:** The existing five negative callback cases retain correct causes/accounting; success, output failure, actor uncertainty and duplicate events are covered. No partial work becomes completed coverage. G1 requires R3-02–04 and relevant prior positive controls green; other open gates remain named.

## R3-05 — Make cached observations and planned commands unambiguous

**Purpose:** Eliminate execution-looking replay and stale cross-target presentation.

Carry observation/command ID, target epoch, capture start/end, original status, raw reference and completeness. Label planned versus executed versus replayed data. Deduplicate presentation within matched context without dropping distinct observations. Compact recovered optional-page explanations while retaining the originals.

**Acceptance:** The blocked-stop replay issues zero extra commands, preserves its actual capture time and does not appear to be fresh final health. Same text on a changed target/epoch remains distinct. No-log and delayed/repeated presentation cases are covered.

## R3-06 — Apply one recovery-mode and budget contract

**Purpose:** Make Auto, Ask, Stop and zero/exhausted allowances mean the same thing everywhere.

Implement the master specification's initial-selection/recovery/control distinction, current default/range/shared allowance and consistent reservation/debit. Ask requires one explicit recovery decision and cannot silently become Auto unattended. Stop/zero do not disable mandatory containment or evidence preservation. Document and migrate any settings semantics.

**Acceptance:** Test each actual optional-query/read/firmware transition with positive Auto, accepted/declined Ask, unattended Ask, Stop and zero/exhausted budgets. Show the attempted branch and debit. No retry is exempt merely because it is called investigation. No added question in ordinary preapproved Auto recovery.

## R3-07 — Consolidate evidence, assessment and canonical results

**Purpose:** Establish one authority for requirements, findings and results.

Extend existing operation/evidence/approval interfaces rather than add another planner. Separate capability, applicability, permission, selection, requirement and completion. Give causes valid lifecycle rules and explicit provenance. Separate canonical result codes/exit mapping from friendly headings before changing public text.

**Acceptance:** Terminal, optional report, event history and exit mapping agree. Invalid/duplicate/stale records cannot complete or close work. Existing exit behaviours remain compatible. Unsupported optional evidence can remain an optional gap while genuine faults cannot be ignored because the query was optional.

## R3-08 — Reconcile common procedure, effective settings and acceptance policy

**Purpose:** Preserve the actual accepted HDD/HPE/SSD behaviour and remove contradictory policy explanations.

Use one common procedure with the selected workshop defaults. Do not infer inability from a brand, expand SSD work silently, or credit generic metadata as required array acceptance. Derive setting editability/default explanations from effective policy. Preserve required versus conditional firmware decisions and exact host coverage.

**Acceptance:** Paired applicable/inapplicable/permitted/blocked profile cases pass, including HPE required read and explicit HDD write. Mandatory settings are visibly required, not ineffective toggles. Any customer/brand rule retains its actual source and effect. Required host/firmware distinctions remain intact.

## R3-09 — Bind every native adapter to commands and evidence

**Purpose:** Make backend identity, scope, processes and completion auditable.

Consolidate exact argv builders/validators, range/geometry, tool identity, state freshness, effect and completion predicates. Cache stable facts only under identity/version. Preserve existing NVMe initiation; consider direct state/result/health or read-only HBA additions only with actual fixtures and a demonstrated need.

**Acceptance:** Production previews match executed contracts, wrong similarly named tools are rejected, unknown/malformed schemas are explicit and variants cannot widen effects. Conditional additions receive a supported-evidence or disabled disposition. Required current-state observations remain fresh. No write-as-capability-probe, implicit install/reset/unlock or arbitrary backend string.

## R3-10 — Complete bounded common remedies and runtime adaptation

**Purpose:** Encode supported investigations as finite reviewed transitions.

Use shared triggers/disqualifiers, cause set, fresh checks, effect/range equivalence, evidence target, budget and consent. Preserve mandatory gaps and conditional long-test policy. Prevent repeat cycles and uncontrolled writer replay. Improve path/host/device attribution where evidence permits.

**Acceptance:** Every implemented route has an actual execution witness and a disqualifying control. Optional unsupported pages recover when eligible; faults/unknown activity remain represented. A later success closes only its legitimate cause. Required host work cannot be replaced by firmware evidence.

## R3-11 — Strengthen identity, ownership, session and recovery boundaries

**Purpose:** Keep target and activity authority valid across every phase.

Bind full device/namespace/controller context, aliases, parent/child endpoints and connection epoch. Preserve guarded cleanup and settings-only recovery. Define schema migration/rejection. Implement guided rediscovery only within verified physical procedures. Evaluate optional block-node coordination without self-deadlock.

**Acceptance:** Same path/new target, duplicate identity, current-use change, controller-scope conflict and invalid recovery cannot reuse authority. Unknown workers prevent replacement and cleanup mutation. Existing correct cleanup controls stay green. No claim of distributed exclusivity or locks surviving process/host death.

## R3-12 — Add optional qualification reports and coherent evidence saving

**Purpose:** Project the authoritative assessment into explicit persistent outputs.

Add a separately versioned qualification-file format, independent of doctor JSON and private recovery. Include approved profile, target/tool/source identities, precise coverage, causes, changes and pending work. Support explicit late save only for retained data, with unavailable earlier detail disclosed. Preserve existing file-target/collision guards.

**Acceptance:** No default file creation or machine-stdout contamination. Failed/partial/interrupted/successful runs agree across outputs. Saving failure remains separate from device failure and respects any required reporting obligation. No report can reauthorise a device.

## R3-13 — Implement discoverable navigation and deliberate approval

**Purpose:** Make ordinary use understandable at the decision point.

Create one action model for keyboard and line modes. Show Options/Details/Change drive/Help/Quit; retain semantic expert aliases. Implement the selected Escape/Back rules and explicit target-session lifecycle. Preserve one scoped Yes, default No, protected Quit, Enter-only completed-stage pauses and repeated Ctrl+C controls. Bind inputs to their decision generation.

**Acceptance:** Real PTY event tests cover arrows/Tab/Escape, partial sequences, typed words, typeahead/paste, repeated Enter, EOF/TERM/HUP, resize and disabled colour. Without usable interactive input, SIGINT requests stop without prompting. Bound control requests/escalation/observation, not a guaranteed time to quiescence of kernel-blocked I/O; retain pending/unknown state where required. No hidden logged Back exit, stale queued consent or invisible selectable row. Root Escape remains review; deliberate Yes focus plus Enter approves once.

## R3-14 — Make settings, progress, results and commands truthful

**Purpose:** Align presentation with effective work and preserve useful terminal history.

Restore parent context after settings edits. Show meaningful plan/execution states and disabled logging dependencies. Lead with stop/result and safe action, then optional detail and a compact final footer. Label aggregate work, verified/persisted credit, deadlines and autonomous firmware activity correctly. Separate exact command rendering from prose wrapping.

**Acceptance:** Named 60/80/100-column/24-row fixtures keep target/effect/default/actions visible; wide/plain/light/dark/short layouts remain usable. Long paths/quotes/Unicode reconstruct intended argv. Progress/error concatenation is fixed. Renderer failure cannot delay containment. LSBLK output remains untouched.

## R3-15 — Add advisory inventory and correct launcher boundaries

**Purpose:** Deliver the requested lsblk-before-disktest workflow without weakening authority or scripts.

Implement bare-interactive default listing, explicit optional listing for other interactive uses, selected-provider/native/sysfs bounded fallback and cancellation separation. Preserve argv/stdin/status and avoid duplicate parser or tables. Implement current-shell and executable paths distinctly, including recursion/reload behaviour.

**Acceptance:** Existing provider/config remains intact. Ordinary listing failure can reach the engine; cancellation and unknown provider activity cannot unexpectedly escalate. Already elevated launch uses only trusted system routes or skips listing. Existing machine output is unchanged. No human-table scraping becomes target selection.

## R3-16 — Deliver independent installation, activation and rollback

**Purpose:** Provide one practical installer with independent product ownership.

Implement portable/custom/user/system destinations, reuse-first selection, per-product Bash/Zsh activation and preview. Record owned/external files and config sources. Stage/verify, define an activation point and recoverable multi-file transactions, detect concurrent/local edits and preserve backups.

**Acceptance:** Offline and exact-release paths, missing network, quoting/permissions/symlinks, interruptions, rollback failures, relocation and independent uninstall are covered. A DiskTest action cannot upgrade/remove/reconfigure Adaptive LSBLK. No universal atomicity claim from one rename, arbitrary eval, sudoers edit or mandatory framework.

## R3-17 — Make publication product-specific and freeze companion bytes

**Purpose:** Distribute two independent products without cross-triggering releases.

Add product-tag/asset selection and separate manifests/validation. Preserve the original companion ZIP and all members; package installer support externally. Explicitly map distribution 2.0.0 to runtime 2.0. Combined download remains optional packaging.

**Acceptance:** Every frozen byte matches. Companion releases retain make_latest=false; companion-only changes cannot publish DiskTest. Wrong SHA/version, immutable collisions, drafts/prereleases, missing assets and historical releases are tested. Current outer setup instructions resolve the frozen manual's different standalone alias advice.

## R3-18 — Integrate the meaningful regression and measurement layers

**Purpose:** Test the real changed contracts rather than accumulate method counts.

Run source-bound cross-layer corpora, supported native production-command regular-file tests, exact coverage tails, actual PTY/shell/installer matrices and negative boundaries. Preserve old native tests but strengthen pause evidence. Compare fixed baseline performance/output using relevant repeated trials and disclosed noise.

**Acceptance:** No false PASS/device-FAIL/avoidable abandonment in the covered labelled cases. All required software tests pass with each prerequisite/skip treated explicitly. No declared supported path is validated only through a bypass seam. Proposed matrices become executed evidence; missing physical/human tests stay missing.

## R3-19 — Freeze the candidate and complete named qualification

**Purpose:** Make the full implementation concrete, reviewable and source-bound.

Complete current docs, help, support/procedure/install/report guides, roadmap, requirement dispositions and release notes with natural paragraph wrapping. Commit the candidate, build/test it, generate runtime-bound captures and retain external/CI receipts. Conduct the applicable authorised hardware and unassisted operator tasks; preserve exact identities and limitations.

**Acceptance:** Every required requirement has implementation and evidence references; conditional items are supported or explicitly disabled. No known advertised P0/P1 correctness/operator-control defect remains. Missing hardware/human evidence produces an honest candidate and open-gate list, not a false stable result. Avoid impossible self-referential commit hashes in checkpoints.

## R3-20 — Verify exact merge/publication and finish delivery

**Purpose:** Publish only the source and products that actually passed their gates.

Within the current release instruction, validate the exact candidate/merge source, run the applicable pipeline, rebuild and inspect extracted packages, stage draft assets/checksums/receipts and publish consistently. Keep main's automatic publication implications explicit. Synchronise branches with expected-head checks and preserve concurrent work.

**Acceptance:** Public tag points to the intended commit; literal version, member/archive hashes, permanent validation and product/latest routing agree. Verify public downloads and installation behaviour. Report source/commit/release identities, actual tests and remaining limitations. If an external gate blocks stable publication, finish all authorised software and state precisely which gate remains; do not claim merge/release occurred.

## Completion records and next-turn recovery

After each coherent checkpoint, record:

| Field | Required content |
| --- | --- |
| Step and status | R3 ID/substep; intentionally red, partial, software candidate or release-eligible |
| Source | Actual branch/HEAD/tree/runtime hash, ancestry and clean/dirty state |
| Change | Problem, resulting behaviour and affected boundaries |
| Validation | Exact command, interpreter/native tool identity, pass/fail/skip, source-bound receipt |
| Gate state | P0 causes/closure, worker control, typed stop/accounting, remaining functional and external gates |
| Requirements | Closed/in-progress rows and evidence; conditional disposition |
| Next | One concrete action and expected files/tests |
| Authority | Current implementation/release scope and any actual physical target/effect boundary |

A checkpoint cannot include its own containing commit hash without changing it. Use the previous checkpoint SHA/current source manifest and externally attached or subsequent commit identity. On resumption compare the checkpoint with actual source and preserve present work. Never indiscriminately kill processes by name; test harnesses clean up only recorded owned identities.

The source-bound evidence is already sufficient to start R3-01. No separate planning approval is needed after the user requests implementation. Completion remains the defined behaviour and its applicable evidence, not the end of a chat or a fixed number of commits.

