# DiskTest 0.9.0 RC 4 — residual audit and completion plan

Started 5 December 2026 AEDT. Development baseline `86d42ccef6dedcd8619458edcafad39e5b7415b5` (published RC 3 `d1015f08dddd9c60c0c54335c12881382d926b56`). The owner requests completion of the unfinished overhaul in RC 4, including necessary justified breaking changes, a renewed source audit, optimization, testing and actual candidate delivery.

## Assessment and scope

RC 3 delivered a substantial software candidate. Its public evidence establishes 1,858 regression methods, 43 synthetic scenarios and 4,649 package checks on each of three actual Python versions, plus the native-file checks, seven Linux userspaces and reproducible delivery. It does not establish named physical bench or unassisted operator qualification. [RC 3 publication report](../RC3-PUBLICATION-VERIFICATION.md)

The latest owner direction remains the [Linux/default-log amendment](../rc3/amendment-02/AMENDMENT.md). 0.9 and 1.0 target Linux and retain Python 3.8 when practicable. 0.9 operational logs default to debug; the existing version policy chooses verbose for an unset 1.0 level. Explicit choices survive migration. The four displays and five independent log levels, source folder, portable pyz, managed user/system install and Python package routes stay supported. The graphical desktop interface, native non-Linux ports, optional native package-manager formats and repository hosting are outside the required present scope. Native deb/rpm packages may be promoted only with their own lifecycle evidence. 2.0 is the non-Linux investigation. [Original 129 requirements](../REQUIREMENT-STATUS.md) · [Original 22 findings](../rc3/FINDINGS.csv)

## Source-grounded residuals

| ID | Finding at RC 3 | Required RC 4 action / proof |
| --- | --- | --- |
| R4-01 | 16,509 physical lines in engine.py; the package extraction moved most functionality into another monolith. The 389 top-level definition dependencies have only one multi-definition strongly connected component in the static audit. Models, policy, discovery, terminal presentation, logging, supervision, planning and execution still share one global namespace. | Extract ordinary cohesive modules with explicit dependencies. Keep one composition root; migrate tests to symbol ownership and remove internal reexport/patch aliases. Measure module sizes, dependency cycles and import/startup behavior. Retain independent authority validators. |
| R4-02 | Admission still converts several exact/prefix prose reasons to typed findings. Old fixture verdicts are inferred from display text by legacy_outcome_disposition. Display aliases are retained in live runtime conditions; the parser epilog incorrectly says logging is opt-in. | Convert scoped finding producers to stable code-owned types, keep unknown hazards restrictive, migrate fixtures, and remove presentation-to-disposition inference. Normalize documented historical inputs at a deliberate boundary. Review old aliases and correct request/help conflicts. |
| R4-03 | Config contains preferences, target expectations, policy, approvals, backend snapshots and lifecycle state. Existing immutable step settings and owned recovery dispatch improve correctness but do not remove all mixed responsibilities or history-dependent work. | Make field ownership and persistence/materiality projections explicit. Preserve exact live authorities. Audit copied evidence and repeated scans; improve demonstrated work-count issues and bound retained operational state. |
| R4-04 | Raw command events and JSONL exist. Verify real semantic output and human/machine completeness, segment transitions, default and explicit logging, error/finalization paths, prompt density, target selection and helper scope. | Repair demonstrable gaps, add independent controls and capture actual terminal sessions. Keep useful warnings, no default device, deliberate no-default-effect approvals and truthful layout/usage. No automatic deactivation or broad override of active-use holds. |
| R4-05 | Seven Linux lanes exercise basic delivery and doctor, not each native utility or an actual booted rescue environment. Unresolved backing is refused. | Extend named userspaces with safe regular-file/probed capabilities where feasible, packaging lifecycle and positive logging journeys. Keep native hardware, SELinux enforcement, unresolved backing and boot persistence explicitly scoped. |
| R4-06 | The live 129-row requirement map, old work package headings/navigation and several guides still refer to RC 1 or the preimplementation plan. Tool/test names retain old numbers; the current source map must identify modules after migration. | Reconcile the existing IDs and active amendment against actual source and named tests. Keep historical reference receipts intact, update root guides and roadmap. Review obsolete tooling and aliases by current consumer; do not erase intentional historical provenance. |
| R4-07 | Stable 0.9 and 1.0, G5 physical and human qualification, are not released. Conditional extensions require authentic device/tool evidence. | Publish immutable RC 4 only after exact-source software qualification, capture verification and independent public-download checking. Record bench/operator, unsupported or deferred items separately, including the later 1.0 promotion. |

## Design constraints

One version authority, one runtime, one closed operation registry. Module dependencies flow from composition and UI/workflow toward typed records, explicit operations, native observations and pure helpers. Each module owns its definitions and mutable state. Cross-module calls name their destination module, with no runtime namespace mutation or dynamic import façade. Tests observe real boundaries; historical fixtures and explicit external data migrations may remain, but internal historical adapters must have a named consumer. Configuration cannot turn arbitrary data into shell commands or executable policy.

Facts, permission, completion and result are separate. Existing local endpoint/drive/controller lease coordination across versions, typed stop/custody rules, independently checked effect contracts, exact coverage, restrictive unknowns, and safe recovery stay mandatory. Preserve user data and logs across installer lifecycle. Real physical tests require authorized expendable targets outside this software session.

## Work sequence

1. Record intake, residual register and exact baseline. Audit source and its callers.
2. Extract cohesive source owners with direct imports. Migrate source metadata, fixtures, patch sites and tools. Validate focused contracts and the complete suite against the changed runtime.
3. Repair demonstrated contract/UX issues and remove obsolete internal adapters with positive/negative regressions. Audit field ownership, output/capture, evidence growth and current-versus-historical compatibility. Preserve intended public migration behavior explicitly.
4. Expand named Linux and delivery evidence and refresh the terminal gallery from frozen RC 4 bytes. Apply the comparison gate against RC 3. Update active requirements, support matrix, onboarding, examples, release notes and recovery.
5. Commit frequently on dev, validate exact candidate source on the Python 3.8/3.12/3.15 and Linux matrix, build all four reproducible formats, publish through the candidate branch, download and check all public assets, then retain a postpublication verification checkpoint on dev. Stable/main must undergo its distinct G5 and stable-source qualification.

Completion is assessed from the actual code, tests, release and remaining proof obligations, not the existence of this plan. Record any unresolved or explicitly deferred subitem, its reason, evidence and next concrete action. Do not claim source decomposition, hardware or novice usability complete from a passing count alone.

### Source migration checkpoint

The original 389 definitions now live in 36 cohesive modules extracted from the former engine, in addition to the previously authored modules. The new engine is 787 lines of composition. The largest coordination module is 1,922 lines. Static relative dependencies are acyclic. The bootstrap, runtime version, ordinary import layout, exact public module hash binding and historical source reader remain shared. Current regression assertions and mocks use the actual module owners; the small static test namespace serves historical capture tools and child-process fixture snippets only.

The first complete local run executed all 1,858 methods and found seven migration issues in fixtures (three outdated imports, two synthetic proc-path patches, and two subprocess patches aimed at the old namespace). The seven independent existing methods passed after correcting their respective owners. No runtime defect was waived and no test removed. The full corrected candidate suite still needs to run against the final RC 4 source.

## Integrated RC4 source audit

These observations refer to the authored application after the RC4 owner,
request, output and evidence work. They measure maintainability, not safety
or runtime performance by themselves.

| Measure (physical lines, AST imports/handlers) | Published RC3 | RC4 source |
| --- | ---: | ---: |
| Authored package Python modules, including init | 8 | 47 |
| Total authored package physical lines | 16,986 | 17,691 |
| engine.py | 16,509 | 704 before final small projection cleanup |
| Largest module | 16,509 | 1,920 (execution_flow.py) |
| Full module-relative dependency cycles | One shared monolith, not meaningful as a decomposition measure | 0 |
| Bare / Exception / BaseException handlers | 43 | 45 |

The composition file is about 95.7% smaller, while overall authored physical
lines increased about 4.2%: explicit imports, separation and checked boundaries
add lines. It would be misleading to say the product became 95% smaller.

The broad-handler audit checked their owners and behavior. The remaining
handlers are concentrated in worker settlement, independent cleanup/finalization,
boundary serialization, audit delivery and error reporting. These catches are
not interchangeable with normal policy/error classification; some must catch
interruption as well as ordinary exceptions to stop or retain an owned worker.
They are not removed simply to lower a metric. Expected failures use the typed
error paths, unexpected failures are propagated or assessed as internal/
incomplete, and a failed sink is not evidence of synchronization.

### Disposition of the residuals

| ID | Integrated source and proof obligation |
| --- | --- |
| R4-01 | Former engine responsibilities now have explicit package owners. The structural contract checks acyclic relative imports, no wildcard imports, unique principal owners and lightweight version/help. Tests patch the real owner, not an engine façade. [Architecture](../../ARCHITECTURE.md) |
| R4-02 | Scope comes from producer-selected admission codes; unknown free-form reasons remain fully restrictive. Typed disposition is independent of rendered verdict. Direct mode aliases and duplicate no-log state were removed; only documented input/recovery boundaries translate old spellings. Helper scopes reject ignored workload or export flags. |
| R4-03 | Finding closure and terminal-observation lookup use identity indexes; accepted completion sources and stage unions own their incremental state. A public projection cannot prove host completion. Config/command lifecycle attributes are declared, and plan and exception parameter projection shares one owned field list without changing either authority scope. A live Config still aggregates several roles; immutable operation views, reviewed persistence and target-epoch resets are explicit. Remaining mixed nested records need evidence-led typed extensions, not a new competing decision model. |
| R4-04 | Native output is represented once in complete projections; summary excerpts are filtered independently. The decision card precedes terminal delivery, sink failure is retained, and observed bytes reach result capture even after a display failure. Concise, normal, verbose, debug are canonical. None is a log choice, not a second toggle. The independently verified regenerated synthetic gallery is required before publication. |
| R4-05 | Expanded named userspace harness tests exact bytes, direct read, fio psync, ext4/fsck/signature on disposable files, source/portable/managed synthetic inspection and actual target-free doctor journal on tmpfs. A local Debian disposable 32 MiB trial passed the four native controls (fio 3.41). The hosted matrix, not the local result, qualifies the named images. |
| R4-06 | Mapped 79 unique old script symbol anchors across all 129 original requirements to their actual owners; replaced the removed completion inference with the ledger-owned check. Active guides, landing page, installation/customization, recovery, roadmap and release notes describe actual boundaries. Explicit POSIX exec-wrapper controls compare source argument/status preservation using paths containing spaces. |
| R4-07 | Candidate publication is gated on the exact-source matrix, verified screenshots, paired performance comparison, packaging and independent public-download checking. It does not change the stable release or establish physical G5. |

### Human-facing amendment coverage (A01–A14)

| Contract | Source state | Remaining claim boundary |
| --- | --- | --- |
| A01 Linux scope | Linux through 1.0; no speculative non-Linux port | 2.0 platform-specific research |
| A02–A04 recording choices/default/projections | Four canonical displays, five independent log levels including none; default debug in 0.9, version rule verbose in 1.0; complete application events with raw bytes once | A 1.0 source needs its own qualification; complete journal covers only selected capture segments |
| A05 early journal and epochs | Protected invocation journal, fresh target session, strict backing guard | Unresolved shared or unknown backing still holds target admission |
| A06–A07 target choices/warnings | Empty initial/new-target default, typed usage/layout, fresh identity review; layout warnings separated from active-use/preservation limits | Actual unassisted workshop operator acceptance; no Yes can prove missing authority/current-use facts |
| A08–A10 delivery and interpreter | Shared isolated bootstrap, source folder, pyz, managed user/system/custom/portable and Python packaging; retain 3.8 | Exact source must pass each real interpreter; elevated path trust remains required |
| A11 Linux environments | Seven named userspace qualifications; real regular-file controls and logs added | No vendor-kernel, SELinux-enforcement, booted rescue/persistence or physical controller claim |
| A12 distributed formats | Source ZIP, pyz, sdist, wheel and exact manifests | Native deb/rpm lifecycle, apt/dnf repository or PyPI hosting remain conditional/unshipped |
| A13 customization | Documented exec wrapper, explicit preferences/restrictive policy and authored-source owner workflow; literal arguments and status tested | Edited source must earn its own receipts; no arbitrary executable policy or user-path elevation |
| A14 correctness and recovery | Shared and independently validated operation/custody/evidence contracts; frequent checkpoints; fixed comparison gate | Measured software performance is not a universal bound or physical speed claim |

Original RC3 findings ARCH-01–06, CD-01–07, PERF-01–04, TOOL-01–03,
QA-01 and DESIGN-01 retain their individual historical baseline and reviewed
status in [RC3 implementation work](../rc3/IMPLEMENTATION-WORK.md). RC4 further
addresses ARCH-02/03/05/06, CD-01/04/07, PERF-03/04, TOOL-03 and DESIGN-01:
shared material fields, stable scoped findings and result, native/summary
projection separation, retained state indexing, and actual package-bound
module ownership. The prior exact integer/default/dispatch, lifecycle, parser,
wrapper, package hash and batched-build fixes remain tested. No new large
generic plugin/configuration framework is introduced.

### What cannot be declared finished by software tests

Stable 0.9 and 1.0 have not been published; the 1.0 default is selected by
the existing version rule and exercised through controlled version tests.
Named hardware/controller/firmware, real work-order evidence, actual
interruption/boot/persistence of rescue media and the unassisted novice trial
(A-G13/G5) need the authorized workshop. Higher-scale retained state and
performance must be measured on representative long workloads. Optional native
package formats, non-Linux ports, native unusual-format readers, alternate
discard routes, global HBA scheduling and automatic mutation crash resume have
their existing explicit conditional or deferred contracts. No source refactor
is a proof that previously unsupported hardware can be operated on.

### Regression checkpoints

The integrated prequalification run executed 1,868 methods in 150.975 s with
unchanged runtime/test/fixture inputs. It recorded 16 failed assertions/subtests
and one error. These were outdated fixture expectations for a typed NVMe/media
finding, a now-known RC4 reader, a noncanonical direct fixture setting and the
new lightweight wheel version path. The actual old expectation failures were
retained locally and the corrected tests assert typed scopes, safe routing,
explicit unknown future migration, recovery without authority, and actual
version output. No assertion was removed as a workaround. The focused suite
and wrapper/version controls then exercised these corrections. Full final
qualification remains required on the frozen release source.

The corrected integrated suite passed **1,870 methods** in 152.268 seconds
with unchanged inputs. A subsequent gallery run exposed a capture-harness
double specification of the display mode. The capture harness now uses the
actual default for ordinary cases and one explicit mode in the named
verbosity cases. The expanded seven hosted Linux userspaces at the earlier
development checkpoint all passed their new regular-file and journal
contracts. They will be repeated against the exact candidate.

The performance profiler also had a real historical single-file assumption:
its previous baseline was a monolithic RC2. RC4's baseline loader now reads the
complete immutable package at RC3's verified Git commit via the established
checked batch reader, binds all member hashes, and checks both temporary
runtime copies before/after measurement. A changed package member with an
unchanged launcher fails the new negative control. Conflicting doctor output
forms reject at the canonical request boundary. All 44 focused performance,
capture and RC4 contract methods passed after these repairs.

The [local paired performance receipt](receipts/local-performance.json)
contains 100 measured fresh synthetic processes and ten excluded warm-ups,
with the original unchanged gates applied. Its separately verified complete
RC3 baseline is d1015f08, runtime tree SHA-256
839047b8e02327ea827943f752923ccd56972efaacd4f7aab40c9eaf20402e16.

| Workflow | RC3 median wall, ms | RC4 median wall, ms |
| --- | ---: | ---: |
| HDD default | 382.273 | 320.215 |
| SSD default | 392.041 | 326.345 |
| Restricted OEM | 283.263 | 243.494 |
| Encrypted read | 298.154 | 254.113 |
| Plan-only startup | 300.483 | 217.279 |

Median peak resident memory fell from 74,624 KiB in each baseline case to
24,408–24,536 KiB in current cases (fresh temporary authored source, no new
bytecode). Both wall and memory gates passed. This is a controlled synthetic
software comparison on this host, not a prediction of bench-speed or long-run
memory bounds. The final hosted gate retains its own actual samples.

The regenerated complete gallery independently verified 75 synthetic sessions,
179 images and 555 prompts. One full local CPython 3.8.20 run next found a
stale tuple mock in the independent performance-gate test (1,871 methods;
one fixture error, no failures or skips, unchanged inputs). It now shares the
baseline bundle fixture while retaining its forged/ungated-receipt assertions.
All 20 performance tool and gate methods passed separately on actual local
CPython 3.8.20, 3.12.16 and 3.15.2. This test-only correction does not alter
the verified runtime, performance measurements or screenshot generator bytes.
The candidate branch must pass from its updated exact committed source; no
earlier failing run is counted as green.
