# DiskTest release history and scope

Use [TODO.md](../TODO.md) for the sole work queue, including [RC14](../TODO.md#repair-order), [stable 0.9](../TODO.md#field-evidence-and-stable-09) and [Adaptive LSBLK 2.1](../TODO.md#adaptive-lsblk-21). This page records release boundaries and the evidence needed to claim a capability. [Changelog](../CHANGELOG.md) · [Qualification history](0.9.0/QUALIFICATION-HISTORY.md) · [Release controls](../CONTRIBUTING.md#releases)

## Release progression

| Milestone | Scope and exit criterion |
| --- | --- |
| 0.9 RC5 — published | Integrated runtime, canonical settings/capabilities, execution and evidence, UI/gallery and four-format delivery. Exact-source candidate workflow and G1–G10 passed at `f97f8f3`; [public-download receipt](0.9.0/rc5/receipts/publication-f97f8f3/README.md) is retained. |
| 0.9 RC6 — published and verified | Concrete recovery, qualification and delivery findings repaired; current product guidance and all usage routes completed. The [published candidate](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) passed final qualification and fresh public-download verification at `5ae4c4f`. [Original evidence](0.9.0/rc6/receipts/publication-5ae4c4f/README.md); RC5 remains preserved. |
| 0.9 RC7 — published evaluation | Frozen public candidate; workshop evidence informs RC8. No retrospective publication changes. |
| 0.9 RC8 — published and verified | Whole-task presentation, retained navigation drafts, stronger target-selection explanations, verified installer lifecycle and labelled tar.zst delivery. Exact-source automated software and publication evidence remain distinct from workshop qualification. |
| 0.9 RC9 — published, field acceptance failed | Contextual SMART and SCSI activity, history/continuity, canonical recovery, transient-reader settlement, exact persistence recovery and compact recording. Exact candidate software/publication verification remains separate from physical acceptance. |
| 0.9 RC10 — published | [Verified release](0.9.0/rc10/receipts/publication-4b18af7/README.md) with the [unified procedure](0.9.0/rc10/README.md) and durable job history. |
| 0.9 RC11 — workshop acceptance failed | [Verified release](0.9.0/rc11/receipts/publication-0af9947/README.md) with [surface choices and grades](SURFACE.md), guarded cycle controls and linked fresh attempts. |
| 0.9 RC12 — published, acceptance suspended | [Field review](0.9.0/rc13/FIELD-REVIEW.md) records eight decisions without qualification. Preserve the released bytes and earlier false PASS witnesses. |
| 0.9 RC13 — failed archive | [Historical prerelease](0.9.0/rc13/receipts/archive-f57a36cc/README.md) for simulation and comparison only. |
| DiskTest 0.9 RC14 | [Offline trials](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md) only. The current launcher still runs RC13. |
| DiskTest 0.9 stable | [Stable acceptance](0.9.0/STABLE-ACCEPTANCE.md) requires a verified candidate, delivered field evidence and a separately checked stable build. |
| Adaptive LSBLK | Runtime 2.0 remains independent. The [companion contract](../CONTRIBUTING.md#adaptive-lsblk-release-contract) describes a separate 2.1 release from the same stable revision. |
| DiskTest 1.0 | The 0.9 rehearsal gives no automatic sign-off for a subsequent source or package. Linux remains the target platform. |

## First practical qualification

The [physical template](PHYSICAL_QUALIFICATION_TEMPLATE.json) holds 19 cases and 190 checks. Record the applicable observation against the delivered bytes, named host, controller, firmware, identity, geometry and approved effects. Preserve private evidence and record actual omissions. The [stable protocol](0.9.0/STABLE-ACCEPTANCE.md) owns physical and operator acceptance. The [workshop contract](0.9.0/rc14/WORKSHOP.md) describes the intended interface. Older operator guides describe their own releases.

## Evidence for extending support

A support claim covers only the demonstrated route. Ordinary SATA and SAS HDD and SSD cases include HP/HPE. Verify transfer without a local workload for EMC, Sun and 3PAR orders. Exercise unusual formats and conflicting classifications independently. NVMe, PATA, Fibre Channel, USB bridges and shared controllers each require their own observations. Booted rescue media, actual RHEL enforcement, rapid removal, defective media and multiple jobs cannot be inferred from a userspace image.

Use [paired measurements](0.9.0/rc14/BENCH.md) for performance, resource limits and contention. Compare the same authorised work, accuracy, recovery, operator latency, custody and recorded proof. A smaller package must preserve reproducibility, installation, rollback and evidence access. See [conditional scope](0.9.0/CONDITIONAL-SCOPE.md) for the historical boundaries.

## Deferred capabilities

| Capability | Required review before enabling |
| --- | --- |
| Native DEB/RPM, external repositories or PyPI distribution | Equivalent source and dependency/ownership/actual install-upgrade-rollback-remove lifecycle. Four existing formats remain sufficient. |
| New native read/write, discard or comparison backends | Independently verified exact range/effect/coverage, partial failure, persistence and custody. Use the reviewed method and scope. RC14 proposes optional final discard selected by default only on eligible SSD plans with explicit approval. |
| SCSI unusual-format surface I/O and full PI | Verified host/controller/protocol geometry, protection-tag and completion semantics; no conversion or automatic protection changes in ordinary procedure. |
| Extended security/encryption state/configuration | Authoritative observations and representative examples; no inferred keys, change or unlock. |
| Segmented reads and global resource scheduler | Proven nonoverlap, bounded contention, lease/custody, cancellation and practical performance; preserve independent target and controller ownership. |
| True crash continuation and multi-host fencing | Independent durable authority/identity/coverage design; never retry an ambiguous mutation or inherit an old approval by default. |
| Windows, macOS, BSD and other native platforms | Native identity/use/effect/privilege/actor and persistence contracts plus actual platform and hardware qualification. Linux-only refusal is not native support. |

## Owner decisions and source recovery

The [licence decision](https://github.com/Julesc013/disktest/issues/6) belongs to the maintainer. The original 0.6.0 and 0.7.0 sources remain unavailable without authentic bytes. Keep published tags, downloads and receipts intact. See [source history](HISTORY.md).
