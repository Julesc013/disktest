# How DiskTest runs an order

An order has one session owner, one resolved policy and one assessment. The [operator procedure](WORKSHOP_PROCEDURE.md) describes the visible steps. The [application reference](../source/disktest/README.md) gives reproducible examples.

## From selection to closeout

| Boundary | Responsibility |
| --- | --- |
| [Entry](../source/disktest/bootstrap.py) and [workflow](../source/disktest/workflow.py) | Select the authorised interface. Keep rehearsal, inventory and the installed workshop entry distinct. |
| [Discovery](../source/disktest/discovery.py) and [station](../source/disktest/linux_station.py) | Identify the actual attachment, exclusions, use and ownership. Keep the descriptors and access guard through review. |
| [Intake](../source/disktest/intake.py) and [policy](../source/disktest/policy.py) | Bind current observations, requested operations, write limits and the proposed end state to a preview. Require explicit approval of its effects. |
| [Session](../source/disktest/session.py) and [agenda](../source/disktest/agenda.py) | Select work from outstanding obligations and the state of submitted effects. Skip removes the named method. Independent work can still run. |
| [Execution](../source/disktest/execution.py) and [coverage](../source/disktest/coverage.py) | Record the request and settle only confirmed ranges. Track reads, writes, persistence and comparison separately. |
| [Health](../source/disktest/health_provider.py) and [assessment](../source/disktest/assessment.py) | Keep observations attributable to the held target. Reassess the current evidence and identify gaps. No earlier grade grants permission for another effect. |
| [Report](../source/disktest/report.py) and [files](../source/disktest/operator_files.py) | Present the condition and unfinished work independently. Keep private evidence separate from delivery of an operator copy. |

## Which observation can a command use?

| Decision | Evidence and lifetime | What invalidates it |
| --- | --- | --- |
| Show the picker | The latest [inventory](../source/disktest/discovery.py) can explain missing and excluded drives. A row alone cannot authorise a command. | Refresh or a changed selection requires a new inspection. |
| Hold the device | [Custody](../source/disktest/linux_owner.py) checks every visible thread, including its own mount view and open descriptors. Each directory handle lives for one walk. The opening and closing inventories must agree. | A retired peer discards a partial view. A live unreadable entry, changed scope, competing owner or expired observation stops admission. |
| Inspect health | An isolated group of observation-only queries can use the host survey immediately after the guard starts. Each request still checks guard and handles. A closing survey confirms the group. | No group extends to an effect, a replacement or a later rescan. |
| Pin outputs | The [binding](../source/disktest/binding.py) returns the graph just checked against this target and lease. The same operation uses it to verify output storage. | Changed identity, use, ownership or output directory prevents proceeding. |
| Submit and settle work | The [session](../source/disktest/session.py) accounts separately for a short read, a failed comparison, a missing persistence barrier and an unresolved effect. See the [transition comparison](../tests/engine/measure_transitions.py). | An unsettled writer prevents dependent work. A host refusal cannot supply a media failure. Final assessment needs current evidence. |

For a slow launch, compare discovery and inspection times in the private trace. The [synthetic load measurement](../tests/engine/measure_startup.py) separates selection from acquisition and output checks. Its processes use independent mock stations. It cannot measure simultaneous physical throughput.

## Why the distinctions matter

A short write establishes only a prefix. A complete write can still need persistence. A fresh health reading may confirm a stable count without identifying which defect changed. A rejected disk can finish its remaining checks. A sound disk may have a valid sample assessment and an outstanding long operation. The [regression examples](../tests/engine/test_order_obligations.py) test these decisions at the session boundary.

The [SAS capture](../source/disktest/sas_capture.py) can record a missing history observation while continuing to track a previously accepted test. The original command remains authoritative. Losing the attachment or observing contradictory identity is a different event. The [SAT path](../source/disktest/sat_capture.py) supplies protocol-specific observations to the same order.

[Design and acceptance examples](0.9.0/rc14/README.md) · [Qualification](PERFORMANCE.md) · [Engineering record](WORK_0.9.0.md)
