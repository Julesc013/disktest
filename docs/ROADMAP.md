# Release scope

DiskTest 0.9 targets controlled Linux stations. The [supported connections](SUPPORT_MATRIX.md), [installation procedure](INSTALLATION.md) and [operator guides](README.md) describe the available product. The [work queue](../TODO.md) owns priorities and progress.

## From candidate to stable

The candidate is for evaluation. The software review checks behaviour, retained evidence and delivery for one source revision. [Physical evaluation](PHYSICAL_QUALIFICATION.md) then checks representative drives, controllers, firmware, actual operator use and the resulting reports. Assess any divergence against the original evidence and retain an adverse control for fixes.

A further candidate is appropriate if site feedback changes the application, supported paths or delivered behaviour. Stable 0.9 requires the [stable acceptance record](0.9.0/STABLE-ACCEPTANCE.md), including the outstanding physical and human decisions.

## Deferred capabilities

- Additional controller, transport and telemetry profiles require representative observations and independent proof of identity, ownership, coverage and error interpretation.
- New native backends and unusual sector or protection modes require exact transfer, persistence and integrity evidence. Ordinary qualification never reformats an unsupported device to gain access.
- Crash continuation and multi-host coordination require an independently verified way to establish current authority and reconcile outstanding effects. A recovered file cannot grant consent.
- New platforms and distribution channels need equivalent installation, rollback, isolation and support evidence.

[Source history](HISTORY.md) and prior release records preserve earlier decisions. Adaptive LSBLK has a [separate release process](https://github.com/Julesc013/disktest/tree/dev/docs/alsblk).
