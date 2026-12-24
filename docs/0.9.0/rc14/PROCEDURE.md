# RC14 procedure and qualification contract

[Start](README.md) · [Engine](ENGINE.md) · [Open decisions](DECISIONS.md)

This is the design for the rewrite. **Workshop direction** records the requested behaviour. **Proposed** marks an engineering choice or conservative interim rule. A pending policy cannot grant new authority. The acceptance cases use artificial devices and explicit test-only values.

**Implementation evidence.** The [20 December review](REVIEW.md) found early final health, unrecorded resolutions and infeasible returns in the offline model. Apply the [closure rule](ENGINE.md#one-closure-calculation-for-every-exit-route) on all routes. A safely acquired interim sample can guide work. Only a sample acquired after the last material settlement and end-state confirmation can be final.

## What a result certifies

**Workshop direction.** One PASS means the drive demonstrated the applicable functions and media reliability checks and meets a verified destination profile in a condition suitable for ordinary array initialisation. Distinguish conformance to a known profile from a witnessed insertion in a particular array. If actual array initialisation is mandatory and unavailable here, arrange transfer during intake. Do not claim to have performed it. Neither lifetime reliability, data sanitisation nor original factory contents follow from a PASS.

| Operator sees | Exact meaning | Next action |
| --- | --- | --- |
| STOP before admission | Local qualification is prohibited or no approved path can deliver a required result or end state. No drive grade. | Record facts, specific constraint and destination. Collect permitted information only. |
| Running, recovering, waiting for device or paused | Live session. Show what changed, what is waiting, current evidence, what can run next and when. | Continue automatically when possible. Preserve the same target and session. |
| PASS | The applicable grade requirements are met. Show the actual supporting proof, gaps and exclusions. | Continue authorised work while the procedure is incomplete. Finish automatically only on a settled PASS with no remaining requested work. |
| FAIL | The named policy rejects the target on attributable evidence. | Show the reason and attempted counts immediately. Continue useful authorised work and challenges unless ending. Preserve evidence for a second technician. |
| Ended by operator or execution interrupted, with insufficient evidence | Administrative fact about the run. A missing drive, dead controller, failed logger or software bug alone supports neither drive verdict. | Record exact remaining work and why. Keep retry choices available while open. Close only on explicit exit or actual process loss. |

There are two drive verdicts. A hold or transfer describes eligibility. An assessment if ended now is a snapshot. Neither creates an additional grade or a late STOP. Do not turn an ordinary recoverable condition into a third verdict under a new name. Before an explicit end, manual intervention is unnecessary for all recovery covered by the approved plan. A permanent physical disconnect cannot produce a reliable grade on a healthy drive. An implementation error gets an incident ID and a regression witness, never a media-failure code.

### What runs until morning

**Workshop default, 22 December 2026.** Finish testing automatically only when every requested objective in the approved revision has current passing evidence, all actors and effects are settled, required persistence and cleanup are proved, the final state is known, final health is current and there are no unresolved adverse findings. The review remains open. An elapsed duration, an attempt count, a repeated fault and a grade change are never terminal events. Show the grade the evidence supports now, whether the work is complete, and what happens next. A later incident can withdraw a provisional PASS.

| Observation | What remains owed | Next turn |
| --- | --- | --- |
| Requested method unavailable or temporarily skipped by the program | The original objective with its exact gaps | Keep its route eligible for reconsideration. Try an equivalent approved method, independent work, then a due retry. |
| Operator explicitly defers a requested step | Keep the step visible and suppressed until the operator restores it. | Finish other safe work. Wait for a changed instruction if only suppressed work remains. A technical retry must never override a human exclusion. |
| Objective removed from the requested set before approval | Disclose the exclusion and actual grade basis. Preserve mandatory policy requirements. | Complete the revised scope if it is feasible. Never show an omitted test as passed or silently lower the standard after approval. |
| Evidence meets a permitted substitute for grade only | A PASS may be available with outstanding work. A genuine adverse finding still takes precedence. | Announce the basis once. Keep the remaining authorised work running. Ctrl+C shows the current grade, gaps and consequences of End. |
| Confirmed failure | The finding and any remaining diagnostic or recovery obligations | Attempt useful independent checks, revisit the approved challenge at a measured pace and preserve the finding until its specific disproof criterion is met. A repeat count alone changes neither the grade nor permission. |
| No productive effect is currently safe | Show the precise constraint, next observation and last confirmed work. | Observe the relevant condition without busy polling. If identity, use, writer settlement or evidence is uncertain, withhold conflicting effects. A changed target requires new approval. |
| Explicit End | No new principal work. Prior effects still need settlement. | Drain the owner, persist and clean up where authorised, observe final layout and fresh health, then review actual evidence. Incomplete is a procedure status. Exit is a separate choice. |

Prefer the normal path while it can progress. Track outstanding work by objective and range. Preserve completed intervals. Localise a failing segment before retrying its smallest useful part. If just one action remains and its obstacle is unchanged, wait until the due observation, try again and stay interruptible. Suppress pointless repetitions of sensitive operations when no safe authority remains. Keep the order alive and explain which change can unblock it. A hard loss of the host may end execution, never imply completion or silently resume destructive work.

**What runs today, 23 December 2026.** The [agenda](../../../source/disktest/agenda.py) rotates independent work past deferred methods and [execution](../../../source/disktest/execution.py) tracks absolute deadlines for rechecking unavailable methods. A skipped sample cannot erase an unrelated health retry. A grade based on an allowed sample substitute still requires an explicit skip or stop and [additional evidence](../../../source/disktest/assessment.py). A technical gap remains eligible. An explicit skip stays suppressed until a reviewed restoration. The [overnight tests](../../../tests/engine/test_overnight_routes.py) distinguish a live observation schedule from an exhausted fictional source. The rehearsal can return incomplete when no new observations exist. Recovery of uncertain effects and renewed physical custody remain required before unattended use.

## Discovery survives an unavailable test

**W14-01/03/04 · D05, D11, D20, D22 · A04–A12.** Give an operator three independent answers. What do we know about this device? Which operations are safe and available through this attachment? Which outcomes could those operations prove for this order? Keep every safely observable disk in inventory. System, in-use and protected devices remain unselectable for destructive work. A restriction belongs to the affected operation and carries its reason. It must never erase the inventory entry or become a media verdict.

1. Read passive host metadata first. Preserve raw units, source and observation time for model, manufacturer, firmware, protocol, bus, block geometry, capacity, protection, ownership and layout. Show missing or contradictory facts explicitly. A missing block queue need not erase a SCSI unit. A rescan replaces an inconsistent observation without rebinding an old selection.
2. Offer narrower read-only identification or health queries only if their endpoint, isolation, safety and support are established independently. No speculative commands to unknown targets, active tests, raw scans, array members or unbound paths. Passive inventory requires neither a Quality Order nor approval to modify a device. Never infer that all commands named “read” are harmless.
3. Evaluate each operation against observations and the available provider. Represent transferred data bytes, protection or metadata bytes and physical alignment separately. Preserve an observed 114, 520, 528, 4104, 4160 or any other length exactly. Keep unavailable values unknown. Never round, subtract guessed metadata, convert formats or guess the next smaller size. An unsupported format alone proves neither a proprietary array nor a faulty disk. A valid block size alone proves neither ordinary ownership nor provider capability.
4. Show each method as available, unavailable with a reason, awaiting a named observation, or excluded by policy. Display what can still be learned. Explain any unprovable claim and offer a compatible change before Start. If only inspection is possible, finish inspection and retain its findings. A specialist referral has no drive grade. Never issue a late policy refusal for a fact already available at review.
5. After approval, continue independent authorised work. A new mount, substitution, ambiguous previous effect or lost custody blocks conflicting effects immediately. Keep safe observation, evidence, control and reconciliation alive. A transient provider failure gets scheduled re-observation. Explicit omissions stay omitted unless the operator restores them. Separate the assessment if ended now from remaining work and verified coverage.

### One policy resolver

**Implemented in the schema 2 planner, 24 December 2026.** The optional `rules` array belongs to the reviewed [station policy](../../../source/disktest/workshop.json). The [resolver](../../../source/disktest/site.py) uses the inspected drive and the operator's answers. It has no expression language or user-supplied permission file. Editing an operator preference cannot install a site rule. No site rule is enabled in the shipped data.

Use a unique lower-case ID, an explicit boolean `enabled`, a nonempty `when` object and a default, a prohibition or both. Match any listed value within a field and require every named field. Text comparison trims and folds case without changing the evidence. A definite mismatch excludes the rule. A missing fact supplies no default. If an unresolved prohibition could affect the proposed work, show the missing fact before approval. Rule order cannot break ties.

| Fields | Values |
| --- | --- |
| `order.brand`, `drive.maker`, `drive.model` | Literal nonblank text. The entered label and actual maker are independent. |
| `order.long_step` | Requested `auto`, `read`, `write`, `verify` or `smart`. Express a prohibition on the actual effect in `forbid`. |
| `drive.media`, `drive.layout` | `hdd` or `ssd`, and `blank`, `labelled` or `test-data`. An unknown layout stays unresolved. |
| `drive.logical_bytes`, `drive.physical_bytes`, `drive.pi` | Positive integer byte counts and an integer protection type from 0 through 3. |
| `defaults.long_step` | `read`, `write` or `verify` for Auto. Explicit choices retain the admission, provider and exposure checks. |
| `forbid` | Union of `media_change`, `principal_write`, `scratch`, `discard` and `firmware`. A Read still requires a write sample. |

This example is a fragment to merge into a schema 2 policy in a development test. The second rule is deliberately disabled. See [paired examples](../../../tests/engine/test_site_rules.py) for conflicts, missing observations, revisions and saved evidence.

```json
{
  "revision": "example-1",
  "rules": [
    {
      "id": "hp-order-prefers-read",
      "enabled": true,
      "when": {"order.brand": ["HP", "HPE"], "drive.media": ["hdd"]},
      "defaults": {"long_step": "read"}
    },
    {
      "id": "preserve-hp-media",
      "enabled": false,
      "when": {"drive.maker": ["HP", "HPE"]},
      "forbid": ["media_change"]
    }
  ]
}
```

The current implementation records matched IDs, policy digest, effective checks and byte limits in the preview and evidence. Firmware revision, transport and protocol predicates, site-specific ceilings and a complete policy comparison remain future work. Keep the following design constraints for extensions.

Resolve from one immutable snapshot. Validate schema, unique IDs, units, known keys, alias collisions and supported effects. Intersect provider capabilities with non-negotiable identity, custody and protection checks, then site restrictions and the approved scope. Combine prohibitions by union and ceilings by minimum. A method declares its effects once, including possible fallback effects. A media-change ban covers samples, correction, partition writes, discard and restoration as well as the principal workload. No profile can create a provider, remove an ownership restriction or grant approval.

Preferences set defaults only. A deliberate operator choice can replace a default within the permitted set. Distinguish default omission, explicit skip and prohibition. Conflicting defaults for an unset field require a visible selection. A contradictory requirement needs a corrected plan before approval. Reject invalid policy for test admission while retaining passive inventory. Do not select by file order. Do not silently turn a full qualification into a read-only PASS. Where mandatory write proof is prohibited, offer independent non-mutating inspection and identify the missing claim.

Expose the matching rule IDs, facts, changed defaults, allowed effects, required proof, alternatives and outstanding uncertainties in preview, evidence and replay. Pin the resolved policy digest, target binding and approved effects for that revision. Edits show a difference and require fresh approval for changed authority. Never hot-load looser permissions into a running order. A rendering preference cannot change the plan. A dry comparison on the same observations must explain any added or removed operation before a new policy ships.

**Specialised formats.** Keep the existing explicit EMC, SUN and 3PAR routes and protection of suspected proprietary metadata. “Dell EMC” alone is not a match for the exact order alias EMC. Preserve a possible DACstore observation and its provenance. Do not infer a signature from sector size, incidental user data or a part number. New detection, interpretation and destructive handling of such layouts are deferred beyond RC14 pending a documented format and labelled positive and negative examples. No reformat, protection change or forced clear is a fallback.

### Current direct SAS development route

The [application policy](../../../source/disktest/workshop.json) currently prices a principal write at one pass, samples at two logical blocks, recovery at 1 GiB and the stability interval at 60 seconds. These are provisional engineering defaults. The procedure converts quantities to the observed logical unit before approval. A read workload can still include destructive sample and recovery work. Auto on this HDD profile selects a zero sweep. An explicit Verify writes a pattern and compares it. A choice of SMART in saved defaults requires a fresh supported selection for this route. Unknown formats remain visible through metadata discovery. Discovery does not approve them.

The internal selector covers single-path SAS HDDs and a narrower class of SATA HDDs directly behind a SAS host adapter. It requires matching integrity, layout, ownership and health evidence. The independent SSD spare source, other transports and physical firmware work remain open. Successful virtual orders confer no physical permission. A clean final check still needs the complete current set of receipts.

**Port identity.** Check the [direct connection](../../../source/disktest/sas_link.py) before numbering a disk, again against its held lease and when checking the frozen selection. The host and target must be distinct. A direct SATA bridge may report the logical unit alone or one matching port. SAS may list other target ports if the connected target is among them and none is the initiator. The live port observation still requires exactly one active link. Keep metadata available when the route is excluded. A zero-filled tail on a complete 255-byte live INQUIRY may be ignored only after validating the declared VPD page. Preserve the full returned bytes. Reject truncation, unexpected nonzero bytes and padding on cached pages.

**SATA through SCSI translation.** The [held attachment](../../../source/disktest/linux_station.py) requires explicit SATA or STP target protocol evidence on the same phy. Manufacturer text cannot supply it. An explicit contradictory protocol excludes the route. With no protocol attribute, the existing SAS path still needs the matching SAS port and transport log. The [SAT provider](../../../source/disktest/sat_capture.py) accepts an unprotected rotating device under the [checked identity contract](../../../source/disktest/sat.py). Confirm full serial, logical unit identifier, model, firmware, count, geometry, command capabilities and rotation. Match the short SCSI projection without losing the full identity used for policy, reports and subsequent comparisons.

Bracket the SMART reading, return registers and Device Statistics pages 1, 3, 4 and 6 with IDENTIFY. Keep the ATA transport sector separate from the observed logical block size. Retain power cycles, written sectors, remaps, pending sectors, uncorrectable errors and interface CRC errors separately. A missing measurement cannot become zero. A threshold warning or counter change between inspection and baseline cannot be erased by a clean post-test value. Incomplete IDENTIFY, a locked unit, background activity, partial data, an ambiguous status or an unverified link cannot start this procedure. [Order regressions](../../../tests/engine/test_sat_order.py) exercise clean, conflicting and late evidence. This does not enable generic USB bridges, onboard ATA controllers, SSDs or arbitrary pass-through commands.

**Protection information (A08).** The [Linux SCSI driver](https://github.com/torvalds/linux/blob/v6.12/drivers/scsi/sd.c#L381-L401) reports the host transfer mode separately from the medium type. For types 1, 2 and 3 require the corresponding numbered DIF or DIX mode on the same unit and agreement with INQUIRY and READ CAPACITY. A DIX-only type 0 report cannot prove a protected path. For type 0 accept a matching class reporting `none` or `dix0`, or explicit direct evidence of type 0 where the entire class is absent. Retain passive inventory on missing or inconsistent details. A larger logical block size alone says nothing about protection. DiskTest never strips protection tuples, changes the type or reformats the drive to force admission.

Bind the class, type and mode through review. The [adverse controls](../../../tests/engine/test_sas_protection.py) detect changed values, swapped attributes and an intervening modification that leaves a changed timestamp on a regular file. The kernel can change and restore a value without an observable timestamp change. [Inotify](https://man7.org/linux/man-pages/man7/inotify.7.html) does not guarantee notifications for sysfs. Require effective exclusion separately. Hardware transfer of integrity information remains unverified.

**Partitioned input.** The [layout reader](../../../source/disktest/layout.py) accepts a matching pair of canonical GPT tables or supported primary MBR entries. The [provider](../../../source/disktest/direct_io.py) binds their exact endpoint bytes and kernel slots and extents before approval. A labelled target requires replacement by a complete authorised Write or Verify. A Read cannot clear a partition map. After persistence and the expected final bytes, reread only the held disk's map and verify removal of its original children. A busy reread retains the outstanding step if the entire binding still matches. Never repeat a write to force a refresh. An interruption after sampling supplies no such permission. The [paired cases](../../../tests/engine/test_received_partitions.py) exercise this on disposable files and a substituted ioctl. Extended partitions, inconsistent maps, creation, native filesystem testing and interrupted-layout recovery remain outside this path.

**Concurrent use.** The [station owner](../../../source/disktest/linux_station.py) holds the block and SCSI generic descriptions. It additionally watches their inodes, the BSG endpoint and the initial partition nodes. Original child references remain pinned after expected map removal. A writable close or replaced name contradicts custody. A read-only close does not. The [Linux notification interface](https://man7.org/linux/man-pages/man7/inotify.7.html) observes individual inodes. It cannot by itself exclude independently created device nodes or another host. Retain host, attachment and port checks and leave the public physical path unavailable.

## One normal journey

1. **Start and select.** Start private diagnostics on verified host storage. List eligible physical devices and approved inventory-only choices. Bind the selected target. Collect identity, current usage, layout, access path, health, capacity, logical and physical geometry, protection configuration, security state and capabilities without changing configuration. The list is advisory.
2. **Confirm the order.** Show the identity and health summary first. Take the Quality Order and its stated brand separately. Resolve classification from all observations and applicable policy. Unknown is different from false. A prior approval, remembered name or model match alone cannot select a drive.
3. **Admit and preview.** Check whether the mandatory claims and desired end state have authorised, technically available paths. Check destination conflicts. Show limits, fallback methods, affected regions, destructive effects, conditional remediation, postconditions, unresolved uncertainties and the policy revision. Pin selected destinations before approval. Open the operator file exclusively for the accepted session and write the approved header before launching work. A changed plan returns to neutral focus. Accept a fresh Yes only for the visible revision. Approved retries within scope need no repeated confirmation.
4. **Establish baseline.** Revalidate the selected physical device and freshness at dispatch. Capture comparable counters, firmware activity and initial layout before any mutation. Refresh any aged intake observation. Negotiate an alternative health representation where necessary. An optional page is not a prerequisite for unrelated work.
5. **Exercise.** Attempt useful firmware, layout, sample and surface methods. Select runnable work by actual dependencies, not the position in a list. A known target failure increases the need for attribution and diagnostic challenge. Preserve every unaffected range. Do not let an optional investigation starve the principal workload.
6. **Revisit.** Return to deferred work, diagnose local holes and health changes, identify equivalent evidence and report exhausted methods explicitly. Prioritise cheap independent checks before another long attempt. Before a destructive end operation collect evidence it could invalidate or hide. Give the operator a useful interruption screen at any time.
7. **Reconcile and finish.** Settle actors, verify persistence, undo temporary structures and confirm final state. Attempt outstanding authorised cleanup on failed drives when safe. Obtain final health after the last material operation. Compare every applicable delta, include contrary evidence, make one decision, save its basis and present a common review. Reopening work creates a linked revision and invalidates affected closing facts. Closing the process makes subsequent testing a fresh session.

## Long step and end state

**Capacity and time.** The operator sees decimal drive size and exact bytes. Verify shows the sum of both passes separately. The [data-driven interval](ENGINE.md#calls-checkpoints-and-worker-lifetime) changes only the grouping of durable outcomes. A worker may have transferred part or all of a group with no settled credit yet. Display that quantity as Unconfirmed. A pause request waits for a safe boundary. Finish unit can take longer on a very large drive. The running rate and ETA use settled coverage and elapsed session time. They cannot predict controller delays, repairs, checks after the surface or time spent waiting for a decision.

A checkpoint can contain many I/O requests. Retain the exact confirmed prefix when an individual request fails. At a discrepancy record the interval covered by the digests and keep its concern until the specific adjudication rule resolves it. Later matching bytes cannot erase it. Give the remaining eligible intervals a turn before revisiting the same disputed window. An unrelated comparison concern cannot reopen a confirmed sample.

If a principal write is cancelled before its next submission, resume untouched work on its original allowance. If a returned I/O error might have altered a request, the direct provider must confirm settlement, persistence and continued custody before a separate corrective write can be considered. Affected bytes consume exposure without earning coverage. Correction requires available authority, persistence and readback. If only a prefix of a deferred range is funded, repair that prefix and keep its uncovered suffix in rotation. Recheck health when no authorised correction remains. Never treat the unpaid suffix as tested or grant additional writes by inferring approval from capacity. A short write, unresolved fence or failed correction supplies no such proof. Preserve the unresolved intent for reconciliation.

**20 December 2026. Adopted D10–D17.** Expose one Long step choice in the preview and saved defaults. The operator-facing word Verify means the pattern service below. Compare may be an input alias. Label the firmware action Extended SMART and the layout observation Check final layout. Never use one control for these three different goals.

| Long step | Intended coverage for N logical blocks | What survives completion |
| --- | --- | --- |
| Auto | Resolve once at planning. Ordinary HDD uses Write, ordinary SSD uses Read. Show the selected method and why. | Exactly the selected claim. No silent switch after Start. |
| Write | Write zeroes over [0,N) with attributable completion and persistence. A full readback is unnecessary. Keep functional samples and any specific health challenge independent. | Full logical zero write. If zero contents are required at handoff, perform non-zero samples beforehand or restore and confirm affected intervals. |
| Read | Read [0,N) including both endpoints of the medium. Track the union of confirmed blocks, even when the order of requests changes. | Read exercise. Preview authorised samples, scratch changes, repairs and SSD discard separately. A preservation order forbids every incompatible effect. |
| Verify | Generate a known address-dependent pattern, write [0,N), establish persistence, then independently read and compare [0,N). Retain seed, algorithm, pass, block size and scope. | Historical verified pattern coverage. End contents are the pattern unless an explicitly reviewed postcondition requires other work. Never add an unrequested full zero. |
| Extended SMART | Manufacturer firmware diagnostic with confirmed support and a relevant, current completion. A reviewed profile can allow it as the principal workload. | Record actual completion and result. Keep the separate functional sample and final observations. The firmware diagnostic supplies no host read, write, zero or comparison coverage. |

One pass of Read requests one capacity of principal data. Write requests one capacity of host writes. Verify requests two capacities of transfer, including one of writes. An additional full zero adds another capacity of writes. These are logical amounts before samples, retries, barriers and metadata. They do not describe flash writes or elapsed time. Distinguish zero-write exercise, independently compared content and validated sanitisation. No sanitisation claim follows from this plan.

Parametrise limited and repeated workloads with an explicit time budget, pass count, per-pass proof and independent expected pattern generation. Time expiry leaves the actual extent complete and preserves any whole-range claim still open. Multiple generations cannot be combined as one complete Verify. These modes are future work.

A mandatory zero, comparison, preserved payload or profile may rule out an override. Explain the conflict before approval. Re-resolve incompatible optional effects and show the differences. Authorise initial SSD whole writes independently from all local write allowances. Check the support and scope of discard separately. A changed order, choice, budget or content generation needs a revised plan. Store the policy digest and a separate target-bound plan digest. No saved approval.

**Provider contract.** Use a versioned pattern keyed by run nonce, pass and absolute logical address, independent of request length, chunk order or host endian. Derive bytes again in the checking path. Challenge swapped neighbours, aliasing by a large stride, stale pass, torn short block, missing barrier, wrong seed, wrong target and selected offsets above 32 bits. Reopening and comparing data in a regular file tests those bytes only. Qualify real cache and direct-I/O behaviour on the claimed backend. A read equal to old zeroes cannot establish that a requested write ran.

**Order rule.** Preserve the entered Quality Order brand separately from the manufacturer and product. Compare exact aliases after trimming and case normalisation. EMC, 3PAR and SUN transfer even at standard geometry. A Dell order on an ordinary Dell EMC manufactured part remains Dell. A verified proprietary marker, specific restricted model or shared ownership remains an independent restriction. No substring ban, guessed tail offset or automatic owner clearing. Keep future brand aliases in reviewed data. Add family-specific methods only with controlled recognition, physical scope and independent evidence on the intended system.

## Profiles and effects

| Intake result | Default plan for the rewrite | Boundaries |
| --- | --- | --- |
| Ordinary HDD including HP/HPE | One complete logical zero write with persistence, verified sample I/O and final checks. Verify is an alternative principal workload. Extra passes require approval. | HP/HPE no longer implies read-only or default full read. A full zero order remains a full zero order. Plan non-zero samples before the last zero or restore those ranges afterwards. |
| Ordinary SSD including HP/HPE | One complete logical read, bounded write and independent readback samples, wear review and optional final discard proposed on by default when supported. | Prefer the read before destructive work so the original readable surface is examined. Show the exact authorised sample ranges, possible fault writes and discard separately. No default full SSD zero. |
| Explicit preservation or non-destructive task | Only methods that respect the instruction. | A write, sample, metadata change or discard requires separate authority. If the order cannot qualify under this constraint, say so at intake. |
| EMC, Sun or 3PAR order, or independently verified restricted product or ownership | STOP and transfer for array testing even at 512 or 4096 bytes. | Policy applies until deliberately revised. Distinguish HP/HPE from 3PAR. Keep ambiguous Dell EMC labelling, OEM aliases and additional brands under explicit rules. A generic detected maker never cancels an order restriction. |
| Known or credibly suspected protected array ownership, DACstore or unresolved proprietary structure | STOP and transfer. Keep the information path read-only. | Preserve the whole target. Neither absence of a recognised signature nor an ordinary partition layout proves a protected region absent. No ownership clearing, raw cloning or guessed offset. |
| Unsupported geometry, incompatible PI path, missing provable identity, locked or reserved drive, unapproved virtual or shared target | Collect only appropriate observations. STOP before local qualification if required access or restoration is unavailable. | Preserve the received low-level configuration. No low-level format, sector conversion, PI changes, firmware flashing, security resets or reservation clearing. |
| Eligible 512 or 4096 byte logical media including 512e | Use a validated route for the actual protocol, alignment, capacity and active integrity configuration. | Other lengths need independent method proof and policy before enabling. A factor of 512, disk brand or existence of an sg node proves nothing about this path. |

**Proposed.** Offer destructive defaults only in the preview on an admitted drive. Final SSD discard runs once after required reads, comparisons and diagnosis, if explicitly included, supported and not in conflict with the end state. An unsupported optional discard has no effect on qualification when the required state is verified separately. An uncertain partial discard triggers observation and reconciliation. Never infer zero content, erase assurance or read coverage from deallocation. If discard would prevent a mandatory end-state check, exclude the optional discard and retain the check. When both are mandatory and incompatible, refuse that plan before approval. On an unresolved failure, preserve useful evidence for a second technician.

Read-only access to a restricted disk for inventory is not a local test. A future approved metadata handler needs an identified family and revision, authoritative region and ownership semantics, exact scope, test fixtures and independent verification on the intended controller. Adding a brand to an exception table cannot provide those capabilities.

## Claims and acceptable substitutes

Separate **order requirements**, **chosen methods** and **physical conclusions**. A fixed comparison or wipe requirement is never loosened because a command failed. Methods report precise facts. The policy names which combinations suffice. Once a required fact is proved, retain superseded attempts and their reasons.

| Claim | Positive evidence | What cannot satisfy it |
| --- | --- | --- |
| Correct target | Matching current identity, capacity, path scope and session custody, checked at the effect boundary | Same device node, serial alone, matching order or a stale listing |
| Whole-device exercise | Policy-approved full range read or settled persisted full range write. Both if individually ordered. | Byte totals with overlaps or holes, a timed sample ending early, TRIM or an unscoped firmware result |
| Write and independent comparison | Known expected bytes, confirmed write, persistence boundary and a separate comparison over the same current ranges | Successful write exit, buffered echo, zero byte count without I/O, plain read |
| Firmware diagnostic | Supported, attributable, completed self-test or approved alternative for that diagnostic goal | An old record, cancelled test, unrelated active test or a utility warning by itself |
| Layout function | Where explicitly ordered, correct creation, kernel visibility, functional check and removal proved on this target | A full zero write alone cannot demonstrate successful partition creation |
| Desired final layout | Direct current observations of applicable label locations plus reconciled kernel state and required persistence | A tool exit, a stale kernel view, empty mount list or a single signature scan |
| Destination profile | Authoritative applicable part or generic profile, configuration and end-state observations | Inferred brand compatibility or an assumption that any array will accept blank media |
| Health and reliability | Attributable baseline and final minimum fields, incident reconciliation, wear and trend rules, no unresolved material fault | A single SMART OK line, missing fields treated as zero or the last successful retry alone |

**Proposed starting rule.** Use the [common resolver](ENGINE.md#one-procedure-for-every-route) to require identity, the approved principal workload, functional sample comparison, disposition of material health incidents, destination conformance and fresh final evidence. Each explicitly ordered operation adds its own required claim. Short and long self-tests are optional by default. Use a long self-test as supplementary evidence unless the profile explicitly defines an equivalent media-assessment route. Do not claim host coverage, a wipe, PI verification or comparison from it. An early time limit cannot manufacture complete coverage. See [pending equivalence choices](DECISIONS.md).

### The partition example

- **Creation was only a way to test I/O.** After a settled tool failure, establish actual layout, schedule the raw path within the reviewed effects and retry the original method if still useful. A full persisted zero plus an independently checked sample, healthy post and verified blank layout can satisfy the functional and end-state goals. Explain exactly why the unused scratch path is now redundant. Do not recreate a partition solely to make the checklist green.
- **Partition support is on the order.** A raw transfer is useful evidence but cannot fulfil that separate claim. Revisit creation with a compatible method. A demonstrated device inability can justify FAIL under policy. Inadequate host tooling is a host issue.
- **The error indicated media damage.** Keep the incident alive even after a complete zero. Investigate the range and counter trend. A later successful command cannot retroactively make the original failure a tooling issue.

### Which work still counts

Record separately whether a method was inapplicable, deliberately excluded before approval, skipped by the operator, deferred automatically, attempted and failed, superseded by a named proof or completed. A required claim with no proof stays outstanding. Automatic deferral carries its wake condition. A deliberate operator skip suppresses that method until explicitly reopened. It never silently authorises a different effect. A qualifying alternative can satisfy the same claim and must be named on the result.

### Failed drives

Attempt every useful feasible test, including authorised local read and write challenges on an ordinary HP/HPE drive or SSD. A diagnosis never increases permissions. Continue separate work after evidence of FAIL. Show the accumulating diagnosis and remaining uncertainty. A finding can be cleared only by its own documented disproof or recovery criterion. A persistent failure or a genuine lost capability remains in the summary. Preserve low-level configuration and the actual final layout even when full restoration is impossible. Finish the diagnosis in this session without depending on a second test. Retain the failing ranges, error trend, tried methods, competing path explanations and last usable evidence for review.
