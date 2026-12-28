# Choose the long operation

**All qualification orders can write to the device.** A functional sample remains separate from the long operation. Use [metadata inventory](../README.md#inspect-linux-metadata) if the data must survive.

| Choice | What establishes completion | Limits |
| --- | --- | --- |
| Auto | The operation shown in the approved preview. | Ordinary hard disks including HP/HPE default to Write. Eligible SSDs default to Read. |
| Read | Confirmed reads over every requested logical range. | A host read cannot establish the persistence of a prior write. |
| Write | Confirmed zero transfers across the requested surface, persistence and the required end state. | Routine zeroing does not independently compare every byte. Check for gaps and disputed persistence. |
| Extended SMART | A supported SAS HDD starts the selected diagnostic, records a matching result and is independently confirmed idle. | No host read or zero coverage. A selected short test remains a separate obligation. |
| Verify | Complete pattern write, persistence and matching readback. | Write and Compare have distinct progress. The first can reach 100% while the second still has work. |

## If progress stops or changes

Partial transfers retain the confirmed prefix. DiskTest can move to another eligible range and return to a gap. A failed flush can require another barrier and an independent full comparison. A diagnostic probe alone earns neither persistence nor comparison credit.

A confirmed local discrepancy can use one approved block for correction. The owner must still have the same target and sufficient allowance. It rewrites that block, flushes and compares it independently. A clean recheck can resolve that discrepancy. A repeated mismatch or a change elsewhere remains visible. A host read error alone cannot authorise the correction. A reserved tail sample keeps its allowance.

For firmware tests, a missing history page can be read again against the same accepted test. Never manually start a second test to get a missing result.

[Order controls](RUN_RECOVERY.md) · [Read a report](QUALIFICATION_REPORT.md) · [Technical procedure](0.9.0/rc14/PROCEDURE.md)
