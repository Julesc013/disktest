# DiskTest roadmap

**RC14 continues with the offline implementation.** The [restart review](0.9.0/rc14/REVIEW.md) puts evidence and closure repairs before provider expansion. See the [20 December handoff](0.9.0/rc14/HANDOFF.md). Use the [active queue](../TODO.md), [procedure](0.9.0/rc14/PROCEDURE.md), [engine](0.9.0/rc14/ENGINE.md), [acceptance cases](0.9.0/rc14/ACCEPTANCE.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md). The existing runtime is the failed RC13 reference. Preserve one Linux application, portable distribution and optional managed installation.

## Release progression

| Milestone | Scope and exit criterion |
| --- | --- |
| 0.9 RC5 — published | Integrated runtime, canonical settings/capabilities, execution and evidence, UI/gallery and four-format delivery. Exact-source candidate workflow and G1–G10 passed at `f97f8f3`; [public-download receipt](0.9.0/rc5/receipts/publication-f97f8f3/README.md) is retained. |
| 0.9 RC6 — published and verified | Concrete recovery, qualification and delivery findings repaired; current product guidance and all usage routes completed. The [published candidate](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) passed final qualification and fresh public-download verification at `5ae4c4f`. [Original evidence](0.9.0/rc6/receipts/publication-5ae4c4f/README.md); RC5 remains preserved. |
| 0.9 RC7 — published evaluation | Frozen public candidate; workshop evidence informs RC8. No retrospective publication changes. |
| 0.9 RC8 — published and verified | Whole-task presentation, retained navigation drafts, stronger target-selection explanations, verified installer lifecycle and labelled tar.zst delivery. Exact-source automated software and publication evidence remain distinct from workshop qualification. |
| 0.9 RC9 — published, field acceptance failed | Contextual SMART and SCSI activity, history/continuity, canonical recovery, transient-reader settlement, exact persistence recovery and compact recording. Exact candidate software/publication verification remains separate from physical acceptance. |
| 0.9 RC10 — published | [Verified release](0.9.0/rc10/receipts/publication-4b18af7/README.md) with the [unified procedure](0.9.0/rc10/README.md) and durable job history. |
| 0.9 RC11 — workshop acceptance failed | [Verified release](0.9.0/rc11/receipts/publication-0af9947/README.md) with [surface choices and grades](SURFACE.md), guarded cycle controls and linked fresh attempts. |
| 0.9 RC12 — published, acceptance suspended | [Field review](0.9.0/rc13/FIELD-REVIEW.md) records eight decisions without qualification. Preserve the released bytes and earlier false PASS witnesses. |
| 0.9 RC13 — failed archive | [Historical prerelease](0.9.0/rc13/receipts/archive-f57a36cc/README.md) for simulation and comparison only. |
| 0.9 RC14 — [offline trials](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md) | [Clean core](0.9.0/rc14/README.md), useful automatic recovery, exact range proof, common review, bounded diagnostics and deliberate cutover. |
| Field evaluation | Use the actual published candidate on named authorized expendable media and record unexpected behavior, permitted scope, results and usability. Feed reproducible findings into the next candidate or stable work. |
| 0.9 stable | Complete applicable hardware, operator, company, design and 1.0-readiness acceptance (G11); distinct stable build, legacy isolation, rollback and exact-source qualification. Freeze the supported public contract. |
| 1.0 | Consolidate fixes from practical use, independently qualify its actual source/package; review recording defaults and the new saved settings contract. Linux-first scope continues. |
| Later major versions | Consider native non-Linux storage backends, additional adapters and delivery packaging only with independent effect, identity, ownership and lifecycle evidence. |

Historical planning/failed attempts remain in the [RC5 dossier](0.9.0/rc5/README.md). RC7–RC9 publications remain frozen. RC9 failed workshop acceptance; RC10 corrective planning supersedes it. Do not promote stable until actual applicable field/operator and stable acceptance are established. Physical acceptance remains separate from prerelease publication. Each new candidate still requires its own applicable software and delivery evidence. The [stable protocol](0.9.0/STABLE-ACCEPTANCE.md) defines the mandatory external gate. A synthetic PASS, userspace image or full automated suite is not a physical acceptance or a guarantee of no future defects.

## RC14 integration strategy

Use the [acceptance examples](0.9.0/rc14/ACCEPTANCE.md) to establish the new contract before porting algorithms. Exercise independent alternatives, negative controls and interruptions against a simulated clock. Then qualify real utilities on disposable files. Adopt old code only after it meets a new, narrow interface without importing the old controller. Retire displaced code in the integrated replacement.

Earlier command-line, preference and history compatibility are outside the new contract. Preserve historical material for inspection. Keep the companion independent. The [workshop design](0.9.0/rc14/WORKSHOP.md) controls new defaults and the [decision register](0.9.0/rc14/DECISIONS.md) records open policy. Before stable, independently verify the exact package, operator tasks, actual hardware, elapsed sessions and intended deployment.

## First practical qualification

Use the exact release package, a named approved bench and the [physical template](PHYSICAL_QUALIFICATION_TEMPLATE.json). Keep native logs, target-free doctor output, exact version/hash, identity, geometry, actual permitted effect, operator decision, outcomes and deviations. The template contains 19 cases/190 checks; execute the applicable named observation, not an inferred pass.

| Priority | Work | Closure |
| --- | --- | --- |
| P0 | First ordinary SATA/SAS HDD and SSD, including HP/HPE ordinary class | Fresh exact identity/use/layout and effect approval; required write/read/sample/barrier/health outcomes on approved expendable media. |
| P0 | EMC/Sun/3PAR, unusual geometry/PI, actual restricted or contradictory endpoints | Preservation, correct restriction or explicit execution error, destination obligations and no forbidden effects; actual controller evidence. |
| P0 | Unassisted first-use task pilot | Observe novice and experienced users choosing the right target, review, settings, protected default-No decisions, status, recovery and result; record assistance, errors and retest fixes. |
| P1 | NVMe, PATA, Fibre Channel, USB/bridge, storage controller and shared-use combinations | Named path/firmware/tool/sector/security state; do not advertise untested combinations. |
| P1 | Interruptions, actual faulty media, hot removal and multiple independent drives | Retained worker/lease custody, truthful partial coverage, independent target isolation, actual controller/thermal/cache behavior. |
| P1 | Persistent workstation deployment | Trusted system installation, actual starting shell/path, log destinations, physical permissions, process settlement and recover/upgrade/rollback. |
| P2 | Booted guest/rescue and actual RHEL enforcement | Distinct native kernel/SELinux and rescue boot/overlay/persistence observations; image userspace alone is not sufficient. |

Correct reproducible safety, incorrect disposition and data integrity defects before throughput or presentation enhancements. Retain the failing observation as a sanitized test when possible. Evaluate company/work-order acceptance only with the authorized owner. See the [operator procedure](WORKSHOP_PROCEDURE.md).

## Engineering and optimization after the software freeze

The software is decomposed into explicit source owners. Investigate unfinished requirements and measured defects, duplicated responsibility or demonstrated maintenance improvements; preserve independent checks of authority, effect and completion. Keep completed software work distinct from the physical measurements and conditional capabilities below.

| Work | Trigger and acceptance |
| --- | --- |
| Real I/O performance and backend selection | Same authorized effect/range on named drives and HBAs, measured throughput/CPU/RSS, verified persistence and result parity. Compare the approved profile on the same hardware before changing native backend preference. |
| Long-run evidence resource cost | Measure multi-hour recording, synchronization and retained observation memory on actual workload; retain complete requested evidence. The bounded stress harness is not constant-memory proof. |
| Concrete parsing/capability and procedure defects | Capture source/units/unknown/conflicting cases, regression and affected physical controls; no brand-wide success exception or new authority. |
| Architecture, startup and interaction | Profile actual avoidable work, maintain acyclic shared ownership, preserve exact observations/commands, improve only when measured. Apply fixed performance budgets and rerun affected screens. |
| Delivery footprint and maintenance | Preserve full-source reproducibility and linked docs/evidence; prefer the small pyz for portable use. Consider a separately qualified smaller operational source bundle/evidence archive only if lifecycle/links/verification remain intact. |
| Additional Linux/Python environments | Named current versions and actual interpreter execution; explicit unavailable tool/host scope, not compatibility inferred from syntax or brands. |

[Architecture](ARCHITECTURE.md#8-structural-debt-that-remains) · [Performance methodology](PERFORMANCE.md) · [Conditional scope](0.9.0/CONDITIONAL-SCOPE.md).

## Deferred capabilities: not enabled by this roadmap

| Capability | Required review before enabling |
| --- | --- |
| Native DEB/RPM, external repositories or PyPI distribution | Equivalent source and dependency/ownership/actual install-upgrade-rollback-remove lifecycle. Four existing formats remain sufficient. |
| New native read/write, discard or comparison backends | Independently verified exact range/effect/coverage, partial failure, persistence and custody. Use the reviewed method and scope. RC14 proposes optional final discard selected by default only on eligible SSD plans with explicit approval. |
| SCSI unusual-format surface I/O and full PI | Verified host/controller/protocol geometry, protection-tag and completion semantics; no conversion or automatic protection changes in ordinary procedure. |
| Extended security/encryption state/configuration | Authoritative observations and representative examples; no inferred keys, change or unlock. |
| Segmented reads and global resource scheduler | Proven nonoverlap, bounded contention, lease/custody, cancellation and practical performance; preserve independent target and controller ownership. |
| True crash continuation and multi-host fencing | Independent durable authority/identity/coverage design; never retry an ambiguous mutation or inherit an old approval by default. |
| Windows, macOS, BSD and other native platforms | Native identity/use/effect/privilege/actor and persistence contracts plus actual platform and hardware qualification. Linux-only refusal is not native support. |

## Project maintenance and source history

The maintainer must explicitly select a project license; none is inferred. Recover missing original 0.6.0/0.7.0 only from authentic bytes. Preserve reviewed historical releases and independent Adaptive LSBLK bytes. New changes ship in a new version; GitHub release immutability is not required. Retain [source history](HISTORY.md) and [contribution/release instructions](../CONTRIBUTING.md). Dev is the recoverable development branch; a reviewed exact candidate branch publishes only the corresponding non-latest prerelease. Main remains the separately gated stable route.
