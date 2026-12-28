# DiskTest 0.9 RC14 software review

[Reviewed source 6eec4298](https://github.com/Julesc013/disktest/commit/6eec429867701b895c68e83aa5ffdd29d694f916) · [Application results](https://github.com/Julesc013/disktest/actions/runs/52322560958) · [Independent rebuild](https://github.com/Julesc013/disktest/actions/runs/52340853941) · [Verification record](verification.json) · [Transfers and measurements](boundaries.json)

The three independent reviewers accepted the software for a release candidate on the [supported Linux station configurations](../../../../SUPPORT_MATRIX.md). The tests used fictional orders, disposable files and emulated controllers. They do not qualify a physical drive, adapter or firmware combination. The [readiness register](../../../rc5/RELEASE-READINESS.json) binds the application and these records. Recheck the register on the release revision. The release page and G10 record describe delivery.

## What changed in practice

- In a set of 24 paired orders the earlier application omitted twelve requested firmware tests. This revision ran all 20 applicable tests exactly once. It respected both explicit skips and left the other two orders without an unrequested start. Reopening incomplete work preserved the earlier evidence.
- A complete adverse SMART record can contradict a later success even with an unrecognised command, a damaged tail or an unsuccessful history read. The [health review](health.md) covers the originally incorrect PASS decisions. A short prefix alone cannot earn completion.
- A delayed or failed history observation may be retried for the existing firmware command while identity and custody hold. Loss of the drive, serial or port withdraws authority. Media faults remain distinct from host errors.
- Skip, Finish and End remain visible after a transfer drains. The grade, checks outstanding, actual coverage and delivery status are distinct. A scripted delivery failure returns 3. A clean sample cannot certify a whole-disk zero pass.

## Reproduction and limits

| Check | Observations |
| --- | --- |
| [Independent engine run](https://github.com/Julesc013/disktest/actions/runs/52327333385) | 1,322 tests passed without skips in 2189.506 seconds on CPython 3.12.16. Local discovery was interrupted by a workstation disconnection. The separate hosted run includes three native ext4 checks unavailable locally. |
| Interpreter and Linux userspace checks | All nine interpreter versions passed the same 1,322 methods. Python 3.16 remains experimental. The original 63 CLI reports, 54 expected refusals and 144 reports from twelve Linux userspaces were checked. UBI 8, 9 and 10 did not supply the native fio and ext4 utilities. |
| Managed stations | Replayed ten order, eleven recovery and seventeen transport boots. A [Debian package installation failure](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161820940600) interrupted the first attempt before the orders guest ran. The [retry](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161863400751) passed on identical source. |
| Controls and delivery | 73 terminal pairs in seven groups produced 70 reports and three intended output interruptions. Installation, upgrade, rollback and interrupted removal were exercised. The [second build](https://github.com/Julesc013/disktest/actions/runs/52340853941) checked all 38 archives against GitHub, reconciled 32 matrix inputs, reproduced the seven rehearsal files and rejected 14 altered inputs. |
| [Whole-file trials](https://github.com/Julesc013/disktest/actions/runs/52322619815) | 36 reads and 36 zero passes covered 41,070,624,768 principal bytes across SAS, SAS with Type 2 protection and SATA through a SAS adapter. Each used 512-byte and 4,096-byte units at 64 MiB and 1 GiB and at one logical block either side. [Independent reconstruction](https://github.com/Julesc013/disktest/actions/runs/52327134252) matched all 72 final images. All 72 changed grades were refused. |
| Supplemental measurements | 29 commands covered storage, repair, archive, concurrency and delivery controls. Six simulated firmware durations yielded three PASS and three expected FAIL results at 12, 24 and 64 hours with one issued test each. These clocks were accelerated. |

The [earlier Python 3.8 check](https://github.com/Julesc013/disktest/actions/runs/52315166490/job/161795739320) failed inside a pipe test before the application ran that case. The [test correction](https://github.com/Julesc013/disktest/commit/6eec429867701b895c68e83aa5ffdd29d694f916) observes actual backpressure up to a one-byte write before returning the descriptor to blocking mode. All 78 runtime files stayed identical. [Python 3.8.20](https://github.com/Julesc013/disktest/actions/runs/52322560958/job/161821044708) passed the corrected check.

## Independent decisions

| Scope | Source records |
| --- | --- |
| [Evidence, operator control and recovery](recovery.md) | [G1](G1.json) · [G5](G5.json) · [G8](G8.json) |
| [Policy, identity and operations](health.md) | [G2](G2.json) · [G3](G3.json) · [G4](G4.json) |
| [Delivery, compatibility and guides](release.md) | [G6](G6.json) · [G7](G7.json) · [G9](G9.json) |

Use the [handoff](../../HANDOFF.md) for the application commands. The [measurement job](https://github.com/Julesc013/disktest/blob/131c1a65604f2ca2e9b68fc997246997dadb33e7/.github/workflows/measurement-review.yml) and [receipt replay](https://github.com/Julesc013/disktest/blob/7f64b8361baab691c9db1ff7fb9e4afcbfaa1cab/.github/workflows/measurement-review.yml) specify the independent checks. Public records retain measurements and digests. Hosted working files have limited retention. Rebuild from the exact source before comparing any result.

**Every workshop order can overwrite data.** This includes Read and Extended SMART. Follow the [installation and station checklist](../../../../INSTALLATION.md#workshop-station-checklist) and review the proposed effects before approval. [Physical and stable acceptance](../../../STABLE-ACCEPTANCE.md) remain separate.
