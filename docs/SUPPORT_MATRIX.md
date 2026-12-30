# DiskTest RC24 support and limits

| Path | Evidence and limits |
| --- | --- |
| Typed whole-device input | Linux kernel name, absolute device path or `--device`. A partition, blank or ambiguous input cannot silently select a parent. No inventory process or cable count. |
| SATA, SAS, ATA, PATA, SCSI, NVMe, FC, iSCSI, MMC, flash, USB, virtual and unknown | One common route in [the fixture matrix](../tests/engine/fixtures/intake.json). Health probes vary. These are software cases. They do not establish physical support for a particular HBA, model or transport. |
| Mixed Linux guest | [Post-release confirmation](0.9.0/QUALIFICATION-STATUS.md#post-release-controller-checks) exercised the released PYZ through emulated SAS1068, AHCI, USB storage and NVMe. [Eight SAS orders](0.9.0/QUALIFICATION-STATUS.md#eight-overlapping-sas-orders) overlapped on one emulated adapter. The guest returned different levels of health information on each path. |
| Identified shared or remote storage | Inspection is available. Detected remote sessions or alternate unit paths without proved ownership cannot enter destructive work. This release has no cross-host fencing. Treat unrecognised shared storage as unsafe. Do not use any shared or concurrently managed unit. |
| Live OS, current boot and swap | Inspection only for detected live root, home, boot, EFI, active swap and overlapping or mapped backing. Linux may not reveal legacy boot paths, every remote actor, hidden namespaces or every storage stack. A dedicated station with independently established ownership is required. |
| Ordinary data mount | Read information immediately. An approved Start lists named unmounts. Stop on use changes, unexpected nested mounts or a busy release. Active btrfs member sets are conservative inspection-only. An unused old OS signature alone is not a protection rule. |
| Geometry | Destructive orders require 512 or 4,096 logical bytes, whole aligned capacity, Linux disk sequence support and room for the sample. No 520-byte reformat. The guest exercises both supported logical sizes. |
| Tools | Python 3.11–3.14 are exercised by CI. The kernel journey uses Debian 13 under QEMU. No universal distribution, firmware or performance claim. |

## Why a disk may be hidden or refused

There is no table in this release. Name the device directly. An explanation should apply to that target. Preserve the first reported reason and the private log. [Active policy](SETTINGS_AND_POLICY.md) is separate from device protection.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/SUPPORT_MATRIX.md)
