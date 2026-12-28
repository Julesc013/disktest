# After an interruption

If the session is still open, start with [the order controls](RUN_RECOVERY.md). If the terminal or process disappeared, keep the attachment and evidence intact. Another process may still be observing a pending effect.

1. Record the last known target, job reference, action and time. Check the station owner and any active operation before touching the connection.
2. Preserve the original job, journal, native replies and diagnostics. An acknowledged command can still be running. A lost acknowledgement can also mean the command was submitted.
3. Distinguish confirmed transfers from durable changes and completed checks. A write return alone cannot prove persistence. A clean later status cannot establish that a test never started.
4. If a live owner offers Reopen, inspect its new preview. A closed report or a recovered diagnostic grants no authority to resume. Resolve any outstanding activity or unknown effect before considering a fresh order.

## Which recovery path applies?

- **Managed station** — keep the job ID and ask the station administrator to inspect the matching private job. Preserve unknown effects as unknown. Do not start another order to reconstruct missing evidence.
- **Retained direct SAS rehearsal** — use the [diagnostic recovery and comparison commands](../source/disktest/README.md#recover-an-interrupted-direct-sas-write-or-self-test) with the original retained directory. A missing or inconsistent receipt may prevent recovery.
- **Closed fictional order** — compare the saved report with its matching [offline record](../source/disktest/README.md#keep-and-verify-an-offline-record). Default disposable evidence expires.
- **Installation failure** — follow [repair and rollback](INSTALLATION.md#recover-roll-back-or-uninstall). Repairing the program cannot settle a drive operation.
