# DiskTest release scope

## Development sequence

[TODO.md](../TODO.md) is the only active queue. This page defines useful stopping points. [Current operator guide](../README.md) describes what ships today. Change the row here when a decision changes. Link tests and findings from the queue. Keep historical versions in Git.

| Release | What a technician should gain | Evidence to move forward |
| --- | --- | --- |
| **0.9.0-rc.26** | Correct the field problems, clarify commands and results, improve diagnostics and complete the independent offline setup lifecycle. Keep direct execution fully usable. | The same direct order from source, PYZ and installed entry. Verified setup ZIP, update, rollback, repair, recovery and removal. Failures leave recoverable software. Review available field evidence. State any missing physical evidence. |
| **RC27 and further candidates as needed** | Resolve specific defects from the reviewed downloads and the station. Close documentation and qualification gaps. | Reproduce each issue and its opposite case. Repeat affected journeys and verify public bytes. Reuse RC26 if it needs no change. Never cut an empty RC for the calendar. |
| **0.9.0** | Dependable typed Linux qualification for a declared workshop scope. One preview, explicit Start, observable progress and a delivered result. | Full software verification and [stable acceptance](0.9.0/STABLE-ACCEPTANCE.md) including physical, operator and company evidence. Document known limits. |
| **0.9.x** | Correctness, reliability, supported platform and installation fixes. | Preserve existing report meaning. Requalify affected paths. Keep new interaction work out of maintenance releases. |
| **0.10 Beta 1** | Optional drive table and keyboard selection with a permanent typed fallback. | [B15](0.9.0/rc14/ACCEPTANCE.md#restart-examples) through both entry paths. Same identity, effects and verdict across selection methods. |
| **0.10 Beta 2** | Consistent presentation, accessible output and a few validated settings. | An unfamiliar operator can select, correct, decline, interrupt and recover the result. Plain, narrow and redirected terminals retain evidence. |
| **0.10.0 if useful** | A supported intermediate release when the interface is ready and users benefit before 1.0. | Run the applicable stable matrix. Otherwise take the reviewed changes into the 1.0 betas. No mandatory 0.11 or 0.12. |
| **1.0 betas** | Establish compatibility, deployment and support commitments using the working product. | Exercise old and new records, real upgrade and rollback, defaults, interrupted maintenance, packaging and unassisted use in the supported environments. |
| **1.0.0** | Stable workshop experience and supported production use. | Publish the supported CLI, settings, evidence formats, exit semantics, ownership, maintenance window and recovery limits. Repeat full acceptance on the delivered inputs. |
| **1.x** | Incremental improvements driven by field use. | Preserve the supported public contracts. Prove compatibility with retained examples. |
| **2.0 and later** | A deliberate incompatible change only when the benefit justifies migration. | Give users an export or migration, parallel reading of records where promised, an end-of-support notice and a tested route back before retiring old support. |

## Scope boundaries

**0.9 protects the direct order.** A named Linux block device goes directly to inspection, regardless of transport. Eligibility is a separate decision. Keep typed input, Read and Zero, a verified write sample, applicable GPT and ext4 work, scoped persistence, fresh final evidence and separate grade, coverage, completion and delivery. Both procedures can erase data. Keep discard off. [RC25](0.9.0/QUALIFICATION-STATUS.md#rc25-software-review) is the direct software baseline. Its release does not establish complete physical qualification.

**0.10 changes interaction.** The [table](0.9.0/rc14/WORKSHOP.md#later-table) returns a device reference to the direct resolver. Keep protected OS backing absent, reveal swap only for inspection and preserve ordinary choice numbers. Group by actual controller then known physical location when reliable. Do not require bay data. The current one-transcript model carries forward. Add optional presentation fields one at a time.

## Optional work after the direct path

Choose at most one new proof obligation per change. Start with the question an operator needs answered. Admit a feature before 1.0 only if a user needs it, its effects can be clearly approved and its absence would materially limit the release. Otherwise leave it here. A new test does not automatically become a default or a prerequisite for existing grades.

| Need | Smallest useful addition | What must be distinguished |
| --- | --- | --- |
| Did a Zero order leave readable zeros? | Optional full readback comparing each requested byte against zero after persistence. Report mismatch locations and confirmed spans. | Writing all bytes, reading all bytes and comparing all bytes are different evidence. A comparison cannot certify sanitisation. |
| Does a device reliably return data at the correct address? | Separate destructive Verify with deterministic offset-dependent content, persistence and independent comparison. Decide the required final layout before Start. | A zero pattern alone cannot distinguish swapped offsets. Pattern verification and a final blanking pass have different effects and durations. |
| Can firmware supply independent diagnostics? | Optional supported short or extended SMART self-test with an initial log snapshot, ownership check, status and correlated final result. | A pre-existing test, unsupported request, timeout or old result cannot stand in for a new completion. Never cancel somebody else’s test. |
| Is time or repeated load the requirement? | Explicitly bounded time or pass count and a receipt for each actual interval and pass. | Elapsed time, one verified sample and repeated full coverage answer different questions. |
| Did the station restart overnight? | Start with read-only reconstruction of a previous order. Add continuation only for a demonstrated operational need. | A recorded result grants no live authority. See [recovery boundaries](0.9.0/rc14/ENGINE.md#recovery-boundaries). |
| Does a second workshop need different behaviour? | Add known, validated site rules or evidence destinations with effective value and origin. Consider a Debian package if a managed fleet needs it. | Site policy can narrow eligibility. Device ownership and system protection remain technical constraints. A package manager owns its files. |

## Related products

Keep independent publication and support decisions. DiskTwin 0.4 prioritises helper discovery, partial evidence, capture reconciliation and offline setup. Adaptive LSBLK 2.2 prioritises independent maintenance while retaining native argument forwarding and live output. Share small test tools where the same behaviour exists. See [product ownership](../CONTRIBUTING.md#adaptive-lsblk-release-contract). Neither program is a DiskTest prerequisite.

[RC25 roadmap](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/docs/ROADMAP.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/ROADMAP.md)
