# DiskTest completion TODO

## RC10 — corrective engineering program (integrated development; qualification open)

**Start with the [unified specification](docs/0.9.0/rc10/README.md).** The [acceptance register](docs/0.9.0/rc10/README.md#acceptance-register) owns the requirements and evidence state. The [latest checkpoint](docs/WORK_0.9.0.md) identifies the current source and next failing cases. Earlier entries below retain their original scope.

- [x] Migrate new terminal results and qualification exports to the four outcomes with separate cause and process codes. Preserve prior stored records.
- [ ] Complete mixed-cause, recovery, controller and installation checks on the [current source](docs/WORK_0.9.0.md).
- [x] Characterize the existing control flow on all 51 built-in scenarios, 78 scripted cases and 1,536 eight-hit input schedules. Preserve the results as an engineering baseline.
- [x] Reproduce round, deadline and region exhaustion, fail-without-post cases and eight-process handover gaps. The [engineering review](docs/0.9.0/rc10/OVERNIGHT.md) is a plan and measurements of the uncorrected program.
- [x] Reproduce [missing and stale final health](docs/0.9.0/rc10/CONTINUATION-AUDIT.md#final-health-and-shared-load) and distinguish local harness timeouts from actual hardware failures.
- [x] Reproduce the [thermal, restored-settings and publication defects](docs/0.9.0/rc10/CONTINUATION-AUDIT.md#revision-2-baseline) and reconcile the private indexes and historical CLI captures. The first repairs and remaining gaps are in the [work log](docs/WORK_0.9.0.md).
- [x] Preserve T10-44 first, then T10-57 and T10-51–53. Repair the demonstrated final health, mandatory close, advisory heat and restore cases.
- [x] T10-43–44 · Retain reviewed diagnostics after corroborated initial ATA rejection and preserve both target identities on a replacement refusal.
- [x] T10-57 · Bind the prepared assessment to the job chain. Reconcile a lost publisher reply without a second publication. Reject altered decision, missing receipt and changed-mode controls.
- [x] T10-43, T10-45, T10-51 and T10-55 · Recover the six FFF read cases with changed probe geometry and independent control receipts. Preserve unresolved relapse and persistent errors. Retain advisory-only NVMe behaviour through recovery.
- [x] T10-57 · Refuse a missing, substituted or corrupted closed history, internal Debug or selected activity log before result publication.
- [x] T10-60–61 · Restore the historical profiler and independent qualification step checks. Repeat hosted verification on the integrated input.
- [x] T10-57, T10-59 · Freeze report data and the Details rows before closure, keep the committed ID on replay and reject cross-job substitutions.
- [x] T10-46, T10-55 · Apply the ordinary transfer clock to each independent recovery read and respect tighter selected time limits.
- [x] T10-43, T10-45, T10-55 · Prove the four- and twelve-fault read cases with strictly smaller paired probes, a complete independently verified partition and distinct full-window receipts.
- [x] T10-43–44 · Keep disjoint third-range evidence across two settled generic errors. Preserve separate causes and stop affected transfers on a mixed path fault.
- [x] T10-43–44, T10-47 · Continue a fully failed but settled read to its independent tail and long test. Refuse a missing or disputed dispatch receipt and retain zero credit where no read was proved.
- [x] T10-47, T10-54–55 · Check remaining rounds, exact reads, persistence endpoints and comparison feasibility before recording correction authority and again at launch. Show the zero-or-one limit in Review.
- [x] T10-59 · Show the same coverage scope inside the operation view without relying on previous scrollback. Preserve the S29 and S36 viewport checks.
- [x] T10-15–16, T10-20 and T10-43–44 · Keep an unresolved target medium window uncredited after a clean challenge. Continue separate approved reads, enforce mixed-path restrictions and collect post-health. See the [paired controls](tests/test_read_continuation.py).
- [x] T10-43–45, T10-55 · Preserve the next initial checkpoint across prior retained reads and selected round limits zero through six. Keep the exact uncredited byte count and reject mixed-path observations.
- [ ] Extend T10-43–46 and T10-55 to delayed observation, many regions, relapse and shared-controller pressure. Complete T10-44 and T10-57 across all interruptions and delivery routes.
- [x] R10-27 / T10-47 · Replay seven synthetic interruption prefixes, reject missing, reordered and mismatched dispatch records, and preserve uncertain actor custody.
- [ ] R10-27 / T10-47 · Reconcile the remaining effect boundaries, worker survival, persistence, crash and restart cases on the frozen input. Never replay a write from historical authority.
- [x] R10-38 / T10-58 · [Reconcile an external roster](docs/QUALIFICATION_REPORT.md#checking-a-batch-handover) with independent custody and retained decisions. Keep the initial failed request after a successful retry.
- [x] T10-46, T10-49, T10-55 · Verify ten late Auto queue admissions, eight selected time boundaries and four sustained-fault controls under virtual clock jumps.
- [x] T10-49, T10-58 · [Witness a synthetic shift](docs/QUALIFICATION_REPORT.md#repeating-an-elapsed-software-check) from synchronized roster through independent inspection. Reject lost journals and crossed, missing or changed output.
- [ ] R10-38 / T10-58 · Capture production requests independently before launch, verify live supervisors and reconcile cause, containment, prevention and retest evidence.
- [x] R10-39 / T10-59 · Close the original warning occurrence by finding and source command. Retain independent notices with identical human text.
- [ ] R10-39 / T10-59 · Reconcile the [worker handoff](docs/0.9.0/rc10/CONTINUATION-PLAN.md#integration-handoff) against live work. Freeze the approved rows, shadow decisions, explain divergences and retire competing logic as each replacement takes over.
- [x] R10-29, R10-40 · Preserve slow CLI cases and reconcile nested software test discovery with independently collected IDs.
- [x] R10-40 / T10-60 · Extract shared workflow and failed-read stimuli. Preserve independent case expectations.
- [x] R10-40 / T10-60 · Remove 127 imports from case modules, preserve all 2,640 existing IDs during extraction and include the new support paths in capture verification.
- [ ] R10-40 / T10-60 · Reconcile the integrated capture receipts before retiring old runners, duplicate cases and generators.
- [x] T10-43–44, T10-59 · Bind settlement order separately from prerequisite proof and check the proposed dispatch before calling a handler.
- [x] T10-46 · Queue incident probes on a shared adapter and revalidate before spending a round. Exercise abandoned tickets, inheritance and separate queues.
- [x] T10-45, T10-55 · Preserve independent observations and adverse trends when a new interval bridges two existing incidents. Refuse pooled local authority.
- [x] T10-46 · [Measure real process queueing](docs/QUALIFICATION_REPORT.md#measuring-controller-queue-pressure) at 1, 2, 8 and 16 workers with synthetic drives. Retain raw times and test altered records.
- [x] R10-41 / T10-61 · Move Adaptive LSBLK into `source/alsblk/` with an independent archive, tests and qualification inputs. Verify frozen members and independent ownership.
- [x] R10-41 / T10-61 · Move the DiskTest package and its consumers into `source/disktest/`, replace the checkout launcher with `run.py` and retain the `disktest` command.
- [x] T10-60–61 · Separate launch, installation and Python packaging. Bind both reviewed example files and the in-tree backend to the test inventory. Check isolated reconstruction and historical archive handling.
- [ ] R10-41 / T10-61 · Apply the [path map](docs/ARCHITECTURE.md#target-layout) to the remaining tools, archives and maintained docs. Coordinate each path change with its package, installer, workflow and verification consumers. [Structural acceptance](docs/0.9.0/rc10/CONTINUATION-VALIDATION.md#structural-acceptance).
- [ ] Implement the [bench temperature and defaults contract](docs/0.9.0/rc10/README.md#bench-temperature). Verify guard-off parity, explicit guards, restored choices and permitted side effects under T10-51–54.
- [ ] Replace forward-only scheduling, verify every reachable stage after failure, and prove final health is fresh before any terminal result. Keep stricter effect and custody rules.
- [x] T10-55–56 · Preserve incident ownership and merged ceilings, repeat checks after Ask, roll job history before per-file limits and verify the chain before release of a result.
- [x] T10-56 · Reserve independent job closure space before admitting live work. Check simultaneous allocations, sparse allocation, ENOSPC and descriptor release.
- [x] T10-56–57 · Keep the segment identity index bounded. Withhold publication on late loss of a predecessor or journal, a boot identity change and injected space exhaustion at close.
- [ ] T10-56 · Extend memory bounds to command and interval indexes. Check competing storage writers and independent journal limits during sustained work.
- [ ] Exercise T10-47–49 and T10-55–58 across durable effects, one committed result, UI, capacity, deadlines, long shifts and controller contention. Investigate every production error and retain its prevention test.
- [ ] Apply T10-50 in [release order](docs/0.9.0/rc10/README.md#implementation-and-release-order). Review and seal, verify the exact candidate and its downloads, then do the physical workshop pilot before stable.

- [x] Reject malformed transfer evidence, bind fio file, direction and extent, and accept a properly re-proved selective SCSI recovery. Include transient, persistent and misleading controls.
- [x] Exercise shared-name concurrency, worker loss after a partial write, a failed persistence acknowledgment, a real short EOF and temporary-file probes with injected EIO. Kernel fault injection remains environment-dependent.
- [x] Separate target-free helper dispatch, reject ambiguous history selection and report launcher and runtime digests separately. Keep historical audit bundles out of the user downloads.

See the [current recovery checkpoint](docs/WORK_0.9.0.md) for actual qualification results and remaining publication work. Use the [implementation sequence and first executable block](docs/0.9.0/rc10/IMPLEMENTATION-AND-DELIVERY.md) and [push protocol](docs/0.9.0/rc10/CHECKPOINTS.md). The W numbers group scope. Integrate storage and durable intent before enabling unattended recovery writes.

- [ ] W2 / W7 release controls — the RC9 predecessor and RC10 migration are implemented. Check the final reviewed input, including administrative and ordinary installations, fresh command evidence, terminal captures and package reconstruction. Keep each earlier result tied to its recorded revision.

- [x] Reconstructed the interrupted work on dev. The earlier unverified prototype and its claimed 16 methods remain excluded from evidence. See the [recovery handoff](docs/0.9.0/rc10/INTERRUPTED-IMPLEMENTATION-HANDOFF-2026-12-12.md).
- [x] W1 planning: preserve R10-01–12; add R10-13–22, reconcile adaptive profile/effect/acceptance, in-run incident and every stage, finite budgets, terminal focus and readability, independent recording/state/report paths and installer lifecycle.
- [ ] W2 — independent sanitized red/green fixtures and negative controls now exist for major identity, diagnostic, interval, read-recovery, state, installer and presentation contracts. Complete additional all-stage, actual native, field and acceptance tests from T10-01–42. The prior 86 methods are historical, not RC10 qualification.
- [x] W3: canonical model representation and exact diagnostic baseline provenance integrated; final independent exact-source qualification remains W7.
- [ ] W4: ATA/SAT diagnostic roles and SCSI current operation-specific activity integrated. Replay and physical positive/negative activity controls remain open.
- [ ] W5a: typed cause and interval/provenance model integrated. Complete independent review of remaining stage-specific closure and mixed-source controls.
- [ ] W5b: bounded transient read/compare recovery and disjoint read with explicit holes integrated. The narrowly eligible ordinary read-stage local correction, independent closure and exact reviewed/actual/verified scope, plus workshop-scale 208 GiB prefix/partial ENODATA and owned native endpoint/errno admission, are integrated with focused synthetic evidence. Other ambiguous mutation/stage paths stay restrictive; physical, policy and broader qualification remain open.
- [ ] W5c — durable off-target state, intent, settlement and settings-only historical recovery are integrated. Concurrent simulated jobs, loss of a worker after a partial write and missing persistence acknowledgement have regression tests. Independent review and actual interruption tests on approved hardware remain open. A previous job never authorizes a new operation.
- [ ] W6a: guided trusted installer, one schema/path resolver, persistent preferences, independent paths and maintenance integrated. Actual isolated ordinary-account installed synthetic qualification/review/restart and eight parallel cases passed at the recorded tree; exact c0adea1 isolated administrator passed; final reviewed candidate, physical and unassisted operator acceptance remain open.
- [x] T10-12, T10-34 · Lead help with the simulated procedure and data-loss warning. Group the reference by task and explain guided installation before listing switches. Check [source and installer help](tests/test_entry_guidance.py) without creating user state.
- [x] T10-34, T10-44, T10-59 · Show the live incident action in Ctrl+C status. Retire the investigation timer on an unresolved gap and clear its instruction at the next stage.
- [x] T10-34, T10-53, T10-57 · Preserve simulation scope in the final screen and saved decision. Show the effective read limits and distinguish stored correction settings.
- [ ] W6b: styled keyboard focus, precise incident/status/result and independent sinks integrated; current representative screen review passed 82/82 and 434 actual bindings in the recorded intermediate source. Exact c0adea1 software screen revalidation passed; the broader semantic redundancy and actual operator acceptance remain open; 643→0 scoped duplicate words, −3.01% total Normal / −19.44% summary in 13 exact corrected cases.
- [ ] W7 — review the [current evidence](docs/0.9.0/rc10/SOFTWARE-REVIEW-2026-12-13.md), including both sets of conflicting fio reports, the native test results and timing observations. Cross-check G1–G9 independently, seal the reviewed source and repeat the exact verification. Earlier [qualification results](docs/0.9.0/QUALIFICATION-STATUS.md) remain bound to their inputs.
- [ ] W8 — after the prerelease, run the authorized overnight and parallel pilot. Record company acceptance criteria, including any explicitly approved treatment of new remaps or defect growth. Review every discrepancy, delivery failure and historical HOLD before stable.
- [ ] W9: complete the independent candidate review, seal and publish through the guarded candidate workflow, then verify all public assets. Preserve main and stable.
- [ ] W10: complete applicable G11 stable acceptance and qualify actual stable source.

[Original RC9 postmortem](docs/0.9.0/rc10/POSTMORTEM-AND-PLAN.md) · [Recovery and verdicts](docs/0.9.0/rc10/RECOVERY-AND-VERDICTS.md) · [Presentation and paths](docs/0.9.0/rc10/PRESENTATION-AND-PATHS.md) · [Audit and T10-15–42](docs/0.9.0/rc10/SOURCE-AUDIT-AND-VALIDATION.md). Published RC9 failed field acceptance; its software/publication receipt stays historical. See the [12 December development checkpoint](docs/0.9.0/rc10/IMPLEMENTATION-STATUS-2026-12-12.md). Runtime version now identifies development RC10; no release or promotion yet.

## RC9 — field-correctness candidate

- [x] Recover the exact previously published baseline and record the bounded implementation plan.
- [x] Implement contextual SCSI SMART routes, typed activity observations, historical media evidence and canonical diagnostic recovery.
- [x] Implement opt-in operator recording, transient firmware progress and repeated-query projection.
- [x] Repair the overnight ownership/worker-exit race, bounded read-only consumer rechecks, long-stage advisory locks and exact persistence-barrier retry.
- [x] Add actual disposable-file exit/suspend regressions, independently selected SCSI SSD diagnostic routes and workshop-scale synthetic completion/missing-evidence controls.
- [x] Complete fresh development-source software and delivery qualification and review G1–G9 evidence.
- [x] Seal the reviewed inputs, complete final exact-source candidate qualification, publish RC9 and independently verify all public assets.
- [ ] Run independent controlled physical diagnosis and stable G11 acceptance.

[RC9 plan](docs/0.9.0/rc9/PLAN.md)

## RC8 — workshop candidate

- [x] Recover the frozen RC7 workshop evidence and release identity; develop on dev only.
- [x] Implement task-level progress, compact prompts, reversible target drafts, eligible selector rows and default home artifacts.
- [x] Implement version-verified managed setup, doctor, upgrade and cleanup; preserve recoverable before-images and prior ownership.
- [x] Implement exact RC8 asset labels, canonical filenames and Zstandard source delivery.
- [x] Complete exact-source automated qualification, reviewed software gates, publication and independent download verification.
- [ ] Obtain physical workshop feedback and complete separate stable/operator/company acceptance.

[RC8 implementation plan](docs/0.9.0/rc8/PLAN.md) · [Current qualification](docs/0.9.0/QUALIFICATION-STATUS.md)

## Prior RC6 work

RC6 software, documentation and delivery completed, 9 December 2026 (AEDT). [RC6 plan](docs/0.9.0/rc6/PLAN.md) · [Current status](docs/0.9.0/rc6/STATUS.md) · [Roadmap](docs/ROADMAP.md) · [Published RC5 evidence](docs/0.9.0/rc5/receipts/publication-f97f8f3/README.md).

RC5 was published on 8 December 2026 at 13:51:58 AEDT from `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`. Its release and downloads remain unchanged. Completed RC5 checks below retain their original scope; they are not fresh RC6 test results. RC6 is an explicitly requested new candidate with its own source, verification and publication.

## RC6 software, delivery and documentation

RC6 is [published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) and its complete [final workflow](https://github.com/Julesc013/disktest/actions/runs/48208916638) passed, including actual public-download verification. Original receipts are [retained](docs/0.9.0/rc6/receipts/publication-5ae4c4f/README.md). This is the later development closeout; packaged files retain their dated prepublication checkpoint and link to current state.

- [x] Recover actual RC5 tag, commit, release, seven assets and successful independent public-download verification; retain its original receipt.
- [x] Complete the bounded implementation/delivery audit, repair concrete findings and retain focused regression evidence.
- [x] Reconcile the product README, current guides, roadmap, requirements and release notes with actual behavior and recorded publication state.
- [x] Check single-file, portable source, managed, wheel and source-build routes, with exact commands, ownership requirements and local effects.
- [x] Close applicable performance/footprint findings with measured scope; keep physical throughput and sustained-history limitations explicit.
- [x] Qualify the authored runtime/tools in the full interpreter, CLI, native-file, userspace, capture, package and lifecycle matrix; retain original failures, skips and their resolutions.
- [x] Review current gate-specific evidence and requirement associations without relabelling historical execution commits.
- [x] Run the final sealed-source candidate workflow and publish the new ordinary, non-latest RC6 prerelease, preserving RC5.
- [x] Independently verify actual public downloads, source/checksums/rebuild and safe entry routes; retain the resulting receipt on dev.
- [x] Apply the prepared product homepage README after successful public verification, preserving the stable runtime and latest stable release.

## Completed RC5 software and documentation

[Integrated review](docs/0.9.0/rc5/RC5-CLOSEOUT-20261208.md) · [Exact evidence](docs/0.9.0/rc5/receipts/qualification-7e0b6d4/README.md) · [86-row review register](docs/0.9.0/rc5/completion-register.csv) · [Roadmap](docs/ROADMAP.md).

- [x] Recover actual dev, repair PTY fixture races, integrate verified gallery and native fio catalog, preserve the failed attempts.
- [x] Correct HP/HPE common procedure/default and eligible explicit HDD writes; specialist preserved read/transfer and voluntary generic preservation.
- [x] Bind native capacity/PI observations, exact target/layout, reviewed classification and independent hard gates/fresh approval.
- [x] Canonical selections/context/capabilities, typed preferences, explicit self-test requirements, preferred/strict backend and recovery.
- [x] Bounded common inventory providers, internal target selector, provider settlement/cancel/trust and actual delivered-route controls.
- [x] Canonical command/actor/recording/events, independent finalizers, truthful status/progress and independent log/display choices.
- [x] Review all 82 registered software screen contracts, 416 semantic frame bindings, 19 representative PNGs including widths/resize and actual native/admin variant receipts.
- [x] Verify integrated regression: nine interpreter lanes × 2,193 methods, no failures/errors/skips, 43 CLI cases per lane and 12 named userspaces.
- [x] Verify 61 required native disposable-file checks, both pinned upstream fio builds (61 checks and 9 native methods each), native floor/ARM smoke and below-floor/Darwin refusal.
- [x] Verify five applied paired performance budgets and 11 bounded stream/ observation stress cases; retain earlier failures and growth limitations.
- [x] Verify four formats, 44 independent downloaded-asset guide/lifecycle checks, 52 isolated administrator checks and 140 companion methods.
- [x] Review 172 inherited requirements, 86 work/backend/fixture items and 33 supplemental families against actual named method and scoped evidence.
- [x] Reconcile evergreen README, quick start, current guides, support, changelog, consolidated roadmap and exact release usage table.
- [x] Retain complete original integrated and native receipts.

## Completed RC5 publication

- [x] Seal G1–G9 with the actual reviewed tracked-input fingerprint.
- [x] Run the final exact-source matrix and publication preflight on the sealed source: [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/47973033301).
- [x] Publish non-latest RC5 from its exact candidate branch.
- [x] Verify actual public tag, commit, seven assets, latest stable pointer, download checksums, independent rebuild and safe smoke (G10); [original verification receipt](docs/0.9.0/rc5/receipts/publication-f97f8f3/postpublication-verification.json) retained from the successful hosted run.

## Stable 0.9 and 1.0 (external to the software candidate)

- [ ] Perform applicable named [19-case / 190-check physical qualification](docs/PHYSICAL_QUALIFICATION_TEMPLATE.json) on authorized expendable hardware, including cache/barriers, firmware, hotplug/interrupt, multiple drives, controllers, geometries/PI and specialists.
- [ ] Conduct observed novice/expert task pilot and fix/retest actual findings.
- [ ] Obtain authorized company/work-order acceptance and freeze the public scope. Do not advertise unobserved hardware.
- [ ] Complete distinct stable-source settings/package/install/rollback, design and release approval (G11).
- [ ] Qualify actual 1.0 source, unset optional recording defaults to None and preserved explicit selections; independently approve publication.

## Deferred / evidence-driven engineering

- [ ] Qualify actual booted distribution kernels, RHEL enforcing SELinux, rescue boot/overlay/persistence and additional hardware/port combinations.
- [ ] Measure equivalent approved fio/dd workloads, sustained recording, retained-history memory growth and parallel contention on real benches.
- [ ] Address further measured structural, performance and usability findings with focused changes and affected-contract verification.
- [ ] Independently qualify new native backends, unusual formats/PI, remote fencing, scheduler, package/repository or Windows/macOS/BSD projects before enabling them. These are explicit excluded effects/claims.
- [ ] Owner selects license and recovers missing historical original bytes.

The candidate is a software milestone, not a field-maturity guarantee. [Stable acceptance protocol](docs/0.9.0/STABLE-ACCEPTANCE.md).
