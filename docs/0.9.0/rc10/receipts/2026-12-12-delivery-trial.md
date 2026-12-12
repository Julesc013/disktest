# RC10 partial prospective version and delivery trial (not release qualification)

A detached local trial merged delivery checkpoint `6e5d57a723576d1614ec272116f9c2a456d25dd3`, installer source `3bc5457` and state source `7d9b94c`. Only that disposable worktree's version literal changed to `0.9.0-rc.10`. Trial commit `80c883b57210fe8c77a008b2a7982314c6e486a8` is local-only, tree `6b4e7deeb4ae2719ff634b47526b9de896a34f68`, runtime tree SHA-256 `9ec958fb8e8c8d6c880efe180c3748aa7f2a1580d8b26d08eb9f3e7542a423ad`. The trial excludes the other in-progress recovery, protocol, proof and presentation slices. Neither its source nor its built candidate was published. Its results guide integration only; repeat all required evidence on the final exact committed candidate.

| Actual ordinary-account test | Observed result |
| --- | --- |
| `tools/build_formats.py --expect-version 0.9.0-rc.10` | Four formats and manifests built, ZIP 120,809,953 bytes, SHA-256 `ffd28a8c581073bb003b4ddebf63da24dff697abe9c93e067d16c4bf7a96c622` |
| `tools/qualify_managed_lifecycle_rc5.py` with actual produced ZIP and immutable RC4 / RC9 `git archive` sources | 114 passing checks; verified RC9 upgrade, doctor, rollback, reupgrade, cleanup, idempotent removal, reinstall, missing-entry repair, owned reset and unrelated-byte preservation; exact RC9 runtime tree identity confirmed |
| `tools/validate_cli08.py` | 51/51 synthetic scenarios passed; checked source unchanged |
| `tools/capture_routes_rc5.py --text-only` and independent `verify_route_gallery_rc5.verify_route_gallery` | 138 actual non-workload/disposable install routes, 195 text viewports, verified selected ZIP hash agrees with build manifest |
| `verify_published_release.smoke_entries` invoked on fresh locally built assets | Ten actual checks passed: extracted source and portable version/synthetic plan, ordinary virtual environment and offline wheel installation/version/plan, byte-identical Zstandard source wheel rebuild and lifecycle from immutably named RC9 |
| `tools/profile_release083.py --baseline-ref v0.9.0-rc.9 --repeats 1` (without gates) | Five synthetic cases, ten measured processes; all output semantics and raw recording checked. HDD 0.690→1.196 s, SSD 0.713→1.280 s, restricted OEM 0.441→0.469 s, encrypted read 0.472→0.733 s, plan-only 0.338→0.310 s. Concurrent suite and capture activity confounds timing; these figures warrant investigating journal synchronization overhead. No applied performance gate passed. |
| `tests/run_suite_08.py --report-json ...` | 2,345 methods executed; 2,325 passed, six failed, 14 skipped native fio dependency. Inputs unchanged, all method outcomes uniquely recorded. This unsuccessful partial run cannot qualify RC10. |

### Full local suite disposition

- `test_event_producer_inventory_rc5.EventProducerInventoryRC5.test_current_code_owners_and_envelope_material_fields` — dynamic profile event producer unclassified.
- `test_rc4_contracts.RuntimeOwnershipTests.test_relative_runtime_imports_are_acyclic_and_owners_are_unique` — settings and journal setup import cycle.
- `test_rc5_documented_routes.DocumentedRoutes.test_doctor_and_configuration_examples_are_single_target_free_documents` — selected profile path in private disposable directory refused as untrusted.
- `test_rc5_selection_origins.CanonicalSelections.test_each_registered_input_resolves_canonical_type_and_origin` — independent input fixture missing the four new directory settings.
- `test_qualification_09.QualificationReports.test_rc8_default_late_save_from_downloads_stays_in_verified_home` — late actual PTY report completion missing; state owner notified.
- `test_prompts_rc2.RC1SettingsMigrationTests.test_rc1_migration_rejects_unknown_candidates_and_changed_settings_shape` — test expected RC10 to remain an unknown reader; retain identical negative control with unreviewed RC11. Focused retest passed after the correction.

All five state-related failures sent to the relevant implementation owner; no gap hidden. The tested source lacked subsequent state fixes. The 14 skips belong to `test_active_observation_090`, `test_native_runtime_090`, `test_rc5_fio`, `test_runner_07` and `test_runtime_090` for the native Flexible I/O Tester or required status interval unavailable locally. Actual administrator, pinned alternate interpreter and Linux image lanes, final terminal semantic map, physical workshop and operator acceptance remain unperformed.

### Additional independent read-only check

The new `verify_published_release.preserved_candidates` ran against anonymous public GitHub API metadata using only GET requests. All three pinned candidate snapshots (RC7, RC8, RC9) verified unchanged on 12 December 2026, including the saved asset labels, IDs, bytes and digests, release body, tag, source branch, main and stable identities. No release commands or mutations were made.
