# Software performance measurements

The 0.9 profiler compares the candidate’s **software process overhead** with a reviewed immutable published runtime; RC4 uses RC3. Earlier releases retain their own historical receipts and comparison baselines. It measures fresh Python processes that use the built-in synthetic backend. It does not measure a drive, controller, native storage utility, read/write throughput or the duration of a workshop qualification.

## Run and verify

Use a Linux checkout with the published baseline tag available:

```bash
git fetch origin refs/tags/v0.9.0-rc.3:refs/tags/v0.9.0-rc.3
python3 -B tools/profile_release083.py \
  --output evidence/performance.json \
  --baseline-ref v0.9.0-rc.3 \
  --repeats 10 --apply-gates
python3 -B tools/profile_release083.py --verify evidence/performance.json
```

The profiler itself never fetches code. It resolves the local reference to a reviewed immutable Git commit, reads the complete authored runtime (launcher plus every package member) and verifies its launcher and tree digests against the published identity. Historical monolithic baselines keep their own exact one-member manifests. RC3 is commit `d1015f08dddd9c60c0c54335c12881382d926b56` with complete runtime SHA-256 `839047b8e02327ea827943f752923ccd56972efaacd4f7aab40c9eaf20402e16`. A matching version or launcher alone cannot substitute a modified core. Both complete runtime copies are checked before and after measurement. Capture files and copies are removed; the retained schema-3 JSON records per-member hashes and measured results.

Every measured DiskTest command contains `--simulate`, `--no-log`, `--color never` and `--progress plain`. There is no target argument and no `--doctor` execution. The harness checks the expected exit status, synthetic marker, disposition and relevant coverage text before accepting a sample. The candidate’s output also has to retain its explicit activity/custody and change statements. Each version has its own reviewed output contract; historical fixtures are not rewritten to resemble the new interface. The plan-only case must not execute a synthetic command. Restricted cases also check that the displayed command stream contains no host writer; the release's independent policy and execution tests provide the stronger operation-boundary evidence.

## Cases and sampling

| Case | Software path | Required outcome |
| --- | --- | --- |
| `hdd-default` | Ordinary HDD procedure | PASS and complete full zero-write coverage |
| `ssd-default` | Ordinary SSD procedure | PASS and complete full logical read |
| `restricted-oem` | Restricted unusual-format target | Diagnostics-only transfer; no displayed writer |
| `encrypted-read` | Preserved encrypted layout | Required write evidence remains incomplete; permitted full read completes |
| `plan-only-startup` | Discovery, planning and exact command preview | No test starts |

The default performs one verified warm-up for each source and case, then ten measured repetitions. This is **100 measured fresh processes plus 10 excluded warm-up processes**. Each uses a fresh lightweight resource collector; these additional collector processes are outside the measured wall/CPU/RSS values. Measurements run sequentially; each iteration alternates the baseline/current launch order. A configurable finite timeout bounds each child, and a timed-out child is killed and reaped rather than counted as a successful sample.

## What the numbers mean

| Quantity | Method | Practical boundary |
| --- | --- | --- |
| Wall time, seconds | `perf_counter` around launch through child completion | Includes process startup, program execution, temporary output writes and up to 2 ms of wait polling delay |
| User/system CPU, seconds | That child's Linux `wait4` resource record | Parent profiler CPU and unrelated processes are not added to the child's CPU total |
| Peak resident memory, KiB | That child's Linux `wait4` maximum resident set from a fresh lightweight collector | Includes the child's pre-exec footprint; the collector's current RSS before launch is recorded separately, never subtracted |
| Median and range | Recomputed from all retained samples | Describes this small run; it is not a confidence interval or significance test |
| Current/baseline ratio | Ratio of the two medians | Measures this synthetic software path; it does not predict storage throughput |

The report identifies the actual interpreter, host platform, logical CPU count, host load observations, baseline commit, both source hashes, profiler hash, fixed terminal environment, command arguments and every sample's exit/output receipt. The verifier rejects changed source/tool bytes, inconsistent sample counts, missing validation checks, malformed metrics and summaries that do not match their samples.

Linux child resource accounting includes memory inherited before `exec`. Parsing the runtime in the main profiler can therefore create an artificial common RSS floor for every measured child. The fresh collector avoids inheriting that large parent allocation when it launches DiskTest. A regression test deliberately allocates 64 MiB in the main process and verifies that a trivial measured child does not report that allocation. The measured maximum still includes the small collector footprint present before the DiskTest child executes; it is an operating-system process measurement, not Python heap or allocation attribution.

The `status: passed` field means the source bindings and expected software outcomes held. With `--apply-gates` (required for candidate publication), the median wall time cannot increase by both more than 15% and 25 ms, and peak RSS cannot increase by both more than 10% and 8 MiB. The gate does not discard or retry samples automatically. A passed gate does not mean every path became faster. An exploratory run without the flag makes no performance-budget claim. Added validation and provenance can legitimately consume more CPU or memory. Meaningful optimization requires a repeatable cause and unchanged qualification behavior.

## Limits

These short runs occur on a shared host without CPU affinity, cache isolation or control of unrelated work. Both the raw samples and their ranges must be considered before attributing a timing difference to code. Console output and validation behavior also differ between releases by design.

A real workshop run is dominated by native utilities, media, firmware, transport, queues, controller contention and optional logging. Those effects require the [physical qualification procedure](PHYSICAL_QUALIFICATION.md). Software profiles support maintenance decisions; they do not replace the [support matrix](SUPPORT_MATRIX.md), native disposable-file checks or workshop acceptance.
