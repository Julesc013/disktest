# DiskTest RC3 code scrutiny and overhaul report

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

**Review date:** 5 December 2026, AEDT. **Status:** completed source review and
proposed design/implementation programme; RC3 runtime changes are not implemented
by this report. The reviewed runtime remains `0.9.0-rc.2`.

## 1. Recommendation

RC3 should be a substantial staged refactor centred on ownership, shared
definitions, bounded processing and explicit failure/diagnostic contracts.
Start with the reproduced defects, establish the new boundaries, then decompose
the authoring source and qualify the actual single-file artifact. This review
provides concrete work rather than a general “clean up the code” recommendation.

The user's concerns are supported in several specific places: scalar validation
can drift between entry points; operation settings are not as immutable as their
interface describes; shared backend/policy facts have multiple owners; internal
exception information is flattened; cleanup can stop prematurely; debug output
does not project all retained decisions; and two helpers have demonstrated
quadratic processing. These findings justify corrective work. They do not show
that every exception/callback is bad, every numeric literal should be external
data, or every large function is defective.

RC2 already has useful operation/settings catalogs, typed target/provenance,
command contracts, bounded recovery, an evidence ledger and source-bound release
verification. Those are assets to strengthen. A refactor that removes an
independent validator, weakens fresh target checks or confuses a debug event with
completed evidence would lose correctness even if it reduced line count.
[Architecture evidence](audits/ARCHITECTURE-AND-DATA.md#3-existing-boundaries-to-preserve);
[control evidence](audits/CONTROL-AND-DEBUG.md#existing-mechanisms-that-the-refactor-must-retain).

### Delivered review package

| Artifact | Purpose |
| --- | --- |
| [FINDINGS.csv](FINDINGS.csv) | 22 classified findings/design items, owners, sources, evidence, limits, acceptance gates and work-package mapping |
| [DESIGN.md](DESIGN.md) | Nine architecture decisions, state/data ownership, operation/control/event interfaces, failure semantics and deterministic single-file authoring design |
| [IMPLEMENTATION-PLAN.md](IMPLEMENTATION-PLAN.md) | Fourteen ordered packages, concrete commits, dependencies, stop conditions, recovery discipline and release sequence |
| [VALIDATION-MATRIX.md](VALIDATION-MATRIX.md) | Sixteen correctness/boundary gates, six proposed performance/resource gates and qualification layers |
| [Architecture audit](audits/ARCHITECTURE-AND-DATA.md) | Detailed source references, import-only reproduction, compatibility inventory and decomposition |
| [Control/debug audit](audits/CONTROL-AND-DEBUG.md) | Synthetic fault/cleanup/debug witnesses and explicit authority/failure design |
| [Performance/validation audit](audits/PERFORMANCE-AND-VALIDATION.md) | Timings, deterministic scan counts, real package controls, current testing strengths and remaining gaps |
| [Measurements](measurements/PERFORMANCE-README.md) | Executable probes and compact source-bound receipts; static inventory and control/debug files are indexed from README |
| [WORK.md](WORK.md) | Recovery entry point, exact baseline, completed work, limitations and next implementation action |

## 2. Scope, identity and method

The audited development checkpoint is
`510379f6a7bea72c06e3ef858600e8952b6e4f15`. Runtime, installer, tests, tools,
workflows and captures are unchanged from published RC2 source
`78ca6ece36e40464babc7e9bd76958fb7a380866`; the intervening checkpoint records
publication verification. The runtime SHA-256 is
`13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb`.
The immutable [RC2 publication record](../RC2-PUBLICATION-VERIFICATION.md) and
[source inventory](measurements/source-inventory.json) establish that baseline.

Three specialist reviews ran in isolated worktrees, covering architecture/data,
control/debug and performance/validation. Integration cross-reviewed the designs,
rechecked the configuration and control witnesses, and checked source/probe
identities. Review activity uses static inspection, import-only tests, existing
simulations, controlled Python workers and disposable regular files/local package
fixtures. No physical device was tested and no destructive disk utility was
launched for these probes.

**FACT** means inspected source or a retained observation. **INFERENCE** means a
consequence supported by those facts whose production scope remains qualified.
**PROPOSAL** means future implementation or acceptance target. Priority orders
RC3 work; it is not a vulnerability rating. A source-backed risk is not a
reproduced exploit. The review is extensive but does not prove the absence of
all other bugs or cover every possible hardware/controller combination.

### Measured review surface

| Exact RC2 runtime measurement | Value |
| --- | ---: |
| Physical lines / bytes | 15,653 / 921,125 |
| Top-level classes / functions | 49 / 266 |
| All function definitions, including methods/nested definitions | 601 |
| Annotated `Config` fields | 76 |
| `Execution` span / direct methods | 1,815 lines / 64 |
| `Runner` span / direct methods | 1,293 lines / 28 |
| `Probe` span / direct methods | 829 lines / 13 |
| Largest function, `Runner._run` | 682 lines |

These are inclusive physical spans and AST inventories, not cyclomatic
complexity, defect density or performance scores. The narrow exact-body scan
found no identical runtime function bodies with at least three top-level
statements after docstring removal. That does not exclude semantic duplication.
The concrete duplication found here concerns rules, backend pairs, metadata and
overlapping responsibilities. It requires an ownership fix rather than a search
and replace over visibly identical functions.
[Generator and definitions](measurements/source_inventory.py);
[inventory receipt](measurements/source-inventory.json).

## 3. Findings that should lead the implementation

The register carries full detail and mappings. The following changes have direct
evidence and useful bounded acceptance tests.

| Finding | Observed behavior | RC3 correction and qualification |
| --- | --- | --- |
| ARCH-01: scalar drift | Invalid `color` and `self_test` reject in `setting_value()` but pass `validate_config()`; invalid input mode/retry controls reject in both | One scalar contract for parsing and canonical validation. The current public CLI uses the stricter parser; no public-input bypass was shown |
| ARCH-02: mutable operation view | No overrides return the original Config; overrides create a shallow nonfrozen copy sharing backend and exception-activation dictionaries | Deeply immutable effective settings plus explicit session authority/state. No authorization bypass was demonstrated |
| ARCH-04: stale HPE policy prose | Platform text still describes the old blanket payload restriction although evaluated project policy permits deliberate optional writes | Correct the message and bind explanatory constraints to reviewed structured policy; do not change the actual policy default in a cleanup |
| CD-01: incomplete debug projection | An ordinary recovery simulation retains/exports decisions that terminal debug and even the debug file log do not all show | Define full debug event coverage independently of logging. This expands RC2's narrower documented debug contract |
| CD-02: internal fault handling | Injected `ValueError` with `KeyError` cause becomes a message-only HOLD and triggers three further synthetic read-only diagnostics | Preserve bounded type/cause/trace context and distinguish internal defects from classified device failures; no unsafe mutation was observed |
| CD-03: incomplete finalization | Injected failure on the first of two ordinary-file closes leaves the second open and skips the execution checkpoint/summary | Attempt independent eligible finalizers after established custody, retaining primary/secondary errors; outer finalizers remain separate |
| CD-04: silent excerpt eviction | Seventeen retained failed observations produce only sixteen queued excerpts, without an eviction notice | Preserve bounded storage with explicit dropped/coalesced/retained counts; do not erase authoritative evidence |
| PERF-01 / PERF-02: superlinear helpers | Fragmented JSON and long unbroken tokens repeatedly scan accumulated/remaining text | Incremental framing and indexed wrapping with deterministic work bounds and semantic controls |
| TOOL-01: checksum membership mismatch | Builder includes a valid nested `SHA256SUMS`; verifier excludes every file with that basename and rejects exact membership | Exclude only the archive-root checksum manifest, retaining independent coverage/path/hash checks |

Reproductions, pinned source links and limits:
[ARCH-01–04](audits/ARCHITECTURE-AND-DATA.md#4-prioritized-findings),
[CD-01–04](audits/CONTROL-AND-DEBUG.md#findings),
[performance/package findings](audits/PERFORMANCE-AND-VALIDATION.md#2-demonstrated-findings).

### What the debug witness actually establishes

The `async-fallback` simulation with debug terminal output and no file log
retained/exported 67 observations and four recovery transitions: proposed,
accepted, reserved and attempted. Its terminal had no command-provenance record
and no recovery route ID. Selecting a debug file log included all 67 provenance
records and finding/closure records in that file, but still omitted the route
identity from both text sinks. A separate nonempty observation-event fixture
also survived export without either text projection.

The data is therefore not wholly lost. The weakness is that the highest
human-visible verbosity does not provide a complete correlated explanation.
Current help describes debug as raw JSON/repeated probes; the user's requested
full-debug expectation is a broader product contract that RC3 must explicitly
implement and test. Simply printing every existing `UI.record()` call would
duplicate other output and would still miss event families.
[Control receipt](measurements/control-debug-receipt.json).

### Performance observations and limits

Measurements used CPython 3.12.16 on the recorded Linux host. Parser/wrapper
timings are medians of three uninstrumented repetitions; scan counts came from
separate instrumentation. They are host observations, not portable promises.

| Case | Observed result |
| --- | --- |
| 64 / 128 / 256 KiB JSON, 1 KiB fragments | 67.35 / 289.10 / 1,024.99 ms |
| Same documents in one fragment | 3.80 / 7.52 / 16.05 ms |
| Depth-scanner character visits for fragmented documents | 2.20 / 8.59 / 33.95 million |
| 4 / 8 / 16 / 32 / 64 KiB unbroken token, width 80 | 12.34 / 47.00 / 180.60 / 698.51 / 2,798.61 ms |
| Controlled 2 MiB Python-worker output, raw / fio capture | 67 / 1,143 ms, one sample each |
| Maximum observed guard-callback gap in that fio-capture sample | 121.91 ms |
| Interrupt in that fixture | Returned after 228 ms; child stopped, active state cleared, interrupted output rejected as completion |

The deterministic scan counts establish quadratic repeated work for the tested
fragmentation, not merely a noisy slow run. Synchronous capture in the supervisor
makes that work relevant to control responsiveness. The controlled process probe
does not qualify native fio, establish a universal cancellation deadline or show
a failed physical-device guard. The wrapping benchmark establishes helper
scaling; reachability of a 64 KiB token through every actual input field was not
established. The current JSON corpus also does not bound allocation cost for
many-small-object documents; the RC3 matrix adds those shapes.
[Microbenchmarks](measurements/performance-micro.json);
[controlled supervisor receipt](measurements/performance-supervision.json).

There are measured secondary opportunities. One package build launched 768
`git cat-file` processes for 768 public files; it took 3.376 seconds, with
2.608 seconds inside those calls. Batching committed object reads is worth
evaluating, subject to byte-identical output, bounded framing and atomic-write
failure controls. Normal CLI startup also deserves tracking: fresh version/help
cases were about 325/335 ms with a 70,144 KiB peak RSS on this host. Compilation
was a substantial cost in a separate attribution experiment. Splitting authoring
files does not itself remove compilation of the generated single file.
[Build receipt](measurements/performance-build.json);
[CLI receipt](measurements/performance-cli.json);
[attribution limits](audits/PERFORMANCE-AND-VALIDATION.md#1-measurements-and-their-limits).

## 4. Underlying architectural diagnosis

### Shared facts are only partly centralized

`OperationSpec` already defines 14 operations and `SettingSpec` defines 20 shared
settings; seven operation parameters have common parsing. The missing work is
completeness: several bounds recur in validation/help, operations recur in tools,
previews and descriptions, and preferred/alternative backend pairs are repeated
between selection and explanation. Unknown-operation fallbacks can hide a
development omission. Canonical scalar validation already differs from the input
parser, which is a concrete symptom of that distributed ownership.

The design extends the existing registries with code-owned value contracts,
materiality/persistence classification and complete operation/backend descriptors.
Cross-field constraints remain ordinary named code. Fixed ABI/protocol facts stay
named constants; restrictive external policy remains data and cannot load Python,
shell commands or arbitrary callbacks. A generic configurable workflow language
would enlarge the audit problem without solving these demonstrated mismatches.
[ARCH-01, ARCH-03, ARCH-04](audits/ARCHITECTURE-AND-DATA.md#4-prioritized-findings).

### Settings, authority and lifecycle need separate owners

The 76-field Config carries operator preferences, expected target identity,
approval/exception state, discovered tools/backends and lifecycle/output state.
It also receives undeclared attributes. Approval, exception and work-order
fingerprints maintain different material-field lists; some differences are
intentional, but missing classification is easy to overlook.

Split these responsibilities into immutable settings/target/tool/policy snapshots,
explicit session authority and a mutable resource/session coordinator. Effective
operation settings expose only resolved operation values. Keep distinct named
projections for different fingerprints and persistence schemas. Deep immutability
and explicit invalidation matter more than the number of dataclasses introduced.
[ARCH-02](audits/ARCHITECTURE-AND-DATA.md#arch-02--p1-separate-operator-settings-from-runtime-authority-and-discovered-state).

### Control and evidence need typed transitions

Recovery dispatch currently infers attempt status partly from a history-list
length and dynamic result attributes. Pause state crosses mutable callbacks and
a global flag. Some stop decisions still inspect message text, and mandatory
functions are conditionally invoked through `globals()` fallbacks. No budget,
custody or missing-validator production bypass was reproduced. These mechanisms
make later refactoring harder to audit because their contracts are implicit.

Introduce owned dispatch receipts, explicit charged/refunded states, typed stop
causes and a session-owned control mailbox. Preserve conservative accounting for
entered dispatch even if spawn fails without a PID. Resume requires fresh
input/target/approval generations and actual guards; termination stays latched.
Keep native-process, local-worker, firmware and launcher custody models distinct.
Move prose-derived findings to stable producer-owned codes while keeping unknown
and mixed causes restrictive.
[CD-05–07](audits/CONTROL-AND-DEBUG.md#findings);
[ARCH-06](audits/ARCHITECTURE-AND-DATA.md#arch-06--p2-finish-typed-observations-and-producer-owned-finding-codes).

### Whole-run resource use and development reuse need explicit contracts

RC2 has important per-stream/document/log/recovery/export limits already. The
audit does not demonstrate an unbounded leak. It identifies a remaining question:
how repeated retained observations, finding updates, copied completion views,
hashing and ID searches behave over a long invocation. Measure 10/100/1,000
controlled observations, establish whole-run budgets, and retain required proof
or stop explicitly before exhausting them. Do not silently discard evidence or
create hidden log files to keep running.

Development tooling repeats runtime-metadata extraction and uses older test
modules as helper libraries. Current capture generation rebinds a prior capture
module's globals. An explicit `tests/support` and tooling package can share pure
fixtures/metadata/framing. Keep independent expected-value, package-membership
and publication checks. Repeated validation at different trust boundaries has
a purpose; deleting it as duplicate code would weaken the result.
[PERF-03/04 and TOOL-03](audits/PERFORMANCE-AND-VALIDATION.md#3-additional-findings-requiring-bounded-investigation).

## 5. Decomposition that preserves the deployable product

Keep the current single-file, standard-library deployment and Python 3.8 contract
while improving the development structure. Proposed authoring units cover model
and settings; catalog/policy/planning; command contracts and protocol observations;
evidence; supervision and recovery; operation coordination; persistence;
presentation; simulation; and the CLI composition root. Extract cohesive owners,
not one file per class or a broad miscellaneous utility module.

The generated artifact approach needs a proof, not an assumption that concatenating
Python modules preserves semantics. Specify supported internal imports, unique
top-level symbols, dependency order, defaults/decorators, entrypoint and lack of
hidden import effects. Reject unsupported module forms. Produce readable sections,
a source map and hashes for every authored input/manifest/generator; compare
module and generated-artifact behavior and independent build bytes. The actual
artifact must pass the real interpreter and extracted-package gates without the
source tree.

There is a concrete integration obligation: the current package allowlist covers
specific root files and `docs/tests/tools`; the suite recorder similarly hashes
the current layout. New authored directories or build manifests will not be
automatically included. Extend the suite, assembly, publisher, verifier and source
package inventories, and test missing/changed inputs. Otherwise a modular build
could look source-bound while omitting part of its actual source.
[Package allowlist](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/build_release.py#L18-L24);
[suite inventory](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tests/run_suite_08.py#L95-L107);
[receipt verification](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/verify_release08.py#L220-L239).

Correctness and interface work can land inside the existing file before this
build proof. A failed proof can lead to an explicitly recorded ADR-02 deferral;
it cannot be called completed decomposition. The default plan still targets the
complete declared overhaul. See [DESIGN.md](DESIGN.md) for the full interfaces
and decision boundaries.

## 6. Compatibility: retain deliberate contracts, retire accidental ones

The right removal test is a known consumer/support decision plus a migration or
rejection contract. The word “legacy” is insufficient evidence.

| Path | Recommended disposition |
| --- | --- |
| Cooperative old/new target-lock namespace | Retain: old and new processes must contend for the same target ownership |
| Bounded native-tool syntax/capability alternatives | Retain supported cases and original mixed-cause evidence; remove only with an explicit host/tool support decision |
| Python 3.8 runtime/launcher fallback | Preserve current contract during RC3; decide future support using actual deployment needs and tested host capability |
| Saved-settings release-specific conditions | Replace with a closed schema/semantics/producer migration table; explicitly decide RC2-to-RC3, reject unknown future input |
| Canonical outcome/finding fallbacks used by old callers | Migrate consumers and fixtures, then remove adapters; missing/unknown state remains restrictive |
| `command_failure_kind()` | Keep until live production consumers move to multi-cause predicates; it is not currently dead code |
| Optional-global existence checks for mandatory functions | Replace with unconditional validated dependencies after fixture/caller migration |
| Public CLI aliases | Normalize once at the input boundary or deliberately retire with documented migration; avoid legacy spellings throughout the domain |

This table is supported by the [compatibility inventory](audits/ARCHITECTURE-AND-DATA.md#arch-05--p1p2-replace-accidental-compatibility-with-explicit-contracts).
A plain RC3 version bump currently rejects prior RC2 recovery selections unless
their migration is explicitly handled. Rejection is conservative, but it is a
real release behavior to decide and test before generating the final captures.
Saved settings never restore permission, coverage, offsets, locks or budgets.

**External support fact, checked 5 December 2026:** Python's official lifecycle
table lists Python 3.8 as end-of-life since 7 October 2024. This makes minimum-version
policy worth reviewing; it does not establish which Python installations the
workshop needs. Continuing application compatibility and upstream interpreter
support are separate claims. Keep RC3's documented minimum until a deliberate
support decision changes it; do not silently adopt newer-only syntax during
cleanup. [Python Developer's Guide](https://devguide.python.org/versions/).

## 7. Testing: preserve strengths and close specific gaps

The existing suite has substantive properties: source hashes and individual
outcomes, strict fio boundary/rejection cases, actual custody/failure tests,
deterministic packaging and independent source/archive/publication validation.
The audit ran **43 focused existing tests**, all passed with zero errors,
failures or skips. Their source/test/tool/fixture hashes remained unchanged.
The additional actual builder/verifier fixture then found a case those tests
did not cover. A large green suite is useful evidence within its tested scope;
it is not an architecture or performance completeness certificate.
[Targeted receipt](measurements/performance-targeted-tests.json);
[current test strengths](audits/PERFORMANCE-AND-VALIDATION.md#5-test-quality-gaps-and-the-rc3-verification-design).

The nested checksum positive control passed **4,368 package checks and eight
synthetic CLI runs** on its disposable fixture. That count belongs to that
fixture, not the published RC2 package or a future RC3 release. The published RC2
qualification has its own immutable receipts; the full suite and interpreter
matrix were not rerun just to validate these documentation changes.
[Paired package receipt](measurements/performance-checksum.json).

The current profiler explicitly requires `performance_gate_applied == False`.
Its green result verifies source/case/outcome/resource-accounting integrity and
retains observations; it does not enforce a latency or memory budget. Add an
immutable RC2 engineering baseline, deterministic linear-work gates, whole-run
resource bounds and calibrated timing targets. Preserve 0.8.5 historical data
as history rather than the only comparison for a refactor.
[Profiler contract](https://github.com/Julesc013/disktest/blob/78ca6ece36e40464babc7e9bd76958fb7a380866/tools/profile_release083.py#L265-L294).

The proposed validation matrix covers setting parity and mutation isolation;
approval/plan material; command/target effects; mixed-cause evidence and exact
coverage; budgets and cross-session forgery; signal/control/custody; internal
faults and every independent finalizer; complete debug and every real verbosity;
schema compatibility; module/artifact equivalence; package fault/atomicity;
fixture order isolation; and actual emitted UI. Selected guard-removal mutation
tests stay entirely synthetic. Property tests keep seeds and independent expected
results. Actual Python 3.8 execution remains required; grammar parsing is not its
replacement.

Timing targets in the matrix are proposals pending reference-host calibration,
with raw samples, declared noise policy and explicit applied/failed/unavailable
status. They do not bound OS behavior universally. No performance target permits
releasing custody of an unresolved worker or skipping fresh safety checks.
Physical-device/controller and unassisted-operator G5 remain separate and open.

## 8. Implementation order and definition of completion

The [fourteen-package plan](IMPLEMENTATION-PLAN.md) follows three tranches.

1. **Repair demonstrated weaknesses:** preserve the RC2 reference; add focused
   witnesses; fix scalar/view/catalog/checksum problems; strengthen internal
   failure/finalization; replace repeated parser/wrapper work and define budgets.
2. **Establish explicit ownership:** split settings/authority/resources; connect
   complete debug events; complete operation/backend contracts and typed findings;
   own dispatch/control state; retire audited compatibility and fixture coupling.
3. **Decompose and qualify:** prove deterministic authoring/build integration;
   set the RC3 version and migration semantics; regenerate actual samples/images;
   run final exact-source software/native-file/package gates; publish and verify
   a new immutable candidate. Stable promotion retains the distinct G5 boundary.

Frequent coherent commits record the problem, behavior, preserved invariant,
actual checks and remaining failures/skips. They separate behavior repair from
mechanical extraction and policy changes. Recovery checkpoints state exact
source and the next executable action. An interrupted session must be able to
tell whether a result applies to current code without trusting chat memory.

Completion means reproduced defects repaired; every mandatory declared contract
migration finished; deliberate dispositions for measured opportunities; old
duplicate paths removed; all required exact-source gates passing; and documentation
and captures matching the shipped artifact. A deferred architecture decision is
explicit remaining work. A candidate release may only narrow that scope through
an explicit recorded disposition and cannot claim the complete overhaul.

No person-hour or calendar estimate is established by this audit. First measure a
representative ownership/control migration and the new regression surface; line
count and prior test count do not provide a defensible schedule. The immediate
implementation task is RC3-WP-01: focused scalar-validation, finalization and
parser-scaling regressions with positive controls, followed by their bounded fixes.
