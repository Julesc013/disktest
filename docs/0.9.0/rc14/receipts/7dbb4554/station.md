# Station settings, drive selection and ownership

Independent reviewer `/root/station_rc16` passed G2, G3 and G4 on [7dbb4554](https://github.com/Julesc013/disktest/commit/7dbb4554b65b413a9b316841b23f23b200c5eab5). Git blob checks matched the 974 files in the review copy before and after testing, including all runtime files and engine tests. The 78 runtime inputs totalled 1,075,847 bytes and matched `a79cc1875430a45e85f4716eb8a4b1f02e461bf1975d2466598a0d43fce2db31`. All device and command observations were fictional. Native transfers used private files.

## Reproduction

Run each group from the root on Linux with CPython 3.12.16 as an ordinary account, with private temporary directories for HOME, XDG_CONFIG_HOME, XDG_STATE_HOME and TMPDIR.

```sh
python3 -B -m unittest tests.engine.test_defaults tests.engine.test_site_rules tests.engine.test_settings_menu tests.engine.test_operator_account tests.engine.test_install_locations tests.engine.test_installer_closure tests.engine.test_class_limits tests.engine.test_capability_scope tests.engine.test_approval_gate
python3 -B -m unittest tests.engine.test_installed_orders tests.engine.test_discovery tests.engine.test_station_picker.Selection tests.engine.test_station_picker.Neighbours tests.engine.test_linux_owner tests.engine.test_linux_view tests.engine.test_device_access tests.engine.test_sas_link tests.engine.test_station_mounts
python3 -B -m unittest tests.engine.test_sas_activity tests.engine.test_sat tests.engine.test_transfer_receipts tests.engine.test_station_recheck.Recheck tests.engine.test_station_diagnostics.StationDiagnostics.test_changed_capability_cannot_start_the_selected_test tests.engine.test_station_diagnostics.StationDiagnostics.test_failure_survives_final_health_and_independent_report tests.engine.test_sat_order.HeldOrder.test_statistics_are_bracketed_in_issue_order_before_any_offer
python3 -B -m unittest tests.engine.test_inventory tests.engine.test_operator_entry tests.engine.test_prompt_contract
python3 -B -m unittest tests.engine.test_writer_custody tests.engine.test_parallel_custody tests.engine.test_health_gaps.HealthGaps.test_sat_missing_telemetry_preserves_prior_contradictions
python3 -B -m unittest tests.engine.test_station_continuity tests.engine.test_station_geometry tests.engine.test_linux_station tests.engine.test_station_picker.Operator
```

The six groups passed all 234 methods without skips. Times include startup and some groups ran concurrently. Counts across reviewers can overlap.

| Group | Methods | Elapsed seconds | Peak RSS in KiB | Captured bytes |
| --- | ---: | ---: | ---: | ---: |
| Settings | 47 | 64.835 | 32,624 | 147 |
| Discovery | 75 | 10.012 | 38,560 | 432 |
| Custody | 27 | 17.516 | 36,268 | 127 |
| Inventory and prompts | 43 | 85.033 | 34,476 | 143 |
| Writer and telemetry | 10 | 45.013 | 50,212 | 110 |
| Continuity and geometry | 32 | 376.965 | 48,724 | 133 |

## Decisions

**G2 passed.** A 163-byte synthetic legacy profile retained display and logging preferences without importing device selection, permission, workload or deletion authority. The reviewer exercised all 12 interactive preference pairs, exact private backup on explicit save, six attempted authority fields, stale input and five invalid files. With closed input, the ordinary unauthorised invocations returned 2, 125, 2 and 2. Only the explicitly scripted Read returned 0 and a fictional pass. Additional checks took 2.768 seconds and 26,308 KiB peak RSS.

**G3 passed.** The reviewer added anonymous RPC, NFS server, desktop portal, GVfs and NFSv4 mounts to the 4,096-byte fixture. Seven invalid setup choices could not grant authority. Ten ambiguous or contradictory mount cases prevented selection, including nonzero majors for both services, similar names, overlay, Btrfs, fuseblk, SSHFS and unknown ext4 backing. A late mount in the last task excluded the drive and invalidated the old number. A clean rescan could offer a fresh number. Ten foreground retry cases covered arrows, commands, Enter, plain mode and pasted input. The survey and prompt groups took 1.625 and 2.573 seconds, with peaks of 32,288 and 32,204 KiB.

The 256-task fixture with 128 rows per task took 0.091 seconds to admit and 0.104 seconds to exclude a late mount. A second fixture used 512 tasks in 64 namespaces, 192 entries per table and changing RPC paths and minors. Clean scans took 0.263–0.688 seconds. A late XFS mount excluded the target in 0.308 seconds and unresolved overlay storage blocked the scan in 0.570 seconds. This group took 3.305 seconds with a peak of 32,228 KiB. These figures describe private fixtures only. Unresolved storage, station churn, insufficient privileges and unsupported routes can still block intake.

**G4 passed.** With the 33-block SAT fixture at 4,096 bytes per block, the reviewer placed both service mounts in task 101, designated adapter 1, selected drive 1, acquired the native disposable image and requested both samples. Read altered the first and last blocks only. Write zeroed every block. Verify compared 33 of 33. Saved reports verified at 6,744, 7,405 and 7,967 bytes. After preview, each of six separate changes prevented Start without a write. The changes were a mounted target at the service path, a service name on device 8:0, an unknown FUSE filesystem, a changed disk sequence, invalid swap information and a byte-identical replacement of the adapter policy.

For extended SMART the five histories were clean, one byte short with clean evidence, a failed prefix followed by clean evidence, the same prefix with confirmed medium failure, and complete medium failure. The results were PASS, PASS, no grade, FAIL and FAIL. Each trial issued one extended request and changed one 512-byte sample. The reviewer corrected two initial expectations about the tail sample pattern and completion proof on failure and reran the independent checks without changing product code. The additional group took 58.192 seconds with peak RSS 48,480 KiB.
