# Where did the other seven drives wait?

[Queue](../../../TODO.md) · [Workshop](WORKSHOP.md) · [Acceptance A21–A23 and A29](ACCEPTANCE.md) · [Storage measurements](BASELINE.md#concurrent-transaction-replay)

**19 December 2026 · Investigation plan.** The reported symptom is that a long transfer coincides with setup failures on other drives and that a later isolated run can succeed. The first question is whether the delayed command even launched. Queue saturation remains unverified. An elapsed timeout cannot answer that question. Do not reproduce this using RC13 on hardware.

## Journal limits and replacement

On [4b2b1889](https://github.com/Julesc013/disktest/commit/4b2b1889dfef42a6a4808678c085ec8aacad1a19), 444 private orders used 1, 8, 12 and 16 processes. A worker reduced only its own soft file size limit to the previous acknowledged end or 17 bytes beyond it for a single journal append. Restore the limit before recovery. Compare the exact witnessed prefix, reissued ranges, image bytes and saved report with the original order. The 296 unchanged orders completed once. In 148 controls a changed byte prevented a completed report. No recovery repeated a submission. The run took 14.160 seconds and the maximum child resident set reported by the harness was 68,704 KiB.

The two sizes were 512 and 4,096 logical bytes. The 222 filesystem cases used a modelled tool on a real temporary file. The remaining 222 used partition and sample operations alone. These limits exercised partial writes and refusal by the host filesystem. They do not model a controller power cut, a full physical device or an independent initiator. Reproduce the logic with the [focused cases](HANDOFF.md#current-checkpoint-and-next-integration).

## Private file orders · 25 December 2026 AEDT

On [f54778e5](https://github.com/Julesc013/disktest/commit/f54778e527bcf6f8b4e23d53cf29c3081061858b), run the [focused checks](HANDOFF.md#current-checkpoint-and-next-integration). The [short write controls](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_scratch_short.py) cover two logical units, seven positions and two fragmentation patterns. Compare the complete requested interval after every short return. For length L and K short returns, the ordinary file provider requests L bytes for the original view and K × L bytes for subsequent checks. These reads are separate from independent workload coverage and the final checks. A one-byte-at-a-time provider can make this expensive. The disposable file has a 16 MiB ceiling. No direct I/O throughput claim follows.

The [abrupt exit exercise](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_scratch_process.py) ends the private worker at 42 points across both logical sizes. It predicts the image bytes in advance, then checks the actual file and independently retained journal witness from the supervising process. All three forms of interruption leave an open intent. The operating system stayed running throughout.

| Additional private experiment | Measured result |
| --- | --- |
| Two cohorts at each of 1, 8, 12 and 16 workers with a shared lease directory per cohort | 74 distinct orders, 74 competing child claims refused. 56 PASS, seven conflicts, six missing receipts and five changed layouts before sampling. All 18 adverse orders remained ungraded. |
| Submitted bytes and observed output | 1,615,856,640 application bytes submitted to the private parents, 817,074 journal bytes and 472,818 report bytes. The sum of worker write counters was 2,492,588,032 bytes including other file activity. |
| Time and memory | 15.037 seconds elapsed with concurrent checks, 21.1361 worker CPU seconds and a largest single worker RSS of 56,108 KiB. |
| [Append and SQLite references](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_store_comparison.py) | The same 192 prefixes from 16 orders produced 384 matching recoveries. Rejected 384 wrong witnesses, 1,152 truncations and 192 changed frames. The comparison took 9.871 seconds with peak child RSS 56,888 KiB. |

The byte counts describe newly allocated regular files and userspace observations. The additional experiments used scripted tools, synthetic identities and a temporary workspace. They establish neither power-loss persistence nor hardware performance. The reference stores cannot grant permission to resume a previous order.

## Long transfers and partial requests on cab6adfc

**24 December 2026 AEDT · W14-04/05 · A14/A16/A29.** Reproduction from the [frozen source](https://github.com/Julesc013/disktest/tree/cab6adfce65c4e0ff01af922c9d45e9e0e2f87f3) uses synthetic clocks, ordinary temporary files and simulated station observations. Run from the repository root. The clock values below belong to a single run with other tests active. Direct script invocation omitted the package import path for four tools. The module commands below completed successfully.

| Command | Evidence | Wall time and peak resident memory for the parent |
| --- | --- | --- |
| `python3 -IB tests/engine/measure_diagnostic.py` | 226,803 virtual seconds, one firmware start, 3,785 active observations, 10,114,493 native bytes, 8,985 journal bytes. Replay passed and a one-byte change failed. | 16.050 s, 32,340 KiB |
| `python3 -B -m tests.engine.measure_capacity --all` | 18 symbolic Read, Write and Verify runs from 24 MB to 96 PB. All 1,574,108 checkpoint intervals accounted for. | 54.672 s, 74,092 KiB |
| `python3 -B -m tests.engine.measure_recording` | All three replay digests matched. The two 20 TB Verify models each regenerated 596,048 polls and 2,030,974 journal bytes. The compressed files took 393,091 and 565,766 bytes. | 47.750 s, 35,896 KiB |
| `python3 -B -m tests.engine.measure_sparse --large` | 24 MB and 48 GB. The latter completed 716 direct reads with guards around 4 GiB and a final 17,162,240 bytes. Only 24,576 bytes allocated. | 34.424 s, 114,684 KiB |
| `python3 -B -m tests.engine.measure_repair --large` | Three 1,140,854,784-byte files. Clean, interrupted after the first block and interrupted after the first block of the tail. All three complete contents and journal replays checked. | 23.206 s, 107,264 KiB |

Each interrupted call changed 4,096 bytes then returned an injected I/O error. The first case retried exactly 1 GiB. The second retried only 64 MiB and the final 4,096 bytes. The independent test inspected every byte of all three files. Only the interrupted tail required the application to recheck earlier output with a separate full comparison. Sparse holes, modeled capacity and injected errors cannot predict physical throughput, firmware behaviour or controller contention.

### Which bytes were actually checked

**W14-04/05/07 · A14/A16/A28/A29.** The [first measurement](https://github.com/Julesc013/disktest/tree/477d0df8af23d6df66c5ec72421792943c14de82) still accepted correct final contents after deliberately removing the corrective sync or read from the test double. Neither omission occurs in the normal provider. The [new observer](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/measure_repair.py) requires each successful correction to be followed by a successful sync and exactly its own reread before the next correction. A later inspection cannot supply missing events.

| Injected error position | Corrective syncs | Corrective reads in bytes | Separate comparison in bytes | Independent final inspection in bytes |
| --- | ---: | ---: | ---: | ---: |
| None | 0 | 0 | 0 | 1,140,854,784 |
| Start | 16 | 1,073,741,824 | 0 | 1,140,854,784 |
| At 1 GiB | 2 | 67,112,960 | 1,140,854,784 | 1,140,854,784 |

The [first instrumented run](https://github.com/Julesc013/disktest/tree/068b090af1b1a5d1ee118802cb15cd5fdc191aea) took 20.434 s and 107,208 KiB peak resident memory. With an interruption on the first request there is no earlier output to revisit. With an interruption in the tail, the previous GiB is already credited. The [transfer reader](../../../tools/transfer_controls.py) now independently derives all expected counts from the fixture geometry. Historical records lacking these checks do not qualify a new build.

## Capacity and settlement

**24 December 2026 AEDT.** The [new grouping](https://github.com/Julesc013/disktest/tree/f251459e41cdfd796f7a04b5de83394a0dcb5639) begins above 1 TiB. A preference for 1,024 groups per pass avoids thousands of extra command and settlement headers at workshop sizes. A 32 GiB soft ceiling keeps ordinary groups from growing proportionally on larger drives. Beyond 4 PiB the existing 131,072-group bound takes precedence. This controls clean grouping only. Keep the same 1 GiB maximum zero submission and 64 MiB normal requests. Both are clipped to the remaining aligned extent. A 24 MB target therefore takes a single clean principal call per leg. On a 96 PB drive one full checkpoint contains 683 such zero submissions or 10,928 normal requests. Real dispatch, polling and mandatory evidence still have costs.

| Nominal capacity | Logical bytes | Interval GiB | Ranges per pass | Read journal bytes | Verify journal bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| 24 MB | 512 | 1 | 1 | 28,048 | 32,224 |
| 48 GB | 1,024 | 1 | 45 | 73,984 | 215,968 |
| 36 TB | 4,096 | 32 | 1,048 | 1,121,116 | 4,404,496 |
| 24 PB | 8,192 | 171 | 130,712 | 136,490,332 | 545,881,360 |
| 64 PiB + 4 KiB | 4,096 | 513 | 130,817 | 136,599,952 | 546,319,840 |
| 96 PB | 65,536 | 683 | 130,904 | 136,690,780 | 546,683,152 |

Run `python3 -B -m tests.engine.measure_capacity --all` on a clean checkout as an ordinary user. Six inputs times Read, Write and Verify walk 1,574,108 symbolic transfer ranges. The fixture checks exact coverage, persistence before comparison, final health, high-address pattern distinction and the last block. Reported journal amounts are projected clean admission space with both samples. The fixed 1 GiB comparison for 96 PB Verify was 373,363,526,416 bytes. Neither figure includes the other evidence files, optional logs or unforeseen recovery. The 131,072 target applies to regular forward windows per pass. A final tail, extra observations, faults, retries and authorised edits are accounted separately. No physical throughput is inferred.

Run `python3 -B -m tests.engine.measure_sparse --large` for actual Linux reads on private files. The 24 MB and 48 GB images require 1 and 716 principal calls respectively. The latter includes a 17,162,240-byte tail. Markers straddle the 4 GiB boundary. Setup uses sparse files, then writes small samples at the endpoints. This checks offsets and native returns without allocating 48 GB of Python memory. A sparse file omits physical work at holes. Use [the regular-file controls](#request-size-and-recovery) for independent write and compare trials.

Run `python3 -B -m unittest tests.engine.test_capacity tests.engine.test_activity_scale tests.engine.test_transfer_receipts` to challenge interval rounding, the maximum aligned offset, a one-byte short reservation, a revised order, an interrupted request inside a larger interval and edited summaries. The largest geometry above is a model input. It asserts no support for that exact transport, device firmware or logical block on a particular host.

### What gets written during a long Verify

**24 December · Revised groups.** On [f251459e](https://github.com/Julesc013/disktest/tree/f251459e41cdfd796f7a04b5de83394a0dcb5639), `python3 -B -m tests.engine.measure_capacity --recorded-verify` recorded 30 and 981 groups per leg. Without station polls, the 32 GB control used 69,449 journal bytes, 80,238 raw debug bytes and 6,027 archived bytes. The 20 TB model used 2,030,942 journal bytes, 2,347,769 raw debug bytes and 154,983 archived bytes. Both verbose outputs had 46 lines. Run-specific identifiers and timings affect exact archive sizes.

A separate 20 TB experiment used an ordinary operator file process and 596,048 generated SAS observations, one per principal request, with repeating 0–6 ms command durations. The complete stream expanded to the same count and digest. It occupied 9,408,312 raw and 392,359 compressed bytes. The verbose log used 2,174 bytes. At the simulated 200 MB/s a 19 GiB group needs about 102 seconds to finish, versus about 5 seconds at 1 GiB. Interruption still applies between individual requests. The accelerated wall clock, repeated page contents and synthetic timings make this a cost study. A live drive may need many more records.

Use `python3 -B -m tests.engine.measure_recording` for the [repeatable measurement](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/measure_recording.py). It runs the small control and the large case twice, once accelerated and once advancing the owner clock at the simulated device rate. The file child and compression use actual elapsed time in both runs. The second large run sent 8,542 idle summaries instead of 3,922. All 596,048 observations again matched. The modelled cadence cost 10,261,178 raw and 561,419 compressed bytes. The clock controls owner batching only. It does not reproduce two days of actual disk latency or power interruptions.

**27 December · Interleaved dispatch.** Use `python3 -B -m tests.engine.measure_recording --dispatch` for the [six finished orders](../../WORK_0.9.0.md#27-december-2026-aedt--receipt-confirmation-and-diagnostic-replay). A scripted SAS station writes a private file in 8 KiB requests and compares the pattern. The operator file process records real command batches supplied by the fixture. Compare both ordered digests captured before recording with the expanded archive after Exit. Check the separate journal and the received block total as well. These runs include intake, sample, write, readback and review. The sequential 20 TB model above measures a different workload.

| Write requests | Reported counter | Activity polls | SAS batches | Compact confirmations | Raw bytes | Archived bytes |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Absent | 13 | 8 | 2 | 49,268 | 4,067 |
| 1 | Present | 13 | 10 | 2 | 51,610 | 4,166 |
| 32 | Absent | 80 | 39 | 33 | 65,380 | 5,606 |
| 32 | Present | 80 | 41 | 33 | 75,397 | 5,756 |
| 128 | Absent | 272 | 135 | 129 | 114,518 | 10,044 |
| 128 | Present | 272 | 137 | 129 | 148,391 | 11,032 |

Sizes include the surrounding order and can vary with timing and identifiers. The comparison requires exact reconstructed content and counts. It sets no speed or compression threshold for a physical device.

**Earlier 1 GiB control.**

Run `python3 -B -m tests.engine.measure_capacity --recorded-verify` with a private temporary folder. On [24 December](https://github.com/Julesc013/disktest/tree/cb85077e8f82ccf2d3f8bb7951f2a148f44f9c20), a 32 GB control and a 20 TB model used the same 4 KiB logical blocks and 1 GiB coverage intervals. The engine wrote real temporary journals and automatic diagnostics and decoded the archives to check their digests. The verbose renderer wrote to memory. The target, clock, activity and health were simulated. The measurement excludes a real terminal, progress snapshots, native command responses, retries and device transfers.

| Capacity | Ranges per leg | Journal frames | Used journal bytes | Debug bytes | Zstandard bytes | Verbose lines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 GB | 30 | 136 | 69,449 | 80,214 | 5,993 | 46 |
| 20 TB | 18,627 | 74,524 | 38,500,173 | 44,748,646 | 2,796,837 | 46 |

The 20 TB run took 16.88 seconds elapsed and 16.85 CPU seconds on the development host. At the programmed rate of 200 MB/s the procedure advanced 200,010 simulated seconds. It reserved 77,814,400 journal bytes, distinct from the used prefix. Compression met the desired 1–10 MB range for this trace. The raw trace exceeded 10 MB. Keep space for the original until compression verifies. A clean simulated order cannot establish the storage requirement of a faulting SAS device.

## Request size and recovery

**23 December 2026 AEDT.** Run `python3 -B -m tests.engine.measure_requests --large --repeat 3` with a private temporary directory on the filesystem under test. These are medians of three rotated trials at [9551da04](https://github.com/Julesc013/disktest/tree/9551da042baebf91580175c4493d73e14c32afc7) on a shared Linux workspace. The 117 orders used 4 KiB logical blocks, real direct file transfers and synthetic host and SAS replies. Wall time sums principal transfer tickets, including their admission checks and CPU work. The separate target fence, setup, closeout and independent file oracle are outside that timer. Maximum RSS covers the process through order completion.

| Work | Request MiB | Data calls | Median seconds | Peak KiB |
| --- | ---: | ---: | ---: | ---: |
| Zero 64 MiB | 8 | 8 | 0.147 | 39,636 |
| Zero 64 MiB | 16 | 4 | 0.106 | 39,636 |
| Zero 64 MiB | 32 | 2 | 0.090 | 39,636 |
| Zero 64 MiB | 64 | 1 | 0.087 | 39,632 |
| Zero 1 GiB | 8 | 128 | 2.214 | 39,508 |
| Zero 1 GiB | 64 | 16 | 1.297 | 39,508 |
| Zero 1 GiB | 512 | 2 | 1.010 | 39,632 |
| Zero 1 GiB | 1,024 | 1 | 1.042 | 39,504 |
| Read 1 GiB | 64 | 16 | 0.656 | 96,852 |
| Read 1 GiB | 1,024 | 1 | 0.773 | 1,079,892 |
| Verify 1 GiB | 64 | 32 | 9.751 | 100,964 |
| Verify 1 GiB | 1,024 | 2 | 10.830 | 1,083,920 |

Zero calls can share backing pages. For Read and Verify, eight simultaneous GiB buffers alone could consume 8 GiB. The 64 MiB preference gives up little time in these trials. The 1 GiB zero preference minimises calls, with no claim to be fastest on every host. A slower device can take much longer to return a single large call. Measure on the released candidate before tuning. These tests cannot establish a physical transfer rate, command count on the bus or the cause of a workshop udev delay.

[Hosted controls](https://github.com/Julesc013/disktest/actions/runs/51231876242/job/158247247050) used one process per full stream for each comparison utility. Run `python3 -IB tests/engine/measure_streams.py --large` with GNU dd and fio available. At 8, 64 and 1,024 MiB per request for 1 GiB of zeros, one hosted trial measured 5.703, 4.722 and 4.606 seconds inside the provider. GNU dd took 5.951, 4.158 and 4.461 seconds. fio took 4.892, 4.178 and 4.669 seconds. The external commands include startup and final synchronisation. Compare like-for-like request sizes within each implementation. Missing files and an altered final byte are rejection controls. The utilities have no authority over an approved drive.

[Workshop policy test](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/measure_repair.py) uses the actual picker with a substituted station. Run `python3 -B -m tests.engine.measure_repair --large`. A 1,140,854,784-byte target took one GiB call and a 67,112,960-byte tail. After one real block and an injected error on the first call, the entire submitted GiB needed sixteen 64 MiB corrective requests. A failure on the second call required only two corrections of 64 MiB and 4 KiB. Earlier output then required a fresh comparison. Clean work needed no second sweep. Verify the complete file and replay for every case.

## Direct order recheck

**23 December 2026 AEDT.** The [integrated application](https://github.com/Julesc013/disktest/tree/803fba2e2256c09df24304c64ad5bfad42966c0c) ran as an ordinary user with temporary home, state and configuration directories. All Linux kernel and drive interfaces in these trials were substituted. Wall time includes the harness. CPU and maximum resident set come from child resource usage. Concurrent process peaks are not additive. These measurements include contention with other local tests.

| Run with `python3 -B -m tests.engine.measure_NAME` | Elapsed s | CPU s | Max RSS KiB | Result |
| --- | ---: | ---: | ---: | --- |
| `workshop` | 6.191 | 6.126 | 30,892 | Eight symbolic orders, 69,371,338,006,528 principal bytes and 64,612 checkpoints. All eight passed. Longest virtual duration 234,709 s |
| `diagnostic` | 17.627 | 17.345 | 31,992 | 226,803 simulated seconds and 3,785 active polls. One accepted diagnostic. 10,114,490 raw bytes and 8,953 journal bytes |
| `direct` | 27.610 | 110.102 | 29,780 | 74 orders. Four late-mount denials, 70 without denial |
| `orders` | 21.703 | 50.585 | 23,112 | 148 runs, 140 PASS and eight expected STOP. Maximum simultaneous admissions 16 |
| `terminals` | 27.883 | 28.232 | 23,088 | 72 terminals at 56–58 columns. 54 PASS, 18 without a grade |
| `sessions` | 4.540 | 20.314 | 28,856 | Eight batches in both directions at 1, 8, 12 and 16 sessions |
| `archives` | 2.927 | 8.484 | 23,888 | Four concurrency levels and injected unfinished appends. Verify the recovered bytes |
| `delivery` | 43.753 | 38.530 | 47,856 | Two builds and four entry formats. Nine adverse direct checks per format |
| `install` | 16.756 | 20.492 | 54,440 | Twelve transitions including upgrade, rollback, re-upgrade, doctor and removal |

The synthetic task-cost probe placed 350 peers with eight open descriptors each beside one checked request. At [7cf37d77](https://github.com/Julesc013/disktest/tree/7cf37d7710bfa9c81404d28f57ed86995c50a63a) the request cost 0.6694 s wall and 0.6652 s CPU. [Grouping the checks](https://github.com/Julesc013/disktest/tree/b6bf8713c87e352732764edd8959aeaece61eeca) reduced 14 full task scans to four and measured 0.1949 s wall. [Directory entry reuse](https://github.com/Julesc013/disktest/tree/34bd4eeb7acae080ceb9673c4d23fb2b47a20e63) measured 0.1286 s wall and 0.1282 s CPU. This isolated measurement only describes the synthetic fixture. Measure steady-state multi-drive throughput separately. The remaining scans, synchronous commands and controller topology still matter.

Independent review of [5e3a39e9](https://github.com/Julesc013/disktest/tree/5e3a39e931b3e0de02bce1b2083ca8bc55f45058) exercised the real append, replay and export code with symbolic data transfers. A 14 TB Verify used 25,827,203 of 54,473,692 reserved journal bytes over 52,168 frames. The 100 TB case used 185,759,507 of 388,946,236 reserved bytes over 372,544 frames, with 93,133 tickets per sweep. Generation, replay, report export and verification took 92.33, 7.98, 29.42 and 44.75 seconds respectively. The report alone was 76,956,240 bytes. Middle-byte corruption invalidated the live reservation, replay and verification. The full evidence transcript has a different purpose from the compact elective operator log.

## Contention recheck · 23 December 2026 AEDT

On [c875d5f3](https://github.com/Julesc013/disktest/tree/c875d5f3ed4482accddf7af9858e4fecee3739fc), run `python3 -IB docs/0.9.0/rc14/cases/compare_journals.py` in a private temporary directory. The four-run medians below concern independent synthetic journals under concurrent test load. Kernel write accounting measures host activity. It does not establish bytes on the platter or survival of power loss.

| Writers | Append wall (s) | SQLite wall (s) | Append write bytes | SQLite write bytes |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.053 | 0.172 | 208,896 | 1,216,512 |
| 8 | 0.109 | 0.577 | 1,671,168 | 9,732,096 |
| 12 | 0.123 | 0.702 | 2,506,752 | 14,598,144 |
| 16 | 0.133 | 0.676 | 3,342,336 | 19,464,192 |

Retain segmented append. At 16 writers the final files occupied 259,920 versus 458,752 bytes and the system calls submitted 259,920 versus 13,464,768 bytes. This comparison covers the tested recovery contract. A real controller stall still needs its own observations.

Run `python3 -IB tests/engine/measure_sessions.py --supervised`. All 74 sessions passed, with 444 helpers and 452 reaped children. Journal payload totalled 1,104,048 bytes. Parent proportional memory ranged from 22,237 to 22,937 KiB. Control latency was 760 µs at the median and 17,345 µs at the maximum. The run took 10.705 s wall and 48.307 s aggregate CPU.

Run `python3 -IB tests/engine/measure_orders.py` and `python3 -IB tests/engine/measure_terminals.py`. The orders reached 16 simultaneous admissions, 140 passes and eight expected stops with 843,210 bytes of output in 24.344 s wall and 76.539 s aggregate CPU. Across 72 foreground terminals, 36 uninterrupted and 18 resumed orders passed. The other 18 explicitly ended without a grade. They took 31.181 s wall and 36.787 s aggregate CPU. No real bus, controller or disk was involved.

**27 December · Launcher output.** Repeat the first command with `--inherited-output` to exercise the [launcher handoff](../../WORK_0.9.0.md#27-december-2026-aedt--installed-output-and-order-replay). Each child gets its own two fresh pipes. It retains the existing output descriptors after the test removes permission for a new write open on those pipes. Private preferences and diagnostics are isolated by batch. The parent records each approved identity before allowing any order to proceed. The same independent checker verifies the session, report digest, approved effects, final assessment and charges.

| Trial on [0121bbc5](https://github.com/Julesc013/disktest/commit/0121bbc5a9d6458b81a815c85b45d0cb39633c58) | Elapsed seconds | CPU seconds | Maximum RSS in KiB | Total report and refusal bytes |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 22.526 | 69.400 | 24,404 | 851,146 |
| Inherited output | 21.766 | 66.212 | 24,340 | 851,146 |

Each trial passed 140 admitted orders and refused eight out-of-scope SSD requests. Peak simultaneous admission was 16. The two runs had the same aggregate length. Session identifiers and individual report hashes differ. These measurements use Python 3.12.16, fictional drives and real pipes.

### Task inventory during a direct read

Run `python3 -IB tests/engine/measure_mounts.py` from [de3fecb8](https://github.com/Julesc013/disktest/tree/de3fecb81c802423a9f7f1f2594917df76262b72) as an ordinary user. The simulated Linux provider adds 62 tasks to two existing tasks and gives each task and the observer an identical 128-row mount table. Compare the first 8 MiB read after baseline with one 8 MiB request or eight 1 MiB requests. Both cover the same range. The eight-request shape makes eight firmware observations and 38 use checks.

| Shape | Mount table reads | Parses before and after | Median seconds before and after |
| --- | ---: | ---: | ---: |
| Two tasks, two rows, one request | 30 | 30 → 10 | 0.043 → 0.040 |
| 64 tasks, 128 rows, one request | 650 | 650 → 10 | 0.985 → 0.094 |
| 64 tasks, 128 rows, eight requests | 2,470 | 2,470 → 38 | 2.996 → 0.322 |

The three-run development probe used [4b2c4340](https://github.com/Julesc013/disktest/tree/4b2c4340d205399504c79557a30256facb0217b8) and [1ce38b69](https://github.com/Julesc013/disktest/tree/1ce38b698235f132d5e577ac8df31f6c7d6427aa). In the last row median CPU time was 2.995 and 0.322 seconds. Peak process memory reached 55,268 and 54,724 KiB respectively. Times include checks and an ordinary file transfer under changing concurrent load. They cannot predict drive throughput. The [paired controls](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_linux_view.py) require every fresh read. The only reused result is the contribution of the immediately preceding identical table in the current sweep. A single different first, interior or last entry still exposes a mounted child or rejects an incomplete table. No result survives to the next sweep. The [regression](https://github.com/Julesc013/disktest/tree/f850ca8d9358d502fea790a153d4084c32a82546) first counted 130 parses where two were needed. All 38 focused host, discovery, owner and operator methods passed after correction. The cost of walking every descriptor remains to be measured on the delivered bench.

#### Bounded mount and swap reads

On 26 December 2026 AEDT, the same [private-file exercise](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/measure_mounts.py) ran before, after, after and before the [reader change](https://github.com/Julesc013/disktest/commit/c962e1e3dda6ab42acfd3b3078b375b5c0607ed9). The input was [f105a7af](https://github.com/Julesc013/disktest/tree/f105a7af2e08e4dd559092a437b19890a6841147). Each invocation ran each size three times. These are medians of six observations per revision on the same Python 3.12.16 host. Counts are per transfer, checked for equality across all runs.

| Tasks | Rows | Requests | Sweeps | Mount table reads | Earlier elapsed / CPU ms | Revised elapsed / CPU ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 2 | 1 | 18 | 54 | 64.11 / 64.03 | 52.30 / 52.29 |
| 64 | 128 | 1 | 18 | 1,170 | 163.12 / 162.79 | 125.34 / 125.30 |
| 64 | 128 | 8 | 60 | 3,900 | 545.05 / 543.48 | 432.02 / 431.96 |

For the last row each sweep reads 64 task tables plus the observer. The later checks at dispatch and settlement require more sweeps than the historical table above. Each sweep parsed the identical text once. All eight actual file reads still ran. No timing threshold was calibrated from these medians. The [guest expiry](../../WORK_0.9.0.md#26-december-2026-aedt--bounded-mount-and-swap-reads) remains a separate observation.

The smaller read size limits each request. Peak memory still includes the complete raw and decoded table. In three independent Python 3.12.16 trials at the 8 MiB limit, an ASCII table used 17,807,951 traced bytes with the new reader and 16,778,042 with the old one. A wide-character table reached 51,362,443 and 50,332,534 bytes respectively. The growing buffer adds about 1 MiB at this extreme. These values describe traced Python allocations, not resident memory on the guest.

## First simulated checks

The [virtual shift](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_fairness.py) interleaves eight sessions. Requests are selected from the actual session objects. An external harness withholds selected completions or the opportunity to launch. The long read alone let seven other sessions finish. Combining it with a delayed activity check and an unavailable intent writer let five finish before the clock advanced. Reversing slot order preserved the per-target operations. The simulation establishes independent state and dispatch only. Controller groups, competing leases, kernel events, elapsed time and throughput still need the trials below.

## Audit the reference before changing commands

At [f57a36cc](https://github.com/Julesc013/disktest/tree/f57a36cc15bc15c604267685e5ee5c15dfbd0603), [refresh_partitions](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/execution_flow.py#L1349-L1403) invokes a helper with a 30-second timeout, rediscovers the target and checks health. The subsequent child-view loop is target-specific and bounded by the retry setting. [The builder](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/command_builders.py#L216-L225) selects partprobe or blockdev. [Capability text](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/capabilities.py#L142) mentions udev settle. Text and historical validators cannot establish that a live worker launched that command. Capture actual dispatch before attributing the wait. The [archived SSD case](../rc13/receipts/archive-f57a36cc/reproduction.txt) separately demonstrates a diagnostic gate preventing an independent read.

## Smallest useful record

For each material transition record a monotonic timestamp, session-local target generation, controller group, objective, method, attempt, actor and reason. Give each attempt a queue time, eligibility changes, lease acquisition and release, dispatch, first and last completion, process settlement, persistence, observed on-media state, kernel child state and user-space observation. Link separate observations by ID. Never subtract unrelated boot clocks or assume that all these stages happen in order. Store missing observations as missing. Derive latencies only for observed pairs. Hold a bounded in-memory ring of nearby deltas and retain it on an anomaly. Record no customer payload.

| Earliest divergence | Competing explanation | Decisive comparison and action |
| --- | --- | --- |
| Never eligible despite a current safe route | Recovery keeps selecting a rejected method or reclassifying the same fact | Replay identical facts with different clock ticks and cosmetic messages. Show the unsatisfied predicate. Retire only the unsupported route in that generation. |
| Eligible but no helper starts | Lease, permit, process limit or blocked audit sink | Record owner, resource scope, wait duration and last durable intent. Hold one fake target lease for 14 hours. Only its aliases may be excluded by it. |
| Helper launched and still running | Blocked I/O, shared controller, subprocess pipe or filesystem pressure | Compare command lifetime, stream drain, host pressure, target and sibling completions, resets and link changes. Test delayed output separately from delayed I/O. A signal request does not settle an actor. |
| Media changed, kernel still sees old layout | Notification outstanding, consumer or stale alias | Compare observed child offsets and lengths before and after one permitted targeted refresh. Release any notification-blocking lock before waiting. Do not rewrite a correct label. |
| Kernel already correct, other view stale | Device manager or observer lag | Correlate target event sequence with kernel generation. Inject unrelated events with a healthy target. Require only the view the next method actually needs. |
| All views correct, no principal read | Health, permissions, unresolved actor or stale capability | Preserve the finding and recompute eligibility. A confirmed idle A02 fixture should issue an independent authorised read. The busy twin must wait. |
| One location fails again | Media defect, path fault or shared disturbance | Compare attributable sense data, exact extent, transport and media deltas, adjacent control ranges and an independently approved path. Recurrent host timeouts are insufficient evidence of target failure. |

[udevadm settle](https://man7.org/linux/man-pages/man8/udevadm.8.html) can wait for unrelated events. [Whole-device advisory locks](https://systemd.io/BLOCK_DEVICE_LOCKING/) coordinate cooperating actors. [Linux block statistics](https://docs.kernel.org/6.2/block/stat.html) expose outstanding requests and aggregate time. They cannot identify every command or demonstrate a full udev queue. Treat a missing event and an incomplete monitor as different observations. Deduplicate partitions and paths before aggregating counters.

## Run order and rejection criteria

1. Simulate eight sessions with deterministic ties. Place a 14-hour principal operation in session one. Hold a refresh in two, inject unrelated events in three, stall a diagnostic sink in four and leave five through eight healthy. Repeat each disturbance separately before combining them. At every checkpoint assert exactly which independent dispatch is due. Advance the clock directly to the next due event. Repeat with a continuously noisy descriptor so timer and control handling cannot starve.
2. Reverse arrival order. Change the controller grouping while keeping target identities fixed. Replace one distinct drive with an alias of the busy drive, then swap a new identity onto the old node. The alias must refuse a second writer. The replacement receives zero inherited effects. Drop a notification and demonstrate bounded resampling. Interrupt while waiting, during a write and between completion and its durable record.
3. Exercise eight real processes on disposable ordinary files with process death and delayed reads, writes, output and sync. Check for leaked descriptors, orphaned actors and lock reuse. This tests process isolation only. Keep one-process serial replay as a control. Replay the same observations through display None and all four visible levels. Compare dispatch and fact streams independently of output timing.
4. Only under separate hardware approval, compare one target, eight on one HBA and eight across HBAs. Rotate which slot starts first. Vary read versus write and refresh required versus already correct. Compare event timestamps without changing the hardware mid-trial. Record controller firmware, kernel, tools and path topology. Keep raw records private. Preserve inconclusive trials and censor outstanding durations explicitly.

Reject a design on any unsolicited effect, wrong-device action, duplicate actor, asserted completion from progress, host-only drive FAIL, missing eligible dispatch under the documented fairness rule, unexplained idle gap or cross-target wait on an unrelated long lease. No minimum throughput is implied during an actual shared-controller outage. Publish counts, per-session longest eligible wait, unresolved waits, queue versus execution times, bytes newly confirmed versus repeated, actor peaks, CPU, PSS, host writes and control latency. Report raw small samples before percentiles. Separate time compression from actual overnight qualification.

## Morning review example

A fictional review can read “No drive grade yet. Whole read complete except 4,096 bytes. Read retried 12 times. Two local writes compared successfully. Path errors still rising. Last writer settled. Awaiting alternate path. Next observation in 42 seconds.” Show the actual missing range, current permissions and diagnostic reference in Details. If media failure is already established, replace the opening with FAIL and its rule while retaining the remaining work. If the operator ends the run, record that request independently of the grade. Retrying the gap never clears the other completed ranges.

## Process isolation experiment · 20 December 2026 AEDT

W14-03 and W14-05 · A19, A23, A28 and A29. Reproduce with `python3 -IB docs/0.9.0/rc14/cases/check_workers.py` under an ordinary Linux account. Run from a trusted checkout with temporary space on a disposable host filesystem. The [harness](cases/check_workers.py) accepts no arguments. It creates only private, new regular files. It imports no DiskTest implementation. [Original results](cases/workers.json) came from Python 3.12.16 and 3.13.5 on one development host. Reruns will vary.

One process per file writes 256 address-dependent 4 KiB blocks. The synthetic starting address straddles 2³². Synchronise at half completion, park slot zero, contend on a hard link through a separately opened descriptor, then require every other file to finish before permitting slot zero to continue. Blindly accepting a duplicate writer would fail the check. Verify lock acquisition again after release. Both a reopened worker descriptor and the parent validate contents. In memory, swap neighbouring blocks, change the generation and shorten the final block. The checker must detect all three.

| Processes | Other workers finished before release in each of four trials | Elapsed seconds | Summed child CPU seconds | Largest single child RSS in KiB |
| --- | --- | --- | --- | --- |
| 1 | 0 of 0 | 0.06506–0.14868 | 0.05211–0.10022 | 18,140–18,684 |
| 8 | 7 of 7 | 0.13250–0.25493 | 0.53228–1.31905 | 18,140–18,688 |
| 12 | 11 of 11 | 0.18927–0.28423 | 0.76134–1.49086 | 18,144–18,728 |
| 16 | 15 of 15 | 0.23975–0.32694 | 1.09327–1.81033 | 18,144–18,692 |

Four trials per width combine two interpreters with forward and reverse process creation. Total parent recheck was 155,189,248 bytes, with 444 rejected alterations. Wall time runs from before temporary directory creation through parent recheck. Child CPU and RSS are sampled before sending the result. CPU excludes parent work. RSS is neither PSS nor aggregate memory. The fixed 45-second watchdog bounds a stalled experiment only. These durations include interpreter startup, scheduling, synthetic data creation and cache effects. They do not estimate an HDD or SSD transfer rate.

Separate child exits after intent and after a target change both lacked the final receipt. A healthy child left all three files. The example shows why a missing receipt alone cannot classify a write as absent. It tests process exit, not a power cut, directory durability, a real journal, cache eviction, Linux block device aliases, udev, drive firmware, the replacement executor or release readiness.

## Required escalation from this reference

Run the identical comparator and gated start against the integrated executor. Vary 1, 8, 12 and 16 local sessions, then the approved physical subset. Set an arrival barrier, rotate the long job, invert arrival order, collect asynchronous completions and compare raw dispatch order against the expected eligible set. Include competing terminals that do not cooperate with application locks. Reconcile each target independently. Never infer exclusive custody merely because another participant respects a file lock.

Watch the oldest eligible wait, confirmed progress, p50 and maximum action latency with raw small samples, the longest control delay, pressure, per-job I/O and total memory. Include independent sensors and kernel views where possible. A shared controller incident can legitimately slow every attached path. Reject undocumented lock coupling, idle eligible work, unbounded polling or synthetic PASS from pending work. Keep the isolated harness as a lower-complexity control, not an SLA.

## Append versus SQLite reference · 20 December 2026 AEDT

Run `python3 -IB docs/0.9.0/rc14/cases/compare_journals.py` as an ordinary Linux user in a trusted checkout. Set `TMPDIR` to a disposable filesystem if the default in-memory temporary directory is unsuitable. This uses fresh regular files and no drives or array operations. Per worker, append and SQLite receive the same 24 fictional intent and settlement pairs. The append prototype syncs each frame. The SQLite control commits each typed payload in DELETE mode with synchronous EXTRA. Processes start together, each with its own file. Test widths of 1, 8, 12 and 16 use four shuffled repeats per backend and width. Every completed row is checked by reopening the store.

| Twelve-worker batch | Final file bytes | Logical bytes in write calls | Linux accounted write bytes | Median elapsed |
| --- | ---: | ---: | ---: | ---: |
| Append on workspace filesystem with CPython 3.13.5 | 155,532 | 155,532 | 2,506,752 | 106.36 ms |
| SQLite on same filesystem and interpreter | 245,760 | 10,000,272 | 14,499,840 | 450.41 ms |
| Append on tmpfs with CPython 3.12.16 | 155,532 | 155,532 | 0 | 21.20 ms |
| SQLite on tmpfs with same interpreter | 245,760 | 10,000,272 | 0 | 28.02 ms |

Elapsed time includes process startup, verification and exit. Linux accounted bytes came from the child process counters and cannot measure flash writes or unobserved power-loss behaviour. The workspace filesystem identifies itself as ext2/ext3 family through Linux statfs. The experiment does not identify the backing controller. The two filesystem environments also used different interpreters. Compare each pair on its own. The SQLite reference checks payload equality and sync settings. It does not implement the append prototype's external witnessed-prefix rejection, intent reservation or restoration. Use this measurement to prioritize the append prototype while comparing equivalent crash and long-history semantics.

## Integrated file experiment

20 December 2026 AEDT · [a3278f30](https://github.com/Julesc013/disktest/commit/a3278f3014c9c40d70a5d1256feb4b65b5459b88) · CPython 3.12.16 · `python3 -IB rc14/checks/measure_sessions.py`. Each process owned one new nine-block file, submitted one sample and used a shared cooperative lock directory. Targets alternated 512-byte Write and 4,096-byte Verify. Each worker challenged a duplicate owner, exercised pause and resume, checked the final bytes and reread its decision. One sample receipt was withheld until every sibling finished. In batches wider than one a different worker replaced a failed evidence store. The order column is process creation order. All 74 sessions passed.

| Workers | Order | Peers before release | Batch ms | Sum of worker CPU ms | Largest sampled PSS KiB | Longest control pair µs | Final journal bytes |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Forward | 0 | 201 | 6 | 22,637 | 294 | 11,891 |
| 1 | Reverse | 0 | 249 | 7 | 22,618 | 308 | 11,891 |
| 8 | Forward | 7 | 360 | 99 | 21,139 | 854 | 97,924 |
| 8 | Reverse | 7 | 307 | 99 | 20,848 | 533 | 97,924 |
| 12 | Forward | 11 | 441 | 116 | 20,654 | 468 | 146,888 |
| 12 | Reverse | 11 | 389 | 120 | 20,673 | 479 | 146,888 |
| 16 | Forward | 15 | 544 | 168 | 20,669 | 3,573 | 195,854 |
| 16 | Reverse | 15 | 483 | 159 | 20,674 | 16,076 | 195,854 |

Batch elapsed includes interpreter startup and exit. Per-worker CPU starts inside the worker. Setup means per batch ranged from 1.72 to 2.98 ms. The pause/resume measurement includes two panel renders. Peak process RSS was 26,940 KiB. PSS was sampled at the end of each worker. The 16-worker jobs issued 200 launches per batch. Logical writes totalled 898,978 bytes in each of those batches. The temporary filesystem reported zero backing writes. The 0.19–48.99 ms injected waits and tiny virtual drives cannot estimate sustained throughput, a physical controller deadline or overnight behaviour.

### Storage comparison with common checks

[1272a6d4](https://github.com/Julesc013/disktest/commit/1272a6d4a4ed0c467fa213e0aea57025314bd9e8) updates the [comparison](cases/compare_journals.py) to encode the same frames and check the same historical charge transitions on append and SQLite. Earlier rows above are historical. Each implementation reproduced the six acknowledged prefixes of two uncertain sample writes with later absence and completion. Both rejected missing, corrupt, unconfirmed and foreign evidence. Use the default temporary directory for tmpfs here and set `TMPDIR` to a new private workspace folder for the ext4 run. Each run used 32 shuffled batches across four widths. The following figures are medians of four 12-worker batches per backend and filesystem on CPython 3.12.16.

| Backend | Filesystem | Final bytes | Logical writes | Kernel write bytes | Batch ms |
| --- | --- | ---: | ---: | ---: | ---: |
| Append | ext4 | 194,700 | 194,700 | 2,506,752 | 80.72 |
| SQLite | ext4 | 344,064 | 10,098,576 | 14,598,144 | 443.32 |
| Append | tmpfs | 194,700 | 194,700 | 0 | 20.46 |
| SQLite | tmpfs | 344,064 | 10,098,576 | 0 | 26.67 |

Keep segmented append as the offline implementation. This decision rests on the measured byte costs and equivalent prefix controls for this workload. The SQLite experiment uses separate transactions in DELETE mode with synchronous EXTRA. The experiment does not equate all database recovery guarantees, establish power-cut durability or settle production storage capacity. The retained 14 TB sizing example describes metadata only.

## Supervised file comparison

20 December 2026 AEDT · [6ce5239b](https://github.com/Julesc013/disktest/commit/6ce5239b010c81026757ab28ba84fa14501d2832) · CPython 3.12.16. Run `python3 -IB rc14/checks/measure_sessions.py` with and without `--supervised` from the repository root. Here both used a fresh private `TMPDIR` on ext4. Each batch began in forward and reverse order, one observation per order. The two paths used the same principal bytes, alternating logical sizes, independent expected data, exact journal checks and duplicated lease attempt. The first session withheld a receipt while its peers completed. The supervised case also kept a descendant alive. In every batch with a sibling, the second session recovered a failed settlement sync without rewriting the sample.

| Sessions | Direct elapsed ms, forward / reverse | Supervised elapsed ms, forward / reverse |
| ---: | ---: | ---: |
| 1 | 259 / 272 | 588 / 592 |
| 8 | 527 / 571 | 1,219 / 1,012 |
| 12 | 585 / 577 | 1,278 / 1,282 |
| 16 | 920 / 758 | 1,647 / 1,561 |

| Measurement across 74 sessions | Direct | Supervised |
| --- | ---: | ---: |
| Trial worker CPU seconds | 2.035 | 2.185 |
| Waited child CPU seconds | 0 | 21.921 |
| Largest sampled worker PSS in KiB | 22,773 | 22,771 |
| Largest individual child peak RSS in KiB | No children | 27,956 |
| Journal bytes | 1,057,244 | 1,057,244 |
| Linux process write_bytes | 17,678,336 | 20,086,784 |
| Pause and resume pair in microseconds, observed range | 318–9,870 | 337–2,265 |

One sample and five principal transfers per order produced 444 helper launches and 452 worker or descendant exits inside the helpers. Every sibling finished before the delayed receipt. All 148 runs excluded a second owner and each set recovered six failed syncs. The control measurement includes two model transitions and two 56-column panels before the actual data transfer. It excludes human and terminal delay. The PSS reading is a session sample, and child peak RSS is a maximum, so these numbers cannot be added into a concurrent peak. Linux process counters include staging and filesystem activity and give no physical flash wear measurement.

A separate tmpfs comparison at [0745f629](https://github.com/Julesc013/disktest/commit/0745f6290f22d8110c40635b63c02e5a218cc84d) also passed. Child CPU totalled 20.943 seconds and the kernel write_bytes counter stayed at zero. The experiment provides no physical throughput, device wait or booted host qualification. One fresh interpreter per very small interval has a substantial measured cost. Compare larger bounded work units and retained supervision with the same fault cases before selecting a live provider. Retain the earlier append versus SQLite comparison separately.

## Checkpoint size and transfer buffers · 21 December 2026 AEDT

An independent recheck of [20670698](https://github.com/Julesc013/disktest/commit/20670698c80a897b8c09ea0c227d52792afcef47) separated two controls. The buffer bounds each helper's working I/O. The checkpoint determines the range the scheduler can mark complete at a durable settlement. A larger checkpoint reduces record overhead and increases the extent that may need investigation after an interruption. The experiments do not choose production values.

| Exact file size | Logical unit | One checkpoint per pass | At most 1 MiB per checkpoint |
| --- | --- | --- | --- |
| 2,097,664 bytes | 512 bytes | 16 frames, 9,226 journal bytes | 24 frames, 13,819 journal bytes |
| 2,101,248 bytes | 4,096 bytes | 16 frames, 9,229 journal bytes | 24 frames, 13,810 journal bytes |

Counts include the preview. The worker wrote and compared exactly the principal file size in each case. The final checkpoint included the single remaining logical block. Incomplete receipts withheld PASS. One simulated interruption at 11 TB retried one block. A revised order with insufficient remaining storage was refused before its first mutation.

The separate arithmetic model evaluated a 14,000,000,000,000-byte Verify order on both logical sizes. A 1 GiB checkpoint produced 13,039 ranges per sweep, 26,085 tickets and 52,167 projected records. A 1 MiB checkpoint required 53,405,775 records and exceeded the test store. Across Python 3.12.16 and 3.13.5 the traced incremental peak for the symbolic model was 10,577–13,069 bytes and process peak RSS was 28,184–28,888 KiB. The model did not allocate or transfer 14 TB, write that many journal frames or measure the speed of a disk.

Repeat [the checkpoint cases](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_checkpoints.py) and [streamed file tests](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_streaming.py). Compare deliberate faults with adjacent clean results and record physical costs separately.

## Profiled SAS and storage checks

The independent storage recheck at [c956dba8](https://github.com/Julesc013/disktest/commit/c956dba8c7d4ee977965d83ad14b9338afc1fcc9) covered six reservation, name and custody defects. Per interpreter it passed 63 focused methods and ran 37 concurrent journals across widths 1, 8, 12 and 16. It observed 296 distinct allocations, 3,552 frames, 222 named segments, 2,424,832 bytes reserved and 1,150,935 bytes stored. All 37 duplicates, 428 foreign witnesses and 100 same-length corruptions were refused. Process death after linking preserved the replayable prefix. The 22-file private manifest SHA-256 was `3c91e3f3f2c5ea857330899563b3d9721d608c9ad87f06ed14bc57ceb775395e`.

The independent order recheck at [3fd4a3b6](https://github.com/Julesc013/disktest/commit/3fd4a3b6b6d93e43edfa3fb5171d7fbd50e2933e) ran 57 focused methods on each interpreter. It repeated 25 scenarios on 512-byte tmpfs and 4096-byte ext4 inputs on each interpreter, then ran 16 additional flush cases. It verified 112 journal replays and four expected refusals before dispatch after native evidence damage. Eight transient flush failures recovered after a probe and wait with no data reissue. In eight persistent cases, 24 turns earned no persisted coverage or grade. The 25-file private manifest SHA-256 was `9ba46787f686a6f8a5cd1fc51e971e930427f86acf284eaa384bc14301aa3788`. These scoped reviews on synthetic inputs do not decide G1–G9.

The table records separate commands at 3fd4a3b6. Run each script from [rc14/checks](https://github.com/Julesc013/disktest/tree/3fd4a3b6b6d93e43edfa3fb5171d7fbd50e2933e/rc14/checks) with `python3 -IB` from the repository root. Measurements give elapsed seconds, user plus system CPU seconds and maximum child RSS in KiB. Peak RSS is neither concurrent PSS nor a hardware sizing limit. The temporary installed and terminal fixtures use their own synthetic providers.

| Command | Python 3.12.16 | Python 3.13.5 | Observations per interpreter |
| --- | --- | --- | --- |
| `measure_install.py` | 14.905 / 17.485 / 27,516 | 7.011 / 13.209 / 27,348 | Eight matched reports and operator files. Wrong archive and cross-read refused. Bash, Zsh and Dash. |
| `measure_orders.py` | 27.868 / 96.269 / 22,076 | 20.984 / 76.324 / 22,540 | 140 passes and eight intake stops. |
| `measure_sessions.py` | 3.998 / 20.849 / 30,392 | 3.020 / 16.859 / 29,520 | 74 passes with duplicate checks. |
| `measure_sessions.py --supervised` | 8.662 / 41.163 / 30,400 | 8.012 / 39.017 / 29,556 | 74 passes with supervised file workers. |
| `measure_terminals.py` | 64.296 / 59.971 / 24,500 | 63.638 / 57.909 / 25,356 | 36 uninterrupted passes, 18 resumed passes and 18 ungraded early ends. |
| `measure_delivery.py` | 15.170 / 10.007 / 41,388 | Unrun | Each of source, ZIP, wheel and pyz produced two passes and one intake refusal using temporary packaging inputs. |
