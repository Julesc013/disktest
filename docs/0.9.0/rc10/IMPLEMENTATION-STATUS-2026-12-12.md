# DiskTest RC10 — integrated engineering checkpoint

12 December 2026 AEDT. This is an intermediate development record, not a completed release. It distinguishes code present on GitHub from work in progress and physical acceptance.

## Exact source and persistence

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
