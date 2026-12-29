# DiskTest 0.9 RC17 operator review

Independent subagent `/root/operator_review` accepts R5-G1, R5-G5 and R5-G8 for [8a116fe7917361de8ade708a0e851fd15ca50c78](https://github.com/Julesc013/disktest/commit/8a116fe7917361de8ade708a0e851fd15ca50c78). The tracked input fingerprint for 3,775 files is `a33321438c7c9d438e334cf6c8f5a7ea3716dd2ab1721f2128e4b8a925f8c135`. All 78 application records match [744a3ef3](https://github.com/Julesc013/disktest/commit/744a3ef3f13513acc6b2fc193de36ab4317dbdc3) and [cd68bb3a](https://github.com/Julesc013/disktest/commit/cd68bb3a4df9fc72faf837d6f38d872c4bf1d169). The runtime digest remains `ed5361898642cd6602663b86fc2bab75003dfe7a9cc14f7e8bcbf91cc49eb58a`. The launcher is unchanged. Only the installer, its test and installation guide changed from 744a3ef3.

**G1 PASS.** Following a refused exclusive open, a fresh selection and Read produced matching session, journal, log, report and support archive. The installed command replayed a 5,246-byte report, rejected a changed grade with a recomputed checksum and accepted the original again. Six terminals captured 24 failed scans with current names, latency and reason. No malformed input or stale names leaked into the recovery view or private archive.

**G5 PASS.** Six actual Ctrl-C interruptions returned 130 in Normal, Concise and Verbose, before and after scan recovery. A partially typed selection never opened a disk. Terminal state and cancellation evidence survived. Approval and picker controls passed. Previous interruption checks on the identical application retained exact 67,108,864-byte Read and Verify boundaries. An interrupted principal write on a 1 GiB plus 128 KiB image retained the first 1,073,741,824 written bytes and an untouched marker beyond that boundary. A passing assessment after skipping still recorded incomplete procedure coverage.

**G8 PASS.** A fresh copy missing all four former recognition modules was rejected under RC13, RC17, RC18 and 0.9.0 declarations. All four had incorrectly previewed on 744a3ef3. The corrected installer names the missing module, returns 2 and creates no destination. The complete copy previews normally. Across 32 new private CLI invocations, a wrong pin, altered versions, removed metadata and changed destination were refused. After the altered-version and metadata cases all 176 installed file contents still matched. Installation, verification, unchanged reinstall, removal and explicit fixture operation passed.

The reviewer verified the 36 archived checksums from 744a3ef3. That review ran eight simultaneous terminal writers against one fictional SAS station in 52.788 seconds. All eight reports verified. The interrupted session passed sample and health checks with incomplete coverage. Six sessions passed complete checks. The remaining session reported no grade and exit 3 on a rising error counter despite full zeroing. Newly forged completion evidence was rejected. This batch and the previous Read and Verify probes were carried forward on matching application bytes.

## Reproduction

Run the checked-in controls from the clean commit using an ordinary Linux account and Bash. These 19 methods passed in 24.149 test seconds. The separate review bundle records the command and checksums for each independent probe.

```bash
export PYTHONPATH="$PWD:$PWD/source:$PWD/tests"
python3 -B -m unittest -v \
  tests.engine.test_install_sources.InstallerSources.test_{missing_multiple_modules_cannot_disguise_a_broken_workshop_as_a_legacy_install,changed_version_never_disables_integrity_or_missing_module_checks,missing_late_imports_or_data_never_reach_activation,extracted_installer_verifies_actual_runtime_bytes_and_metadata_pair,archived_workshop_custody_and_version_declaration_are_data_only,scope_options_and_archive_names_can_be_in_either_order} \
  tests.engine.test_station_recovery.{DriveChoice,TerminalPicker} \
  tests.engine.test_approval_gate \
  tests.test_rc10_installer.RC10InstallerTests.test_{local_zip_preview_accepts_no_pin_and_enforces_any_supplied_digest,exact_upgrade_still_works_and_keeps_prior_version}
```

| Fresh check | Elapsed seconds | Captured output bytes |
| --- | ---: | ---: |
| Loose tree preview | 3.197 | 470 |
| Installed integrity | 11.156 | 807 |
| Installed entry and replay | 33.111 | 394 |
| Picker diagnostics and cancellation | 7.428 | 845 |
| Retry and support archive | 17.379 | 1,527 |
| 19 focused tests | 30.929 | 3,619 |

The groups overlapped. They used 71.211 child CPU seconds and 7,662 bytes of captured output. The maximum reported child RSS was 40,588 KiB. CPython 3.12.16 ran as an ordinary account using disposable files, synthetic host information, substituted firmware and device guards, and generated local packages. These results do not qualify physical hardware, privileged system installation or published release assets.
