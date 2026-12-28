# DiskTest 0.9 RC14 software review

[Reviewed source e14f5096](https://github.com/Julesc013/disktest/commit/e14f509689269b357596b4b5562ab0afccf4a279) · [Changes since the previous checkpoint](https://github.com/Julesc013/disktest/compare/28acfacb7f80a3884b991970fb6fcdcf9a2e1e14...e14f509689269b357596b4b5562ab0afccf4a279) · [Test results and hashes](verification.json) · [Whole-file results](boundaries.json) · [Readiness register](../../../rc5/RELEASE-READINESS.json)

The three independent reviewers accepted the software for the [supported Linux station configurations](../../PROCEDURE.md#current-direct-sas-development-route). This review covers fictional orders, disposable regular files and virtual controllers. It confers no hardware clearance or publication authority. Check the register and the complete run on the sealed revision before making the release decision.

## What the earlier incidents mean

The [field review](../../../../WORK_0.9.0.md#28-december-2026-aedt--healthy-drive-recovery-and-release-rehearsal) covers 25 distinct journals and 35,196 records from RC11 through RC13. Those journals establish where the earlier procedure went wrong. They cannot establish which physical drives were healthy.

| Observation | What RC14 must do | Adverse control |
| --- | --- | --- |
| A delayed cleanup or interrupted write | [Reconcile what finished](../../../../../tests/engine/test_closing_outage.py), keep the confirmed extents and recover missing observations under the original ownership. | An unknown writer or a changed drive cannot earn more work or a PASS. |
| Five Skips and one early Finish in the HDD closeout failures | [Report the actual prefixes](../../../../../tests/engine/test_workshop_drives.py) without looking for nonexistent HDD scratch commands. The current HDD policy excludes temporary scratch. | A grade based on samples cannot certify a complete zero pass. |
| An SSD non-medium count increases | [Corroborate a path event](../../../../../tests/engine/test_link_recovery.py) at both ends and keep checking it through review. | Movement hidden by an incomplete page, a counter rollback or a conflicting port invalidates that explanation. |
| SMART remains busy or returns an incomplete page | [Retain valid history](../../../../../tests/engine/test_sas_activity.py), revisit missing information and require fresh final health. | A previous test cannot fulfil the current request. A [complete adverse parameter](../../../../../tests/engine/test_health_gaps.py) still counts inside a damaged response. |
| A comparison differs | [Use an approved local correction](../../../../../tests/engine/test_verify_challenge.py) if scope and budget allow, then flush and compare independently. | A host read error alone cannot justify writing. Persistent differences and independent failure evidence remain visible. |

**Read can change the target.** The selected long operation and the authorised sample, recovery and layout effects are separate. Read the proposed effects before approval. If a mandatory fact cannot be established, the result must show that gap. A temporary host failure alone cannot establish drive failure.

## Measured results

| Test input | Result on the frozen software |
| --- | --- |
| [Application](https://github.com/Julesc013/disktest/actions/runs/52254185965) and [preflight](https://github.com/Julesc013/disktest/actions/runs/52254185890) | All 31 application workflow jobs and the separate preflight passed. The archived controller job is historical evidence only. |
| Interpreters and delivery | 1,299 test methods on each of nine Python versions, including experimental 3.16. Replayed 63 CLI reports and 144 reports from 12 Linux userspaces. |
| Booted guests | Replayed ten managed orders, eleven recovery cases and seventeen transport cases. Six altered boot transcripts were rejected on local replay. The system lifecycle included upgrade from RC13, rollback, re-upgrade, interrupted removal and four shells. |
| [Whole reads and zero passes](https://github.com/Julesc013/disktest/actions/runs/52257977324) | Checked 36 reads and 36 zero passes on SAS, SAS PI type 2 and SATA through a SAS adapter. Each profile used 512-byte and 4,096-byte logical units at 64 MiB and 1 GiB, and one unit either side. The observed principal calls covered 20,535,312,384 bytes per direction. Every final byte matched. All 72 changed grades were rejected. |
| [Supplemental checks](https://github.com/Julesc013/disktest/actions/runs/52254134765) | All 29 commands completed. Simulated diagnostic delays of 12, 24 and 64 hours each produced the intended PASS and FAIL with one start per case. Eight simulated orders represented 69,371,338,006,528 principal bytes. The simulated byte total describes the planned workloads and excludes physical I/O. |
| Controls and storage | Eight terminal captures ranged from 40 to 160 columns. Batches of 1, 8, 12 and 16 concurrent orders produced 70 verified reports across 73 sessions. The other three deliberately lost their output directory. The original recorded work remained distinct from export success. |
| Delivery rehearsal | All four formats matched the hosted digests after a fresh local build. The four supplied-file checks and both historical installation transitions from RC4 and RC13 passed. Local assembly reproduced the validation bytes. A [second build on the release image](https://github.com/Julesc013/disktest/actions/runs/52263442522) matched all six checksum entries. |

The local Zstandard 1.5.7 and hosted 1.6.0 builds produced identical packages. Only the manifest’s `source_encoder` field differed. This also changes the manifest entry in `SHA256SUMS`. The second hosted build reproduced the actual 1.6.0 manifest. Recomputing the checksum list with that manifest and the five independently reproduced files matched the seventh file exactly. Keep the encoder declaration intact when comparing builds.

The [failed application run](https://github.com/Julesc013/disktest/actions/runs/52244868578) exposed an uninitialised station observation state and a packaged guide pointing at an excluded fixture. Both were corrected at [86029dc8](https://github.com/Julesc013/disktest/commit/86029dc8ed4b17c12def6ea54c42f1040f82c14c). The [Python 3.8 witness](https://github.com/Julesc013/disktest/actions/runs/52253655327) then showed that the closing ATA identity could be requested before the statistics even though the returned tuple looked correct. [Explicit sequential requests](https://github.com/Julesc013/disktest/commit/e14f509689269b357596b4b5562ab0afccf4a279) restored the intended order. The [direct recheck](https://github.com/Julesc013/disktest/actions/runs/52254096199) passed on Python 3.8.20 and 3.12.

## Independent decisions

| Review | Gate records |
| --- | --- |
| [Evidence, controls and measured recovery](recovery.md) | [G1](G1.json) · [G5](G5.json) · [G8](G8.json) |
| [Policy, device identity and execution](health.md) | [G2](G2.json) · [G3](G3.json) · [G4](G4.json) |
| [Delivery, compatibility and operator documentation](release.md) | [G6](G6.json) · [G7](G7.json) · [G9](G9.json) |

**Source binding.** The reviewed commit is `e14f509689269b357596b4b5562ab0afccf4a279`. Its 78 application files give runtime SHA-256 `71216907e037afd3c1698d3bb08d71e90a0e9726afe7b2eea0605433bfe9305b`. The [verification record](verification.json) distinguishes the application checkout from workflows on the measurement branch. It records hosted ZIP digests, expiry dates, commands and output hashes. Elapsed and CPU times are seconds. Peak child memory is the cumulative high-water mark in KiB within each measurement job. Observed durations depend on the runner.

**Reproduction.** Follow the [handoff](../../HANDOFF.md) on the reviewed commit. The [whole-file observer](https://github.com/Julesc013/disktest/blob/36825d0c6ce776b2503ceaa273d749049c92000f/.github/workflows/measurement-review.yml) and [supplemental commands](https://github.com/Julesc013/disktest/blob/e1f4174742be3a940175b6accc761775ce5b5408/.github/workflows/measurement-review.yml) pin that checkout. Use only an isolated account and disposable files. The candidate register covers the additional review records and documentation. Its own bytes are excluded from the tracked-input fingerprint. Recheck the seal with `python3 -B tools/release_readiness.py --check`. The seven hashes in the verification record belong to the review build. Rebuild for the sealed revision and verify all actual downloads at G10 after publication.

Physical firmware behaviour, controller isolation across initiators, sustained hardware throughput and unassisted operator acceptance remain unverified. The [field and stable criteria](../../../../../TODO.md#field-evidence-and-stable-09) remain separate.
