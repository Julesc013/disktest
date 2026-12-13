# Stable 0.9 acceptance and 1.0 design readiness

**13 December 2026 AEDT · Stable acceptance open.** RC9 failed field acceptance. The [unified RC10 specification](rc10/README.md) and its software verification precede candidate delivery. G11 follows the independently verified [prerelease](https://github.com/Julesc013/disktest/releases) and requires evidence on the delivered bits. Record actual observations against the [physical guide](../PHYSICAL_QUALIFICATION.md) and [19-case, 190-check template](../PHYSICAL_QUALIFICATION_TEMPLATE.json). Retain the underlying [release controls](rc5/COMPLETION-PLAN.md) and [test plan](rc5/TEST-PLAN.md).

## 1. Declare the intended support envelope

Stable means the accepted software contracts and named deployment claims have evidence. It does not mean every drive, controller, firmware or future Linux version has been tested. Before the bench session, the owner and engineering reviewer must identify:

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

### HP/HPE policy is clarified; exact-candidate and physical evidence remain

The owner's 4 December clarification, retained in the [0.8.5 work record](../WORK_0.8.5.md#hphpe-workshop-policy-correction-added-before-publication), establishes a full-read workshop default to save time. Applicable samples and temporary metadata/filesystem work remain in the common procedure; explicitly selected or required full-zero HDD work and eligible opt-in SSD discard use the ordinary gates. This is not a blanket brand-based write prohibition.

The erroneous RC5 brand-only full-zero `dd` hold was corrected at `d500212` with focused positive/negative regressions. Qualify the exact candidate and actual target; do not ask for the already-given general policy decision again. See [policy reconciliation](rc5/POLICY-RECONCILIATION.md). SSDs retain the common sample-and-read procedure without full zero. Each real target still requires its actual permitted effects, preservation rules, controller/geometry support, ownership, reviewed plan and ending state. Explicit site/OEM restrictions remain binding; a CLI acknowledgement does not override them. No existing physical result or unperformed full-zero check is promoted to PASS.

### Specialist preservation and status are implemented within a bounded scope

Observed EMC/Sun/3PAR targets and the closed built-in preservation routes now permit baseline observations, one eligible full logical read and final observations. No firmware-test start, host write, discard or detach is admitted by this route. Independent target/geometry/current-use gates and explicit site handoffs remain binding. Exact local completion with only separately recorded intended-system obligations pending returns `stop-local`, exit 4; it does not qualify the drive for its intended system. Other missing required work or unresolved evidence remains HOLD, and genuine faults retain precedence.

The managed native-worker status now retains reported progress, shows output and byte-progress ages separately, and uses the current task observation for truthful state and confirmed-pause accounting. It does not establish completed coverage or hardware quiescence. Use the [adopted RC5 decisions](rc5/ADAPTIVE-PROCEDURE-DECISIONS.md) and [RC6 integration review](rc6/REVIEW-20261209.md) for implemented actor status, selection origins, target-bound classification and structured SCSI observations. Record what the actual controller, tools and operator can observe. An unusual-format surface read needs its own qualified route.

## 2. Required software work before stable

### Explicit stable recovery readers

The [explicit reader and producer mappings](../../source/disktest/saved_settings.py#L57-L104) include RC10. The prepared 0.9.0 reader accepts its own records, RC1 through RC10 and 0.8.5. The prepared 1.0.0 reader additionally accepts its own records. Older readers reject unreviewed future producers. Rehearse these migrations with the distinct delivered packages and test explicit restrictions, new fault-limit selections, interrupted jobs and unknown future schemas. A new stability policy needs its own migration and binding review.

`tests/test_stable_recovery_090.py` exercises the actual producer, parser and restore path with patched version identities, synthetic targets and temporary journals. It covers own-version records, supported historical migrations, negative future/unknown cases, explicit log choices, current identity/policy binding, and the separation of settings from old approval and coverage. This is focused code evidence, not an executed stable/1.0 package lifecycle. The [retained receipt](rc5/receipts/stable-settings-workflow-20261207.json) records 61 passing focused methods, independent recovery/logging checks and workflow assertions. Run the same applicable contract against distinct delivered version bytes before stable acceptance.

Each migration restores valid selections only. Test that target references, approval, attestations, completed bytes, qualified results, leases, outstanding workers and evidence from another invocation are never inherited as authority. Preserve explicit log None/Debug/other levels and inventory choices; distinguish an absent old preference from an ambiguous legacy installer Boolean.

### Distinct 1.0 dry build

Use an isolated disposable worktree and package outputs, not the release branch, tag or deployed workshop prefix. Use the explicit prepared 1.0 reader semantics and build all four formats from that source. Execute actual source/portable/installed/wheel routes with isolated settings:

1. Unset optional activity logging resolves to None in RC9, prepared stable 0.9 and 1.0; the private Debug journal remains on. RC7 and RC8 recorded Verbose by default.
2. Explicit None/Debug and supported older choices remain explicit and win over the new default; screen output remains independently selected.
3. Upgrade from the exact RC6 and stable preparation packages preserves valid settings and unrelated files. Repeat is idempotent.
4. Recovery restores selections without authority. Invalid or future input is rejected safely with the documented machine/human output and exit status.
5. Rollback/downgrade restores the correct prior software and recorded shell state without deleting later operator edits, other-product files or logs.
6. Procedure effects, required evidence, commands, reports and UX remain the accepted contract apart from the reviewed version/default migration.

Record exact build source, all format hashes and actual outcomes. Mocking the version in a unit test is useful but does not complete this delivered-product exercise. The dry build does not authorize a 1.0 publication.

### Public-contract freeze

Review CLI aliases and exit meanings, settings/default/origin rules, event and report schemas, recovery semantics, operation effects and evidence, approval fingerprints, safety holds, platform capabilities, installation ownership and supported UX. Resolve remaining required design debt before stable. Prefer another immutable RC when a material contract needs correction; do not leave an intentional architectural replacement for the 1.0 version bump.

## 3. Execute the physical qualification in bounded stages

Use the exact immutable candidate, its checksums and recorded full runtime identity. Keep raw observations private where required and use consistent sanitized references for public engineering evidence. No routine development test is authorized to choose a host block device automatically.

| Stage | Actual work | Required outcome / stop condition |
| --- | --- | --- |
| Preparation | Record host/tool/controller identities; target-free doctor; independent label/device comparison; work-order effects; journal backing | Unknown identity, use, geometry, authority or custody prevents affected work |
| First representative target | One approved expendable target and the applicable reviewed procedure | Correct route, exact range/accounting, original causes, persistence and truthful final state; stop on any unexpected effect |
| Remaining required classes | Required HDD/SSD/protocol/geometry and bridge/controller cells in the declared envelope | Each has its own actual observations; neighboring or simulated results cannot fill a row |
| Interruption and ownership | Approved bounded Ctrl+C/resume/skip/confirmed quit; aliases and independently authorized parallel targets | Actual actor/custody state retained; no duplicate mutation, stale approval or cross-target evidence |
| Delivery and environment | Real intended system installation and applicable booted rescue/security-policy route | Actual root/system, kernel/driver and persistent/volatile-log behavior; container evidence remains separate |
| Result acceptance | Match every prescribed operation and all five coverage categories to original evidence, final health source, assessment, report and intended system | No HOLD as a new result. No PASS with stale or missing mandatory facts. Preserve an attributed drive failure independently of any DiskTest error. |

Apply [T10-43–58](rc10/README.md#acceptance-register) to the delivered candidate. Compare independently classified good, bad and recovered targets under matched exposures. Include an isolated control, shared-controller pressure and an unaffected controller. Keep all requested jobs in the denominator and identify unexplained omissions, stale post evidence, latency-driven misclassification and operator interventions. Each unresolved discrepancy needs a documented cause, action and retest. Preserve private evidence separately.

Compare guard-off and explicitly guarded operation under ordinary bench temperature changes. Check displayed warning source, selected versus effective settings after migration, late result delivery and evidence headroom under shared load. Use the [matched controls](rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures) for synthetic extremes. Reconcile every production error with its retained investigation and prevention test. Require zero unexpected errors on the supported qualification rerun while preserving the original counts and any untested scope.

Use naturally encountered faults or safely modelled software faults where physical fault injection would be unsafe. Do not deliberately overheat a drive, interrupt a controller unsafely, use production media, change sector/PI format, security keys or firmware, or manufacture a disconnect merely to fill a checklist. An unperformed physical fault case remains explicitly unperformed. Flush acknowledgement is not proof of power-loss persistence; a direct-I/O flag is not proof of every controller/cache behavior.

The template statuses are `not_run`, `passed`, `failed`, `blocked`, `not_applicable` and `needs_review`. An exclusion needs a reason. Unknown values remain null. Preserve every failure and intervention, and record the source/environment to which a passing result actually applies.

## 4. Run the unassisted operator pilot

The existing UX plan suggests a small pilot of at least three first-time and two experienced operators. Treat this as a practical proposed pilot, not a statistical population guarantee; record the actual sample and scope. Conduct initial navigation/decision trials with synthetic targets, then any physical trial only on the separately authorized bench.

Observe target/serial selection, understanding destructive effects and missing requirements, adjusting settings/coverage, choosing display/log independently, Back/Help/quit navigation, changing drives, default-No decisions, pause/resume, skip/quit consequences, interpreting Result/Why/Next and finding/saving evidence. Record task success, assistance, wrong selections, confusion, time and comments. An assisted task is not counted as unassisted success.

There must be no mistaken wrong-target approval, bypassed safety restriction or silently expanded destructive scope. A critical failure blocks acceptance and requires an interface/contract fix plus affected retests. Noncritical confusion needs an explicit disposition. Screenshots and automated PTYs prove output behavior; they do not prove novice comprehension or ease of use.

## 5. Acceptance, source changes and release

The engineering reviewer checks source/package identities, scope, actual results, unresolved findings, regression/performance evidence and exclusions. The designated company owner checks work-order/OEM/part/system rules and the actual deployment envelope. Do not invent reviewer names, approval references or physical observations. Public summaries may cite retained private records by redacted identifiers and hashes without disclosing their raw contents.

Changes in software, controller, firmware, kernel, utility, transport, policy or target geometry require an impact review and affected reruns. Old results remain valid descriptions of the old case, not an automatic pass for a new one. Material fixes after RC5 require a fresh candidate and new relevant evidence; do not replace an immutable RC5 tag or asset.

Prepare distinct stable bytes only after required design/software/external closure. The stable workflow's `main` push filter now names the actual version owner, `source/disktest/version.py`; launcher/tooling-only changes do not satisfy that push trigger. This correction is part of `c8c48ea`. The manual dispatch route and independent publication guards remain. Qualify the branch, version and readiness behavior on the exact candidate; the corrected filter is not a release authorization or hosted execution receipt. Run the final stable suite, build, packaging and publication validation on that exact commit. Seal the [readiness record](rc5/RELEASE-READINESS.json) with all G1–G9 evidence and G11's physical, operator, company, design and 1.0-readiness components. The guard checks source-bound records; it cannot authenticate the underlying measurement.

Merge and publish stable only after those checks. Independently verify the public stable source/tag/assets and download/rebuild outcome. Deploy within the accepted scope with the prior software and evidence retained for rollback. Future 1.0 publication still requires its own exact-source release decision.
