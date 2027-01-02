# Controls and reading the assessment

| Action during a test | Consequence |
| --- | --- |
| Ctrl+C before Start | Cancels the selection or draft. A resize during review cancels approval. A resize in the picker returns to direct entry. |
| Ctrl+C during the order | Opens status for the current operation. Type a selection and Enter. Work in progress can still settle while status is visible. |
| R or Enter | Resume. A finished step remains finished. Other unrecognised input prompts again. |
| S on an ordinary step | Stop when safe and omit that step. Required observations and assessment cannot be skipped. A skipped cleanup can leave a temporary layout and suppress conflicting work. |
| S on the long operation | First defer the unconfirmed remainder, observe health and return. A second accepted Skip omits the remaining interval for this order. |
| E | Stop dispatching new tests. Wait for current effects and necessary approved release work, attempt final health and assess what actually happened. The result stays visible. |

A device blocked in a kernel operation can delay settlement. Never disconnect it on the assumption that an interrupt has already stopped the writer. A stalled attempt may retry a confirmed gap with backoff. Check for an active command, retained mounts and prior effects before starting another session. There is no automatic cross-process continuation.

## Assessment

A verified persisted write and independent sample readback can support PASS with less than full coverage. An attributable disqualifying fault supports FAIL. Contradictions, unresolved operations, lost identity or missing sample proof can leave the evidence insufficient. Failed host commands alone cannot condemn a disk. Warnings for limited coverage and unavailable health can coexist with a sample PASS. Read the actual ranges, warnings and final layout separately.

The remaining interval uses an inclusive start and an exclusive end. For example, `[512, 4096)` leaves 3,584 bytes of the long operation unconfirmed. Any earlier sample, filesystem or partial write could still have changed those bytes. Check the displayed GPT, ext4 and removal results on applicable disks. A failed removal or a deliberately retained temporary layout needs inspection before reuse. No order grants approval for a later session.

### Verified sample, different outcomes

In [four file-backed guest orders](0.9.0/QUALIFICATION-STATUS.md#rc25-post-publication-checks), the sample compared successfully and usable health telemetry was absent. An early End during an otherwise successful transfer produced a limited PASS and an incomplete order. Deferring once and resuming allowed the full transfer to finish. When a read failed twice at the same position, ending the retries produced insufficient evidence. The 24 MiB remainder began at the first unread byte. Check the reason alongside the range. Never assume a reported remainder grants permission to start a separate write.

A complete passing order exits 0. A failing drive exits 1. Decline, technical stop, incomplete coverage, insufficient proof or output delivery failure normally exits 2. A successful inspection can also exit 0. Preserve [diagnostics](DIAGNOSTICS_AND_LIMITS.md) before investigating.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/RUN_RECOVERY.md)
