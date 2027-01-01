Follow a batch from the first query to the verified archives. The terminal shows elapsed time, the oldest active command and real counts for targets or a named group of reads. The scrollback keeps each command, retry, outcome and archive digest. Use `--plain` for a permanent transcript without the live line, or `NO_COLOR=1` to keep the meter without colour.

## What changed

- Eligible drives get a baseline `smartctl -a -j` capture alongside extended and native evidence. DiskTwin records SAT variants, checks SCSI page framing and keeps NVMe namespace geometry separate from controller data.
- Offline verification checks 0.5 geometry, SMART results, attempts and index counts against the recorded evidence. A damaged entry no longer hides verified siblings. A drive can report failing health and still yield a valid archive.
- A changed device identity blocks a retry. Unaffected drives continue. Setup can check launchers, repair missing locks and recover separate program and setup versions from matching offline media.

## Choose one download

| File | Use |
|---|---|
| `disktwin.py` | Run directly on Linux with Python 3.10–3.14. |
| `DiskTwin-0.5.0-setup.zip` | Preview installation with `python3 -IBS DiskTwin-0.5.0-setup.zip --offline --user`. Add `--apply` to install. |
| `DiskTwin-0.5.0-source.zip` | Extract the source, tests and guide. Rebuild with `python3 -IBS tools/disktwin/build.py dist`. |

## Run on the station

Use appropriate device permissions and private output storage independent of all selected drives. Check the available system tools first. Compression needs `zstd` or `libzstd.so.1`.

```sh
python3 -IBS disktwin.py doctor
mkdir -p -m 700 "$HOME/twins"
python3 -IBS disktwin.py -o "$HOME/twins"
```

Check the serials. Enter numbers, ranges or paths. **H** toggles hidden rows, **R** refreshes and **Q** quits. To bypass the picker, append confirmed device paths. A partition can select its parent disk. Live queries on a drive are spaced one second apart by default. A settled timeout gets one retry if identity still matches.

Move the batch index and archives together. Run `python3 -IBS disktwin.py --verify FILE --json` on the index or an archive before returning a drive. Review missing health and protocol evidence separately. Captures contain sensitive identifiers and can include vendor data. Queries can wake drives or affect counters and notifications. The fixture describes zero-filled media and contains no media image.

## Validation

[Five Debian 13 guests](https://github.com/Julesc013/disktest/actions/runs/53123679855) each verified 20 virtual drives in 85.29–90.48 seconds. Sampled read, write and discard counters were unchanged. Each run recorded 16 baseline SMART JSON responses, eight overall health verdicts and all three sets of native NVMe identity and health pages.

A separate 16-target simulation completed in 60.36 seconds. All 16 archives verified and the target that exhausted its retry stayed flagged. These timings do not predict physical HBA performance.

See the [operator guide](https://github.com/Julesc013/disktest/blob/disktwin-v0.5.0/docs/disktwin/README.md), [branch checks](https://github.com/Julesc013/disktest/actions/runs/53124102445), `VALIDATION.json` and `SHA256SUMS` for instructions and evidence.
