# First physical evaluation

**Still open.** A candidate download is permission to evaluate software under local authority. It is not an instruction to erase a particular disk.

## Before approval

1. Use the [dedicated-station checklist](INSTALLATION.md#workshop-station-checklist). Start with one expendable, independently identified unit. Do not use a live or shared target.
2. Keep the exact package, release identity, kernel, station layout, HBA and firmware, drive identity and sector sizes private. Record how the operating system and other devices are protected.
3. Start with `--inspect`. Compare the label, capacity, identity, mounted volumes and native health with an independent observation. Confirm that the running system and active swap cannot reach Start. Stop on any disagreement.
4. Decline a preview first. Confirm there was no release of data mounts or target write. Only the technician with local authority decides whether a destructive run should proceed.

## What counts as a useful first result

Use the downloaded file directly. These two commands check the version and request inspection. Select the independently identified disk by number or exact name. Verify that H reveals inspection-only system storage and that a named inspection bypasses the table. The inspection command has no Start prompt.

```sh
python3 -IBS DiskTest-0.9.0-rc.28.pyz --version
sudo python3 -IBS DiskTest-0.9.0-rc.28.pyz --inspect
```

Compare the reported capacity and identity with the device label, controller mapping and a separate local inventory. Disk letters can change on a reboot. A drive may be identified by a kernel number when a bridge withholds its serial. Never treat the number or a similar model name alone as proof of bay identity. If the mapping is uncertain, stop at inspection.

For an authorised preview use the [direct order](../README.md#start-a-destructive-order), accept the proposed test log path and press Enter at Start. Check the target and its mounts are unchanged. To proceed after verifying that refusal, begin a fresh order, recheck the identity and read the exact erasure and unmount request. **Both modes destroy data.** No automatic restoration of a previous partition or data mount is promised.

| What the technician sees | What to verify or retain |
| --- | --- |
| Device or identity differs | Stop. Compare WWID, unit serial, controller mapping and size. Keep the actual reported identity private. |
| Inspection only | Keep the stated reason and current topology. Do not take a second path around a protection. |
| No health data | Compare independent read-only SMART or controller observations. Continuing can earn a functional PASS with a warning. It leaves firmware health unknown. |
| Start declined | Expect no unmount or test write. Diagnostic records on the station still exist. |
| Started, then stopped | Keep the last operation, native error and last confirmed extent. Look for `approved`, `order-error` and `order-outcome` events. An approval can precede a preparation refusal with no assessment. Check the current mounts and layout before retrying. Do not assume no write occurred. |
| Drive PASS | Check that Order is Complete, the confirmed count equals capacity, the sample and remounted file compared successfully, cleanup was verified and the final observation was attempted. Record all warnings. |
| Order Incomplete or an outstanding writer | Never count it as full qualification. Establish that the prior writer has settled before any conflicting use. |

Keep `debug.jsonl`, `order.log` if selected and the terminal buffer in the private job record. The session path is printed during intake. Use [the failure checklist](DIAGNOSTICS_AND_LIMITS.md#first-divergence) to separate the first unexpected event from subsequent cleanup messages. If a session stopped unexpectedly, the optional [offline event index](DIAGNOSTICS_AND_LIMITS.md#find-a-stop-without-sending-a-log) locates approvals, helper results and assessment by line in a private copy. Keep the original even when the last event is incomplete.

## Review existing Zero orders before another run

This is a read-only review. Keep originals private, record local checksums when collecting them and work from copies. Match each diagnostic journal, optional test log and terminal record by session, device and time. The ordinary account and administrator may write to separate locations. A receipt from another launch cannot complete a missing journal.

For each job record one row in the private qualification record. Preserve failures, refusals, incomplete jobs and unknowns in the denominator. Never combine three partial jobs on different devices into one completed test.

| Check | Evidence to compare independently |
| --- | --- |
| Input | Actual application version and available artifact identity, launch route, controller path, unit, capacity, sector size, time and overlap with peers. State which values cannot be verified. |
| Permission and identity | Initial observation, selected order and mode, Start, named mount releases, actual preparation, matching identity and absence of a competing writer. Approval alone does not prove dispatch. |
| Short proof | Sample write, flush, readback and comparison. GPT, partition, ext4 file after remount and cleanup must have individual outcomes or an explicit applicability reason. |
| Long Zero | Match requested bounds, launches, returns, acknowledged positions and completed target flushes. Reconstruct the union of confirmed half-open intervals without double counting. Require exact coverage from zero to capacity for a complete write. Check the last sector and any interrupted tail. Progress alone is provisional. |
| Final evidence | After the last relevant effect, compare fresh health with baseline, source, scope, warnings and adverse evidence. Check final layout, outstanding obligations, grade, order completeness, report delivery and exit if recorded. A full zero write does not establish full-surface comparison or sanitisation. |
| Reliability | Check monotonic timing, stalls at one offset, retry intervals, actual interventions and whether independent peers continued. Report duration per job and elapsed overlap separately. Simulated time and added drive-hours cannot establish an uninterrupted real observation. |

Use the [private index](DIAGNOSTICS_AND_LIMITS.md#find-a-stop-without-sending-a-log) to find records. Where a return, persistence or closeout cannot be established, name that gap and keep the corresponding claim open. The index reports the recorded decisions and cannot independently verify them.

**Choose the next trial from the difference.** A packaging change needs the actual new entry and evidence path tested. A changed write, flush, grade, identity or cleanup needs the affected case repeated. A documented unchanged result remains evidence for its actual input. Never treat an earlier journal as a new candidate receipt. Start the authorised round with the named candidate and one disposable target. Include a complete SSD long read if still missing. Use a second round for corrections or unresolved acceptance gaps. Further trials depend on evidence and permission.

## Suggested first cases

Use an ordinary dedicated SAS HDD and then a separate SSD. Record first and last confirmed bytes, post-flush state, ext4 comparison, final partition state, warnings and health changes. Independently verify the intended outcome. A zero write and a read order have different postconditions. A sample pass alone does not count as full coverage. Keep a separate case for a known adverse unit. Exercise interruption on expendable media under supervision. Never manufacture an error by disconnecting an active target.

Expand to concurrent orders only after reviewing a successful single order. Record actual overlap, scope of failures and any unaffected jobs. Work with [the stability requirements](0.9.0/STABLE-ACCEPTANCE.md). A32 and G11 require physical, operator and company review.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/PHYSICAL_QUALIFICATION.md)
