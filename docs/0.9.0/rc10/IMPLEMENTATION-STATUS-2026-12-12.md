# DiskTest RC10 — integrated engineering checkpoint

12 December 2026 AEDT. This is an intermediate development record, not a completed release. It distinguishes code present on GitHub from work in progress and physical acceptance.

## Current review — after performance correction

The previous checkpoint has advanced to verified GitHub dev `2442c5ee2e928ecab471bfdeae5c36d7b9bc9d9f`, exact local `1e2fcad7e0385a9ad2aa4c76397c68933418aa39` tree `52a9456f39ffe4fb27230add53b5b85d3fa0e0f8`. The working integration subsequently retains the passing performance receipt. [Raw exact-input offline receipts](receipts/software-checkpoints/README.md), [current package audit](receipts/installer-package-6365372.md), [performance receipts including failed and passed runs](receipts/w7-local-profiles/README.md) and [stage-level review](STAGE-RECOVERY-AUDIT.md) provide the detailed evidence. Only the earlier intermediate package, software and capture sources are credited for their exact scope.

- Corrected full local suite at `764425b`: 2,455 methods, **2,441 passed, 14 skipped, 0 failed, 0 errors**, source/test/fixtures unchanged. Missing native fio is not a pass.
- Current synthetic CLI at `6365372`: **51/51**, source unchanged under version-aware independent recovered-result checks.
- Four actual formats at `6365372`: twice built bit-identically; 12,210 extracted verifier checks, 10 entry-point / public-delivery smoke checks (local assets, not a public release), 114 managed lifecycle checks. ZIP 121,860,790 B; 12,356,938 B below 128 MiB cap. System write scope refused without elevation; administrator scope unavailable here.
- Exact paired gate `e317223`: **pass**, 100 measured fresh processes. HDD median wall +10.1%, SSD +13.7%, restricted -14.3%, encrypted +8.5%, plan -12.1%; no failing RSS gate. Previous failures retained. Possible brief focused integration overlap recorded; no sample removed. It is not a physical throughput measurement.
- Serialization equivalent-byte/fault/supervision controls followed by 55 integrated focused methods all passed. New exact `e317223` full local suite ran 2,463 methods: **2,449 passed, 14 skipped, zero failures/errors**, source/test/fixtures unchanged. It binds runtime SHA-256 `a39114c0cac1f14863d1b7f078953533b0d2d7e2c5044d9371fae5eecb99c9b1` also used by the local capture/performance matrix. Native disposable-file harness failed at unavailable fio executable; ext4 tools and administrator scope also missing.
- Hosted [nonpublishing preflight](https://github.com/Julesc013/disktest/actions/runs/48948691494) succeeded at dev `2442c5e`; [Verify](https://github.com/Julesc013/disktest/actions/runs/48948691438) queued when inspected. Earlier runs may cancel on dev updates; final frozen inputs must finish. Readiness register remains open.

### Corrective requirement disposition

Every row below is a *development implementation disposition*, not acceptance of the full T10 matrix. Positive synthetic and negative fixture evidence is distinguished from operator, company and physical work.

| ID | Implemented / investigated | Outstanding evidence or implementation boundary |
| --- | --- | --- |
| R10-01 | Shared ATA representation/selection binding; exact geometry, identity and target check; field-derived and mismatch controls. | Representative real bridge/controller/target selection. |
| R10-02 | Typed SMART roles, optional capability alternatives, zero vs nonzero counters, required narrower observation fails closed. | Actual narrower observation during physical HPE procedures; historic missing responses cannot be invented. |
| R10-03 | SCSI current readiness, explicit activity and restriction separately; bounded attempts and unresolved response controls. | Known-active/idle physical controls; original Samsung zero progress/descriptor status still unresolved. |
| R10-04 | Diagnostic-only baseline retained owned SMART source and independent completeness validator. | Physical replay, final exact candidate qualification. |
| R10-05 | ENODATA/fio errno semantics; grouped CDB/sense/request/sector and clocks; exact bounded diagnostic and conditional correction. | Real same drive/controller/path isolation and conflicting clock relation unresolved. |
| R10-06 | Prior ownership/worker exit guards remain; exact temporary host-buffer barrier retry and new state/transport tests, no lost custody. | Local native fio skip; actual long overnight reader/HBA/parallel workload. |
| R10-07 | Mandatory independent job ledger and durable intent/settled proof; historical current/invalidated ranges and bounded inspection. | Native crash/reboot, multi-hour history and true persistent reauthorization; only settings-only restart implemented. |
| R10-08 | Verified archive, managed lifecycle, repair/reset/rollback/purge, exact ZIP and guide tests. | Actual final integrated administrator and unassisted operator route, complete managed launch race proof. |
| R10-09 | Current defaults and canonical result/why/next; separate private Debug/job/output directory and exact evidence. | Remaining Normal word target and actual operator comprehension. |
| R10-10 | Failure-first red/green remote fixtures, historical replay no fabricated source, version-pinned RC9 comparator and open readiness. | Actual complete interpreter/userspace/native and all requirement dispositions, physical pilot. |
| R10-11 | Exact ranges, comparison and persistence separated; historical versus stage proof/invalidation, no inferred endpoint coverage. | Native backend/physical cache, optional discard geometries and specialist validation. |
| R10-12 | Protocol-specific cause attribution and guard, preserve unknown/mixed cause. | Actual HBA/controller/path cross-testing, firmware/geometry/support envelope. |
| R10-13 | In-run read/compare recovery and safe independent intervals with holes; recovery matrix audited all 14 stages. | Generalized mutation remedies at sample/metadata/filesystem/zero/teardown/firmware are not all implemented; unknown effects remain restricted. |
| R10-14 | Correlated CDB and block position with precise independent fresh read, no guess from dd progress. | Archived HPE clocks conflict; fresh physical evidence. |
| R10-15 | Reviewed scoped ATA/SCSI ordinary read-only-*principal* procedure can have one approved exact physical-sized write remedy; no default full overwrite HP/HPE. | Broader sample/compare/write-stage remedial routes, repeat cycles and actual media repair evidence. Preserve-data forbids any mutation. |
| R10-16 | Clean/recovered/remediated PASS with complete independent proof; preserve original fault, genuine FAIL/HOLD/STOP. | Explicit company policy for newly proven defect growth; no waiver or assumed remap. |
| R10-17 | Defaults 10 rounds, 3 write cap, 3 stable, 900 s/32 regions/7,200 s; overlap budget, zero and Stop controls; actual one local attempt today. | Multi-cycle write policy needs separate effect proofs; multi-hour budget and sustained resource tests. |
| R10-18 | Exact owned proof per kind and stage, expected data and generation invalidation, accepted vs historic coverage. | Complete native workload/fault-injection and physical verification limits. |
| R10-19 | Explicit failure dependencies, all-stage audit, safe compare and temporary exact barrier routes; obsolete unproved direct zero retest removed. | No automatic ambiguous GPT, sample, filesystem, discard, firmware or detach replay. T10-25–31 remain partial. |
| R10-20 | Bold focus, Unicode/ASCII/capability fallback, Ctrl+C custody/details, summary comparison and actual captures. | 25% broad word target not established; 422 actual markers verified across 82 registered screens, 74 contracts closed, eight additive contracts under review; actual unassisted operator acceptance open. |
| R10-21 | Four paths, schema-4 adoption/save/reset, editor, exact file overrides and backing checks. | Real sudo/root/ordinary launch and physical off-target storage qualification. |
| R10-22 | Independent mandatory job history, off-target destination/ownership, bounded inspection, mandatory close before optional report, fail-closed controls. | Native crash/power-loss and long parallel runs; exact final installer/admin lifecycle. |

### Release decision

The appropriate target remains an RC10 *prerelease*, never automatic stable promotion. All R5-G1–G9 must be source-bound, reviewed and sealed before the candidate branch is created. G10 public byte verification follows actual publication; G11 physical/operator/company and distinct stable source are separate. An offline clean suite, successful ordinary-user install or current paired pass cannot establish all these gates. No tag or publication has been attempted, and physical devices were not accessed. The user authorized release only when the applicable gates genuinely pass.

## Earlier updated integrated checkpoint — 18:38 AEDT

The runtime/installer/testing slices have advanced through verified remote dev `449a7376121cb54fac24b521a6768351d326f165` (local `764425b95b2f446a22dfdd837ef042b8a0a39734`, tree `07881adb1a99765413d1bd536da9b5504df5e9dd`). Later capture/verification corrections must still be integrated and tested. No candidate tag was made.

| Correction | Verified work ref commit | Actual evidence and remaining limit |
| --- | --- | --- |
| Narrowed SMART admission | `f09be0cbf4ccd2c70eed67484200b03a0463c66b` | 244 focused methods; failed/declined mandatory alternate remains restrictive even if extended query exits zero. Exact field replay retained, missing alternate explicitly synthetic. |
| Stage review | `5ff1f5edef328f19b494eeace0b7b515b8b80eeb` | 138 focused; [all fourteen registry operations audited](STAGE-RECOVERY-AUDIT.md). Comparison and pure temporary barrier recovery; retire unproved direct zero retry. Uncertain metadata/sample write effects remain HOLD. |
| Local read correction | `904961adfa4a6dd6af6ad816e35c1b6a8258aa51` | Two positive synthetic HPE procedures, including broad CDB containing reported sector and separate exact reproduced block. Negative clock/address/effect/custody/barrier/compare and late-read controls. One conditional correction per incident, ATA/SCSI ordinary read stage only. No hardware remap or acceptance inferred. |
| Historical settings caps | `0cbb6953756993748ac2029badeb74c3238f860c` | 93 focused; explicit current stricter caps and recovery modes remain selected, plan shows effective write limit. |
| Historical interval inspection | `c99c60955c3daff52e5cb108c1e9ff6c38beebf4` | 34 focused plus 2 inspector methods; reconcile settlement/coverage/invalidation and unknown ranges, cap display without inventing coverage. |
| Compact result | `0f0a540c58e32fe19a155686c8dc80b48495c425` | 137 focused; [13-scenario measurement and actual PTY review](receipts/w6-summary-compaction-20261212.md). 19.5% shorter final summary, 3.4% shorter overall Normal, three redundant classes eliminated; 25% goal and all 82 screen states not accepted. |
| Actual installer journey | `e1a5f37bdaa0299aaff620ac20847fb7a08eba33` | [114/114 actual managed lifecycle and 14/14 guide steps](receipts/installer-integrated-local.md), exact earlier RC10 source ZIP, ordinary user disposable root; final exact source/admin remain open. |
| Durable transport | `2f91fc1711e3f81b4973fa4a0b1b05be5cfb4107` | 160 focused, combine write + sync acknowledged only on actual completion; adaptive waitpid polling retains custody. Fresh applied paired performance gate required. |
| Job close/report order | `54af8516bb672a42cc0ffb73c160c49921da1670` | 31 focused; failure injection demonstrates HOLD exit 2 without optional PASS report; mandatory clean close required first. |

The [first full integrated run](receipts/2026-12-12-integrated-8166fb3.md) executed 2,423 methods, 5 failure entries across 4 distinct methods, 14 unavailable-native skips, no errors, inputs unchanged. Later actual corrections cover those entries; do not rerate that earlier run. The subsequent combined `907f35e` (remote `c745e8876d2928f43ee0c843c06b18756e436105`) passed 225/225 focused methods in 43.762 s; `764425b` then passed 32/32 closure/transport/history/proof methods in 23.444 s. A fresh full suite is running on the latter tree.

Applied paired performance on the earlier `8166fb3` tree failed (HDD wall median +30.7%, SSD +29.8%, encrypted +42.8%; no RSS failure; 100 fresh measured processes). Preserve the failed measurements. Profile identifies supervised journal/worker IPC as a principal cost. Re-measure after the transport correction; do not waive the budget.

## Earlier exact source and persistence (historical checkpoint)

- Start of this execution: remote dev `6edb40049a7cc39f1e0315c314defee09bff0595`.
- Integrated checkpoint: verified remote dev `20ac3f6f4dee5503d192fb7d6f2ce4c5140d9192`, tree `78376584ec448524614227bd9c6c9242fb17e71b`; the local commit `8166fb304eafd7f74b45ba3739daf6b42314fd98` has the same tree. GitHub commit creation preserved parent topology and exact tree bytes; local and remote commit metadata differ.
- Published RC9 `430bb4ce51f4541e8ce15bb9556d540103385b74`, main `367e59f98f16512a678aa194628821c87a4e5681`, stable tag v0.8.5 unchanged in direct ref comparison. No RC10 tag.
- Runtime identifies 0.9.0-rc.10; readiness G1–G9 open and fingerprint unset. Release branch not created.

| Work slice | Verified work ref checkpoint | Actual scope |
| --- | --- | --- |
| Identity/protocol intake | `d35008c45960990a7977a45c34e19e988738c083` | Unified canonical identity; source-bound SMART observation; typed optional ATA diagnostics; SCSI activity/readiness distinction. Captured ambiguous SAS state not invented idle. |
| Attribution/coverage | `f2e6d917` (work/rc10/proofs) | Native ENODATA/fio classification, grouped device/command/kernel chronology, interval and generation evidence; independent read recovery closure. |
| Transient/partial read recovery | `ceb5789293a04c9fada38414ed201ccedd33b2c2` | Shared bounded run/region budget, exact read/compare rechecks and remaining bytes, fresh custody, owned health evidence, unresolved disjoint reads with honest holes. Original incident retained. |
| Durable state | `52aba6e751e0d5e4dbebf51a3b81a1f7f5467f49` | Independently configured directories, schema-4 preferences; mandatory off-target journal, bounded inspect, durable intent/settled/proof, settings-only recovery. No blind resume. |
| Installer | `b4fdfc1e` (work/rc10/installer) | Verified ZIP staging, guided and explicit transactions, repair/reinstall/reset, scoped purge, active managed process guard and rollback. |
| Terminal | `6b149572099bce24da4b88fc232099c4f8f32222` | Focus, capability fallback, pause/details, status, semantic projection, interactive directory editor, capture harness. Full current screen map review open. |
| Release controls | `60d8b7d` (work/rc10/delivery) | RC9 predecessor, RC10-specific route, package checks, preservation of prior publication and open version-specific readiness/screen map. |
| Local remediation | `ad541bcbb1fa22d54751b80ddacbfc633e0d7aab` (work/rc10/local-remedy) | Work in progress; tested conditional scope preview, **not** a completed mutating recovery route. |
| Other stage recovery | `4ab40ffdda2551033e0a601ae19ce114b1707277` (work/rc10/stage-recovery) | Red witness, not yet implemented/merged in this tree. |
| Field replay admission | `41e2505e793e77a96fa644110316775df3581b2e` (work/rc10/qualification-replay) | Red witness: unsuccessful mandatory alternate SMART query even when original status zero. Do not admit destructive work on unproven health. |

## Evidence

Integrated exact tree: command `PYTHONPATH=tests python3 -B -m unittest -q test_rc10_intake test_rc10_proofs test_rc10_state test_rc10_ui test_rc10_path_editor test_rc10_installer test_rc10_delivery test_rc10_recovery test_rc7_surface_recovery test_rc5_registered_matrix test_rc5_selection_origins`; Python 3.12.16; **127 methods, 0 failures/errors/skips**, 20.300 seconds. This is focused synthetic/offline verification only. Full suite on this exact tree started; result not yet available at this checkpoint.

Separate earlier branch runs include intake, proof, state, presentation, installer and delivery tests. Some overlap; their method counts must not be summed or treated as integrated final qualification. See their original red/green commits and receipts. A real isolated user installer/artifact rehearsal succeeded on the installer slice with the earlier version literal; it is not an exact final RC10 lifecycle receipt. Earlier combined source trials had actual failures, unavailable-native-fio skips and an unreviewed performance result. In particular, a previously captured historical replay cannot supply unrecorded narrower native responses: document the missing observation and use separately named synthetic controls, never rewrite historical capture bytes.

## Next integration and remaining obligations

1. Complete conditional localization and write/readback for the exact verified range only when already reviewed effects, current target/custody, current medium evidence, uncertainty, state and limits permit. No mutation for read-only or specialist targets. Repeated read failure alone cannot prove physical failure or authorize a write. No default HP/HPE whole-drive overwrite. Site defect-growth acceptance is not inferred.
2. Apply bounded recovery at the separate prepare, filesystem, sample, transfer, compare, persistence, cleanup, post and optional diagnostics/dependency boundaries. Reprove each predicate; do not blindly repeat ambiguous metadata or firmware effects or weaken the validator.
3. Keep explicit holes, original errors and current versus historical observations. Incomplete stage and no current drive proof remain HOLD; attributed confirmed adverse policy is FAIL; stale identity or active custody remains STOP. PASS demands complete owned evidence.
4. Require actual full exact-source suite and CLI, native/version/userspace, packaging and managed lifecycle, PTY/82-state map, performance budget and independent requirement review; inspect actual hosted results, seal only on evidence. Physical workshop and human/operator/company acceptance remain open. The ambiguous original SAS sense state and original HPE incident cause are not established by synthetic tests.
5. Continue verified red/green remote checkpoints and integrate coherent passing slices promptly. Publish a prerelease only when applicable release gates have genuinely passed; then verify downloaded tag and assets. Do not move main or any published tag. G11 stable acceptance is separate.

## Hygiene

Checked tracked top-level files and generated-cache/build/temporary-file patterns at the integrated tree. No tracked pyc, editor swap, temporary or cache files identified. Scratch logs, work trees, private field records and temporary pack/build directories stay outside tracked files. Large older receipt ZIPs and companion independent fixtures have identified audit/qualification purposes; no indiscriminate deletion or history rewriting. Fresh docs/receipt cleanup must preserve historical evidence.
