# DiskTest 0.9 RC19 software review

Three reviewers independently checked [f97a7cae](https://github.com/Julesc013/disktest/commit/f97a7cae0b1f10314fcb7cec4103aeb6bddd8dbf). This covers a software prerelease. Physical controller compatibility, the original workshop station and stable acceptance remain unverified.

| Decision | Evidence | What to check |
| --- | --- | --- |
| [G1](G1.json), [G5](G5.json), [G8](G8.json) | [Operator checks](operator-e.json) | Input at a step change, actual foreground interrupts, concurrent orders, screen and file agreement |
| [G2](G2.json), [G3](G3.json), [G4](G4.json) | [Station checks](station-e.json) | Settings, selection, access changes, settled effects, identity, coverage and final health |
| [G6](G6.json), [G7](G7.json), [G9](G9.json) | [Delivery checks](delivery-e.json) | Installer, previous versions, application receipts, distribution formats and guides |

## Why earlier inputs were rejected

On [730aff1a](https://github.com/Julesc013/disktest/commit/730aff1abf2bb79203fc9947cdf55b3661957597), a paused comparison could stop taking replies once the read returned. Queued or unfinished commands could still skip the next step. A confirmed drive failure could leave final health running indefinitely after an omitted setup or wear check. On [cc838169](https://github.com/Julesc013/disktest/commit/cc8381693c4657a7d4bee061a70291d17a7bc9f2), omitting firmware checks exposed the same finishing problem. The home directory exception could also admit an unusable destination before Start.

On [95f84bc9](https://github.com/Julesc013/disktest/commit/95f84bc910ff073047805ca24548238c74dddf1f), stricter permission checks stopped scripted stdout when a file copy was unavailable. The final input preserves the stdout result and records the delivery error separately.

The final input retains the original operation while consuming old commands, services the paused comparison at an idle boundary and rejects a home folder without owner access. It returns confirmed failures for review while listing omitted obligations. Independent rechecks include 8,285 scripted combinations of work and Skip choices. All reached review, including 504 that had continued polling. These are intentionally selected cases. Their outcome counts do not estimate failure rates on real drives.

On [6dc68bc0](https://github.com/Julesc013/disktest/commit/6dc68bc00d176d2384b4b9783220cfd639a79d7b), the [transport job](https://github.com/Julesc013/disktest/actions/runs/52615747754/job/162817381954) installed RC18 and then incorrectly expected RC17. The run ended with 28 successful jobs, one failure and two cancellations. A regression test now challenges each of the eight version checks from installation to removal. Only the guest harness, its test and the guest workflow changed. The installer, application, workload and full test catalogue are identical.

## What ran

The [corrected development run](https://github.com/Julesc013/disktest/actions/runs/52620714927) starts a separate stock SAS system installation on dev. The verified console includes the RC18 manager transition, rollback, another upgrade, recovery of an interrupted removal, launcher checks in four shells and final removal. The [publication preflight](https://github.com/Julesc013/disktest/actions/runs/52620714976) passed. The [verification record](verification.json) distinguishes this boot and the workflow snapshot at review from the earlier results.

The [original application run](https://github.com/Julesc013/disktest/actions/runs/52615747754) supplied 32 offline lanes. They were checked together locally on their original source. The [operator](operator.json), [station](station.json) and [delivery](delivery.json) records keep the previous observations separate. The release workflow must repeat the entire matrix and complete all 38 normal guest boots and the seven-file rehearsal on the release commit before publication.

- Each of nine Python environments ran all 1,398 methods. The command and Linux checks covered 63 and 144 reports respectively across nine Python and twelve Linux environments.
- The earlier verified guest receipts cover 10 order and 11 recovery boots. The managed pause case discarded an edit before approval, followed by a separate running interrupt and Resume.
- The transfer check used disposable files. It verified 29 successful tool calls, three expected refusals, 39 read, write or verify orders and three repairs. The larger sparse file returned all 48,000,000,000 logical bytes, including the last short request. The separate 18 capacity cases were simulations.
- Seven concurrent terminal batches exercised 73 orders. The three replaced report folders refused delivery. The remaining 70 reports verified. The largest batch ran 16 orders.
- The [additional control sweep](control-sweep.json) compares 1,012 interruptions with 21 uninterrupted references. It checks exact ranges, the final evidence and the difference between an unsupported health route that later returns and a reply from another device.
- The installation checks exercised ZIP, portable, source and wheel entry points and five managed upgrades from RC4, RC15, RC16, RC17 and RC18. All 142 companion checks passed. The frozen Adaptive LSBLK package remains unchanged.

## Remaining limits

No software result grants permission to write to a drive. On the workshop station, check the selected model, serial, capacity, current use and overwrite scope. Even Read can overwrite samples. Do not count a sample-only pass as complete long-pass coverage. A lost device, unsettled effect or unsupported route can still prevent a grade. A folder can become unavailable after approval. Check delivery separately from the grade.

See the [operator changes](../../../../RELEASE_0.9.0-rc.19.md), [engineering record](../../../../WORK_0.9.0.md#30-december-2026-aedt--rc19-recheck) and [work queue](../../../../../TODO.md#next-action). Public download verification belongs to the sealed publication.
