# Find the right diagnostic record

Keep records on private storage away from the drive under test. They can contain device identifiers, order references, file locations and raw protocol data. Share only reviewed, redacted copies.

| Record | Where to look | Use |
| --- | --- | --- |
| Automatic diagnostic | For ordinary orders and inventory, `~/.local/state/disktest/logs` by default. XDG or settings can change the path. | Troubleshoot the session. Compression prefers Zstandard with gzip fallback. |
| Operator recording | The selected log directory when enabled. | Read the operator text independently of screen detail. |
| Saved report | The printed or selected report location. | Review the condition, unfinished work and observed end state. |
| Journal and native evidence | A deliberately retained rehearsal directory, or the managed device owner's private job under `/var/lib/disktest/jobs`. | Check observations, approvals, submissions and confirmed outcomes. |

## When output fails

Keep the job ID and any surviving file paths. Read the warning on the terminal or standard error. Check available space and directory ownership with the station administrator. A report file can be empty or incomplete after a delivery failure. Verify it against the matching evidence before accepting it. A scripted export that fails returns status 3.

A failed optional text file does not erase the drive assessment. Lost mandatory evidence can prevent another operation or a conclusive grade. Do not reissue a command to replace a missing record.

## What to record for a problem

Keep the build and distribution, station and controller versions, connection type, logical size, chosen operation, expected effect, first unexpected message, active operation and final review. Note whether the connection changed, what was retried, which files survived and whether an independent check agreed. Keep originals private.

[Screen and log controls](../source/disktest/README.md#scrolling-console-and-automatic-diagnostics) · [Session collection](../source/disktest/README.md#collect-one-session) · [Recovery](RECOVERY.md)
