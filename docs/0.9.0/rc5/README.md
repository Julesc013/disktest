# DiskTest 0.9.0 RC 5 — 1.0 foundation programme

> **Historical status — 9 December 2026 (AEDT).** [RC5 is published](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.5) at `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`.
> The original content below retains its dated review, planning and design scope; pending/current status wording describes that checkpoint.
> Current work: [RC6 status](../rc6/STATUS.md) and [RC6 plan](../rc6/PLAN.md).

**Current closeout — 8 December 2026:** See the [integrated RC5 review](RC5-CLOSEOUT-20261208.md)
and [retained exact evidence](receipts/qualification-7e0b6d4/README.md).
Integrated software, screen/requirement/delivery review is complete within
its declared scope. Current actions are reviewed register seal, exact
sealed-source validation and immutable candidate publication/verification.
The following earlier stage/status text retains historical source and
accepted design/qualification contracts; its earlier open software items
are superseded by the current [completion register](completion-register.csv).
Stable hardware/operator/company/design acceptance remains external.

---

Latest: [7 December finishing status](FINISHING-STATUS-20261207.md) and [latest exact support qualification](receipts/final-support-qualification-20261207.json).

**Opened:** 6 December 2026 (AEDT). **Updated:** 7 December 2026 (AEDT). **Status:** active implementation; strong source-bound software baseline, incomplete charter, not published. Start with the [current completion plan](COMPLETION-PLAN.md), [TODO](../../../TODO.md), [remaining-action register](completion-register.csv), [test plan](TEST-PLAN.md) and [stable acceptance](../STABLE-ACCEPTANCE.md). The intake below is historical, not the current runtime identity.

The aim is to make stable 0.9 the final coherent architecture, experience and delivery contract for 1.0. A subsequent 1.0 should principally change the version and the unset activity-file default from debug to verbose, plus fixes demonstrated by qualification. It should not require another architectural rewrite, another user workflow or a second installer.

**First M1 correction implemented:** `d500212` restores the accepted HP/HPE
full-read default with selected/required HDD zero under ordinary gates, and
recognizes explicit 3PAR evidence separately. Its 234 focused methods pass;
final-source and physical qualification remain separate. See
[policy reconciliation](POLICY-RECONCILIATION.md) and the
[adaptive procedure decisions](ADAPTIVE-PROCEDURE-DECISIONS.md) for the complete
workflow, geometry/PI, specialist-read, override, status and release contracts.

## Latest recovery and design checkpoint

[7 December recovery design](RECOVERY-DESIGN-20261207.md) records the current failed hosted runs, verified separate capture branch, concrete P0 fixture/binding recovery, architecture and procedure decisions, and [supplemental fixture coverage design](RECOVERY-FIXTURE-DESIGN.csv). It prioritizes existing acceptance work rather than replacing the 86-row register. No release gate is closed by this planning checkpoint.

## Authoritative intake

- Published RC4: [v0.9.0-rc.4](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.4), commit `ab611498f3c0c3a3e660eca3ac373bc44a391170`, Git tree `e12c6ea34178b0be5bbcc413da8ce5cbb8d5854d`.
- Intake dev: `324454c77b0be0d1901df554eae7e67ac5da4fac`, tree `0682ce65a8204b00ebc3cf8ae166b3bf2943d2d0`. It includes the postpublication logging correction at `6e165a40fce00bacbceb692f8640660899826933`.
- Intake authored runtime SHA-256 tree: `f2b8f2b749fc37b0b39f7a64aaf60661df042263eed5e18dbf6be0aac6130ff8`. The unchanged launcher version still says RC4; the runtime is **not** the immutable RC4 distribution.
- Latest stable at intake: [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). No RC5, stable 0.9 or 1.0 release is implied by this plan.
- The full RC4 publication record and all authentic earlier documents remain [historical evidence](../rc4/PUBLICATION-VERIFICATION.md); the [original 129 requirements](../requirement-status.csv) remain intact.

## Read in this order

| Document | Purpose |
| --- | --- |
| [COMPLETION-PLAN.md](COMPLETION-PLAN.md) | Current finite milestones, blockers, release boundaries and evidence policy |
| [POLICY-RECONCILIATION.md](POLICY-RECONCILIATION.md) | Confirmed HP/HPE policy, historical regression and implemented first M1 correction |
| [ADAPTIVE-PROCEDURE-DECISIONS.md](ADAPTIVE-PROCEDURE-DECISIONS.md) | Unified procedure, handling classes, PI/geometry, scoped overrides, recovery, UI/logging and RC5/0.9/1.0 decisions |
| [TEST-PLAN.md](TEST-PLAN.md) | Focused checks, frozen-source matrix, missing coverage and invalidation |
| [completion-register.csv](completion-register.csv) | Current remaining action for all 51 work, 24 FIO and 11 FIX items |
| [RELEASE-READINESS.json](RELEASE-READINESS.json) | All-open reviewed publication gate; software CI is separate |
| [Retained qualified baseline](receipts/qualification-8f0cf6d/README.md) | Full original hosted validation plus scoped actual development receipts |
| [REPORT.md](REPORT.md) | Audited state, reproduced defects, legacy inventory, actual receipts and residual scope |
| [FIO-AND-CAPABILITY-STRATEGY.md](FIO-AND-CAPABILITY-STRATEGY.md) | Actual RC4 fio/fallback audit, supplied-package investigation, new F19 defect and per-operation design |
| [fio-capabilities.csv](fio-capabilities.csv) | 24 supplemental backend/evidence work items mapped to the original RC5 ledger |
| [FIXTURE-MATRIX.md](FIXTURE-MATRIX.md) | Executable synthetic safety and fio matrix, historical replay, target-specific partition-warning gap and 11 supplemental acceptance items |
| [DESIGN.md](DESIGN.md) | RFC-like target contracts for requests, events, journal, commands, startup, data, boundaries and maintainability |
| [DELIVERY-AND-COMPATIBILITY.md](DELIVERY-AND-COMPATIBILITY.md) | Install routes and artifact lifecycle, exact RC4 environment evidence, all-minor CPython and named OS matrix |
| [UX-AND-DOCUMENTATION.md](UX-AND-DOCUMENTATION.md) | Screen-by-screen design, measured current terminal journeys, full capture and tutorial requirements |
| [PLAN.md](PLAN.md) | Ordered work packages and release acceptance gates, including concrete red/positive controls |
| [work-items.csv](work-items.csv) | Machine-readable open RC5 requirement and acceptance register |
| [traceability.csv](traceability.csv) | Every R3 requirement, RC3 finding, amendment decision and RC4 work package carried forward |
| [IMPLEMENTATION-HANDOFF.md](IMPLEMENTATION-HANDOFF.md) | Crash/fresh-chat entry and the first coding steps |
| [receipts/INTAKE.json](receipts/INTAKE.json) | Source-bound planning checks and precise evidence limits |
| [audit_baseline.py](audit_baseline.py) | Reproducible synthetic and static intake audit; never operates on a physical target |
| [audit_delivery.py](audit_delivery.py) | Reproducible actual RC3/RC4 downloaded-package checks in disposable user prefixes and virtual environments |
| [screens.csv](screens.csv) | Screen/state coverage register, required actual capture and semantic checks |
| [Original planning validation](receipts/PLANNING-VALIDATION.json) · [checker](validate_plan.py) | Source-bound intake planning checkpoint before the fio amendment, not a candidate qualification |
| [Fio and amendment evidence](receipts/fio-assets-and-test-context.json) | Supplied file identities, actual RC4/dev regular-file receipts, limitations and prerequisite failures |
| [Fio amendment checks](receipts/fio-amendment-validation.json) · [checker](validate_fio_amendment.py) | 24 backend mappings, receipt identities and exact F19 controls; not a product qualification |
| [Extended planning validation](receipts/FIO-PLANNING-VALIDATION.json) | Planning and documentation consistency at this fio amendment, not RC5 qualification |
| [Current quick start](../../QUICKSTART.md) | Published download routes and explicitly labelled development behavior |

## Direction and scope

1. Fix the demonstrated gaps before changing working procedure logic. Preserve the authoritative admission, worker settlement, recovery and coverage contracts. A blocked or unknown target remains blocked.
2. Use a single invocation event and request system. Human and machine projections, protected journals, internal/native command lifecycle, progress, dialogue, final assessment and installation/launch messages must agree within clearly declared scopes. Do not create a second source of permission.
3. Restore automatic advisory inventory for a human bare wizard: independently available Adaptive LSBLK, stock lsblk, a bounded basic alternative, or an explicit custom provider / none. Start before the internal selector, with a protected evidence prelude and configurable five-second provider deadline. The formatted listing never authorizes a target.
4. Linux is the full procedure support target for 0.9/1.0. Debian is mandatory. Expand actual Linux userspace, guest/kernel and rescue evidence, including official RHEL-derived lanes. The latest owner direction also requests inexpensive BSD/macOS/other Unix exploration: separate the platform mechanisms now and attempt native **target-free** compatibility where feasible, with explicit refusal for unqualified storage operations. Native non-Linux device execution still needs a later separately qualified port; Windows 10 and Windows 7 remain tracked targets, not claims.
5. Preserve Python 3.8 compatibility if safe; actually execute on every minor series 3.8 through 3.15 and the latest 3.16 preview. Mark old and preview interpreters honestly. Keep single-file portable and source-folder execution and a usable ordinary user/system installation.
6. RC5 is a large, intentional breaking-change window. Each permitted break has a migration, user-visible reason, positive control and independent regression. Preserve valid prior settings and the ability to roll back deployed software.
7. Freeze the 1.0 design before stable 0.9, with actual named hardware/controller and unassisted operator evidence for claims. RC5 can be published as an explicitly bounded software prerelease when its own gates pass. If the design is still wrong, use another immutable candidate before stable.

The original intake introduced no runtime change. Subsequent dev commits implement substantial RC5 behavior; their exact [implementation checkpoints](IMPLEMENTATION-STATUS.md) and [current completion plan](COMPLETION-PLAN.md) govern recovery. No RC5 publication or stable promotion is implied by the version string, plan or passing historical software matrix.
