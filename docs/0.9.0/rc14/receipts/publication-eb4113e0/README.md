# DiskTest 0.9 RC16 public delivery

**G10 passed.** GitHub published [v0.9.0-rc.16](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.16) at 2026-12-29 17:39:54 AEDT as a prerelease. The [tag](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.16) and `release/disktest-0.9.0-rc.16` both resolve to [eb4113e0](https://github.com/Julesc013/disktest/commit/eb4113e052cbfa675e7c4a5b74278db59758f44d). The stable release remains [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). [Main](https://github.com/Julesc013/disktest/commit/367e59f98f16512a678aa194628821c87a4e5681) remained unchanged.

[Publication receipt](candidate-publication.json) · [Public verification](postpublication-verification.json) · [Delivery and archive identities](delivery.json) · [G1–G9 software review](../7dbb4554/README.md)

## Additional field report

**A second first-scan failure remains possible.** A [workshop report](https://github.com/Julesc013/disktest/blob/78aa3534ff6128d049a542749128c3d6d3e9361a/TODO.md#next-action) records `incomplete or oversized host observation` on this build. RC16 can suppress every selection when a host read fails. The message lacks the path and conflates several conditions. The original field input is unknown. Release delivery verification establishes which software was downloaded. It cannot establish that a given drive is selectable on a particular station.

A separate replay used Python 3.12.16 and the published Python ZIP in an isolated ordinary account. The [station fixture](https://github.com/Julesc013/disktest/blob/eb4113e052cbfa675e7c4a5b74278db59758f44d/tests/engine/test_station_picker.py) supplied the fake disk. The [RPC and NFS rows](https://github.com/Julesc013/disktest/blob/eb4113e052cbfa675e7c4a5b74278db59758f44d/tests/engine/test_station_mounts.py) remained on the main view. A second task in the same namespace had a restricted root. A complete 200-byte mount table gave one eligible row. An empty table twice produced the reported error. An 81-byte table without the final newline produced the same error. A 248-byte table containing an active target yielded zero eligible drives. Restoring the full 200-byte table yielded one. No target was opened or changed. The replay took 1.38 seconds with 33,732 KiB peak RSS. This demonstrates possible causes without identifying the failed read at the station.

For metadata only, use `/usr/local/bin/disktest --inventory`. A listed device may still be ineligible. Leave mounts and device checks in place. This separate failure is tracked by the [station recovery tests](https://github.com/Julesc013/disktest/blob/78aa3534ff6128d049a542749128c3d6d3e9361a/tests/engine/test_station_recovery.py) on the subsequent development line. The tag and downloads remain unchanged.

## Terminal observations

The [sealed terminal trial](https://github.com/Julesc013/disktest/actions/runs/52454127158) repeated all 24 combinations of display, recording and width in the [recorded observations](terminal-observations.json). Each trial applied Read, Write and Verify after the automatic plan. Only Verify was approved. One Down key produced no full-line erase and did not repaint unrelated settings. Typing three order digits produced one initial erase. Six cases with recording off created no operator log. Each of the eighteen saved logs contained one approved plan, one approval and no escape sequences. The trial took 48.434 seconds with 32,836 KiB peak child RSS.

All four plans remain visible in terminal history. The verbose log does not reconstruct changes from before approval. See the [display and recording queue](../../../../../TODO.md#operator-experience-after-the-station-repair). Windows below 60 columns or 24 rows can wrap a label or clip the highlight.

## Release checks

1. The [readiness run](https://github.com/Julesc013/disktest/actions/runs/52453994592) checked the nine independent decisions on the sealed source. The [31 application jobs](https://github.com/Julesc013/disktest/actions/runs/52453968550) and [preflight](https://github.com/Julesc013/disktest/actions/runs/52453968500) passed. The candidate workflow started after readiness and preflight, while the separate development application run was still in progress. Both runs tested the same sealed commit.
2. All 33 jobs in the [release workflow](https://github.com/Julesc013/disktest/actions/runs/52455185532) passed. Application verification included 1,332 tests on each of nine Python versions, 63 command-line reports, 144 Linux environment reports, 38 virtual boots and 73 terminal pairs. Publication checked the rehearsed assets. A separate job downloaded every public asset anonymously, rebuilt the distributions and checked the release again.
3. A [second download check](https://github.com/Julesc013/disktest/actions/runs/52466790240) compared every file with GitHub, the rehearsal and both publication records. It checked the identities of the original archives. This folder retains the two public receipts byte for byte and the rehearsal result with its archive and file digests. A separate comparison found the earlier 29 releases and 138 assets unchanged by identifier, name, size and digest.

## Installation and first use

The [prepublication upgrade trial](https://github.com/Julesc013/disktest/actions/runs/52444427439) installed the published RC15 ZIP in a temporary ordinary account prefix. A wrong digest was refused. Enter retained RC15 and APPLY activated the prepared RC16 build. After publication, the second download check installed the original RC15 ZIP again. Its shortcut refused the RC16 download without prerelease permission and kept RC15 active. The exact tag and checksum with permission installed RC16 and passed the smoke check. Four unsupported or incomplete invocations produced no order. The installed command could still run an explicit rehearsal.

The public Python ZIP produced reports for fictional Read, Write, Extended SMART, Verify and Auto orders. Each report matched its own journal. The verifier rejected five truncated reports and 10 reports paired with other orders.

The [installed guest tests](../7dbb4554/README.md#what-reached-the-virtual-disk) exercised the administrator-owned system upgrade and the physical selector on emulated drives, including a boot with no initiator list. They checked every sector of a 32 MiB Read and the complete contents after Write. The additional RPC guest run compared both versions on kernel mounts. Physical compatibility remains unmeasured.

## Published files

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [DELIVERY_MANIFEST.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/DELIVERY_MANIFEST.json) | 9,615 | `7782029b19798447bec732fde583bd6ee78710cb75e4b3aed203442433ad5d02` |
| [DiskTest-0.9.0-rc.16-python.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/DiskTest-0.9.0-rc.16-python.zip) | 6,706,357 | `8ac70b50dbd35da04d12b3ad645991703a15e48e2f20a0e81232e42c652351e2` |
| [DiskTest-0.9.0-rc.16.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/DiskTest-0.9.0-rc.16.pyz) | 335,007 | `a435a9a2ee75652a790811539e3e53757614b1db2e645cc84b8b818eb93ac4ba` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/SHA256SUMS) | 555 | `fe33b6780af06283d1c593d8d862e3957bea700364d09b737829b5e7f0414040` |
| [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/VALIDATION.json) | 2,140,991 | `22d4e00b1fb813533e9cbddb19cb1168d5351572f50af55f172def56a48e8988` |
| [disktest-0.9.0rc16-py3-none-any.whl](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/disktest-0.9.0rc16-py3-none-any.whl) | 341,066 | `23593230bfe298bc7cc3b4de9089ce115d8dcb40eaee8888bc2b2c0106a4a568` |
| [disktest-0.9.0rc16.tar.zst](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.16/disktest-0.9.0rc16.tar.zst) | 239,344 | `4a3ed310f47994a2f27f50870c063cbd1964a355434f36b3975b54000fd01704` |

`SHA256SUMS` covers the other six files. The four distributions and the delivery manifest matched the separate readiness build. The validation and checksum files belong to this release run.

## Field limits

No physical drive, controller, technician or company qualification was performed. **Even Read and Extended SMART can overwrite approved samples.** Use only disposable drives on an authorised station. See the [station checklist](../../../../INSTALLATION.md#workshop-station-checklist) and [supported connections](../../../../SUPPORT_MATRIX.md). Keep private evidence off the target. Preserve the tag, branch and published files. [Stable acceptance](../../../STABLE-ACCEPTANCE.md) requires separate evidence.
