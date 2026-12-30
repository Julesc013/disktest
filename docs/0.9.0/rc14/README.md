# DiskTest 0.9 RC14 design reference

**30 December 2026 · [DiskTest 0.9 restart](../../../TODO.md#next-action).** This existing directory also holds the current planning records. Start with [the source map](../../ARCHITECTURE.md), [updated decisions](DECISIONS.md#restart-decisions) and [new acceptance examples](ACCEPTANCE.md#restart-examples). Use each page's restart section for the proposed application. Earlier sections and their receipts describe the original revisions.

[TODO.md](../../../TODO.md) owns priorities and progress. The [handoff](HANDOFF.md) contains recovery commands. Read the [restart review](REVIEW.md) for observed faults and the [model record](../../../source/disktest/README.md) for the limits of the offline implementation. The [managed system command](../../../source/disktest/README.md#dedicated-workshop-entry) is exercised on an isolated virtual station. The [release list](https://github.com/Julesc013/disktest/releases) identifies delivered builds. Hardware qualification remains separate.

[Procedure and policy](PROCEDURE.md) · [Execution and data](ENGINE.md) · [Workshop interface and resources](WORKSHOP.md) · [Acceptance](ACCEPTANCE.md) · [Decisions and sources](DECISIONS.md) · [Adjudication](ADJUDICATION.md) · [Fault families](FAULTS.md) · [Bench evidence](BENCH.md)

## First worked example

An operator selects a SAS SSD, sees its model, serial, capacity, sector format and health, enters the Quality Order and its listed brand, selects the log level and approves a plan. During a temporary layout change a SCSI non-medium counter advances by one. [RC13's reproduction](../rc13/receipts/archive-f57a36cc/reproduction.txt) ends the principal work there. For RC14 the following is a proposed acceptance trace.

1. Keep both readings with the command interval and path. Check whether the earlier writer exited, what the medium and kernel actually contain, and whether another actor owns the target. Keep the diagnostic separate from permission to touch the target.
2. Inspect sense data, the negotiated SMART route, relevant controller or kernel events and current activity. An unsupported page changes the method choice. A credible device fault changes the investigation. Neither a counter delta nor a repeated clean header supplies a cause.
3. If the same drive is bound, idle and approved for raw reads, start the full read even while a partition-only method awaits its next opportunity. Preserve every completed range. If there is a gap, isolate it and keep reading the rest. No request to retry is needed.
4. Once any temporary layout is reconciled, finish the approved write and independent sample comparison. If the file system route cannot run, ask which objective remains unproved. A raw comparison may prove data handling. It cannot prove a separately ordered filesystem test.
5. Resolve each incident under a named policy using fresh observations. Review wear and health changes before an eligible final discard. Verify end state and collect fresh final health after all effects. Only then can the engine report PASS. A continuing path problem stays under investigation. A demonstrated device failure is visible immediately and useful testing continues. A second drive appearing at the same node receives no operation.

Change just one fact in this trace at a time. A wrong WWN must prevent mutation. A confirmed target medium error must survive later clean summaries. A firmware test already running must prevent conflicting work. A permanently unsupported command must never monopolise the night.

## Project boundary

The [application](../../../source/disktest/README.md) is the executable reference. Selection, planning, eligibility, approval and evidence belong to one order. Use the [station checklist](../../INSTALLATION.md#workshop-station-checklist) and [supported paths](../../SUPPORT_MATRIX.md) for the available hardware routes. Design cases include additional capabilities exercised only with fixtures.
