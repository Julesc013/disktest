# DiskTest roadmap

**RC13 development.** Follow the [implementation specification](0.9.0/rc13/WORKSHOP-PLAN.md), [active queue](../TODO.md) and [test continuity protocol](0.9.0/rc13/ACCEPTANCE.md#test-continuity). RC12 acceptance is suspended.

DiskTest has one Linux application and one adaptive procedure, delivered as complete source, single-file Python archive and a managed command, with ordinary Python packaging for development. The goal is an auditable, workshop-ready foundation rather than an expanding series of unrelated rewrites. [Current qualification](0.9.0/QUALIFICATION-STATUS.md) · [Support envelope](SUPPORT_MATRIX.md) · [Working checklist](../TODO.md).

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
| 0.9 RC13 — development | [Replace the controller in place](0.9.0/rc13/WORKSHOP-PLAN.md). Reconcile cleanup, separate SCSI evidence, restore predictable controls, keep progress visible and verify installation selection. Independent software gates precede a supervised candidate. |
| Field evaluation | Use the actual published candidate on named authorized expendable media and record unexpected behavior, permitted scope, results and usability. Feed reproducible findings into the next candidate or stable work. |
| 0.9 stable | Complete applicable hardware, operator, company, design and 1.0-readiness acceptance (G11); distinct stable build, migration and exact-source qualification. Freeze the supported public contract. |
| 1.0 | Consolidate fixes from practical use, independently qualify its actual source/package; preserve the RC9 default-off optional recording and explicit saved choices. Linux-first scope continues. |
| Later major versions | Consider native non-Linux storage backends, additional adapters and delivery packaging only with independent effect, identity, ownership and lifecycle evidence. |

Historical planning/failed attempts remain in the [RC5 dossier](0.9.0/rc5/README.md). RC7–RC9 publications remain frozen. RC9 failed workshop acceptance; RC10 corrective planning supersedes it. Do not promote stable until actual applicable field/operator and stable acceptance are established. Physical acceptance remains separate from prerelease publication. Each new candidate still requires its own applicable software and delivery evidence. The [stable protocol](0.9.0/STABLE-ACCEPTANCE.md) defines the mandatory external gate. A synthetic PASS, userspace image or full automated suite is not a physical acceptance or a guarantee of no future defects.

## Incremental architecture work

**RC13.** Replace competing scheduling, cleanup, diagnostic and presentation decisions in place. Keep the [architecture map](ARCHITECTURE.md#target-layout), existing proof boundaries and independent product sources. Use the [seven units](0.9.0/rc13/WORKSHOP-PLAN.md#first-development-session) and require T13-01 through T13-31 before a supervised candidate. This is the software threshold. The actual field decision follows delivery.

**Next field iteration.** Start with T13-32. Redesign a backend only when named evidence shows a support gap. First reproduce the new failure on the same source and matched controls. Require measured improvement with no hidden lost cases. Consider a clean restart only if the [same independent traces](0.9.0/rc13/DESIGN.md#when-to-abandon-this-implementation) demonstrate that existing boundaries cannot support the required proof. Defer new effects, automated cross-process mutation and additional operating systems.

**Before stable.** Require separate elapsed endurance, named bench, unassisted operator and company acceptance, prior settings and history compatibility, installation and rollback, and the exact stable-source release checks. Stabilise Linux contracts before adding new platforms.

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
| Real I/O performance and backend selection | Same authorized effect/range on named drives and HBAs, measured throughput/CPU/RSS, verified persistence and result parity. Do not change the HDD full-zero/default read strategy or introduce fio-first HDD reads from synthetic timing alone. |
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
| New native read/write, discard or comparison backends | Independently verified exact range/effect/coverage, partial failure, persistence and custody. Retain existing approved dd/fio/blkdiscard contracts and opt-in final discard. |
| SCSI unusual-format surface I/O and full PI | Verified host/controller/protocol geometry, protection-tag and completion semantics; no conversion or automatic protection changes in ordinary procedure. |
| Extended security/encryption state/configuration | Authoritative observations and representative examples; no inferred keys, change or unlock. |
| Segmented reads and global resource scheduler | Proven nonoverlap, bounded contention, lease/custody, cancellation and practical performance; preserve independent target and controller ownership. |
| True crash continuation and multi-host fencing | Independent durable authority/identity/coverage design; never retry an ambiguous mutation or inherit an old approval by default. |
| Windows, macOS, BSD and other native platforms | Native identity/use/effect/privilege/actor and persistence contracts plus actual platform and hardware qualification. Linux-only refusal is not native support. |

## Project maintenance and source history

The maintainer must explicitly select a project license; none is inferred. Recover missing original 0.6.0/0.7.0 only from authentic bytes. Preserve reviewed historical releases and independent Adaptive LSBLK bytes. New changes ship in a new version; GitHub release immutability is not required. Retain [source history](HISTORY.md) and [contribution/release instructions](../CONTRIBUTING.md). Dev is the recoverable development branch; a reviewed exact candidate branch publishes only the corresponding non-latest prerelease. Main remains the separately gated stable route.
