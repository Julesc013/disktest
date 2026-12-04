# RC3 audit: performance, compatibility and validation

**Decision:** fix the demonstrated superlinear parser and renderer paths and the
package checksum disagreement before claiming RC3 is polished. Establish explicit
performance and resource budgets alongside the existing correctness evidence.
Do not trade away custody, fresh target checks or independent verification to
reduce CPU time.

**Audit date:** 5 December 2026, Australia/Melbourne (AEDT). Measurements ran on
4 December UTC; exact timestamps are retained in each receipt. **Audited dev
commit:** `510379f6a7bea72c06e3ef858600e8952b6e4f15`. **Runtime:** `0.9.0-rc.2`,
SHA-256 `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.
The measurements bind these bytes, not a moving branch or a future RC3 build.

This report distinguishes **FACT** (source inspection or retained observation),
**INFERENCE** (consequences requiring qualification), and **PROPOSAL** (future
design or acceptance criteria). No runtime, production test or production tool
was edited. No device, native disk command, publication or remote write was
performed. The full suite was not rerun; the targeted result is 43 tests, not a
replacement for the release's full validation.

## 1. Measurements and their limits

Measurements used CPython 3.12.16 on Linux 6.18.64 x86-64/glibc 2.41 in this
workspace. They are local observations, not hardware throughput measurements or
portable latency promises. The CLI probe used the existing Linux `wait4`
collector, a fresh resource-collection process per invocation, `-I -B`, one
warm-up and three serial samples per case. Every executable CLI case included
`--simulate`; scenario runs also disabled persistence. Microbenchmarks used
three unprofiled repetitions, followed by a separate instrumentation run to
count work. Timings and operation counts were not mixed. See the [measurement
index](../measurements/PERFORMANCE-README.md) for reproduction and raw records.

### Current process baseline

| Safe case | Median wall time | Median CPU time | Median peak RSS | Output bytes in first sample |
|---|---:|---:|---:|---:|
| Version | 325 ms | 324 ms | 70,144 KiB | 20 |
| Help | 335 ms | 334 ms | 70,144 KiB | 15,903 |
| Plan only | 355 ms | 353 ms | 70,144 KiB | 11,388 |
| HDD simulation | 530 ms | 529 ms | 70,144 KiB | 16,905 |
| SSD simulation | 570 ms | 568 ms | 70,144 KiB | 18,921 |
| Restricted OEM simulation | 375 ms | 374 ms | 70,144 KiB | 12,009 |
| Encrypted read simulation | 399 ms | 393 ms | 70,144 KiB | 12,478 |

**FACT:** all observed return codes and scenario-specific output contracts
matched; no sample timed out. Peak RSS is process high-water memory, not retained
memory after startup. The collector itself had approximately 15,052 KiB resident
memory before launch. The collector's own running CPU/RSS are not added to the
child measurements. The child's peak RSS can include the lightweight collector's
inherited pre-exec footprint; that footprint is recorded separately and is not
subtracted. [Raw CLI receipt](../measurements/performance-cli.json).

A separate phase-attribution probe measured compilation at 197–424 ms across
three fresh helper processes, median 262 ms. Instrumented module execution was
32–35 ms. Dataclass construction accounted for about 24 ms of cumulative execution
in the first profile. The helper had already imported several standard-library
modules and profiled `exec`; these phase timings and its 80,328–80,332 KiB RSS
must **not** be substituted for normal CLI latency or RSS. They identify source
compilation as a substantial cost worth tracking. Moving `--version` handling
earlier in the same Python file does not eliminate compilation of that file.
[Import profile](../measurements/performance-imports.json).

**PROPOSAL:** retain the single-file/stdlib/Python 3.8 deployment contract. If RC3
uses development modules and a generated single file, measure the generated
artifact itself. Decomposition improves ownership and testing; it does not by
itself remove source-compilation cost. Do not add interpreter-specific bytecode
or a second launcher as an assumed startup optimisation without an explicit
distribution decision and measurements.

## 2. Demonstrated findings

### P1-PERF-01 — fio framing repeatedly scans and decodes an incomplete document

**FACT:** `FioJSONStream.feed` appends to a growing string, calls
`bounded_json_text` on the complete buffer, and attempts `JSONDecoder.raw_decode`
on each fragment. A completed frame then goes through `strict_json_loads`, which
calls the depth scanner again and decodes again. `parse_fio_result` subsequently
parses the retained terminal text again. The strict terminal check is necessary;
the incomplete-frame rescans are not necessary to that contract. [Source:
parser and capture][parser], [strict JSON][strict-json].

| One valid document | 1 KiB fragments: median | One fragment: median | Depth-scanner characters submitted with 1 KiB fragments |
|---|---:|---:|---:|
| 16 KiB | 4.83 ms | 0.89 ms | 155,648 |
| 32 KiB | 18.15 ms | 1.77 ms | 573,440 |
| 64 KiB | 67.35 ms | 3.80 ms | 2,195,456 |
| 128 KiB | 289.10 ms | 7.52 ms | 8,585,216 |
| 256 KiB | 1,024.99 ms | 16.05 ms | 33,947,648 |

**FACT:** the exact scanner-work count is quadratic in document size at fixed
fragment size. For these single-root ASCII documents of `m` fragments of `c`
bytes, it is `c*m*(m+1)/2 + c*m`; the final term is the strict decoder's rescan.
This does not count work inside the JSON decoder or string copies. Both
fragmentations produced identical final documents in the probe. The 2 MiB limit
bounds retained document size, but does not make work per input byte constant.
[Raw microbenchmarks](../measurements/performance-micro.json).

**FACT:** a 2 MiB document in 64 KiB fragments took median 1.323 s in the pure
parser probe; the largest single `feed` across its three samples was 207 ms.
The real supervisor invokes `capture.feed` synchronously while draining pipes;
guard callbacks, deadline decisions and interactive dispatch run in the same
control loop. [Source: Runner loop][runner-loop].

A separate controlled Runner experiment retained normal process, pipe, signal
and cleanup logic, but used the existing test-only same-session Python worker
and selected fio parsing in memory. It observed the following **single samples**:

| Controlled 2 MiB stdout case | End-to-end elapsed | Maximum feed | Maximum interval between observed guard callbacks |
|---|---:|---:|---:|
| Raw capture | 67 ms | 0.21 ms | 4.78 ms |
| fio parser capture | 1,143 ms | 121.21 ms | 121.91 ms |

An interrupt requested at a known 1 MiB parser boundary returned 228 ms later;
the worker stopped, `runner.active` cleared, and `parse_fio_result` rejected the
interrupted output as completion. This is positive evidence for the sampled
cleanup path, **not** a universal cancellation bound, native-fio qualification,
or a demonstration of unsafe completion. [Controlled supervision
receipt](../measurements/performance-supervision.json).

**INFERENCE:** repeated parsing can delay the supervisor's next guard or input
decision while output is arriving. The test establishes that mechanism and one
observed delay, not a failure of a particular configured guard or physical device.

**PROPOSAL:** implement one incremental, bounded framing state machine that
maintains root/depth/string/escape state across fragments. Account for decoded
UTF-8 bytes explicitly, including fragments crossing multibyte boundaries. Feed
each character into framing once; call the existing strict semantic decoder
once for each complete frame. Preserve depth, byte, duplicate-key and nonfinite
number rejection, concatenated snapshots, sticky failure, trailing partial
rejection and the rule that a progress frame never supplies completion. An
immutable parsed terminal result may avoid the last decode only when its source
digest and owned successful terminal observation are bound together; a mutable
cached dict must never become an alternate evidence authority.

### P1-PERF-02 — wrapping a long token repeatedly measures its remaining suffix

**FACT:** `wrap_cells` measures `prefix + word`, clips one row and slices the
remaining word in a loop. `display_cells` walks the input's characters. This
creates quadratic work for a long unbroken token, even when every output row is
short. [Source: cell measurement and wrapping][wrap].

| Unbroken ASCII token, width 80 | Median wall time | Characters submitted to `display_cells` |
|---|---:|---:|
| 4 KiB | 12.34 ms | 111,008 |
| 8 KiB | 47.00 ms | 431,728 |
| 16 KiB | 180.60 ms | 1,702,304 |
| 32 KiB | 698.51 ms | 6,760,048 |
| 64 KiB | 2,798.61 ms | 26,941,856 |

**FACT:** the probe verified exact reconstruction of the ASCII input and every
row's width. **INFERENCE:** long diagnostic tokens or other rendered fields can
make presentation consume significant control-thread CPU. This audit did not
establish that every real field accepts a 64 KiB token, or that this is a
security vulnerability. The pure helper nevertheless has a demonstrated scaling
defect. [Raw microbenchmarks](../measurements/performance-micro.json).

**PROPOSAL:** scan once, maintain the current row's cell width, and use indices
instead of remeasuring the shrinking suffix. Add independent Unicode properties
for combining marks, wide characters, tabs/control escaping, indentation,
narrow widths and long tokens. Specify what happens when a single glyph is wider
than the available row; do not silently drop characters to meet a width assertion.

### P1-TOOL-01 — builder and verifier disagree about nested `SHA256SUMS`

**FACT:** the builder includes committed public files based on their paths.
The verifier accepts a nested `SHA256SUMS` entry in both the release manifest and
root checksum manifest, validates its bytes, then excludes *every* file with
that basename from the set of actual files. It should exclude only the root
manifest itself. [Builder][builder], [verifier][verifier].

The actual builder and verifier were run on two temporary local commits:

| Fixture path; same contents | Builder includes it | Actual verifier result |
|---|---|---|
| `docs/rc3-checksum-fixture/SHA256SUMS` | Yes | Rejects: `Checksum manifest covers every delivered payload file exactly once` |
| `docs/rc3-checksum-fixture/CHECKSUMS.sha256` | Yes | Passes **4,368 checks**, including 8 synthetic CLI runs; 770 checksummed payload files |

The positive-control count is **4,368**, correcting an earlier transposed count
in working correspondence. This is a reproducible package-tool defect, not
evidence that the published RC2 archive is corrupt. The published source's
renamed local receipt avoids the problematic basename. [Raw paired
control](../measurements/performance-checksum.json).

**PROPOSAL:** compare canonical relative paths and exclude exactly the root
`SHA256SUMS`; retain duplicate/path traversal/symlink/hash and exact coverage
rejection. Add builder → extracted package → verifier integration tests for
nested matching basenames, unknown extra files, missing files and tampering.
Independent verification must still derive actual delivered membership from
the archive/filesystem; simply reusing the builder's expected list would hide
the very disagreement the verifier is meant to catch.

### P2-TOOL-02 — package building launches one Git process per public file

**FACT:** `build_release` calls `git cat-file blob` separately for each public
file. One build of the audited dev snapshot contained 768 public payload files,
made 768 `cat-file` subprocess calls and took 3.376 s; those calls accounted for
2.608 s, approximately 77% of this observation. Total Git invocations were 775.
The complete archive was 32,485,763 bytes, containing 32,089,885 payload bytes
before generated manifest/checksum/archive overhead. This is tooling latency,
not an observed runtime or drive-I/O stall. [Builder][builder], [raw
receipt](../measurements/performance-build.json).

**PROPOSAL:** use a bounded `git cat-file --batch` reader against the already
resolved immutable object IDs. Check object type, declared length, framing and
truncation for each result. Stream archive entries through a temporary output
file while calculating hashes instead of simultaneously retaining the entire
payload dict, `BytesIO` archive and final archive bytes. Keep deterministic
ordering, modes, timestamp rounding, source identity, final dirty-state check
and atomic publication. Require byte-for-byte archive equality for the same
commit before adopting either optimisation. Fault-inject truncated, wrong-size
and wrong-type batch responses plus archive-write failure; no partial output may
replace the preceding complete artifact. The one build is not sufficient to
claim a future speedup or peak-memory reduction.

## 3. Additional findings requiring bounded investigation

### P2-PERF-03 — evidence copying and lookup costs need a run-level budget

**FACT:** `EvidenceLedger.publish_completion` copies published completion/range
views and recomputes stage coverage; `_stage_full` revisits retained completion
records. `Runner.observation_record` serialises and hashes native streams;
recording retains independent snapshots, and `annotate_observation` searches the
observation list by ID. These costs scale with accumulated records and record
size. [Ledger][ledger], [observation ownership][observations].

**FACT:** important limits already exist: default command capture is 16 MiB per
stream; fio's retained document limit is at most 2 MiB; the pre-persistence log
buffer has 4 MiB/4,096-record limits; recovery documents/record enumeration and
qualification export also have explicit bounds. `EvidenceLog.write` marks and
clears an overflowing prelude instead of silently growing forever. It would be
incorrect to describe this runtime as having no resource limits. [Capture][parser],
[Runner defaults][runner-defaults], [log bounds][log-bounds],
[prelude overflow][log-write], [recovery][recovery].

**INFERENCE:** per-record limits do not alone establish a whole-invocation
memory/CPU bound. Repeated observations, findings and published copies deserve a
long-session test. This audit did not demonstrate an unbounded leak or quantify
the maximum record count of every workflow.

**PROPOSAL:** retain immutable owned command/evidence records indexed by stable
ID; compute canonical hashes when an owned record is sealed, and derive mutable
presentation/export views separately. Maintain incremental interval coverage
only after proving equivalence to the existing union calculation. Define limits
for retained raw bytes, observations, events, findings and export size, together
with a cause-specific failure result when a limit is reached. Never discard
proof needed for an existing conclusion or silently truncate the audit to keep
running. Opt-in durable logging is not permission to create hidden files.

### P2-PERF-04 — presentation work has repeated environment and width queries

**FACT:** `_begin_output` refreshes terminal state and closes/finishes presentation
regions; `text` sanitises, measures and may wrap output, and `_emit` flushes
writes. Several formatters revisit cell widths. Existing progress paths already
throttle some rendering, so this is not a claim that all output is unthrottled.
[UI implementation][ui], [progress loop][runner-loop].

**PROPOSAL:** cache a presentation snapshot by terminal-resize/input generation,
precompute cell widths once per rendered item, and batch complete semantic
records where prompt visibility and output-failure detection remain intact.
Benchmark `readable`, `normal`, `native` and `debug`, redirected and PTY output,
with/without opt-in persistence. Preserve full debug audit records even when
display projections are compact. Never apply a presentation cache to current
target identity, ownership, geometry, external activity or fresh guard evidence.

### P2-TOOL-03 — development tooling has duplicated metadata and capture contracts

**FACT:** version extraction exists in `build_release.release_version`,
`profile_release083.literal_version`, `validate_cli08.runtime_metadata` and
`qualify_software083.literal_version`, with overlapping but different validation.
`capture_startup` imports a prior-generation test capture implementation and
rebinds its prompt recogniser/global pattern. The capture chain reaches
`generate_previews_07` and `generate_mock_buffers`; prompt wording and control
footers therefore have multiple consumers. [Metadata extraction][metadata],
[qualification metadata][qualification-metadata], [version validation][profiler],
[capture adapter][captures], [capture rebinding][capture-rebinding].

**PROPOSAL:** introduce a small development-only library for strict literal
runtime identity, canonical relative paths, hashing and transcript framing.
Move reusable PTY/runtime fixtures into `tests/support` and capture utilities
into a named tooling package. Pass current/historical prompt profiles explicitly,
with a pinned historical profile kept immutable. Avoid rebinding module globals.
Keep terminal evidence derived from actual PTY bytes and keep source/rendered
artifact provenance checks. Do not replace the independent visual/behavioural
oracle with the runtime's own rendering function.

The publisher already revalidates source-bound receipts, rebuilds an expected
archive and checks immutable draft/assets and remote state. Repeated checks at
different trust boundaries are intentional. Share pure parsing/normalisation
code where appropriate; retain independent membership, hash, source identity,
outcome and remote-state assertions. Re-read files/remote state at the mutation
boundary; a cached preflight result is not continuing authority. [Assembly][assembly],
[publisher][publisher].

## 4. Compatibility: decide by contract, not by the word “legacy”

| Existing behaviour | RC3 decision | Reason and test obligation |
|---|---|---|
| Python 3.8, standard library, one deployable Python file | Preserve unless an explicit product decision changes support | This is the repository contract and current 3.8/3.12/3.15 CI matrix. A newer-language rewrite is not a cleanup of unused code. |
| Shared older/newer ownership lock namespace | Preserve | Older and newer running versions must still contend for the same target. Renaming a lock can weaken exclusion. |
| Evidence-triggered native-tool syntax alternatives | Keep finite, allowlisted adapters | Tool-version compatibility is operational capability; the original failure and all causes must remain visible, retries bounded and read-only where specified. |
| Recovery selections from 0.8.5 | Decide and document supported migration window | These are selections only; prior approvals/completion do not migrate. Use explicit schema adapters or reject with a clear route to a fresh setup. |
| RC1 → RC2 special-case condition | Replace with a reviewed RC3 migration table if RC3 admits prior records | The current exception deliberately only applies while `VERSION == 0.9.0-rc.2`; merely changing VERSION will reject those records. Defaulting all older records to acceptance would be unsafe. |
| `legacy_outcome_disposition` and text-based compatibility callers | Candidate for retirement after caller inventory | Executed procedures already establish canonical assessment. Update fixtures/callers first and require missing canonical state to fail visibly; do not accidentally interpret arbitrary prose as completion. |
| Old test filenames and pinned historical gallery | Reorganise current helpers; retain historical oracles as history | A version in a filename is not proof that its invariant or fixture is obsolete. Historical artifacts remain labelled and source-bound. |

Sources: [repository guidance][guidance], [CI matrix][ci], [ownership][ownership],
[native compatibility adapter][native-compat], [recovery admission][recovery],
[outcome adapter][outcome], [capture profile][captures]. No external support/EOL
claim is used here; Python 3.8 is a project compatibility requirement.

## 5. Test quality, gaps and the RC3 verification design

### What the current tests already do well

The suite recorder hashes runtime/test/tool/fixture inputs and records individual
method outcomes, including failed or skipped subtests; later parent success
cannot erase a subtest failure. The profiler isolates child resource accounting
and tests that isolation. Existing fio tests cover every small chunk boundary,
trailing partials, strict duplicate/nonfinite/nesting rejection, oversize input,
and interrupted/timeout/nonzero/skipped/truncated completion rejection. Package
tests verify deterministic bytes, Git provenance, modes, dirty-source rejection,
symlink/submodule rejection and payload selection. These are useful safety and
provenance properties, not merely a large test count. [Suite recorder][suite],
[parser tests][parser-tests], [strict tests][strict-tests], [performance tests][performance-tests],
[package tests][package-tests].

**Fresh targeted result:** 43 tests across `FioFramesTests`,
`StrictEvidenceTests`, `ProfileBoundaryTests` and `ReleasePackagingTests` passed,
with no failures, errors or skips. Runtime/test/tool/fixture hashes remained
unchanged. The additional actual builder/verifier filename control found a
contract gap that these existing packaging tests do not cover. [Targeted
receipt](../measurements/performance-targeted-tests.json).

### What “green” does not establish

The current profiler explicitly requires `performance_gate_applied` to be
`False`. Its receipt validator checks exact source, immutable 0.8.5 baseline,
cases, correctness and accounting; no latency, memory or scaling threshold is a
release gate. The CI performance job therefore supplies trustworthy
observations, not proof of absence of a performance regression. [Profiler
contract][profiler-gate], [CI][ci]. Comparing RC3 only with 0.8.5 also mixes the cost of
new functionality with refactoring changes. Retain that historical comparison,
but add immutable RC2 as the immediate engineering baseline.

Many current tests reuse a shared `dc` loaded by `test_foundation`; a static
search found 74 `from test_foundation import` lines. This is useful reuse, but
means test order/global state restoration deserves explicit tests. An order
dependency was **not** demonstrated in this audit. Source hashing catches file
changes, not all in-memory fixture contamination. [Fixture root][foundation],
[UI fixture imports][ui-tests].

The reviewed CI workflow does not configure branch coverage, property-testing
or mutation-testing tools. That does not mean the tests lack meaningful
properties: the chunk-boundary loop is already one. RC3 should measure whether
the dangerous transitions are tested and whether tests detect injected defects;
do not prescribe a tool or coverage percentage as a substitute for that evidence.

### Proposed acceptance matrix

All numeric limits below are **PROPOSALS**, not observed guarantees. Establish
the controlled reference environment in the first RC3 implementation commit;
store its hardware/interpreter/source identity and baseline distributions.

| Area | Acceptance evidence | Stop/review condition |
|---|---|---|
| fio framing complexity | Deterministic scanner work grows linearly with bytes, regardless of tested fragmentation; at most 4 input-character visits per byte for framing/depth accounting, excluding semantic decoder internals | Any quadratic count; input interpreted differently after partitioning |
| Parser correctness | Exhaustive split positions for small frames; seeded random partitions for escaped/multibyte, concatenated, malformed and boundary-sized frames; compare independently with strict one-shot expected objects | Duplicate/nonfinite/depth/size/trailing-partial rejection changes; early snapshot gains coverage |
| Wrapping complexity | Linear character visits; long-token corpus through 64 KiB and widths 1–160; exact ordered character preservation under the documented whitespace/indent contract | Lost/reordered text, control injection, unbounded row growth or quadratic visits |
| Supervisor responsiveness | Reference-host full-size framed output, simultaneous stdout/stderr, signal, terminal disappearance and output/log failure; provisional p99 guard-dispatch gap at most 50 ms and maximum 100 ms over at least 100 measured opportunities | Missed deadline/stop, worker survives released ownership, or budget exceeded; investigate scheduler noise separately |
| Normal process baseline | RC2/RC3 alternating processes, at least 10 repeats plus warm-ups; compare median and tail CPU/wall/RSS per interpreter | Provisional review trigger: wall regression over both 15% and 25 ms, or RSS over both 10% and 8 MiB; do not silently waive by broadening a limit |
| Long sessions and resource bounds | 10/100/1,000 controlled observations plus repeated progress frames; report retained bytes/counts, peak RSS and CPU per added record; exercise configured budget exhaustion | Superlinear retention/work without justification; missing/false evidence after budget exhaustion |
| Evidence-store refactor | Differential exact ranges, findings, assessment, effects, custody, approvals and exit status; attempts to mutate every exposed view must not alter sealed authority | Reference and candidate disagree except an explicitly reviewed bug correction |
| Package path contract | Actual builder/extractor/verifier matrix with nested checksum names, extra/missing files, bad modes/links and duplicate/path-traversal entries | Known-good package rejected or malformed package accepted |
| Build optimisation | Identical archive bytes for the same commit; bounded per-object reader; wrong-size/type/truncated-response and write-failure injection; record process count, elapsed and peak RSS at 100/1,000/10,000 fixture files | Any nondeterminism, unbounded read, changed payload, weakened provenance or partial output replacing the prior artifact |
| Tests and debug | Fixed-seed order permutation and isolated-process runs; fault injection at domain transitions; full-debug event accounting at every terminal/input/output mode | Hidden shared-state dependency, swallowed original failure, missing debug cause or duplicated operator decision |

Use deterministic model/property checks as the main complexity gates. Timing
thresholds need a documented retry/review policy on shared CI because scheduling
noise can exceed small budgets. Do not rerun until green, discard slow samples
without a declared rule, or change acceptance criteria after seeing the result.
For selected safety transitions, mutation tests should prove that removal of
identity, ownership, range, stop or completion checks is detected; keep mutation
execution in the offline synthetic harness, never against devices.

## 6. Dependency order and recoverable implementation commits

1. **Freeze contracts and baseline.** Commit reviewed RC3 design, immutable RC2
   source identity, case inventory, performance methodology and a recovery work
   log. Name which adapters stay, which retire, and which evidence is physical.
2. **Add failing integration/scaling controls.** Land the nested filename
   builder/verifier case, deterministic parser/wrapper work checks, and real
   controlled supervisor deadline/signal workloads. Retain existing negative
   controls and independent expected results.
3. **Correct checksum membership.** Small isolated production-tool change;
   require both nested-name positive and missing/extra/tampered negative controls.
4. **Replace framing, then wrapping, in separate commits.** Preserve terminal
   evidence admission. Run relevant focused semantic tests and performance
   comparisons after each change; only then integrate both with the supervisor.
5. **Consolidate evidence storage and presentation after contracts stabilise.**
   Introduce immutable owned records, indexes and derived views behind existing
   boundary interfaces; migrate one caller family per commit. Only cache facts
   whose validity lifetime is explicit. Budget exhaustion must be a first-class
   result, not a broad exception swallowed by a callback.
6. **Extract development fixtures and strict tooling helpers.** Remove shared
   mutable capture globals and align metadata contracts while keeping oracle
   independence. Preserve a pinned historical capture adapter. Batch Git object
   reads and stream packaging only after reproducible-byte tests are in place.
7. **Run integrated release validation on final committed bytes.** Repeat the
   existing Python matrix, synthetic scenarios, disposable-file native tests,
   qualification mapping and archive verification. Add the new scaling,
   supervisor, resource and property cases. Regenerate actual images/tutorial
   samples after output stabilises, then bind captures and release receipts to
   those exact bytes. Publish a new candidate only when its gates pass.

Each commit should state problem, new contract/behaviour, retained invariants,
exact validation commands/results, unresolved limitations and next safe step.
Update a durable progress document with the last verified commit and any failing
probe. Keep intermediate source, evidence and release identities distinct so a
recovered chat can tell whether a receipt applies to the current checkout.

### Physical qualification remains separate

Synthetic parser/CLI tests cannot establish drive throughput, write persistence,
controller reset behaviour, firmware state, thermal behaviour or operator
usability on physical equipment. Disposable regular-file tests qualify the
tested software/native-tool interaction only. Preserve the project's explicit
physical and operator checklist and outstanding qualifications. Never turn a
faster software result, a larger test count or a clean screenshot into hardware
qualification. This audit recommends **no** change to those claim boundaries.

[parser]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L4485-L4622
[strict-json]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L6455-L6508
[runner-loop]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L5990-L6148
[wrap]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L3114-L3162
[builder]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/build_release.py#L45-L168
[verifier]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/verify_release08.py#L175-L217
[ledger]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L541-L625
[observations]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L5107-L5185
[runner-defaults]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L5039-L5092
[log-bounds]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L1581-L1625
[log-write]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L1963-L1989
[recovery]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L2198-L2329
[ui]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L3621-L3815
[metadata]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/validate_cli08.py#L78-L104
[qualification-metadata]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/qualify_software083.py#L30-L38
[profiler]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/profile_release083.py#L58-L96
[profiler-gate]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/profile_release083.py#L265-L294
[captures]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/capture_startup.py#L23-L125
[capture-rebinding]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/capture_startup.py#L547-L566
[assembly]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/assemble_validation.py#L164-L221
[publisher]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tools/publish_release.py#L89-L146
[guidance]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/AGENTS.md
[ci]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/.github/workflows/ci.yml#L20-L67
[ownership]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L6335-L6401
[native-compat]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L4403-L4482
[outcome]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/disktest.py#L509-L539
[suite]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/run_suite_08.py#L21-L171
[parser-tests]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/test_runner_07.py#L404-L459
[strict-tests]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/test_core_hardening.py#L17-L87
[performance-tests]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/test_performance_tooling_083.py#L19-L123
[package-tests]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/test_release_packaging_082.py#L21-L156
[foundation]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/test_foundation.py#L22-L26
[ui-tests]: https://github.com/Julesc013/disktest/blob/510379f6a7bea72c06e3ef858600e8952b6e4f15/tests/test_ui_09.py#L21-L22
