# Read and verify a result

Read the report in order. Match the job and drive first, then inspect the condition, outstanding work, transfer coverage, final health and saved evidence. A report applies only to the observed target and order. At settled review, `Skipped methods` lists the accepted Skip requests and `Closeout request` distinguishes Finish from End, including choices accepted during a transfer. Check confirmed ranges even if the operation continued while draining.

| Observation | How to interpret it |
| --- | --- |
| PASS | The evidence satisfies the condition rule shown. Inspect any sample basis and skipped operations before signing off the order. |
| FAIL | The report attributes a rejection to the drive. A later clean summary alone cannot clear an earlier unresolved fault. A completed procedure can still end in FAIL. |
| No grade | The available evidence cannot justify either condition. Check the unresolved observation, active effect or lost connection. |
| No checks outstanding | No required checks remain. Read the grade separately. |
| Skipped, missing or partial work | Check the exact extent and method. A read, a confirmed write, a persistent write and a matching comparison establish different facts. |
| Delivery warning | Check which copy failed and what was retained. A scripted report delivery error returns status 3, including after PASS. |

## Common decisions

- For a zero pass, check that the requested range was written and made persistent, any required comparison succeeded and the approved end state was observed. A PASS after samples or a firmware test cannot establish a complete zero pass.
- For a firmware order, look for the accepted start, matching result and independently observed idle state. A missing log page supplies no result.
- For an aggregate increase in defect counts, inspect the attributed evidence and the stability check. Another unchanged total may still leave the cause unknown. A host failure alone cannot reject the drive.
- Check that final health is fresh. Preserve both earlier adverse observations and the reason any concern was resolved.

## Keep a verifiable copy

Follow the [retained fictional example](QUICKSTART.md#try-a-fictional-drive) for the commands. Retain the journal directory and original report together. Preserve the native evidence too for a direct SAS rehearsal. The offline check compares the supplied report with the matching closed journal. It cannot establish who supplied the files or prove the identity of a physical drive from a rehearsal.

A managed order keeps a private job under `/var/lib/disktest/jobs`. Keep its reference with the report. A terminal transcript or a diagnostic archive cannot replace the journal.

[Private output](DIAGNOSTICS_AND_LIMITS.md) · [Interrupted work](RECOVERY.md) · [Operator guides](README.md)
