# Software performance measurements

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [current measurements](0.9.0/rc14/BENCH.md).

The profiler compares **software process overhead** with the reviewed immutable previous runtime; the current baseline comes from the qualification matrix. Earlier releases retain their own historical receipts and comparison baselines. It measures fresh Python processes that use the built-in synthetic backend. It does not measure a drive, controller, native storage utility, read/write throughput or the duration of a workshop qualification.

## Run and verify

Use a Linux checkout with the published baseline tag available:

```bash
baseline=$(python3 -B tools/validation_lanes.py --baseline)
git fetch origin "refs/tags/$baseline:refs/tags/$baseline"
python3 -B tools/profile_release083.py \
  --output evidence/performance.json \
  --baseline-ref "$baseline" \
  --repeats 10 --apply-gates
python3 -B tools/profile_release083.py --verify evidence/performance.json
```

The profiler itself never fetches code. It resolves the local reference to a reviewed immutable Git commit, reads the complete authored runtime (launcher plus every package member) and verifies its launcher and tree digests against the published identity. Historical monolithic baselines keep their own exact one-member manifests. The approved baseline tag, exact commit and complete runtime SHA-256 appear in the qualification receipt; historic baseline identities remain immutable. A matching version or launcher alone cannot substitute a modified core. Both complete runtime copies are checked before and after measurement. Capture files and copies are removed; the retained schema-3 JSON records per-member hashes and measured results.

Every measured DiskTest command contains `--simulate`, `--no-log`, `--color never` and `--progress plain`. There is no target argument and no `--doctor` execution. The harness checks the expected exit status, synthetic marker, disposition and relevant coverage text before accepting a sample. The candidate’s output also has to retain its explicit activity/custody and change statements. Each version has its own reviewed output contract; historical fixtures are not rewritten to resemble the new interface. The plan-only case must not execute a synthetic command. Restricted cases also check that the displayed command stream contains no host writer; the release's independent policy and execution tests provide the stronger operation-boundary evidence.

## Cases and sampling

| Case | Software path | Required outcome |
| --- | --- | --- |
| `hdd-default` | Ordinary HDD procedure | PASS and complete full zero-write coverage |
| `ssd-default` | Ordinary SSD procedure | PASS and complete full logical read |
| `restricted-oem` | Restricted unusual-format target | Diagnostics-only STOP; no displayed writer |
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

## What blocks a candidate

The applied profile requires at least ten paired measurements per case, correct software outcomes and independently recomputed summaries. Every sample is retained. An exploratory run without `--apply-gates` makes no budget claim.

| Median increase over the baseline | RC10 decision |
| --- | --- |
| Plan-only startup, restricted OEM or an unrecognized case | Fail above both 15% and 25 ms. |
| Complete HDD, SSD or encrypted read workflow | Record every crossing of 15% and 25 ms. Fail above both 15% and 250 ms. |
| Peak RSS for any case | Fail above both 10% and 8 MiB. |

These are engineering thresholds. A simulated procedure compresses an entire job, including durable journal and state writes, into one short process. The quarter-second allowance is for that whole job. It does not describe time to first response or permit slower controls. The interrupt suite separately checks the quarter-second control wait, and worker, cancellation and shutdown deadlines are unchanged. The profiler rechecks the selected rules and observations against the exact runtime and samples. Earlier measurements retain their original disposition. The [7404865 SSD result](https://github.com/Julesc013/disktest/actions/runs/48984647912/job/150665311986) failed the prior rule and is an example of the distinction, not a passing receipt for later code.

## Rechecking evidence storage

In the [14 December hosted comparison](https://github.com/Julesc013/disktest/actions/runs/49199375870/job/151353269843) the default SSD workflow rose from 1.359942 s to 1.611245 s. The difference exceeded the 250 ms allowance by 1.303 ms. That failed measurement remains part of the record. The local comparison on the same source passed. All other hosted timing cases stayed within their applicable limits.

At a simulated checkpoint the selected device has no physical backing to query. The isolated writer can recheck its own held file, current path and directory before the separate synchronization request. The parent still requires both replies and supervises timeouts and cancellation. A physical job retains its independently supervised live check with the current selected device. Target selection is unchanged. The [checkpoint regressions](../tests/test_journal_checkpoint.py) cover repeated admission, file replacement, lost directory approval and blocked verification.

## Limits

These short runs occur on a shared host without CPU affinity, cache isolation or control of unrelated work. Both the raw samples and their ranges must be considered before attributing a timing difference to code. Console output and validation behavior also differ between releases by design.

A real workshop run is dominated by native utilities, media, firmware, transport, queues, controller contention and optional logging. Those effects require the [physical qualification procedure](PHYSICAL_QUALIFICATION.md). Software profiles support maintenance decisions; they do not replace the [support matrix](SUPPORT_MATRIX.md), native disposable-file checks or workshop acceptance.
