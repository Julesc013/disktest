# Find the right diagnostic record

Keep records on private storage away from the drive under test. They can contain device identifiers, order references, file locations and raw protocol data. Share only reviewed, redacted copies.

| Record | Where to look | Use |
| --- | --- | --- |
| Automatic diagnostic | For ordinary orders and inventory, `~/.local/state/disktest/logs` by default. XDG or settings can change the path. | Troubleshoot the session. Compression prefers Zstandard with gzip fallback. |
| Operator recording | The selected log directory when enabled. | Read the operator text independently of screen detail. |
| Saved report | The printed or selected report location. | Review the condition, unfinished work and observed end state. |
| Journal and native evidence | A deliberately retained rehearsal directory, or the managed device owner's private job under `/var/lib/disktest/jobs`. | Check observations, approvals, submissions and confirmed outcomes. |

## No drive can be selected

A detected name shows that Linux enumerated a disk. The station must also establish which storage backs the operating system, other active uses and the evidence directory. If that observation fails, no entry can start an order. Typing a different name cannot complete the observation.

| Last observation | What to check |
| --- | --- |
| Inventory incomplete | Preserve the failed metadata source and reason. A failed enumeration cannot establish how many disks are present. |
| Station check incomplete | Keep the complete message including the mount file, actual byte count and any coverage reason. A zero-byte task table can describe a restricted view. It cannot by itself prove a drive is unused. Refresh after a relevant change. If the cause persists, retain the session file and report the exact reason. |
| Scan complete, no eligible rows | Use Hidden to inspect exclusion categories. If setup is offered, review the actual dedicated adapters for this boot. Check the [connection requirements](SUPPORT_MATRIX.md). |
| Selected, then refused | Check the most recent inspection reason and session identifier. Confirm identity, route, exclusive access, layout and available health observations before another selection. Never reuse an old number after Refresh. |
| Order started | Keep the approved plan, last settled step, any pending effect and the final reason. Follow the [order recovery guidance](RUN_RECOVERY.md). |

On the station work branch, `scan-failed` records the attempt, stage, duration and cause. `picker-refused` records the attempt and category of a rejected reply without copying the input. `scan-complete`, `selected`, `acquired` and `inspection` mark separate steps. An earlier build may omit some events. A cancelled picker with no selected drive supplies no drive verdict.

## When output fails

Keep the job ID and any surviving file paths. Read the warning on the terminal or standard error. Check available space and directory ownership with the station administrator. A report file can be empty or incomplete after a delivery failure. Verify it against the matching evidence before accepting it. A scripted export that fails returns status 3.

A failed optional text file does not erase the drive assessment. Lost mandatory evidence can prevent another operation or a conclusive grade. Do not reissue a command to replace a missing record.

## What to record for a problem

Keep the build and distribution, station and controller versions, connection type, logical size, chosen operation, expected effect, first unexpected message, active operation and final review. Note whether the connection changed, what was retried, which files survived and whether an independent check agreed. Keep originals private.

[Screen and log controls](../source/disktest/README.md#scrolling-console-and-automatic-diagnostics) · [Session collection](../source/disktest/README.md#collect-one-session) · [Recovery](RECOVERY.md)
