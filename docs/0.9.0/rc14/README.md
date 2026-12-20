# RC14 · One drive, one open session, one decision

**Offline model · 20 December 2026 · no RC14 product or hardware approval yet.** Read the [restart review](REVIEW.md) first. Continue with the [implementation handoff](HANDOFF.md), [adjudication trials](ADJUDICATION.md), [forty fault families](FAULTS.md) and [bench evidence](BENCH.md). See the [first results](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md). A failed method must leave a reason and a next action. It must never silently cancel independent work. Finishing a whole drive is expensive. Preserve proven ranges and revisit only disputed work.

[Active queue](../../../TODO.md) · [Procedure and policy](PROCEDURE.md) · [Execution and data](ENGINE.md) · [Workshop interface and resources](WORKSHOP.md) · [Acceptance cases](ACCEPTANCE.md) · [Decisions and sources](DECISIONS.md)

## First worked example

An operator selects a SAS SSD, sees its model, serial, capacity, sector format and health, enters the Quality Order and its listed brand, selects the log level and approves a plan. During a temporary layout change a SCSI non-medium counter advances by one. [RC13's reproduction](../rc13/receipts/archive-f57a36cc/reproduction.txt) ends the principal work there. For RC14 the following is a proposed acceptance trace.

1. Keep both readings with the command interval and path. Check whether the earlier writer exited, what the medium and kernel actually contain, and whether another actor owns the target. Keep the diagnostic separate from permission to touch the target.
2. Inspect sense data, the negotiated SMART route, relevant controller or kernel events and current activity. An unsupported page changes the method choice. A credible device fault changes the investigation. Neither a counter delta nor a repeated clean header supplies a cause.
3. If the same drive is bound, idle and approved for raw reads, start the full read even while a partition-only method awaits its next opportunity. Preserve every completed range. If there is a gap, isolate it and keep reading the rest. No request to retry is needed.
4. Once any temporary layout is reconciled, finish the approved write and independent sample comparison. If the file system route cannot run, ask which objective remains unproved. A raw comparison may prove data handling. It cannot prove a separately ordered filesystem test.
5. Resolve each incident under a named policy using fresh observations. Review wear and health changes before an eligible final discard. Verify end state and collect fresh final health after all effects. Only then can the engine report PASS. A continuing path problem stays under investigation. A demonstrated device failure is visible immediately and useful testing continues. A second drive appearing at the same node receives no operation.

Change just one fact in this trace at a time. A wrong WWN must prevent mutation. A confirmed target medium error must survive later clean summaries. A firmware test already running must prevent conflicting work. A permanently unsupported command must never monopolise the night.

## Project boundary

The [RC13 archive](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.13) preserves the exact program at [f57a36cc](https://github.com/Julesc013/disktest/tree/f57a36cc15bc15c604267685e5ee5c15dfbd0603). Its qualification failed. The current executable still identifies itself as RC13. The isolated decision model exercises part of this design. Never use these proposed behaviours to operate the archived release.

- The new core starts from the cases in this folder. Build in a fresh source tree on a work branch. No import of the old runtime, call-through, monkey patch, compatibility wrapper, persisted approval, inherited settings, carried coverage or parallel production engines. Break old flags and schemas where justified. Document the new user contract at cutover.
- Keep a single installable program on dev. Swap source, launcher, data, installer, tests, docs and packaging in one integrated cutover after the simulated and disposable-file paths work. Remove superseded code in that integration. Preserve history in Git. Keep the separate Adaptive LSBLK product and release assets intact.
- The operator owns workshop acceptance rules. The engineering team owns how to prove them. A missing OEM definition is a research question. A code bug is a reproducible defect. Neither is a failing disk.
- No implementation or bench operation is authorised by a planning example. Safety and evidence requirements apply to all modes, including retries, a drive already believed bad and an unattended run.

## Initial implementation boundary · historical starting point

Start with one clean HDD, the HPE counter case above, one gap on a very large disk and an adversarial device replacement. Hand-author expected choices, allowed effects and forbidden actions before writing the selector. Run these cases end to end with a fake clock, scripted devices and a recording executor. The engine must explain its next action and remaining obligations with the screen and optional log disconnected. Delete a required observation and verify that the explanation and decision change. Then introduce real tools on disposable regular files. Delay native device effects until the proof, measurement and review boundaries in [Acceptance](ACCEPTANCE.md) are met.

A design change earns its cost if the same four cases get easier to explain, another independent method can be added locally, or a measured failure or resource limit improves. Shorter source alone is insufficient.
