# Where the RC13 time and bytes go

[Engine](ENGINE.md) · [Resource design](WORKSHOP.md) · [Measurements](baseline/measurements.json) · [Repeat the experiment](baseline/measure.py)

**Measured 19 December 2026 on the frozen [f57a36cc](https://github.com/Julesc013/disktest/tree/f57a36cc15bc15c604267685e5ee5c15dfbd0603) input.** Eight concurrent synthetic processes, two each of SAS HDD, HPE HDD, HPE SSD and SATA SSD. Independent temporary host state per job, Normal output, plain progress, optional operator log off. Python 3.12.16. All eight completed synthetic PASS. No real disks, HBA, udev congestion, drive throughput or overnight time were tested. Do not infer how many bytes a real 14 TB run writes from this short simulation.

| Measurement | Result |
| --- | ---: |
| Elapsed batch, including capture and first compression in the original harness | 2.319 s |
| Summed child user and system CPU from Linux wait4 | 11.044 s |
| Peak RSS range per child, including any inherited footprint | 37,236–38,396 KiB |
| Files under the eight state directories | 9,548,598 bytes |
| Private Debug, 7,476 JSONL records | 5,660,166 bytes |
| Whole-file gzip level 1, one stream per job | 747,286 bytes |
| 92 independent zlib level 1 blocks, up to 64 KiB input each | 868,573 bytes |
| Block compression CPU on the captured set, one warm-up then ten trials | 21.404 ms median, 20.844–23.694 ms |

The raw-to-block decrease was 84.65% to two decimal places. This includes compression overhead within each block and excludes persistent framing, database indexes, writes and syncs. Every block decompressed to the original bytes. Logical state file lengths exclude screen capture, allocation overhead, deleted temporary files and device traffic. Peak child RSS is not an aggregate measure of RAM usage.

The largest Debug categories by bytes were `observation.terminal` (1,516,864), `command.stream_close` (618,963), `message` (570,612), `command.output` (561,192) and `target.context` (467,793). There were 618 command start records and 596 launch records. Measure both. An attempted command and a launched worker are different events. The archived [native chunk encoder](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/native_data.py) already compresses selected outputs. Compressing across repeated envelopes has additional value. Treat storage redesign and reduced repeated probing as distinct experiments.

## Reproduce

Use a disposable unprivileged Linux environment with the reviewed frozen source. Invoke the script from the planning checkout and pass the path to the trusted RC13 checkout. It accepts no device, user-supplied command or arbitrary simulation profile. It verifies the runtime binding, directs tests at built-in fictional scenarios, discards private logs and emits a small aggregate JSON report. The harness needs Python 3.9+ for the Linux status helper. This is separate from the proposed product compatibility floor.

```sh
python3 -IB docs/0.9.0/rc14/baseline/measure.py /path/to/frozen-rc13
```

The first two setup attempts omitted synthetic approval flags and produced pre-work refusals. They are excluded from the baseline. The repeated harness moves compression outside the launch interval, so compare its storage and result counts, not the two elapsed values. A second run produced 5,643,372 raw bytes and 865,338 block-compressed bytes. Session identifiers, timestamps, temporary paths and schedule vary. The raw logs remain private. The retained statistics include their digests. No claim of bit-identical new sessions is intended.

## Scope of the reset

The authored package has 73 Python files, 2,098,907 bytes and 36,073 physical lines including whitespace and comments, excluding the launcher, installer, tests and separate companion. The largest file, `execution_flow.py`, contains 3,762 lines and 138 function definitions including nested functions. Count using `Path("source/disktest").glob("*.py")`, read bytes, `splitlines()` and `ast.walk`. These are a baseline for change review, not design targets.

Measure new work using the same declared scopes. Report dependency direction, number of places that choose work or award credit, command launches, CPU, PSS and RSS, durable bytes, sync count, highest wake delay and UI latency. Add one comparison per semantic change. If a smaller implementation is unable to reproduce an adverse case, it is incomplete.

## Storage comparison and design decision

**A compression boundary need not be a durability boundary.** Keep the compact record of what was authorised, attempted and confirmed durable before depending on it. Batch repetitive diagnostic payloads separately. In the prototype, choose a per-session SQLite database for the current range index and required facts. Store supplemental compressed blocks in that same database, with one row per block rather than a copy per record. Do not postpone required safety or verdict evidence to fill a block. If the only trace of an adverse field is in a raw report, preserve it as material evidence immediately.

The [storage experiment](baseline/storage.py) used the same eight streams as the first measurement. Each independent frame adds 40 bytes for two lengths and a digest. One layout packs complete records up to 64 KiB. The second also closes each frame at a command start or terminal observation, as a proxy for frequent diagnostic flushing. Each SQLite file used 4,096-byte pages, one integer primary key, a compressed blob per row and a rollback journal. SQLite 3.55.0 and zlib 1.4 were used in this environment.

| Layout | Frames | Flat file bytes | SQLite bytes after close | SQLite decrease from raw Debug |
| --- | ---: | ---: | ---: | ---: |
| Pack adjacent records | 92 | 872,253 | 1,011,712 | 82.13% |
| Also split at command boundaries | 1,244 | 1,898,654 | 2,400,256 | 57.59% |

Packing matters more than the small container overhead in this sample. All reopened streams matched the original bytes. A cut last frame and an altered digest were rejected in every case. The second experiment on eight fresh synthetic outputs totalled 5,645,335 input bytes, 1,007,616 packed database bytes and 2,396,160 frequently split database bytes.

This measures final container length with one load transaction per file. It excludes additional fact tables, indexes beyond the row key, transaction latency, peak journal usage and write amplification. The experiment does not establish crash durability, optimal block size, throughput, production savings or the cost of eight concurrent databases. Test those properties before keeping the prototype. If the index is not useful in the complete workload, prefer the simpler framed file. Do not estimate a production retention period from these samples.

To repeat with fresh synthetic inputs, run this under the same restrictions as the other baseline command. The storage replay collects the inputs sequentially to isolate the format comparison.

```sh
python3 -IB docs/0.9.0/rc14/baseline/storage.py /path/to/frozen-rc13
```

## Concurrent transaction replay

**W14-05 · A23 and A29 · 19 December 2026.** The next prototype should start with a per-session append file and a rebuildable in-memory index. This revises the earlier preference for SQLite. Keep SQLite as the comparison until random lookups, fragmented ranges, bounded eviction, crash handling and recovery cost are measured on equivalent implementations. Ship one format. Do not trade away an intent or settled result to reduce write counts.

Eight fresh synthetic RC13 sessions yielded 5,669,316 private bytes. The [replay](baseline/transactions.py) launched eight simultaneous writers on separate files on local ext4. Each pass used the same inputs, zlib level 1, a 65,536-byte block limit and 1,236 compact records containing sequence, kind and digest. Those records approximate boundary frequency only. A real intent must also bind target, authorisation, effect and possible extent. A digest cannot replace the evidence. Each writer reopened its file and checked every fact and the complete original stream. All 64 worker replays matched. [Raw aggregate measurements](baseline/transactions.json) include both run orders, user write counts and commit latency.

| Model | Explicit checkpoints across eight | Closed bytes | Linux write_bytes | Combined worker CPU seconds | Replay wall seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| SQLite bulk control | 8 | 1,130,496 | 1,589,248 | 0.104–0.113 | 0.022–0.027 |
| SQLite split diagnostic block at each boundary | 1,244 | 2,473,984 | 43,368,448 | 0.628–0.642 | 0.903–0.971 |
| SQLite packed diagnostics | 1,244 | 1,130,496 | 32,563,200 | 0.478–0.481 | 0.817–0.858 |
| Packed append and file sync | 1,244 | 942,709 | 6,012,928 | 0.200–0.206 | 0.200–0.228 |

The packed database and bulk control finished at the same size despite a roughly twentyfold difference in accounted writes. The append example used about 81.5% fewer accounted writes than the packed database and closed 83.4% below raw input. Compare the three frequent-checkpoint rows for pacing. Bulk is unsuitable for recording in-flight effects. The experiment excludes the duplicate RC13 job history. The new design should derive the result, review and export from one primary record.

Reproduce on an ordinary Linux account in a trusted disposable directory on the filesystem being measured. Use Python 3.9 or newer. Point the argument at the trusted frozen RC13 checkout. The helper verifies the launcher and source digest. Capture the actual host and storage type separately.

```sh
TMPDIR="$PWD" python3 -IB docs/0.9.0/rc14/baseline/transactions.py /path/to/frozen-rc13
```

**Limits.** Two repetitions in opposite orders on one virtual host give observed ranges only. CPU and [process I/O counters](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html) include setup through close. Wall time starts at the worker barrier and ends at the last close. Both exclude independent reconstruction. Checkpoint counts exclude schema setup. Linux accounting is neither flash wear nor measured physical writes. No RAM claim follows from an in-memory replay. SQLite used DELETE and FULL. The append path provides no transactional index, secure recovery parser or durable parent-directory creation. These methods have different recovery properties. A clean reopen cannot prove power-loss safety.

**Required comparison before adoption.** Use an explicitly versioned bounded record header with length, sequence and checksum. Record one complete intent before dispatch and one attributable settlement before credit. Sync creation in the parent directory and check errors. Preserve the first and latest observation, counts, changes and an explicit omission count for optional repeats. Keep essential adverse observations outside the lossy channel. Compare with [SQLite EXTRA in rollback mode](https://www.sqlite.org/pragma.html#pragma_synchronous) including its directory sync. Kill after every boundary, drop a complete last frame, corrupt the middle, exhaust space and inject short writes. Verify against an independent expected tail and an effect recorder. A file alone cannot reveal deletion of a complete suffix without an independent witness. Mark uncertainty, never silently heal it. Rebuild a read-only history, never a permission to run. Compare 12-hour and 63-hour lookup latency, writes and memory on clean and heavily fragmented inputs before choosing.
