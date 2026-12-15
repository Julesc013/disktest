# RC12 · Finish the approved job

**Design revision 2 · 15 December 2026 AEDT.** [RC12 was published for supervised evaluation](receipts/publication-08935e5/README.md) on 16 December 2026 AEDT. The [released RC11](../rc11/receipts/publication-0af9947/README.md) failed workshop acceptance. The [operator guide](../../SURFACE.md) describes the implemented behaviour. The full requirements below remain the target. Consult [the current evidence and gaps](../../WORK_0.9.0.md) before assuming support.

[Operator experience and outcomes](INTERACTION.md) · [Coordinator and crash recovery](EXECUTION.md) · [All fourteen operations](OPERATIONS.md) · [Acceptance cases](ACCEPTANCE.md) · [Inherited requirements](TRACEABILITY.csv) · [Implementation sequence and handover](DELIVERY.md)

## What a technician should experience

Select the drive, check its label and order, review one adaptive procedure and deliberately approve its effects. DiskTest should finish every useful permitted check, remember exactly what it proved, and say what it is doing when it has to wait. Leave it running without answering the same question twice.

**Retry outstanding work** goes straight to one review of the same job. Show what already passed, what will be retried, additional effects, and anything still blocked. **Go** runs that difference. **Change** edits only choices that can legally change. **Back** returns to the result without doing work. **Done** closes the job. Only an explicit **New test** goes to setup. A recheck of identity is automatic. A changed drive cannot inherit the old job. [Reopening DiskTest](EXECUTION.md#where-retry-ends) starts a separate session. A saved job alone cannot authorise more writes.

The first demonstration must start with a clean optional skip after applicable core work. Show FAST eligibility, then Retry → Go → the missed read → fresh final checks. Observe one drive selection, one job and no repeated partition or sample work. Replace the drive between preview and Go in the paired case. No device effect may reach the replacement. Both behaviours are required.

## Why change the core

The private pilot of [0af9947](https://github.com/Julesc013/disktest/tree/0af99477aa6f5ac4d3c9b7c81412e59c70d892ae) included six hard-drive procedures and three diagnostic attempts on two SSDs. Seven attempts displayed an error and two displayed STOP. Seven durable decisions and two incomplete histories were available. Setup quits and repeated result cards are excluded. No drive FAIL follows from these results. The aggregate observations below omit identifying information. Use fabricated devices and payloads for public tests.

| Observation | Design consequence |
| --- | --- |
| A pause followed 79 persisted checkpoints. No next write was launched. A helper reported completion and subsequent activity evidence became uncertain. | Keep the effect of each command separate from the worker, stage and job. Preserve the operator's selected cycle boundary. |
| Two jobs lost recording eligibility within a millisecond during a partition refresh. A simulated disappearing block entry reproduces the failure mechanism. | Reconcile the held storage dependencies before declaring permanent failure. The exact live ordering of sysfs changes remains unproved. |
| Three GPT commands timed out. In every case the later probes saw both GPT signatures and a protective MBR, with no scratch child. Each investigation ran 46 successful commands without another normal scheduling decision. | A timeout belongs to the supervisor. Prove actual effects before selecting the next operation. The cause of the native delay is still open. |
| Both SSDs showed an advancing background scan with ambiguous fixed and descriptor responses. One also had a specialist restriction. | Resolve readiness, self-test activity, background work and platform eligibility independently. |
| Retry reopened device selection and an editable locked brand. The existing keyboard test expects this behaviour. | Keep the job through review. Test the exact user journey and commands that must never recur. |

### Alternatives considered

| Design | Continuation and crash behaviour | Migration risk | Decision |
| --- | --- | --- | --- |
| Patch Retry and prefill setup | Still loses custody, approved context and interval proof. Hidden reruns remain possible. | Small diff, multiple conflicting lifecycles | Reject |
| Add recovery inside every handler | Good at local diagnosis. Each handler must rediscover timing, authority, outstanding siblings and closure rules. | Grows the current collection of special cases | Keep local observations only |
| Replace the entire application | Could redesign all boundaries. Would discard qualified command contracts, protections, readers, terminal and package work together. | Highest regression and proof burden | Reject for this release |
| Replace the decision loop in slices | A deterministic job coordinator consumes observations and selects one next action. Safety checks and proof validation remain independent. | Requires careful cutover, but supports paired replay and removal of old paths | Adopt |

Revisit this choice if a second scheduler is needed to complete the first demonstration, a restart can duplicate a write, an independent validator must import the selector to predict outcomes, or a blocked job can neither explain its wait nor yield. Resolve those contradictions before migrating more handlers. No daemon, distributed queue, new runtime dependency, unrequested rewrite of installation or broad directory move is needed.

## Which requirements govern

For future work this revision supersedes conflicting behaviour in [RC10](../rc10/README.md), [RC11 revision 3 and section 6](../rc11/README.md) and the shipped guides. Preserve those documents as historical and product references. Keep the stricter device, policy, custody, verification and delivery constraints. The [development checkpoint](../../WORK_0.9.0.md) records progress. A later change must name the rule it replaces, explain why, and change the independent acceptance example in the same review.

| ID | Binding decision for RC12 |
| --- | --- |
| R12-01 | One approved job owns selection, effective settings, outstanding obligations, attempt history, current assessment and delivery across pauses and retries. |
| R12-02 | Retry presents only the remaining procedure. Keep requested and effective settings distinct. Never restore the device wizard, silently change a minimum or re-ask fixed facts. |
| R12-03 | One coordinator schedules first attempts, safe alternatives, investigation, rechecks, waits, amended work and final observations. A settled attempt can leave its requirement open. |
| R12-04 | Every effect needs valid scope, identity, ownership, capability, authority, recording and actor settlement at dispatch. Any change invalidates the affected preview. |
| R12-05 | Track intent, possible launch, actual termination, changed state, persistence and comparison by attempt, extent and content generation. Never infer absence of effect from return status. |
| R12-06 | Preserve each provable success, revisit gaps fairly and exhaust meaningful routes before terminal assessment. No fixed job expiry, unbounded polling or extra mutation allowance. |
| R12-07 | Distinguish timer expiry, loss of control, operator actions, firmware activity, independent device faults and recording failures. Preserve simultaneous causes. |
| R12-08 | Reconcile partial metadata, ownership, partitions, sample writes, filesystem and cleanup before repeating any effect. A visible signature alone cannot prove preparation. |
| R12-09 | Diagnose ATA/SAT, SCSI, NVMe and transport evidence within supported routes. Keep health, activity, access and fault attribution distinct. Retain specialist restrictions. |
| R12-10 | Preserve exact interval and incident semantics, challenge failure hypotheses, limit local corrections to approved effects and never convert a failure to a clean skip. |
| R12-11 | Preserve one configurable surface procedure, full default, sparse and timed choices, SMART Long, settled shortening and independent FAST or FULL evidence. |
| R12-12 | Refresh final health after the last relevant change. Reconcile all requirements and open findings before any verdict. Separate technical result, automation status and stock acceptance. |
| R12-13 | HOLD requires exhausted meaningful resolution paths. DISKTEST ERROR requires an unrecoverable automation failure. Cancellation and intentional diagnostic collection are ordinary session outcomes. |
| R12-14 | Continuous evidence on verified independent storage must survive benign concurrent changes. Unknown dependencies, actual overlap or missing mandatory records block unsafe work. |
| R12-15 | Preserve durable history through review, crashes, storage exhaustion and delivery. No automatic reuse of stale authority, no duplicate effects, no premature PASS. |
| R12-16 | Ctrl+C exposes the real operation, progress, issues, timers and safe controls at every interactive level. Preserve concise boundary facts and independently selected log detail. |
| R12-17 | Keep controller contention, worker survival, temperature policy and long-duration waiting explicit. A slow target cannot starve independent work on another. |
| R12-18 | Keep canonical selection origins, support envelope, ordered effect approvals, legacy input migration, independent inventory and trusted installation intact. |
| R12-19 | Independent expected traces, negative controls and observed user tasks govern correctness. Preserve historical tests or document specific successors and the changed expectations. |
| R12-20 | Qualify the actual integrated source, independently review delivery, verify published artifacts and keep physical, operator and company acceptance separate. |

## Status and non-goals

All requirements above need implementation evidence or explicit preservation checks. RC11's software receipts remain evidence for that release alone. RC12 has no approved release input. This plan authorises neither physical operations nor promotion. Keep private logs, company identifiers, order text, serials and controller paths out of the repository.

Begin with the [paired demonstration and controls](DELIVERY.md#where-to-begin). For the existing failure history see [RC10's postmortem](../rc10/POSTMORTEM-AND-PLAN.md), [overnight cases](../rc10/OVERNIGHT.md) and [the RC11 release record](../rc11/README.md). Keep flash wear, encryption, specialist use, unsupported sectors and controller limits visible. No remote fencing, arbitrary shell extensions, sanitisation claims or new OS support are added.
