Capture whole drives from a shorter picker and keep a readable record of every command in terminal history. Start with the portable file, run guided setup from the ZIP, or extract the complete DiskTwin source to run and rebuild offline.

## Choose one download

| File | Use |
|---|---|
| `disktwin.py` | Run directly on Linux with Python 3.10–3.14. No installation required. |
| `DiskTwin-0.4.0-setup.zip` | Run `python3 -IBS DiskTwin-0.4.0-setup.zip --user` to preview a managed installation. |
| `DiskTwin-0.4.0-source.zip` | Extract, then run `python3 -IBS source/disktwin/disktwin.py` or rebuild with `python3 -IBS tools/disktwin/build.py dist`. |

All three use the same program. The curated source ZIP includes the tests and offline guide. `SHA256SUMS` covers these downloads and `VALIDATION.json`.

## Run on the station

Place output on private storage independent of the selected disks. Confirm the serials and destination before starting. Use appropriate device permissions. Check the available station tools first.

```sh
python3 -IBS disktwin.py doctor
mkdir -p -m 700 "$HOME/twins"
python3 -IBS disktwin.py -o "$HOME/twins"
```

Enter numbers, ranges or paths. **H** toggles hidden rows including loops and partitions. **R** refreshes the list. **Q** quits. Append paths such as `/dev/sdb /dev/nvme0n1` to skip the picker. A partition selects the parent drive.

The collector reports each target, command, retry, exit status, elapsed time, output size and archive digest. Standard output lists published archive paths. Diagnostics go to standard error. Preserve both streams when saving the session. Raw replies remain in the private archives.

## Evidence and limits

- Helper discovery now checks standard Linux system directories and reports missing capabilities. Install the relevant system tools separately. Zstandard requires `zstd` or `libzstd.so.1`.
- The default gap is one second between live queries on a target. A settled timeout gets one retry after recovery while identity remains valid. File-only decoding avoids unnecessary drive waits.
- Move the batch index and its archives together. Run `python3 -IBS disktwin.py --verify FILE --json` on either the batch JSON or an archive. Inventory readiness, native protocol evidence and overall SMART health are separate.
- This is a metadata fixture for zero-filled test media. Queries can wake hardware or affect counters. There is no media imaging, write test, self-test initiation or drive grade. Identifiers and vendor data can be sensitive.

## Validation

[Qualification on the tagged source](https://github.com/Julesc013/disktest/actions/runs/52939788895) covered five Python versions and five fresh Debian 13 guests with 20 virtual targets each. Each guest verified all 20 archives in 86.66–90.04 seconds with unchanged sampled read, write and discard counters. Eight devices per guest returned an overall health verdict. A separate simulated batch with three timeouts preserved all 20 archives. These checks do not establish physical controller compatibility or a fixed time limit.

See the [operator guide](https://github.com/Julesc013/disktest/blob/disktwin-v0.4.0/docs/disktwin/README.md) for installation, exact repair, rollback, verification and recovery.
