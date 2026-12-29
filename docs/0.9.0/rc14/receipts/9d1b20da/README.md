# DiskTest 0.9 RC18 software review

[Reviewed application](https://github.com/Julesc013/disktest/commit/9d1b20da92f4d4b50e3e591ded12da8c68329fdd) · [Hosted checks](https://github.com/Julesc013/disktest/actions/runs/52528427770) · [Publication access](https://github.com/Julesc013/disktest/actions/runs/52528427854) · [Verification data](verification.json) · [Measurements](measures.json)

G1 through G9 passed for the software at `9d1b20da92f4d4b50e3e591ded12da8c68329fdd`. The first input [17c268e3](https://github.com/Julesc013/disktest/commit/17c268e3868003e5ea107b996bedea698848cb83) was rejected. The [corrections](../../../../WORK_0.9.0.md#30-december-2026-aedt--rc18-independent-review-corrections) were reviewed on a new frozen tree. These decisions cover a prerelease. G10 requires the actual published files. [G11](../../../STABLE-ACCEPTANCE.md) remains open.

## Independent decisions

| Gates | Evidence | Findings |
| --- | --- | --- |
| [G1](G1.json), [G5](G5.json), [G8](G8.json) | [Operator review and probes](operator.json) | The visible assessment and saved report agree after a declined retry. The cancelled draft clears correctly. All twelve interactive display and log combinations passed. Eight concurrent terminal orders produced eight verified reports. A substituted destination prevented one export in the adverse group and the seven others verified. |
| [G2](G2.json), [G3](G3.json), [G4](G4.json) | [Station review and probes](station.json) | Changes to pending and remapped counts appeared on both outputs even with constant media errors. The reviewer compared 438 RC17 and RC18 orders and checked 24 partial Read continuations, including stale approvals. |
| [G6](G6.json), [G7](G7.json), [G9](G9.json) | [Distribution, installation and compatibility](delivery.json) | The lifecycle checks cover four predecessor versions. Tests using the public RC17 ZIP also covered interrupted activation, recovery, rollback, installation, repair and removal. The installer examples and the reported storage scope were corrected. |

The [hosted review](G7-hosted.json) records the comparison of all 38 archived job outputs and the replay of 207 report and journal pairs. The reviewer records identify the inputs, commands, limits, negative controls and costs. Counts overlap between reviewers. Do not add them as separate tests. A repeated eight-terminal run and two individual operator tests passed without changing their limits after contention on the shared host. One Bash child in the first local companion run missed its exit deadline. All 142 methods passed on rerun. The preserved Adaptive LSBLK 2.0.0 ZIP and its 30 members matched.

## What ran

- All 31 jobs passed on the reviewed commit. Nine hosted Python environments ran 1,389 methods each with zero skips and verified 63 CLI reports in total. Twelve Linux environments verified another 144 reports.
- The local command `python3 -IB -m unittest discover -s tests/engine -t . -v` reported 1,389 tests, including 3 skips. It took 4,217.1 seconds and recorded 177,812 KiB peak child RSS and 252,319 output bytes. The three native ext4 tests required e2fsprogs, which was unavailable locally. All three passed on all nine hosted interpreters. The [verification data](verification.json) lists the local skips and the hosted results. Two incomplete runs on earlier inputs were superseded.
- The installed guest exercises covered 10 order boots, 11 recovery boots and 17 transport boots. All order boots included the RPC and NFS service mounts and a restricted service root. The installed verifier rejected the opposite grade in six PASS cases and one FAIL case. All seven complete images matched after shutdown. The second controller was refused in 14 image lock checks.
- A virtual system installation used the RC17 manager to upgrade, checked direct status, rolled back, upgraded again and resolved commands in Bash, dash, Zsh and fish. The local rebuild matched the four software packages and validation data directly. The local Zstandard version was 1.5.7. Replacing just that version in the generated manifest with 1.6.0 reproduced the hosted manifest and checksum index digests. Both original digests are retained.
- The RC17 and RC18 transition drivers produced identical output for 144 scripted cases. A separate block-set check detected all five selected changes to coverage accounting. This is a finite set of counterexamples. The comparison alone cannot establish correctness when both versions share a defect.

## What changed since RC14 and RC16

The [changelog](../../../../../CHANGELOG.md) describes each release. RC15 made the physical picker the managed system default. RC16 recognised the RPC and NFS control mounts. A different [RC16 field report](../publication-eb4113e0/README.md#additional-field-report) then showed that a host observation could still hide the entire list. RC17 kept the list visible after an incomplete inspection, identified the failing input and distinguished a restricted service view from missing host evidence. RC18 reduces repeated inspections, records their cost and keeps the scope, outstanding work and grade visible through changes and retries.

The [tag comparisons](measures.json) cover the application and installer. From RC14 to the reviewed source, 27 files changed with 1,294 lines added and 373 removed. From RC16, 25 files changed with 1,156 added and 370 removed. From RC17, 22 files changed with 490 added and 250 removed. These comparisons overlap.

## Before the first order

The [startup driver](../../../../../tests/engine/measure_startup.py) measures discovery, selection, acquisition, initial health and output pinning on independent simulated hosts. Each additional task sees the specified number of regular files under its mock descriptor directory. Values are median seconds for completed processes, followed by completions over attempts. Each row comes from one batch per version on a shared machine. Host load varied.

| Concurrent processes | Extra tasks × descriptors | RC17 | RC18 |
| ---: | ---: | ---: | ---: |
| 1 | Base | 0.47 s (1/1) | 0.31 s (1/1) |
| 1 | 512 × 128 | 13.47 s (1/1) | 6.64 s (1/1) |
| 1 | 1,024 × 256 | 48.33 s (1/1) | 25.03 s (1/1) |
| 8 | Base | 0.50 s (8/8) | 0.65 s (8/8) |
| 8 | 512 × 128 | 20.39 s (8/8) | 12.90 s (8/8) |
| 8 | 1,024 × 256 | 67.13 s (6/8) | 37.09 s (7/8) |

A completed run took 11 full custody observations and 35 task walks including selection, down from 14 and 44. Each version attempted 19 queries including one unsupported optional capability. The 1,024-task eight-process case still rejected a late view. The quiet eight-process case was slower in this sample. A separate check retired one fake peer during selection and another during acquisition at each large size. Both sizes completed after throwing away the partial observations. Never reuse a clearance after the eight-second observation window expires.

Checking a transfer still requires repeated evidence. The [8 MiB checkpoint](../../../../../tests/engine/measure_mounts.py) with 64 tasks, 128 rows and eight requests took 60 task walks on both versions, with medians of 0.797 s and 0.682 s across three trials. These figures cannot predict throughput or a start time for a physical station.

## Maintenance and remaining limits

Across 72 Python files the authored application grew from 22,726 to 22,947 lines. The installer grew from 2,022 to 2,041. The main settlement method fell from 278 to 158 lines as the handling of short reads, disputed comparisons, persistence and missing evidence moved to named functions. The structural screen found no matching bodies of six lines or more or load-time import cycles. It cannot find every repeated decision. The [inventory tool](../../../../../tools/measure_application.py) accepts two Git revisions.

At review, 118 of 136 remote branch tips were ancestors of this commit. The other 18 had no additional changes to the application, installer, runner or managed launcher relative to their respective merge bases. Live release, asset and tag records for RC7 through RC17 and [stable 0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) matched the retained baselines before promotion. The earlier RC17 branch has its own preserved tip. After the application review the contributor guide corrected the historical branch name to RC17. That change affects the installer ZIP and the suite document hashes. The release workflow must rebuild the ZIP and qualify the exact sealed revision.

The original field station was unavailable. Testing used no physical targets. Virtual controllers, regular files and injected replies cannot establish physical controller behaviour, electrical or power-loss characteristics, throughput or operator acceptance. See [supported connections](../../../../SUPPORT_MATRIX.md).
