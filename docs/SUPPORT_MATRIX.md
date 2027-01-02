# DiskTest RC28 support and limits

| Path | Evidence and limits |
| --- | --- |
| Interactive choice | One foreground terminal, final rows retained, explicit refresh. Use a name directly if discovery fails. Connector numbers are hints. |
| Typed whole-device input | Linux kernel name, absolute device path or `--device`. A partition, blank or ambiguous input cannot silently select a parent. No inventory process or cable count. |
| SATA, SAS, ATA, PATA, SCSI, NVMe, FC, iSCSI, MMC, flash, USB, virtual and unknown | One common route in [the fixture matrix](../tests/engine/fixtures/intake.json). Health probes vary. These are software cases. They do not establish physical support for a particular HBA, model or transport. |
| Mixed Linux guest | The [guest test](../tests/engine/guest/exercise.py) exercises emulated SAS1068, AHCI, USB mass storage, NVMe and virtio-scsi paths. Check the [candidate evidence](0.9.0/QUALIFICATION-STATUS.md#rc28-software-review) for the tested input. The [earlier RC24 observations](0.9.0/QUALIFICATION-STATUS.md#post-release-controller-checks) remain separate. |
| Identified shared or remote storage | Inspection is available. Detected remote sessions or alternate unit paths without proved ownership cannot enter destructive work. This release has no cross-host fencing. Treat unrecognised shared storage as unsafe. Do not use any shared or concurrently managed unit. |
| Live OS, current boot and swap | Inspection only for detected live root, home, boot, EFI, active swap and overlapping or mapped backing. Linux may not reveal legacy boot paths, every remote actor, hidden namespaces or every storage stack. A dedicated station with independently established ownership is required. |
| Ordinary data mount | Reveal with H or type the name. Inspection leaves the mounts alone. Start names the mounts to release and defaults to No. Stop on use changes, unexpected nested mounts or a busy release. Active btrfs member sets are conservative inspection-only. An unused old OS signature alone is not a protection rule. |
| Geometry | Destructive orders require 512 or 4,096 logical bytes, whole aligned capacity, Linux disk sequence support and room for the sample. No 520-byte reformat. The guest exercises both supported logical sizes. |
| Transfer helper | Use the trusted native GNU dd directly. It must own its transfer until it exits. The zero-count option check detects an incompatible invocation. It cannot certify a wrapper that hands work to another process. Do not substitute scripts or detached writers. |
| Local setup | [One product per prefix](INSTALLATION.md). Existing mixed or legacy commands require a separate location. No automatic migration, wheel, remote updater, host provisioning or persistent order resume. |
| Tools | Python 3.11–3.14 are exercised by CI. The kernel journey uses Debian 13 under QEMU. No universal distribution, firmware or performance claim. |

## What the field observations support

Two reported RC25 SSD trials reached a verified sample, temporary layout, cleanup and early assessment on SAS and NVMe. Their long reads ended under operator control. The available ordinary-account diagnostic journals concern different launches. These observations support further investigation of those paths. Full long-read, HDD Zero, installed-entry and concurrency claims each need their own evidence. Use the [order review](PHYSICAL_QUALIFICATION.md#review-existing-zero-orders-before-another-run) to establish exactly what completed.

## Why a disk may be hidden or refused

Press H to see mounted, virtual, unknown and protected devices. Down from Refresh reaches the first numbered drive when available. You can also supply the whole-device name directly. A matching alternate path can prevent a test even when its device number or topology is unreadable. If DiskTest cannot check a Fibre Channel host marker, resolve the reported error before starting an order. Preserve the first reported reason and the private log. [Active policy](SETTINGS_AND_POLICY.md) is separate from device protection.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/SUPPORT_MATRIX.md)
