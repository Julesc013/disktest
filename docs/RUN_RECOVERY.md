# During an order

Keep the drive connected. Press Ctrl+C to inspect the order and open the available controls. Check the current operation, confirmed ranges, any active worker and the next observation. A long firmware operation may have no new progress for some time.

| Action | What happens |
| --- | --- |
| Pause | Waits for an appropriate boundary. A submitted command may still be active. |
| Resume | Continues approved work within the same order. |
| Skip | Leaves the selected work incomplete. Other independent checks can proceed when safe. A skipped pass earns no missing bytes. |
| Finish or End | Requests closeout. Submitted work must settle, cleanup remains due and the final observation still matters. |
| Details | Shows what the assessment covers and what remains. |
| Retry or Reopen, when available | Inspect the proposed work and confirm any new approval. Earlier effects and their uncertainties remain recorded. |
| Exit or Ctrl+D at settled review | Closes the reviewed order. Keep the job reference and verify any requested files. |

## If a status seems stuck

Identify whether the program is waiting for a transfer to settle, a persistence check, a new health reading or a firmware result. A pending observation can be retried while other eligible checks proceed. The owner cannot repeat an unknown write or start another test on the assumption that the first failed.

If you have already requested End, requesting it again between attempts can give a failing final observation or flush one last attempt. The remaining gap stays visible. A request to stop never establishes coverage or releases an active worker.

A grade can appear before all eligible work finishes. Read it together with the outstanding checks and final health at review. A failed disk can finish all checks. A PASS can leave an ordered operation incomplete.

[After a lost session](RECOVERY.md) · [Report interpretation](QUALIFICATION_REPORT.md) · [Diagnostics](DIAGNOSTICS_AND_LIMITS.md)
