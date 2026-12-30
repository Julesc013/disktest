# Recording and investigating a run

The program starts capturing events at launch. It keeps the initial text in memory while checking the destination, then opens a private session and records the initial events before health probes. Normal elevated sessions use `/var/log/disktest/session-…/`. A personal invocation defaults to `$HOME/.local/state/disktest/logs/`. The location is printed. Choose `--log-dir` on unrelated, private station storage. An unsafe or inaccessible destination can leave only the terminal output.

- `debug.jsonl` contains time, command arguments, native results, errors, observations and human lines. Output is bounded and long-running helper progress is summarised. It can contain sensitive device, path and order details.
- `order.log` is opened only when selected. It includes the earlier human lines. Terminal decoration and transient carriage-return progress are excluded.
- The terminal retains scrollback. Preserve it if output delivery failed. A lost debug stream can stop new writes. Preserve evidence before any cleanup.

## First divergence

Record the exact version, entry file, platform and kernel, transport, reported geometry, first unexpected operation, last confirmed range, stderr, controls used and final outcome. Compare with [the executable cases](../tests/engine/README.md). Keep original private records unmodified. Share only sanitised copies that remove order, device and customer identifiers. A firmware access error is evidence about observation quality. It cannot by itself prove drive failure.

## Limits

Station observations can race with an external actor. Use a dedicated machine with no unmanaged writers, shared paths or automount activity. A hung kernel operation can delay safe closure. Keep outstanding work explicitly incomplete. Never assume an empty partition list proves a full wipe.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/DIAGNOSTICS_AND_LIMITS.md)
