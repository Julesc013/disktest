# Stable 0.9 acceptance and 1.0 design readiness

**2 January 2027 AEDT · Stable acceptance open.** [Direct-order decisions](rc14/DECISIONS.md#restart-decisions) and [scope](../ROADMAP.md#development-sequence) identify the current product. G11 follows an independently verified candidate and needs evidence against the delivered software. Use the [physical guide](../PHYSICAL_QUALIFICATION.md) and [private template](../PHYSICAL_QUALIFICATION_TEMPLATE.json). The [older checklist](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/docs/0.9.0/STABLE-ACCEPTANCE.md) records historical expectations. Reconcile their scope before sign-off. This plan grants no waiver.

## 1. Declare the intended support envelope

Stable means the supported software contracts and named deployment claims have evidence. Before the bench session the owner and engineering reviewer record the following inputs.

| Required input | Why it is necessary |
| --- | --- |
| Bench name, Linux distribution/kernel, CPU architecture and installation route | Defines the actual environment being accepted |
| Controller/HBA/bridge, driver and firmware | Different host paths can change identity, command, error and persistence behavior |
| Explicitly expendable targets and independent label/device identifiers | Provides target identity and authority to replace host-visible contents |
| Required protocols/families, logical/physical geometry and relevant restrictions | Determines representative cases and supported/unsupported cells |
| Per-target permitted effects and required ending state | A diagnostics request is not blanket authorization for zeroing, metadata, samples or discard |
| Evidence destination on a different backing device and retention/private-data rules | Prevents destruction of evidence and unnecessary publication of private records |
| Actual operators and responsible engineering/company reviewers | Enables recorded usability and intended-system acceptance rather than assumed sign-off |

Unavailable classes may be explicitly outside the release envelope, with a reason and a next qualification action. A class required by the intended workshop cannot be silently removed to obtain a green release. Retain useful diagnostic/STOP outcomes for unsupported cases; never relabel them PASS.

### Current workshop policy

Use the [restart procedure](rc14/PROCEDURE.md#restart-procedure). Check ordinary HP/HPE handling, HDD Zero and SSD Read defaults and unknown media separately. Both modes include destructive work. Confirm sample, applicable GPT and ext4 work, extent, persistence, fresh final evidence and ending state. Full Zero does not imply a complete comparison. Read cannot promise data preservation. Neither certifies sanitisation. Apply [owner decisions](rc14/DECISIONS.md#owner-decisions-during-planning) to incomplete coverage and missing health. A drive PASS cannot close an incomplete full order.

An EMC, Sun or 3PAR order transfers without a local workload. Keep generic Dell distinct from the Dell EMC manufacturer name. Confirmed or suspected protected ownership remains a separate restriction. Test the exact candidate with no effect on protected devices. The earlier specialist local read, HOLD, FAST and other old outcome expectations are historical. Verify current PASS and FAIL justification, intake-only STOP, administrative end, open investigation and actual worker status separately.

For prolonged jobs run [the concurrency comparisons](rc14/BENCH.md) and [A32](rc14/ACCEPTANCE.md) after verified prerelease publication with separate hardware authority. Include real 12-hour and 63-hour observations, isolated and concurrent cases, control latency, all incomplete jobs and actual interventions. Do not keep writing a completed order merely to fill a duration. Include a 12-job workload within the declared support envelope or disclose the untested capacity.

## 2. Required software work before stable

Freeze the exact DiskTest input. Run the complete supported software matrix, [direct-order cases](rc14/ACCEPTANCE.md#restart-examples) and [offline setup cases](rc14/ACCEPTANCE.md#setup-acceptance). Verify direct and installed use, generated artifacts, concurrent orders, safe denial, recovery and removal. Exercise shared inputs for each affected [product](../../CONTRIBUTING.md#adaptive-lsblk-release-contract) separately. No DiskTest receipt approves a companion.

### Proposed 0.9 boundary

Pending owner review. Qualify the direct Linux order, Read and Zero, the verified sample and applicable GPT/ext4 work, one terminal and test transcript, private debug evidence, and only the interactive paths actually delivered. Exercise a default picker alongside direct name entry if included. Keep one order per process. An omitted optional feature needs an explicit scope decision where an earlier contract required it.

- **Install and recover.** Retain the standalone PYZ, executable setup ZIP and runnable source ZIP plus the checkout route. Exercise personal, system, movable and custom prefixes. Start with the incoming installer for an intact managed predecessor. A structural refusal must preserve the original installation and explain the alternative. Prove an independent fresh install and recovery from matching media. No requirement for every earlier RC to read later formats. Preserve configuration, records, operator data and unrelated programs.
- **Proposed exclusions.** Leave wheels, legacy installer migration, obsolete verbosity combinations, general online updating, alternative media tests and automatic order resumption outside the proposed 0.9 support promise. Record an owner decision on earlier requirements before closing them. Keep the issued archive readers and their original evidence accessible.
- **Release rehearsal.** Exercise the [actual publication workflow](../../.github/workflows/release.yml) in a non-publishing test. Replace its dependency on the retired application layout and validate the exact current assets. A candidate remains a prerelease, leaves latest unchanged and needs its own reviews. A stable release must refuse incomplete G11, wrong branch, changed source, stale receipts or an unintended sibling. Exercise all three built formats and the user-visible launch and repair paths from fresh files. See [the two reproduced mismatches](../WORK_0.9.0.md#2-january-2027--launcher-and-publication-trials).

### Historical data and installation

The replacement is free of legacy settings and internal API compatibility requirements. Use a fresh install from RC27. Preserve prior files without migration. Verify update and rollback between compatible setup 2.0 selections. No inherited permission, target, grade, completed range, in-flight actor or application lease can be assumed. Detect a still-running older owner. Test explicit rejection of incompatible records and safe selection of compatible settings created under the new public contract. Keep historic readers and their evidence in the historical releases.

### Distinct 1.0 dry build

Retain the G11 1.0-readiness exercise. In a disposable worktree build a distinct forward version using the real builder. Compare against the proposed stable input. Do not tag or deploy it. Record source revision, package identities, defaults, observed outcomes and rollback.

1. Exercise each proposed download, source checkout and managed entry with no installed siblings. Check one screen transcript, optional test log and private diagnostics. Test explicit supported choices.
2. Repeat installation, interrupt an upgrade, roll back and preserve edits. Reject incompatible state. Recovery cannot restore device authority.
3. Compare synthetic commands, settled effects, coverage, grade and delivery across versions. Document and test any intentional migration.

**Scope decision required.** The proposed exercise covers three curated downloads. The [previous checklist](https://github.com/Julesc013/disktest/blob/fe94c79c863d17a7993e0ec16ed2c2202032ec1e/docs/0.9.0/STABLE-ACCEPTANCE.md#distinct-10-dry-build) assumed a wheel and older settings and verbosity combinations. Record explicit owner disposition or fulfil the outstanding checks before stable. Repeat compatibility and deployment work with the actual supported versions in the 1.0 betas.

### Public-contract freeze

Review CLI aliases and exit meanings, settings/default/origin rules, event and report schemas, recovery semantics, operation effects and evidence, approval fingerprints, safety holds, platform capabilities, installation ownership and supported UX. Resolve remaining required design debt before stable. Prefer another immutable RC when a material contract needs correction; do not leave an intentional architectural replacement for the 1.0 version bump.

## 3. Execute the physical qualification in bounded stages

Use the exact immutable candidate, its checksums and recorded full runtime identity. Keep raw observations private where required and use consistent sanitized references for public engineering evidence. No routine development test is authorized to choose a host block device automatically.

| Stage | Actual work | Required outcome / stop condition |
| --- | --- | --- |
| Preparation | Record host/tool/controller identities; target-free doctor; independent label/device comparison; work-order effects; journal backing | Unknown identity, use, geometry, authority or custody prevents affected work |
| First representative target | One approved expendable target and the applicable reviewed procedure | Correct route, exact range/accounting, original causes, persistence and truthful final state; stop on any unexpected effect |
| Remaining required classes | Required HDD/SSD/protocol/geometry and bridge/controller cells in the declared envelope | Each has its own actual observations; neighboring or simulated results cannot fill a row |
| Interruption and ownership | Authorised Ctrl+C, Resume, Skip and End trials, aliases and independent parallel targets | Retain actual effects. No duplicate mutation, stale approval or cross-target evidence. |
| Delivery and environment | Real intended system installation and applicable booted rescue/security-policy route | Actual root/system, kernel/driver and persistent/volatile-log behavior; container evidence remains separate |
| Result acceptance | Match every prescribed operation and all five coverage categories to original evidence, final health source, assessment, report and intended system | No HOLD as a new result. No PASS with stale or missing mandatory facts. Preserve an attributed drive failure independently of any DiskTest error. |

Apply [T10-43–58](rc10/README.md#acceptance-register) to the delivered candidate. Compare independently classified good, bad and recovered targets under matched exposures. Include an isolated control, shared-controller pressure and an unaffected controller. Keep all requested jobs in the denominator and identify unexplained omissions, stale post evidence, latency-driven misclassification and operator interventions. Each unresolved discrepancy needs a documented cause, action and retest. Preserve private evidence separately.

Check current temperature advice, warning provenance, late result delivery and log headroom under shared load. Keep [matched controls](rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures) for synthetic extremes. Require zero unexplained production errors. Retain each investigation and prevention test. Disposition historical controls for absent features explicitly.

Use naturally encountered faults or safely modelled software faults where physical fault injection would be unsafe. Do not deliberately overheat a drive, interrupt a controller unsafely, use production media, change sector/PI format, security keys or firmware, or manufacture a disconnect merely to fill a checklist. An unperformed physical fault case remains explicitly unperformed. Flush acknowledgement is not proof of power-loss persistence; a direct-I/O flag is not proof of every controller/cache behavior.

The template statuses are `not_run`, `passed`, `failed`, `blocked`, `not_applicable` and `needs_review`. An exclusion needs a reason. Unknown values remain null. Preserve every failure and intervention, and record the source/environment to which a passing result actually applies.

## 4. Run the unassisted operator pilot

The existing UX plan suggests a small pilot of at least three first-time and two experienced operators. Treat this as a practical proposed pilot, not a statistical population guarantee; record the actual sample and scope. Conduct initial navigation/decision trials with synthetic targets, then any physical trial only on the separately authorized bench.

Observe independent target identification, inspection, correcting the order, declining Start, understanding named mounts and erasure, responding to missing health, using status, Resume, Skip and End, interpreting a limited PASS and finding both records. Include setup, recovery and removal. Record assistance, confusion, mistakes, elapsed time and comments. Count assisted and unassisted results separately. Test the optional menu and field settings when they ship.

There must be no mistaken wrong-target approval, bypassed safety restriction or silently expanded destructive scope. A critical failure blocks acceptance and requires an interface/contract fix plus affected retests. Noncritical confusion needs an explicit disposition. Screenshots and automated PTYs prove output behavior; they do not prove novice comprehension or ease of use.

## 5. Acceptance, source changes and release

The engineering reviewer checks source/package identities, scope, actual results, unresolved findings, regression/performance evidence and exclusions. The designated company owner checks work-order/OEM/part/system rules and the actual deployment envelope. Do not invent reviewer names, approval references or physical observations. Public summaries may cite retained private records by redacted identifiers and hashes without disclosing their raw contents.

Review changes to source, package, controller, firmware, kernel, utility, policy, geometry and deployment. Earlier records describe their original inputs. A changed command, target protection, persistence, grade or delivery path requires affected journeys to be requalified. A material fix requires a new immutable candidate.

Prepare distinct stable bytes only after the required design, software and external work is complete. Check the [actual publication route](../../CONTRIBUTING.md#releases) before changing a version or branch. Run final stable tests, build, packaging and publication validation on that exact input. Seal the [readiness record](rc5/RELEASE-READINESS.json) with G1–G9 and all five G11 components covering physical, operator, company, design and 1.0 readiness. A structural check cannot authenticate the measurements.

Merge and publish stable only after those checks. Independently verify the public stable source/tag/assets and download/rebuild outcome. Deploy within the accepted scope with the prior software and evidence retained for rollback. Future 1.0 publication still requires its own exact-source release decision.
