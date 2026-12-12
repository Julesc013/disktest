# DiskTest RC10 software qualification at a508242

**13 December 2026 AEDT · Software checks passed. Independent release review pending.** RC10 remains unpublished. These results apply to the tested development commit. The [engineering review](SOFTWARE-REVIEW-2026-12-13.md) describes the defect reproductions, code changes and limits.

[Exact source](https://github.com/Julesc013/disktest/tree/a508242ff87987456cb3ad7bef53efe286c966e4) · [Verify](https://github.com/Julesc013/disktest/actions/runs/49005041670) · [Preflight](https://github.com/Julesc013/disktest/actions/runs/49005041725) · [Delivery sequence](IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence)

The [changes since the interrupted session](https://github.com/Julesc013/disktest/compare/7404865745692b8fdfa843cf026d56844852dd09...a508242ff87987456cb3ad7bef53efe286c966e4) comprise 24 work commits integrated through five merges. This report follows the tested revision and is excluded from the measurements below.

## Decision for the reviewer

All nine independent review gates remain open. An independent reviewer still needs to trace the observations to the decisions, including the withheld results. Review the release notes and gate records together. Recompute the fingerprint after the reviewed files are committed. Seal the register in a separate commit and verify that exact input again. Keep main, stable and previous release assets unchanged.

| Gate | Evidence checked on the development source | Review focus |
| --- | --- | --- |
| G1 · Events | All 11 [stress cases](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/tools/stress_events_rc5.py) passed. Retaining 100,000 synthetic observations reached 276,124 KiB peak RSS on this host. | Verify terminal ownership, journal failure and preservation of original evidence. Memory scales with retained history. |
| G2 · Settings | [State and migration cases](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/tests/test_rc10_state.py) exercised saved choices, invalid destinations and torn records. | A previous job supplies settings only. It cannot supply authority, identity proof or completed ranges. |
| G3 · Identity | [Intake tests](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/tests/test_rc10_intake.py) and the historical replay cover model truncation, foreign observations and incomplete discovery. | Require corroboration for a shortened ATA model. Check the diagnostic baseline against the correct device epoch. |
| G4 · Execution | 67 native checks on disposable files, [supervised faults](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/tests/test_rc10_disposable_faults.py), concurrent same-order sessions and [recovery controls](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/tests/test_rc10_recovery.py) passed. | Check exact endpoint and interval, preservation, outstanding workers, failed writes, barriers and rereads. An engine that never started has different evidence from a failed read. |
| G5 · Interface | 131 start-up cases, 418 viewports, 1,239 prompts and 19 control sessions passed. | Trace approval, cancel, Ctrl+C and the explanation of what is still active. Automated replay cannot establish novice usability. |
| G6 · Delivery | Two identical builds. 35 source and 3,428 extracted checks. 145 ordinary-account and 149 isolated administrator lifecycle checks. | Check the user and privileged trust boundaries, upgrade and rollback from RC4 and RC9, relocation, preserved files and printed commands. |
| G7 · Environments | All eight Python 3.8–3.15 lanes and the separate 3.16 preview passed 2,510 methods apiece with no skips. All twelve [Linux userspaces](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/tools/validation_lanes.py) passed their assigned checks. | Userspace tests have different tool coverage. They do not qualify every kernel, controller or firmware. |
| G8 · Integration | Verify passed 23 jobs. All 22 artifact checksums matched. Reassembly from 21 input archives and a locally rebuilt ZIP reproduced the hosted validation file byte for byte. | Review the measurements below and the previously retained timing failures. Preserve the distinction between a simulated workflow and media throughput. |
| G9 · Terminal evidence | 275 transcripts, 147 route cases, 82 screen contracts and 434 semantic frame bindings passed. All 43 top-level Markdown files checked in the extracted ZIP resolved their local links and anchors. | Read the result cards against their actual command histories. Verify both narrow and plain terminal output and the current release notes. |

## What happened to suspect drives

The [historical receipt](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/docs/0.9.0/rc10/receipts/field-replay-20261213.json) was reproduced from checksum-verified private derivatives. Its source index covers 170 files. The original archive could not be independently rehashed. Among 750 observations, 78 distinct usable observations covered 66 groups. The 91 groups retained their routes across 39 HDD, 24 SSD, three inventory-only and 25 with insufficient information. These counts describe how DiskTest selects a procedure. They do not classify the drives as healthy or defective.

- Four fault types across 14 geometry classes exercised transient errors, credible short reads, repeated errors and mixed connection evidence. Unsupported 520/528-byte formats remained restricted. Usable read evidence under preservation did not grant permission to perform missing writes.
- Both 27-case sets of conflicting fio reports withheld read credit. There were 18 connection holds and 36 incomplete holds. The three positive controls passed, including a short transfer and a transient error followed by sufficient reproof. A failed read can issue I/O and return no bytes. A 512-byte transfer can report zero whole KiB.
- Twelve additional GNU dd checks covered exact reads, genuine short EOF and independent verification after writing zeros to private disposable files. Separate injected cases covered EIO, a lost worker receipt after partial output and a failed persistence acknowledgement. These cannot demonstrate real power-loss durability.
- Eight concurrent simulated jobs included three with a shared order and serial. The existing activity file survived, and the tests checked unique recordings and private journal ownership.

### Expected outcomes of all 51 built-in scenarios

Every distribution agreed on 22 PASS, 21 HOLD, three FAIL and five STOP results per run of the matrix. The expected failures and holds count as successful software tests. The labels and exit status are separate. For example, an identity change must stop work even though its exit status is shared with a failed drive.

| Result card | Exit | Scenarios |
| --- | ---: | --- |
| FAIL — Drive failed required checks | 2 | `medium-error`, `ata-pending`, `write-growing-fault` |
| HOLD — Diagnostics collected; testing is still required | 3 | `nvme-permission-denied`, `usb-limited` |
| HOLD — Not qualified for release | 3 | `missing-host-tools`, `read-backend-unavailable`, `discard-error`, `nvme-8k`, `nvme-worn`, `scsi-history`, `encrypted-layout`, `inactive-member`, `missing-metadata-tools`, `hpe-unknown-defects`, `diagnostic-gap`, `diagnostic-command-gap`, `sata-hdd-1536`, `sata-ssd-3072` |
| HOLD — Testing incomplete: connection needs attention | 3 | `crc-error`, `flush-error`, `write-local-fault` |
| HOLD — Testing incomplete: temperature needs attention | 3 | `nvme-temperature` |
| HOLD — Testing interrupted; coverage is incomplete | 130 | `cancel` |
| PASS — Recovered | 0 | `read-resume`, `write-resume` |
| PASS — Required tests completed | 0 | `sata-hdd`, `sas-hdd`, `sas-short-same-hour`, `ssd-no-discard`, `sata-ssd`, `nvme-ssd`, `nvme-4kn`, `nvme-legacy-dell`, `hpe-hdd`, `hpe-ssd`, `unsupported-selftest`, `sata-hdd-1k`, `sata-hdd-2k`, `sata-8k-physical`, `sas-4kn-pi2`, `async-fallback`, `unknown-media`, `other-disk-events`, `hot-hdd`, `hot-ssd` |
| STOP — Full logical read completed; specialist acceptance remains | 4 | `sun-disk` |
| STOP — Testing needs a compatible system | 4 | `emc-520`, `scsi-8k-native`, `sed-locked` |
| STOP — Testing stopped: target safety needs attention | 2 | `identity-change` |

## Installation and downloads

The documented portable simulation completed in plain 80-column and colour-capable 40- and 120-column pseudo-terminals. The output showed the destructive plan before approval and distinguished the selected full write from an unselected full readback. Automated interaction is software evidence only.

The single-file checksum test rejected altered bytes and accepted the restored file. Guided user setup cancelled on Enter, lowercase `apply`, `y`, Ctrl+C and EOF. Literal `APPLY` installed successfully. Both printed commands ran in Bash, Dash and Zsh. Four pre-existing shell startup files remained byte-identical. The path included spaces, Unicode and an apostrophe.

All 51 scenarios produced their expected result labels and exit codes through each of four entry points, for 204 packaged runs. The entries were the extracted source, relocated portable file, wheel in a new virtual environment and a moved managed prefix. Rebuilding the wheel offline from the source distribution reproduced identical bytes. Removing the wheel left the moved installation intact.

| Development payload | Bytes at 7404865 | Bytes at a508242 | Reduction | SHA-256 at a508242 |
| --- | ---: | ---: | ---: | --- |
| Installable ZIP | 126,570,205 | 5,009,902 | 96.04% | `f2736753a146741169d27756834db61098352dde54a3be7269d43bc33d945399` |
| Portable pyz | 1,725,556 | 469,826 | 72.77% | `0abba92f7629cfdeaf5fbaf08d57463233b5cf15c40153d2172a1d8c80847604` |
| Wheel | 1,737,736 | 474,689 | 72.68% | `000c0cd4850cca3b81962e01ca6c2b1b1323cfe180eb9b0384a2557709a64fc1` |
| Source tar.zst | 336,466 | 335,057 | 0.42% | `f69092c0d120435b9ec86d1b9f33408691f2eece1ee443430f3fd9714bcc8237` |

The package savings come mostly from compression and keeping historical screenshots and nested archives in Git. The 65 application and installer source files grew by 410 bytes and 58 lines overall. The main invocation function fell from 704 to 575 lines. The parser now shares job and counter validation across completion, recovery and fallback. The long-running worker supervisor remains a maintenance risk. Splitting it without preserving its settlement behaviour would be a higher-risk change.

## Timing relative to RC9

Each profile used ten alternating pairs per case, 100 fresh measured processes in total. Values below are median wall times in milliseconds. These measurements describe synthetic procedures only. Physical scan throughput remains unmeasured.

| Case | Local RC9 | Local RC10 | Hosted RC9 | Hosted RC10 | Hosted change |
| --- | ---: | ---: | ---: | ---: | ---: |
| hdd-default | 534.6 | 594.2 | 1222.9 | 1351.3 | +128.4 ms |
| ssd-default | 537.8 | 588.6 | 1338.7 | 1463.4 | +124.7 ms |
| restricted-oem | 337.6 | 303.9 | 678.8 | 631.0 | -47.8 ms |
| encrypted-read | 387.2 | 387.1 | 871.6 | 956.4 | +84.8 ms |
| plan-only-startup | 275.6 | 228.5 | 522.0 | 489.7 | -32.2 ms |

The [timing policy](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/docs/PERFORMANCE.md) blocks the three complete workflows when the median increase exceeds both 15% and 250 ms. The earlier 15% and 25 ms boundary still produces an advisory. Startup and the restricted route retain that stricter blocking boundary. Memory and interruption checks remain separate. Neither run triggered an advisory. Earlier failed runs retain their original results.

## Reproducibility and release boundaries

- Git commit `a508242ff87987456cb3ad7bef53efe286c966e4` and tree `2b1de19b7c3fe99bd4ef8ee8342943eb95c8989f`.
- Runtime SHA-256 `ee60de16f1d09b82fbbe8d2a7320abe4a27992f3f4638e47cc80737ebd97dcab`.
- Fingerprint over 3,192 inputs `0c31eb7186d09a9f46ee7fadf99f3b8368eb6247eb0ae3a2a85363441d7ecf2f`. The active readiness register is excluded. Its check correctly rejected the unsealed input.
- Reconstructed validation file of 12,437,472 bytes, SHA-256 `b9d235981d7b6eeaaa94a3c45ea1a29b721193b5116fabd3f3dd85136ea86e41`.
- Local suite ran 2,510 methods with no errors or failures. All 14 local skips required fio and each passed in all nine hosted suites. Do not add overlapping suites or repeated routes to calculate unique tests.
- The [contributor guide](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/CONTRIBUTING.md) and [verification workflow](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/.github/workflows/ci.yml) identify the repeatable commands. Use the pinned source above. Later input changes require fresh checks.

After independent review and the sealed verification, the guarded workflow must publish a non-latest prerelease and verify seven actual downloads, including the delivery manifest, validation file and checksums. Development hashes above identify this build only. Kernel device-mapper fault injection was unavailable on the local runner. The 190 checklist items mapped to 65 executed software tests. No physical drives were tested.

Before stable, use the delivered candidate on approved expendable targets. Verify known-good controls and earlier failure cases, alternate controller paths, real cache and power-loss behaviour, specialist restrictions, parallel overnight work, unassisted operator use and site decisions about confirmed media growth. Keep workshop evidence private and publish only sanitized results.
