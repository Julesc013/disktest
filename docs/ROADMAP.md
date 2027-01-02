# DiskTest release scope

## Development sequence

[TODO.md](../TODO.md) is the only active queue. This page defines useful stopping points. [Current operator guide](../README.md) describes what ships today. Change the row here when a decision changes. Link tests and findings from the queue. Keep historical versions in Git.

| Release | What a technician should gain | Evidence to move forward |
| --- | --- | --- |
| **[RC26](0.9.0/QUALIFICATION-STATUS.md#rc26-software-review)** | Direct orders, field corrections, better evidence and independent offline setup. | Use this exact behaviour and these downloads as the comparison for every new input route. Check the three expected HDD Zero records separately. |
| **RC27 proposal** | Default interactive picker without a device, H for all observations, keyboard navigation, retained progress, clear partial results and inline procedure review. Prioritise partition visibility, interruption boundaries and retry evidence first. Preserve direct names and procedure defaults. Rehearse the [incoming setup and installed command](ARCHITECTURE.md#launcher-proposal-for-rc27) independently. | Fix material field defects first. Require [B15](0.9.0/rc14/ACCEPTANCE.md#restart-examples), isolated peer failures, identity checks, transcript and packaged-order parity on the new path. A second safe stopping point is a maintenance-only candidate if selection needs more work. |
| **RC28 if needed** | Finish any deferred input, accessibility or field fixes. Add a preference only for a demonstrated operator choice with a clear owner. | Run the station comparison on the actual changed entry. Repeat affected delivery, migration and operator tests. No candidate solely to advance the number. |
| **0.9.0** | Dependable supervised Linux qualification. One preview, explicit Start, observable progress and a delivered result. Include only paths proven within the support scope. Resolve [distribution scope](0.9.0/STABLE-ACCEPTANCE.md#proposed-09-boundary) and the stable publication route before the freeze. | Full software verification and [stable acceptance](0.9.0/STABLE-ACCEPTANCE.md), including physical, operator and company evidence. Unfinished optional work stays out of the supported build. |
| **0.9.x** | Correctness, reliability, supported platform and installation fixes. | Preserve report meaning and defaults. Requalify affected paths. No silent changes to recognised evidence or effects. |
| **0.10 betas and optional stable** | Use the first beta for an outstanding interaction or a specific intermediate capability such as Zero comparison. Use a second beta to qualify the chosen capability and any settings it actually needs. | Start from one demonstrated need and a separate review of effects. If nothing warrants a separately supported release, go from stable 0.9 into 1.0 betas. |
| **1.0 betas** | Establish compatibility, deployment and support commitments using the working product. | Exercise old and new records, real upgrade and rollback, defaults, interrupted maintenance, packaging and unassisted use in the supported environments. |
| **1.0.0** | Stable workshop experience and supported production use. | Publish the supported CLI, settings, evidence formats, exit semantics, ownership, maintenance window and recovery limits. Repeat full acceptance on the delivered inputs. |
| **1.x** | Incremental improvements driven by field use. | Preserve the supported public contracts. Prove compatibility with retained examples. |
| **2.0 and later** | A deliberate incompatible change only when the benefit justifies migration. | Give users an export or migration, parallel reading of records where promised, an end-of-support notice and a tested route back before retiring old support. |

## Scope boundaries

**0.9 protects the direct order.** A named Linux block device goes directly to inspection, regardless of transport. Eligibility is a separate decision. Keep typed input, Read and Zero, a verified write sample, applicable GPT and ext4 work, scoped persistence, fresh final evidence and separate grade, coverage, completion and delivery. Both procedures can erase data. Keep discard off. [RC25](0.9.0/QUALIFICATION-STATUS.md#rc25-software-review) is the direct software baseline. Its release does not establish complete physical qualification.

**Bring interaction forward in small steps.** The [table](0.9.0/rc14/WORKSHOP.md#later-table) supplies one identity-bound choice to the existing resolver. Improve the same transcript and [order inputs](SETTINGS_AND_POLICY.md#proposed-order-and-preference-controls) without adding separate display modes. Deliver and verify each step independently. If a new input breaks parity, keep the direct order usable, remove the failing change from the release input and repeat qualification on the resulting bytes.

**Defer changes to proof.** A new health phase, transfer engine, verification method or process continuation changes the evidence being relied on. Qualify each independently of the picker. The [procedure review](0.9.0/rc14/PROCEDURE.md#reviewing-the-order-before-a-new-default) defines the decisions and counterexamples. Going directly to 1.0 betas still requires the compatibility and deployment work below.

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

[DiskTwin 0.5.0](https://github.com/Julesc013/disktest/releases/tag/disktwin-v0.5.0) and [Adaptive LSBLK 2.3.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) are separate releases. Keep their source, setup, tests, package inventory and verification records product-owned. Start with the [combined source rehearsal](WORK_0.9.0.md#1-january-2027--inline-picker-and-command-review) and [release ownership plan](../CONTRIBUTING.md#source-and-release-ownership). Share a disposable prefix, PTY driver or build comparison only after two tests demonstrate the same need. Never share the oracle that decides whether an order is proven. No companion is required to run DiskTest.

[RC25 roadmap](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/docs/ROADMAP.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/ROADMAP.md)
