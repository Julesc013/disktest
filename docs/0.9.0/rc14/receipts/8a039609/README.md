# DiskTest 0.9 RC17 software review

[Reviewed application](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410) · [31 jobs](https://github.com/Julesc013/disktest/actions/runs/52469771836) · [Preflight](https://github.com/Julesc013/disktest/actions/runs/52469771873) · [Measurements](verification.json) · [Quick start](../../../../QUICKSTART.md)

The [RC16 field report](../publication-eb4113e0/README.md#additional-field-report) exposed an all-or-nothing interface. One failed read removed every drive from the menu. The message was shared by empty input, a missing newline, an embedded NUL and a file over its byte limit. It did not identify the file. The exact workshop cause remains unknown. There is no evidence that an operator action or a limit on the number of drives caused it.

## What changed

- [Observation tests](../../../../../tests/engine/test_station_recovery.py) cover the four cases, an invalid encoding, restricted tasks and loss of a previous view. [Host reads](../../../../../source/disktest/linux_view.py) report a path, cause, observed count or lower bound and limit. A complete host view can cover a restricted service in the same mount namespace under the documented root checks. Missing or contradictory proof remains a refusal.
- [Drive selection](../../../../../source/disktest/workshop.py) uses display names even after a failed observation. Enter starts on the first eligible drive or Refresh. The [recorded picker](screen.json) used 47 terminal bytes with zero full-line erases per identical refresh in Normal and Concise. Verbose retained a new 649-byte panel. On the mixed list, Down and Right each sent 171 bytes without a full-line erase. These are stable 100 × 30 pseudo-terminal measurements. Plain output and tiny windows have different limits.
- A refusal before work returns to selection with a new identity. A lost device guard closes the affected observation. A confirmed interruption cannot establish success for unseen bytes. The [operator review](operator.md) checked the grade, actual file contents, outstanding steps and retained evidence together.

## What initially failed

[78aa3534](https://github.com/Julesc013/disktest/commit/78aa3534ff6128d049a542749128c3d6d3e9361a) exposed split evidence identities after retry, incomplete late withdrawal handling, an invisible typed nomination after moving the cursor, unreachable rows in a long list and stale cancellation text. The regression tests preceded the corrections. A terminal test also sent a literal backslash and n instead of Enter. [183fe5fe](https://github.com/Julesc013/disktest/commit/183fe5fe2a9e2c31303ab30e5970eb7b2167bfe7) corrected the application and that driver. Fifteen older clock subcases still expected the former two-second deadline. [8a039609](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410) retained those instants as positive controls and added explicit checks around eight seconds. The two superseded full runs were cancelled during development. Their partial results are excluded from the final suite count.

## Independent decisions

| Scope | Decision records |
| --- | --- |
| [Evidence, terminal and parallel integration](operator.md) · [timings](operator.json) | [G1](G1.json) · [G5](G5.json) · [G8](G8.json) |
| [Settings, inventory and control of the device](station.md) · [timings](station.json) | [G2](G2.json) · [G3](G3.json) · [G4](G4.json) |
| [Installation, compatibility and help](delivery.md) · [local checks](delivery-local.json) | [G6](G6.json) · [G7](G7.json) · [G9](G9.json) |

The runtime digest is `28e6b9496ee45268d4a021252ef6c1ba16849b60a5a7e1142c066d59aa43cadc`. All nine hosted interpreters ran the same 1,346 methods. On local CPython 3.12.16 the discovery command ran 1,346 methods with 1,343 passes and three skips because e2fsprogs was unavailable. This took 4058.128 seconds with 171,576 KiB peak child RSS and 244,202 output bytes. Each skipped test passed on all nine hosted interpreters. The local rebuild matched the ZIP, PYZ, source archive, wheel and validation file byte for byte. A strict seven-file comparison failed on the encoder version recorded in the manifest and its dependent checksum. Local Zstandard 1.5.7 and hosted 1.6.0 produced identical compressed bytes. Using the manifest recovered from [the hosted job](https://github.com/Julesc013/disktest/actions/runs/52469771836/job/162318551435) reproduced all seven digests. The private build digests identify the application review. Use the published ZIP digest for installation.

## Installed Linux observations

The [ten order boots](https://github.com/Julesc013/disktest/actions/runs/52469771836/job/162318472919) each included two Linux RPC service mounts and an empty mount table under a restricted service root. Seven admitted cases covered four full reads, one full zero pass and two SMART outcomes. The other three excluded a writer, contradictory ATA register data and an additional SAS port. The virtual controller independently counted 65,536 distinct sectors on each read. All seven 32 MiB images matched the expected bytes after power down. The zero pass replaced nonzero data and the partition table. The other six changed a 512-byte sample. The second controller was denied at approval and review on all seven admitted orders. The installed verifier rejected all seven opposite grades and accepted the originals, including one FAIL.

[Eleven recovery boots](https://github.com/Julesc013/disktest/actions/runs/52469771836/job/162318473227) and [seventeen transport boots](https://github.com/Julesc013/disktest/actions/runs/52469771836/job/162318473318) completed the 38-boot suite. This included a managed system upgrade from RC16, rollback, re-upgrade and Bash, dash, Zsh and fish checks. The [independent terminal batches](operator.md) are separate synthetic trials. No physical adapter, disk or firmware was tested. A heavily loaded host can still miss the observation deadline. See [measured limits](station.md#what-can-still-be-slow) and the [support matrix](../../../../SUPPORT_MATRIX.md).

## Local replay

Run the following from a clean checkout of `8a0396090a5426e46d76c689e07a4929e44c2410` as an ordinary user with the delivery tools installed. The GitHub workflow artifacts are temporary. Their identities and the durable measurements are recorded in [verification.json](verification.json).

```bash
python3 -IB -m unittest discover -s tests/engine -t . -v
scratch=$(mktemp -d)
gh run download 52469771836 --dir "$scratch/in" --pattern 'offline-matrix' --pattern 'guest-*' --pattern 'operator-journeys'
python3 -B tools/qualify_candidate.py --evidence-root "$scratch/in" --commit 8a0396090a5426e46d76c689e07a4929e44c2410 --workflow-url https://github.com/Julesc013/disktest/actions/runs/52469771836 --output "$scratch/out"
```
