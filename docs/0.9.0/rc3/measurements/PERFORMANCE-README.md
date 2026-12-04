# RC3 performance/validation audit receipts

These are observations of immutable RC2 runtime bytes at dev commit
`510379f6a7bea72c06e3ef858600e8952b6e4f15`, prepared on 5 December 2026 AEDT.
They are not RC3 implementation results, physical qualification or a full-suite
rerun. No production runtime/test/tool files were changed. No remote was written.

| Artifact | What it records |
|---|---|
| [performance_probe.py](performance_probe.py) | Exact safe CLI, parser, renderer, build and paired checksum probes; standard library, Python 3.8+ syntax |
| [validation_probe.py](validation_probe.py) | Import phase profile, controlled Runner pipe/signal experiment and selected existing tests |
| [performance-micro.json](performance-micro.json) | Three uninstrumented timings per input, separate deterministic scan counts, exact source/tool/probe identity |
| [performance-cli.json](performance-cli.json) | Fresh Linux child wall/CPU/RSS/output hashes; one warm-up and three samples for each of seven cases |
| [performance-build.json](performance-build.json) | One real build of the base snapshot; Git process counts/times and archive hash/size |
| [performance-checksum.json](performance-checksum.json) | Real builder/verifier rejection with nested `SHA256SUMS`, renamed-file positive control; temporary local commits only |
| [performance-supervision.json](performance-supervision.json) | Real same-session Python worker and normal Runner control loop; in-memory selection of fio parser; one sample per condition |
| [performance-imports.json](performance-imports.json) | Three fresh helper processes: unprofiled compilation and cProfile module execution; attribution only |
| [performance-targeted-tests.json](performance-targeted-tests.json) | 43 existing focused tests, individual outcomes and source/test/tool/fixture hashes; no failures/errors/skips |

The primary [audit report](../audits/PERFORMANCE-AND-VALIDATION.md) explains design
implications, limitations, priorities, compatibility decisions and proposed gates.

## Reproduce

Use an isolated checkout of the audited base with these two probe scripts copied
into this relative directory. A later documentation-only checkout can reproduce
runtime micro/CLI observations, but the package file count and archive hash will
reflect that later commit. Keep the build probe's `archive_source_commit` when
interpreting a rerun. The checksum probe deliberately checks out the fixed base
inside its disposable local clone.

Run one section at a time from the repository root. The shell deadlines below
bound the audit process; these are not production acceptance thresholds.

```sh
timeout 120s python -I -B docs/0.9.0/rc3/measurements/performance_probe.py --section micro --output /tmp/rc3-performance-micro.json
timeout 120s python -I -B docs/0.9.0/rc3/measurements/performance_probe.py --section cli --output /tmp/rc3-performance-cli.json
timeout 60s python -I -B docs/0.9.0/rc3/measurements/performance_probe.py --section build --output /tmp/rc3-performance-build.json
timeout 120s python -I -B docs/0.9.0/rc3/measurements/performance_probe.py --section checksum --output /tmp/rc3-performance-checksum.json
timeout 60s python -I -B docs/0.9.0/rc3/measurements/validation_probe.py --section imports --output /tmp/rc3-performance-imports.json
timeout 60s python -I -B docs/0.9.0/rc3/measurements/validation_probe.py --section supervision --output /tmp/rc3-performance-supervision.json
timeout 120s python -I -B docs/0.9.0/rc3/measurements/validation_probe.py --section tests --output /tmp/rc3-performance-targeted-tests.json
```

For the build probe, tracked files must be clean. Temporary fixture commits are
created and deleted locally by the checksum probe; no remote operation occurs.
Every executable DiskTest CLI invocation contains `--simulate`. Supervision
starts only a controlled Python worker writing synthetic JSON, and sends SIGINT
only to its own probe process so Runner's installed handler can process it.

## Interpretation rules

- Preserve full raw samples; report medians/ranges and deterministic work counts.
  Do not turn these few observations into a portable p99 or a claimed speedup.
- Microbenchmarks exclude import. Instrumentation counts run separately from
  timings. ASCII framing inputs contain one valid bounded document; Unicode,
  malformed and concatenated cases are future acceptance tests plus existing
  focused semantic tests, not all measured by this microbenchmark.
- CLI peak RSS comes from the existing fresh collector. Import-profile RSS and
  profiled execution are a different experiment; the harness preloads modules.
- The supervision fixture overrides only test admission/capture selection. Its
  result does not qualify native fio or an actual drive; timings are single
  samples. Interrupted data remained inadmissible as completion.
- The checksum positive control passed **4,368** checks/8 synthetic CLI runs.
  Neither temporary fixture archive was published or retained as a release.
- Every receipt names the probe hash that produced it. Source hashes and the
  exact input fixture generation are retained; temporary megabyte payloads,
  complete archives and redundant verbose check lists are reproducible and
  intentionally omitted from this compact evidence set.
