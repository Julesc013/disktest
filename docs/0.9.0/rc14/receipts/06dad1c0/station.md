# Settings, selection and custody

Reviewer `/root/bench_review` independently passed G2, G3 and G4 at [06dad1c0](https://github.com/Julesc013/disktest/commit/06dad1c00bc79643b98073f6e582929a589f03f2). The reviewer matched 316 files (3,288,605 bytes) against GitHub before and after the checks. They covered the runtime, engine tests, installer, packaging metadata, launcher, inventory custody and transfer controls. The 78-file application digest was `0e9420812665469f6fd2518c42acbdd0de2bbb15c64274f21d8d98c0cc438ac3`.

## Reproduction

On CPython 3.12.16 each group used fresh private home, configuration, state and temporary directories. The groups overlapped. Times include startup. No method was skipped.

| Check | Passed methods | Elapsed seconds | Peak child RSS in KiB |
| --- | ---: | ---: | ---: |
| G2 | 47 | 71.614 | 32,884 |
| G3 | 71 | 13.238 | 39,112 |
| G4 | 27 | 20.760 | 36,268 |
| Additional fixture controls | Separate | 50.474 | 42,636 |
| Additional command controls | Separate | 2.998 | 26,344 |

```sh
python3 -B -m unittest tests.engine.test_defaults tests.engine.test_site_rules tests.engine.test_settings_menu tests.engine.test_operator_account tests.engine.test_install_locations tests.engine.test_installer_closure tests.engine.test_class_limits tests.engine.test_capability_scope tests.engine.test_approval_gate
python3 -B -m unittest tests.engine.test_installed_orders tests.engine.test_discovery tests.engine.test_station_picker.Selection tests.engine.test_station_picker.Neighbours tests.engine.test_linux_owner tests.engine.test_linux_view tests.engine.test_device_access tests.engine.test_sas_link
python3 -B -m unittest tests.engine.test_sas_activity tests.engine.test_sat tests.engine.test_transfer_receipts tests.engine.test_station_recheck.Recheck tests.engine.test_station_diagnostics.StationDiagnostics.test_changed_capability_cannot_start_the_selected_test tests.engine.test_station_diagnostics.StationDiagnostics.test_failure_survives_final_health_and_independent_report tests.engine.test_sat_order.HeldOrder.test_statistics_are_bracketed_in_issue_order_before_any_offer
```

## Decisions and adverse cases

**G2 passed.** A 148-byte synthetic schema 4 profile remained intact with a private 0600 backup created only on explicit save. The reviewer crossed three display levels with four recording levels and checked rejection of stale edits, six authority fields, three unsafe modes, malformed input, duplicates and unknown fields. An ordinary invocation of `python3 -IBS run.py` with empty stdin and respectively no options, `--workshop`, `--display normal`, `--demo` and `--scripted read` gave statuses 2, 125, 2, 2 and 0. Only the explicit scripted order produced an offline PASS. A bare command explained how to start without creating files.

**G3 passed.** On `test_station_picker.private_station(unit=4096)` the dedicated picker rejected empty, zero, out-of-range, wildcard, padded, duplicate and mixed selections, changed wiring and competing settings. Only a valid choice created the list. Substituting the target address, setting read-only or host-managed zoning, adding a second port, reporting 520-byte blocks or removing `scsi_generic` excluded the disk. Reversing each change restored fresh selection. Twelve stale snapshots and two selections after wiring or policy replacement were refused. No device opened.

**G4 passed.** The reviewer used `test_sat_order.disk(unit=4096, blocks=33)`, `_pick` with setup, adapter 1 and drive 1, then `sas_order.acquire_native` with a simulated guard and command response source. With `test_direct_order.prepare(..., tail=True)` and `test_health_gaps.finish`, Read, Write and Verify produced verified reports of 6,744, 7,405 and 7,967 bytes. Read changed only two approved blocks, Write zeroed the image and Verify compared all 33 blocks. Closing identity substitution and a pre-intake EAGAIN stopped before writing. A transient unavailable statistics page 4 at postflight recovered without repeating the read. A pending-sector increase before that gap prevented PASS.

Five extended SMART trials through `test_station_diagnostics.order` used a normal second page, a clean page short one byte, a 24-byte failed-page prefix followed by a clean result, a truncated failure followed by confirmed medium failure and a complete medium failure. Outcomes were PASS, PASS, ungraded, FAIL and FAIL respectively. Each issued one extended start and changed only the single approved sample. Both passes included a later final health check.

These independent checks used simulated hosts and disposable files. They do not establish physical compatibility or real kernel exclusion. Even Read and Extended SMART can overwrite samples.
