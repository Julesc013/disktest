# Recording and investigating a run

The program starts capturing events at launch. It keeps the initial text in memory while checking the destination, then opens a private session and records the initial events before health probes. Normal elevated sessions use `/var/log/disktest/session-…/`. A personal invocation defaults to `$HOME/.local/state/disktest/logs/`. The location is printed. Choose `--log-dir` on unrelated, private station storage. An unsafe or inaccessible destination can leave only the terminal output.

- `debug.jsonl` contains time, command arguments, native results, errors, observations and test log lines. Output is bounded and long-running helper progress is summarised. It can contain sensitive device, path and order details.
- The test log `order.log` defaults to Yes at order entry. The path is automatic. The file includes earlier output and the last picker window reflowed to 80 columns. A declined test log leaves the separate debug log enabled. If the technician chose to save a transcript and then declined Continue, closed input or interrupted Start, look for the cancellation in that same file. Terminal decoration and transient carriage-return progress are excluded.
- The terminal retains scrollback. Preserve it if output delivery failed. A lost debug stream can stop new writes. Preserve evidence before any cleanup.

## First divergence

Record the exact version, entry file, platform and kernel, transport, reported geometry, first unexpected operation, last confirmed range, stderr, controls used and final outcome. Compare with [the executable cases](../tests/engine/README.md). Keep original private records unmodified. Share only sanitised copies that remove order, device and customer identifiers. A firmware access error is evidence about observation quality. It cannot by itself prove drive failure.

## Find a stop without sending a log

The optional [event index](../tools/order_index.py) runs separately from the application, from the product source ZIP or a matching checkout. Give it one readable, private copy of an RC25 through RC28 session. It reads standard input and needs no drive name, administrator access or network.

```sh
python3 -IBS tools/order_index.py < /path/to/private/copy/debug.jsonl
```

Use the line number and elapsed seconds to locate the first unexpected event in the original. Check the corresponding lines of the test log for the exact action and diagnostic. A helper exit code can describe missing telemetry. Check the matching health observation before interpreting it. A launch without a return leaves execution uncertain. `approved` followed by `stopped` can mean preparation failed before an assessment. Check mounts and the actual disk state independently.

For a verified RC26 through RC28 sample the reader expects the returned `sample-write`, `target-flush` and `sample-read` effects in that order and in the same operation. Compare the recorded sample range and its verification result. Final health must follow the last transfer settlement.

The index prints recognised events, tool names, statuses, field counts and recorded ranges. It omits command arguments, free text and identifiers. Keep the index private too. Timing and capacity can still identify a job. An exit of 0 means the stream was indexed. It says nothing about authenticity, completeness or drive fitness. A broken line, unsupported schema, mismatched helper pair or second session start returns 2. With RC26 the index checks session, sequence, selected identity, mode, operation numbers, flush records and contiguous coverage. It reports a missing last return, settlement, delivery or assessment separately. An incomplete stream can be useful even when no outcome is available. An earlier RC25 record has fewer checks. Preserve the original even when the end is missing.

## Reading the private event file

| Observed event | How to use it |
| --- | --- |
| `started` and `inspection` | Identify the selected disk and the original use snapshot. Match them to the label independently. |
| `launch` and `return` | Pair command arguments with the actual status, timeout, cancellation and captured text. A missing return requires investigation. |
| `health` | Check phase, available fields, missing critical and optional items, conflicts and measured errors. A final observation can still lack telemetry. |
| `approved` then `stopped` | Read the refusal. Confirming Start did not prove exclusive access. Check which, if any, approved mounts were released. |
| `attempt`, `work-return`, `settled` | Match the requested remainder, returned helper, required target flush and observed descriptor offset. A zero-count GNU dd preflight before approval earns no coverage. |
| `control`, `retry` | Check the action and whether a Skip was accepted. Follow the confirmed offset and delay. A scheduled retry adds no evidence of success. |
| `delivery` | Check transcript state, loss and intended exit. Verify actual files and process status independently. |
| `order-error` | Locate the operation that lost evidence or could not continue. Inspect the latest physical state before considering another operation. |
| `order-outcome` | Compare `sample_verified`, `layout`, `long_attempts`, `long_confirmed`, `long_outstanding`, `final_observed`, `grade` and `complete`. A null grade means insufficient evidence. An absent record proves neither success nor an unchanged disk. |

The writer check in elevated inspection reports only the visible local processes at that moment. A disappearing file descriptor can retire normally. An unreadable live observation or a confirmed competitor is a reason to investigate. Before each ordinary unmount the application compares the remaining mount identities and the reviewed set of backing devices. A changed target or competing writer stops further dispatch. If a previous mount was already released, check it separately before restarting. Resume also triggers fresh checks before the next sample write, transfer or format. An inspection exit of zero confirms the inspection ran, even if testing is restricted.

## Limits

Station observations can race with an external actor. Use a dedicated machine with no unmanaged writers, shared paths or automount activity. A hung kernel operation can delay safe closure. Keep outstanding work explicitly incomplete. Never assume an empty partition list proves a full wipe.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/DIAGNOSTICS_AND_LIMITS.md)
