# Release scope

DiskTest 0.9 targets controlled Linux stations. The [supported connections](SUPPORT_MATRIX.md), [installation procedure](INSTALLATION.md) and [operator guides](README.md) describe the available product. The [work queue](../TODO.md) owns priorities and progress.

## Development sequence

**30 December 2026 · Proposed release boundaries.** The [one work queue](../TODO.md#next-action) owns current implementation. [Design backwards from the finished program](ARCHITECTURE.md#design-from-the-finished-program-backwards). The sequence is conditional on evidence. The product can remain useful at any completed stage.

| Stage | User outcome | Reason to proceed to the following stage |
| --- | --- | --- |
| 0.9 | Name any Linux block device, inspect, approve, run, interrupt, assess and keep a usable record. GPT and ext4, a shared human transcript, simple terminal styling, local source and a single-file Python archive. Every transport enters the same workflow. | Real operators can complete and explain the ordinary order. Earlier hardware, control and evidence failures have regression cases. |
| 0.9.x | Correct proven defects and fill evidence gaps without changing the promised workflow. | No unaddressed loss of evidence, false grade or unsafe selection. |
| 0.10 | Add the controller-ordered table, reusable keyboard input, optional physical bay mapping and independent per-field output settings. | A different presentation cannot change device binding, commands, assessment or delivery claims. |
| 0.11 | Workshop profiles, alternative approved tests, full comparison and self-tests, optional discard, additional evidence sources, repeats and recovery where justified. | Each new rule has a witness, adverse control and clear effect on the result. |
| 0.12 | Optional independent offline setup, maintenance, additional local formats and separate companion delivery. | Broken setup cannot block an ordinary local run. A failed activation preserves a working version. |
| 1.0 | Choose the supported operating environments, methods and service promises from measured evidence. | Reproducible installation where offered, repeatable bench orders, field support, operator and company acceptance. |

**Scope boundary.** All transports are in the initial design. Hardware qualification is tracked by observed configuration and operation. Multiple paths, remote exports, absent telemetry and unsupported geometry may constrain a particular operation or claim. [Shipped support](SUPPORT_MATRIX.md) continues to describe the existing product until replacement evidence is published.

## From candidate to stable

The candidate is for evaluation. The software review checks behaviour, retained evidence and delivery for one source revision. [Physical evaluation](PHYSICAL_QUALIFICATION.md) then checks representative drives, controllers, firmware, actual operator use and the resulting reports. Assess any divergence against the original evidence and retain an adverse control for fixes.

A further candidate is appropriate if site feedback changes the application, supported paths or delivered behaviour. Stable 0.9 requires the [stable acceptance record](0.9.0/STABLE-ACCEPTANCE.md), including the outstanding physical and human decisions.

## Deferred capabilities

- Hardware-specific optimisations and broadened telemetry claims require representative observations and independent proof of identity, ownership, coverage and error interpretation.
- New native backends and unusual sector or protection modes require exact transfer, persistence and integrity evidence. Ordinary qualification never reformats an unsupported device to gain access.
- Crash continuation and multi-host coordination require an independently verified way to establish current authority and reconcile outstanding effects. A recovered file cannot grant consent.
- New platforms and distribution channels need equivalent installation, rollback, isolation and support evidence.

[Source history](HISTORY.md) and prior release records preserve earlier decisions. Adaptive LSBLK has a [separate release process](https://github.com/Julesc013/disktest/tree/dev/docs/alsblk).
