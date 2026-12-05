# RC3 validation matrix and release gates

**Historical record — [amendment 02](amendment-02/README.md) is active.**
Resume from its [handoff](amendment-02/HANDOFF.md) and
[plan](amendment-02/PLAN.md), beginning **A-WP-00/A-WP-01**.
The current contract is default-on logging with **none, concise, normal, verbose,
debug** choices: debug in 0.9, verbose in 1.0, independent of display.
**0.9 and 1.0 are Linux-only; non-Linux work is deferred to 2.0.** Retain
**Python 3.8** unless a necessary change has a specific, justified compatibility
cost. Earlier conflicting recommendations below, including opt-in logs,
mandatory Windows work and F00/F01 entry, are historical. Source findings,
measurements and immutable identities retain their original scope.

**Historical follow-up integration:** [PLAN.md §3](followup/PLAN.md#3-acceptance-additions-and-replacements)
added FG01–FG14 and replaced earlier output/build/resource assumptions. Its
[work-package crosswalk](followup/PLAN.md#4-crosswalk-to-all-original-packages)
and the original package numbers below identify historical owners. Use the
[amendment 02 plan](amendment-02/PLAN.md) for current gates and sequencing.

Status: **proposed acceptance contract**, 5 December 2026 AEDT. Existing audit
results are listed in [REPORT.md](REPORT.md); this matrix does not claim an RC3
implementation has passed. The historical work-package detail remains in
[IMPLEMENTATION-PLAN.md](IMPLEMENTATION-PLAN.md).

## 1. Evidence rules

Every receipt identifies source commit and runtime hash, interpreter/platform,
test/tool/fixture/generator hashes, exact invocation, individual outcomes,
failures/skips/unavailable prerequisites and whether relevant inputs changed.
Bind measurements to the artifact actually executed. Preserve the raw samples
and explicitly distinguish synthetic, replay, disposable-file, physical-device
and unassisted-operator observations.

Use the existing exact-source suite recorder and release assembler; extend their
schemas explicitly where new evidence is needed. A later parent pass cannot erase
a failing subtest. Missing prerequisites are unavailable evidence, not passing
evidence. A documentation audit, static grammar check or mocked runner cannot
substitute for actual interpreter/native-process execution.

For each corrected defect retain a minimal old-behavior witness, an assertion
for intended new behavior, a valid positive control and the relevant failure
boundary. Expected output comes from independently stated contracts; do not ask
the implementation under test to generate its own expected result.

## 2. Boundary and property matrix

| Gate | Required cases / independent assertion | Work packages |
| --- | --- | --- |
| V01: scalar and relational settings | Every registered setting/parameter through CLI, editor, preferences, recovery and canonical construction; exact valid boundaries; invalid choice/type; bool-as-number; NaN/infinity; integer precision; automatic/off/zero; per-step inheritance and cross-field relations | 01, 02, 05 |
| V02: ownership and invalidation | Mutate every exposed operation/nested view without changing parent/authority; material edits invalidate correct bindings; display edits preserve documented behavior; fresh target/session resets; no restored approval/coverage | 02, 05 |
| V03: policy/catalog completeness | Every definition/reference resolves; dependency DAG; unknown executable key rejects; HPE/restricted-route output agrees with evaluated rules; selected/required/blocked/unsupported stay distinct; prose changes cannot grant permission | 02, 07 |
| V04: preview/binding/effects | Compare evaluated preview and runtime argv/effects/ranges/conditions; pinned descriptor/scratch binding remains current; malformed argv, wrong target, broadened range and unexpected backend independently reject | 07, 08 |
| V05: evidence and mixed causes | Exact interval union and persistence ordering; no progress/timeout/interrupted/truncated output earns completion; changed target epoch, stale/cross-command result and mutable view reject; capability+transport/media causes stay distinct; follow-up closes only supported causes | 07, 08 |
| V06: recovery accounting | Auto/Ask/Stop and exhausted route/shared limits; pre-dispatch refusal; before-launch guard failure; output failure after dispatch; failed spawn; post-launch error; nested safety observation; equivalent syntax cycle; cross-invocation route forgery | 08, 09 |
| V07: control and custody | Repeated Ctrl+C, queued/pasted input, fresh prompt generation, declined quit, late signal during resume, latched stop precedence, terminal EOF, observer timeout, changed target/session, actual worker/custody settlement and exactly-one terminal accounting | 03, 08 |
| V08: internal faults and finalizers | Inject before launch, during supervision, after terminal evidence, during assessment, at each close/checkpoint/summary and during rendering; preserve original/secondary causes; no ordinary optional investigation after an unclassified internal defect; independent eligible finalizers attempted; no numeric-FD retry after ambiguous close | 03 |
| V09: complete events and bytes | Follow-up FG01–FG05: compare independently generated original observations/bytes, including cleanup drains, against immutable event/chunk identities; complete-sink parity and exact offsets/counts/digests; bounded UI caches separate from full history; no event grants authority | F04 |
| V10: modes and delivery failures | Follow-up FG03–FG07: concise/normal/verbose/debug; independent verbose/debug complete logs and logging off; strict machine stdout and separate human channel; slow/full/broken stdout/stderr/logs; early/late capture; no duplicate bodies; required-stop versus optional-detach | F04, F05 |
| V11: completed fact versus projection | Inject serialization/write failure after a validated terminal/ledger transition: canonical coverage, finding closure and drive assessment unchanged; delivery/internal-session failure explicit; affected sink's future-work policy still applies | 03, 06 |
| V12: compatibility | Known RC2/RC1/0.8.5 schema/semantics decisions; unknown future version rejects; no prior authority/offsets/budgets; retained native fallbacks/legacy lock contention; removed adapter has no production consumer | 09 |
| V13: source/build equivalence | Follow-up FG08: ordinary modules/package/selected `.pyz` have equivalent contracts; portable worker relaunch; actual supported interpreters; deterministic bytes and complete authored-input provenance; extracted artifact executes with declared dependencies | F00, F03, F06 |
| V14: package and installation | Actual builder→extractor→verifier with nested checksum name, extra/missing/tampered files, mode/link/path/duplicate failures; immutable Git bytes; malformed batch output and interrupted archive writes preserve prior artifact; extracted installer/runtime smoke checks | 02, 04, 12 |
| V15: fixture independence | Current helpers in explicit support modules; fixed-seed test-order permutations and isolated-process controls; globals restored; historical capture profile pinned; selected guard-removal mutations are caught by independent synthetic assertions | 09 |
| V16: operator output | Real emitted prompt/menu order, full choice set, bracketed default, no duplicated option recital; all verbosity/step/failure screens; current source-bound PTY buffers and regenerated images manually inspected and automatically verified | 11 |

Use seeded generative/property loops with recorded seeds where they reveal a
boundary more effectively than enumerated examples. A third-party property,
coverage or mutation tool is an optional development choice, not a runtime
dependency. Measure dangerous transition coverage and whether relevant injected
defects are detected; do not substitute an arbitrary coverage percentage or
test-method count for those properties.

Native supervision tests must include actual controlled processes and the
existing disposable-file native harness where applicable. A pure state reducer
can prove transition logic under its inputs; it cannot prove that Linux workers
actually exited or that a physical device persisted writes.

## 3. Performance and resource gates

The current measured baselines and their scope are in the
[performance audit](audits/PERFORMANCE-AND-VALIDATION.md). These limits are
**proposed targets**, not guarantees observed in RC2 and not evidence that an
unimplemented RC3 meets them. Adopt or revise them with an explicit rationale
after reference-host calibration in WP-04, before judging a candidate. Do not
silently move a limit after seeing a failed result.

| Gate | Proposed target and method | Interpretation |
| --- | --- | --- |
| P01: JSON framing work | Framing/depth instrumentation no more than 4 character visits per incoming byte over the ASCII corpus; linear bound across every tested fragmentation; UTF-8 byte cap remains 2 MiB; semantic decoder work counted separately | Deterministic complexity gate; test complete/partial/malformed, escaped strings, Unicode, maximum depth, concatenated frames and EOF |
| P02: wrapping work | Proposed counted-work bound ≤8 × (input characters + emitted indentation characters) +64 setup visits for the 4–64 KiB corpus and widths 1–160; review the fixed coefficients against the actual algorithm before adoption; ≤2.5× doubling is only a supplementary scaling smoke check | Preserve ordered text under documented whitespace rules, Unicode cells, wide-glyph overflow, indentation and exact-command exceptions; no timing-only pass |
| P03: supervisor response | On named reference workers, provisional guard-dispatch p99 ≤50 ms and maximum ≤100 ms across at least 100 measured opportunities during full-size stdout/stderr parsing and control requests | Report raw gaps, workload and scheduling context; not a universal OS/cancellation guarantee; never release unresolved custody to meet a latency target |
| P04: process baseline | At least 10 alternating RC2/RC3 samples per case/interpreter plus declared warm-ups; review trigger when median wall time worsens by both >15% and >25 ms, or median peak RSS by both >10% and >8 MiB | Separate startup compilation, steady processing, native I/O waits and output volume; unavailable measurements remain unavailable |
| P05: long invocation | Follow-up FG01–FG05: increasing original observations and growing complete journal; enforce named RAM/queue/parser/UI budgets, never intentional total-history truncation; truthful sink failure and completeness | Record byte/event counts, CPU, peak RSS, throughput and control latency; no hidden spool when logging is off |
| P06: package build | 100/1,000/10,000 fixture files; bounded batch reads, process count, elapsed time and peak RSS; identical archive bytes for the same source | Tooling opportunity; fault/atomicity correctness is mandatory even if faster |

Include adversarial bounded document shapes: many tiny keys/objects/array
elements, maximum permitted nesting and repeated snapshots, alongside large
strings. The current padding-string benchmark does not establish decoded-object
memory or CPU bounds for those shapes. Measure those costs before accepting a
parser/resource budget.

For P01, UTF-8 bytes and decoded characters must remain separately named in the
receipt. Framing counters are instrumentation for the algorithm, not elapsed-time
measurements; collect uninstrumented timing samples separately. For P02, define
the counted operations and fixed overhead in the probe rather than subtracting
an arbitrary amount to obtain a desired ratio. A doubling ratio alone does not
prove linear work: an N log N algorithm can pass it. Retain source-level bounded
visit reasoning and the adopted absolute c·N+c₀ work budget.

P03's few-sample quantile has limited statistical precision. Retain at least
100 opportunities, the maximum and the complete distribution; use more samples
when qualifying the actual deadline contract. A shared CI host needs a declared
noise/retry rule established before the run. Retain all attempts, never rerun
until green or discard inconvenient samples. Deterministic complexity/resource
failures cannot be waived as scheduler noise.

The applied gate status is explicit in each receipt: not configured, unavailable,
passed or failed. Historical receipts whose `performance_gate_applied` is false
remain historical measurements. A new applied budget must be represented by a
new, validated schema/contract rather than reinterpreting old data.

## 4. Qualification layers and release exit

| Layer | What it establishes | What remains outside it |
| --- | --- | --- |
| Static/contract and focused synthetic tests | Schema completeness, logic, bounds, known fault handling and independent property assertions | Actual OS/device behavior not exercised |
| Controlled native process / disposable regular file | Tested process custody, pipe/signal/native-tool interaction and file effects on that host | Physical media, firmware, controller, sector/persistence behavior |
| Actual selected-interpreter/OS matrix and full CLI suite | F00/FD09 defines supported runtimes and any explicit legacy lane; FG08–FG13 require exact candidate execution | Unexercised hosts/hardware are not qualified by fixtures or import success |
| PTY/buffer/image/operator review | Actual emitted UI, control sequences and reviewed presentation of the tested cases | Unassisted physical operator qualification unless performed separately |
| Rebuilt extracted package and public download | Exact source/artifact/manifest/tag/asset identity, install smoke behavior, publication integrity | Drive acceptance or missing earlier qualification |
| Named physical/operator G5 | Only the explicitly performed device/controller/operator procedures | Untested hardware combinations or universal guarantees |

RC3 publication requires resolved P1 findings, completed contract work in the
declared scope, no failed/skipped required release gate, current version/migration
semantics, current captures and exact-source reproducibility. P2 opportunities
must have a recorded disposition and evidence; a measured optimization that is
not beneficial can be rejected. Follow-up F06/FG08 replaces the old custom-build
ADR-02 gate with ordinary modules and proven package/selected `.pyz` deployment.
The complete requested overhaul remains unfinished if its declared architectural
or required native-platform work is deferred. Unperformed qualification stays open.

The candidate publisher must continue distinguishing prerelease publication
from stable promotion. Existing physical/operator G5 remains open until actual
evidence closes it. Regenerate affected receipts after any source/version/tool
change. Independently verify public downloads after publication and record the
exact final outcome in the recovery checkpoint.
