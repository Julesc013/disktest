# DiskTest 0.9.0 candidate qualification status

## RC10 software integration · 14 December 2026 AEDT

Use [Revision 3 and the acceptance register](rc10/README.md#acceptance-register), [current work](../WORK_0.9.0.md) and the [release checklist](../../TODO.md). Previous qualification records apply only to their recorded source. The [publication register](rc5/RELEASE-READINESS.json) is open.

| Decision | Current position |
| --- | --- |
| Can I try the software? | Use the [simulation](../QUICKSTART.md) on the current checkout. |
| Are the earlier failures covered? | Check the [original failures](rc10/POSTMORTEM-AND-PLAN.md#failure-register), current tests and linked checkpoint together. A passing transfer and a complete assessment are separate observations. |
| Can an RC be published? | Follow the [review and seal procedure](rc10/IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence) on the exact integrated commit. |
| Can I promote it to stable? | [Stable acceptance](STABLE-ACCEPTANCE.md) requires the workshop pilot on the delivered candidate and separate stable qualification. |

## Historical RC10 acceptance scope · 13 December 2026 AEDT

Revision 2 introduced the temperature and delivery controls. The [8bc8d3f workflow](https://github.com/Julesc013/disktest/actions/runs/49089739647) passed the old expectations. The [fresh audit](rc10/CONTINUATION-AUDIT.md#revision-2-baseline) reproduced incomplete and inconsistent post evidence, thermal qualification vetoes, restored settings overriding current selections and premature PASS output. A late Debug close failure also left a passing simulated export. T10-43–58 remain open. See the [work log](../WORK_0.9.0.md) for exact checks. A green documentation build does not qualify the proposed runtime.

## Earlier RC10 unattended completion review · 13 December 2026 AEDT

[Baseline 4bffa91](https://github.com/Julesc013/disktest/actions/runs/49056930920) passed its existing software workflow. The [overnight review](rc10/OVERNIGHT.md) reproduces premature exits across the full range of incident round settings and shows why classifying a drive alone does not establish coverage. Unclassified jobs and unexamined reachable intervals remain operational failures. The new unattended coordinator, U01–U12, elapsed soak and subsequent candidate qualification are open. No hardware credit is claimed.

## Earlier RC10 continuation requirements · 13 December 2026 AEDT

[Integrated a508242](rc10/QUALIFICATION-a508242.md) passed the previous software qualification including all nine Python suites and the twelve userspaces. The new [investigation audit](rc10/CONTINUATION-AUDIT.md) shows that some cases stop before useful follow-up, and that one late failure can leave valid independent observations without stage credit. Apply the [new acceptance tests](rc10/CONTINUATION-VALIDATION.md) to the revised execution model. A planning or characterization commit cannot close these requirements. G1–G9 remain open. The physical evaluation follows prerelease publication.

## Earlier 13 December checkpoint · before a508242

Use the [current software review](rc10/SOFTWARE-REVIEW-2026-12-13.md) and [development checkpoint](../WORK_0.9.0.md) to identify the runtime being qualified. [7404865](https://github.com/Julesc013/disktest/actions/runs/48984647912) failed an SSD timing threshold. [330db15](https://github.com/Julesc013/disktest/actions/runs/48998885393), [1df012c](https://github.com/Julesc013/disktest/actions/runs/49000989379) and [8e5be29](https://github.com/Julesc013/disktest/actions/runs/49003023725) each passed 23 hosted jobs. Additional inconsistent native reports exposed false passes after those runs. The shared decoder in [f8ab032](https://github.com/Julesc013/disktest/commit/f8ab03255ecb7c80b20f3e309d1d1fa5fa589dd0) needs its own integrated verification. Independent review and publication remain separate from software verification. Physical workshop evaluation follows candidate delivery and remains required before stable.


## RC10 exact integrated software qualification passed — 12 December 2026 AEDT

The exact integrated dev source `c0adea1386c3f53f4e4842ea15e864b6b9d86fe1` (tree `06b10ae57744aa9025446f4d113e2157c6add796`, runtime `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`) [Verify 48963863405](https://github.com/Julesc013/disktest/actions/runs/48963863405) **passed all 23 jobs**; publication preflight passed. Independently downloaded and SHA-256 verified all 21 lane ZIPs plus official assembled validation artifact, all nine 2,474-method/51-CLI lanes with no skips/errors/failures, 12 named userspaces, 67 native disposable-file checks, 82/434 representative screen, 149/149 actual isolated administrator lifecycle, unchanged applied profile HDD +10.97% / SSD +9.67% passed. Independently reassembled official 20,555,530-byte VALIDATION.json **byte-identically**, SHA-256 `5539a07b51b42680ad2a4a4e1cd9f55e8905bce76e463d247d5c4a167be86dbf`. [Exact qualification supplement](rc10/FINAL-LOCAL-QUALIFICATION-c0adea1.md) and [all 51 synthetic outcomes](rc10/SCENARIO-MATRIX-c0adea1.md); canonical report covers 22 requirements, 42 test families and all fourteen stage operations; first five merges plus performance merge, 24 commits, all runtime work on dev. Exact final local suite 2,474/14 fio skips, 145 user install, full 82/434 and repeated four-format/package verification passed. Subsequent documentation-only integration does not change the tested runtime or retroactively qualify new source input; review/seal and final exact candidate qualification still required. No physical, workshop/operator/company/independent stable acceptance, no RC10 release/tag/branch, no main/latest-stable change. G1–G9 remain unsealed; next W8 actual controlled pilot, owner/site/license decision and independent gate review, then W9/W10 only if applicable. Preserve actual predecessor performance failures and current successful source-bound evidence.

## RC10 corrected integrated development — 12 December 2026 AEDT

[Resumed engineering and acceptance report](rc10/RESUMED-ENGINEERING-REPORT-2026-12-12.md). Corrected remote work source `0538a01`, runtime `6fb33538dd4d9f36d0af8f180e4c8bfd330b5f9695f7d39296ac2d35f3421296`: 2,474 local methods, 2,460 passes, 14 native-fio skips, zero failures/errors; 51/51 CLI, 82/434 representative terminal review, 145/145 actual isolated ordinary-user lifecycle, reproducible delivery and 35/12,312 source/extracted checks. Applied corrected paired profile passed all five cases/100 processes. Preserve actual first integrated hosted [Verify 48961675275](https://github.com/Julesc013/disktest/actions/runs/48961675275): nine suite/CLI lanes, 12 userspaces, 82/434 and 67 disposable native checks passed, applied profile HDD/SSD failed, later admin/assembly skipped; all 21 downloaded artifact digests independently checked. New corrected dev must complete exact hosted qualification and reviewed seal. No physical, unassisted operator, site policy or public RC10 acceptance; readiness open, no release or main/stable promotion.

## RC10 implementation in progress — 12 December 2026 AEDT

The [integrated development checkpoint](rc10/IMPLEMENTATION-STATUS-2026-12-12.md) records actual committed code and focused results. The local tree at integration `8166fb3` was published to GitHub dev at `20ac3f6` and passed 127 focused methods. These are not final qualification. The RC10 readiness register is open; the actual release candidate, physical pilot, unassisted operator acceptance and stable promotion are outstanding.

## Expanded RC10 corrective planning — 11 December 2026 AEDT

The [expanded RC10 plan](rc10/POSTMORTEM-AND-PLAN.md) is ready for failure-first implementation preparation: 22 requirements and 42 acceptance specifications, covering existing RC9 field defects plus correct unattended recovery across every stage, localized approved write/verify and stable outcomes, precise sample/stage coverage, independent recording and job-state/report paths and semantic terminal focus/readability. The [source audit](rc10/SOURCE-AUDIT-AND-VALIDATION.md) is tied to dev e07338ccb31aec4aa1a90f657ba040c69dc20bd0; 86 existing focused methods passed on Python 3.12.16 after restoring exact missing fixtures, and eight offline witnesses established baseline mechanisms. This is planning evidence, not RC10 qualification. All W2–W10 implementation, software, package, applicable site acceptance, physical and operator gates remain open; W2 independent failing fixtures next. No runtime or published artifact modified; no new release or promotion authorized.

## RC9 field rejection — RC10 planning, 11 December 2026

**RC9 is not workshop-ready. Stable promotion remains blocked.** The new [field postmortem and RC10 corrective specification](rc10/POSTMORTEM-AND-PLAN.md) records eight RC9 wizard invocations without a completed qualifying procedure, plus a separate successful doctor. Offline exact RC9 source witnesses identify cross-layer model refusal, ATA diagnostic role misclassification, ambiguous SCSI activity, missing baseline provenance and ENODATA classification. The field medium error and installer usability failures require independent corrective work. Historical G1–G10 software and public verification receipts are unchanged; they were not physical acceptance. All RC10 implementation, fresh qualification and field acceptance remain open. Preserve RC9 and prior release bytes.

## RC9 published and independently verified

The [RC9 prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.9) was published from `430bb4ce51f4541e8ce15bb9556d540103385b74` on 11 December 2026 13:20:22 AEDT. [Final candidate workflow](https://github.com/Julesc013/disktest/actions/runs/48694622458) and [retained public-delivery receipts](rc9/receipts/publication-430bb4c/README.md) establish G1–G9 and G10 independently for the exact public bytes. All seven assets were downloaded and checked, all 10 smoke/entry checks passed. Prior RC7 and RC8 publications, main and stable remain preserved. Keep the released tag/assets unchanged. Next is the authorized physical workshop retest and actual hardware/operator/stable evidence, not stable promotion or a claim of guaranteed completion.

## RC9 development-source qualification reviewed

[RC9](rc9/receipts/qualification-2f3d3e5/README.md) addresses the workshop ownership-race, diagnostic-admission, recovery and recording defects. The [actual hosted development-source qualification](https://github.com/Julesc013/disktest/actions/runs/48690729664) passed on `2f3d3e52a9d8fb54a933b8aa322404643dfa964b`. Reviewed G1–G9 evidence is available for sealing; actual candidate publication and independent fresh-public-download verification remain separate. Stable and physical acceptance remain open.

## RC8 published and independently verified

The [RC8 plan](rc8/PLAN.md) addresses observed progress, navigation, recording, protected-target selection, installation and distribution defects. RC7 remains the immutable published evaluation baseline. The [published RC8 prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.8) passed the final exact-source [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/48479073828) and independent public-download checks. See the [actual publication receipts](rc8/receipts/publication-840b189/README.md). Physical and operator acceptance remain outstanding; older receipts are not RC8 qualification.

## RC6 and RC5 publication history

**RC5 and RC6 are published and independently verified. RC6 completed its software, documentation and delivery scope. Stable 0.9 and 1.0 remain unqualified.**

| Boundary | Verified state |
| --- | --- |
| RC5 publication | [v0.9.0-rc.5](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.5), published 8 December 2026 at 13:51:58 AEDT; prerelease, non-draft, GitHub `immutable=false` |
| RC5 released source | Commit `f97f8f31b9fe8701a4ca7dd659e0a1bc809f5961`, Git tree `481abdae52851f4c2561d5922bb4d9ed596aa490` |
| RC5 final candidate qualification | [Workflow 47973033301](https://github.com/Julesc013/disktest/actions/runs/47973033301) succeeded; the published [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.5/VALIDATION.json) binds the actual packaged source |
| RC5 independent public verification | [Workflow 47974290764](https://github.com/Julesc013/disktest/actions/runs/47974290764) downloaded all seven assets, checked their sizes and SHA-256 digests, independently rebuilt/validated exact source, checked G1–G9 and 82 screen contracts, and exercised safe source/pyz and offline wheel routes |
| RC5 permanent G10 receipt | [Original downloaded artifact and provenance](rc5/receipts/publication-f97f8f3/README.md); unchanged receipt records stable `v0.8.5`, unchanged companion assets and no physical/operator qualification |
| RC6 authored source | `91f190e1d229f2e880d5763391f6f2091a927796`; [direct push qualification](https://github.com/Julesc013/disktest/actions/runs/48206606477) passed. [Integrated review](rc6/REVIEW-20261209.md) and original current receipts preserve its scope. |
| RC6 publication and G10 | [Released](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) at 13:05:25 AEDT on 9 December from `5ae4c4f2290a333af066dacf7b028a1c1580580e`; all seven assets independently downloaded/rebuilt/validated and eight smoke commands passed in [workflow 48208916638](https://github.com/Julesc013/disktest/actions/runs/48208916638). [Original receipts](rc6/receipts/publication-5ae4c4f/README.md) retained; GitHub immutability disabled. |
| Physical, operator and stable acceptance | Open: named drive/controller/cache/firmware behavior, observed unassisted tasks, applicable company acceptance and actual stable-version qualification |

Earlier development statements below describe their dated source. Their "not yet released" and pending-gate wording is historical and does not override the current publication record above. Historical receipts and failed attempts retain their original bytes and scope.

## Historical integrated RC5 review — 8 December 2026

**Integrated software matrix and finite review complete; publication requires the sealed register and final exact-commit candidate workflow.** Stable 0.9/1.0 are not qualified. Integrated dev 7e0b6d4 passed [Verify 47927725007](https://github.com/Julesc013/disktest/actions/runs/47927725007) and actual publication preflight. The [review](rc5/RC5-CLOSEOUT-20261208.md) and [full receipt](rc5/receipts/qualification-7e0b6d4/README.md) record 2,193 methods per nine passing interpreter lanes, 43 CLI cases per lane, 12 userspaces, 61 native regular-file checks, both upstream fio source lanes, 52 administrator-lifecycle checks, applied paired performance, full screen evidence and explicit requirement dispositions. The release VALIDATION.json binds the actual final packaged commit; prior receipts below remain historical. No physical or unassisted operator acceptance performed.

## Historical development checkpoints

---

## Current development — RC5 closeout, 7 December 2026

**RC5 is partly implemented and not yet released. Stable 0.9 and 1.0 are not ready.** The [completion plan](rc5/COMPLETION-PLAN.md), [remaining-action register](rc5/completion-register.csv), [test plan](rc5/TEST-PLAN.md) and [stable protocol](STABLE-ACCEPTANCE.md) define the remaining gates. The [retained evidence bundle](rc5/receipts/qualification-8f0cf6d/INDEX.json) contains the original full hosted receipt and scoped local/exploratory results. The newer [exact 692e634 hosted baseline](rc5/receipts/qualification-692e634/README.md) is independently validated; all nine 2,128-method lanes, 12 Linux userspaces, required native and paired tests, package checks and isolated system lifecycle passed. It is historical to 692e634, not a qualification of subsequent fixes.

**Policy correction:** the owner already clarified HP/HPE on 4 December. Default full read and eligible explicitly selected/required HDD zeroing are accepted requirements. RC5's erroneous brand-only full-zero hold was corrected at `d500212` with focused positive/negative tests. See [policy reconciliation](rc5/POLICY-RECONCILIATION.md). Actual per-target authority, exact-source qualification and physical qualification remain separate.

| Evidence at its recorded source | Exact result / limitation |
| --- | --- |
| Dev `8f0cf6d`, Verify run [47654001041](https://github.com/Julesc013/disktest/actions/runs/47654001041) | 1,924 methods on each of eight stable Python series plus 3.16.0a2; zero failures/errors/skips; 43 CLI scenarios per lane |
| Native regular files | 61 actual checks with no unavailable prerequisite in the required lane; no physical controller/device evidence |
| Twelve named userspaces | Declared scopes passed; UBI fio/ext4 and SystemRescue fio absence explicitly recorded; no RHEL/rescue boot claim |
| Paired RC4 software performance | Five cases × ten paired repeats, existing wall/RSS gates passed; no hardware-throughput claim |
| Stress and projections | Eleven stream/observation cases and forty representative display/log combinations passed; retained provenance is not constant memory |
| Preceding 8f0cf6d runtime gallery | 75 sessions / 181 images / 555 prompt frames; invalidated by later runtime changes; full S01–S82 and generated-state mapping remains open |
| Actual delivery at `73dd147` | Nine ordinary-user/custom/portable/wheel/sdist lifecycle checks; same runtime, distinct source; system/root/guest incomplete |
| Exploration at `f767b8d` | Actual Python 3.8.0 and Linux ARM64 safe smoke; Darwin arm64 correctly refuses; no native macOS storage support |
| Installer status at `5bf5fdd` | 41 installer and six delivery methods pass; later support/tests need their own final matrix |
| Publication guard at `2b5c679` | 85 focused methods pass; independent review confirms the four final corrections; real unsealed register rejects publication |
| Local full suite at `2b5c679` | [1,963 methods](rc5/receipts/closeout-suite-2b5c679-summary.json), zero failures/errors, eight unavailable libaio skips; all inputs unchanged during that run; later policy-template edits need fresh input-bound qualification |
| Hosted `76f34f6`, run [47662870474](https://github.com/Julesc013/disktest/actions/runs/47662870474) | Failed: extracted-package TODO links on 3.8–3.13 and implicit JSON-depth rejection on 3.14–preview; twelve userspaces passed; assembly skipped |
| Validation repair `a57718b` | Forty focused readiness/packaging methods pass, independently reviewed; actual newest-interpreter execution remains a separate gate |
| HP/HPE restoration `d500212` | 234 focused methods pass; three actual synthetic PTY sessions/five images; canonical gallery and final-source/physical qualification remain separate |
| Native-capacity consistency `527661d` | 132 focused methods and independent overlapping 103-method review; optional present counts require consistent own geometry; no new raw READ CAPACITY parser or device I/O |
| Specialist preserved reads `c44cbe3` | 334 focused methods, 43 CLI cases, independent 168 methods plus 18 closed synthetic controls; transfer-local exit 4 retains intended-system acceptance |
| Observed status `fa8f277` | 118 focused methods with two explicit native-fio prerequisite skips; six actual disposable-fixture PTY sessions/fourteen images; final source-bound gallery remains separate |
| Stable settings/trigger `c8c48ea` | 61 focused methods, independent recovery/logging/workflow review; actual future-version packages and publication not yet qualified |
| Hosted integration `c8c48ea`, [run 47716453508](https://github.com/Julesc013/disktest/actions/runs/47716453508) | 2,018 methods on the retained 3.12 lane: 2,013 passed, five failing methods/seven assertion entries, zero errors/skips; old inventory-only/status expectations corrected with 161 focused and 161 independent passes; next full run remains required |
| Actual versioned packages at `40cd378` | [710 audit checks](rc5/receipts/stable-rehearsal-20261207.json) passed across actual RC5/0.9.0/1.0.0 four-format builds, defaults, packaged recovery and ordinary-user lifecycle; all twelve artifacts reproduced; no full stable/system/physical/publication acceptance |
| Integrated local source at `4a884f3` | [2,049 methods](rc5/receipts/software-checkpoint-4a884f3.json): 2,035 passed, zero failures/errors, fourteen unavailable-native-fio skips; inputs unchanged; all 43 CLI cases and eleven stress cases passed |
| Gallery source `120d3a1`, [run 47719205594](https://github.com/Julesc013/disktest/actions/runs/47719205594) | 78 canonical sessions / 184 images / 555 prompts and separate six native-control sessions / fourteen images passed source-bound verification; eighteen selected PNGs independently inspected; matching boundary transcript revealed a follow-up resume-wording defect, so corrected runtime needs regeneration |
| Screen implementation/evidence map | [All 82 registered states](rc5/SCREEN-COVERAGE-STATUS.md), 22 settings and 14 operations mapped to implementation, evidence and next actions; executable semantic acceptance remains open |
| Release readiness | All G1–G9 remain open until full charter closure; G10 publication unperformed; G11 physical/operator/company/design/1.0 acceptance open |

The application reports 0.9.0-rc.5. The green baseline runtime tree is `739987880816e8fd652a59c488f542714b17f1c5710313b0a57ba95f816e8410`. Changing installer, tools, tests or the physical template invalidates matching suite input receipts even when that runtime digest stays identical. No previous receipt is relabelled as the new source. Main/latest stable remains 0.8.5 at this audit; RC4 stays immutable. The following release records are historical.

## Historical RC 4 qualification and release

[RC 4 report and plan](rc4/REPORT-AND-PLAN.md) · [Operator notes](../RELEASE_0.9.0-rc.4.md) · [Exact RC 4 release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.4)

**RC 4's recorded publication gate is complete for its immutable source.** The prerelease tag and release branch identify commit `ab611498f3c0c3a3e660eca3ac373bc44a391170`; its public [`VALIDATION.json`](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.4/VALIDATION.json) records 1,871 passing methods with zero failures, errors or skips on each actual CPython 3.8.18, 3.12.16 and 3.15.2 interpreter. It also records 43 CLI scenarios and 4,833 package checks per interpreter, 61 native disposable-file checks, the paired RC 3 performance gate, and seven named Linux userspace lanes. A postpublication source review found duplicated command invocation/completion output in verbose and debug projections; the correction passed the exact-source suite locally at commit `9e76123740c31b073ab707c156e7e2000402b1c5`, and the same source tree (`645cb687113b05928d6e371f8e4c9e64d5673303`) is now on GitHub `dev` at `6e165a40fce00bacbceb692f8640660899826933`. The correction is not in RC4. Its local exact-source replay ran 1,874 methods with zero failures/errors and 13 fio-dependent skips; see the [postpublication verification](rc4/PUBLICATION-VERIFICATION.md) and [suite receipt](receipts/dev-command-lifecycle-followup.json).

RC 4 remains a prerelease; latest stable is **v0.8.5**. The `dev` correction is not yet a candidate: its Python 3.8/3.12/3.15 and Linux/package release matrix must be rerun after the version/build update. Neither RC4 nor the local `dev` replay qualifies stable 0.9.0 or 1.0. G5 remains open for named physical drive/controller/firmware tests and unassisted workshop operators. The SystemRescue lane exercised its extracted userspace under the CI runner kernel; it did not boot the ISO. Windows, macOS and BSD/other Unix native storage-operation support remain separate later investigations. The current RC5 plan above adds target-free exploratory scope, not shipped support.

## Published RC 3

**DiskTest 0.9.0 RC 3 is published and independently verified.** All seven public assets passed integrity checks and all four distribution formats were reproduced from the released commit. Stable remains **v0.8.5**. [RC 3 publication report](RC3-PUBLICATION-VERIFICATION.md) · [Independent receipt](rc3/receipts/publication-verification.json)

The RC 3 release attachment is the exact-source record for the software suite, CLI scenarios, native regular-file checks, performance comparisons, distribution userspaces and extracted-package verification. Each environment is identified in that receipt. The native checks use disposable regular files. The named Debian workshop controller, actual drives and firmware, booted rescue media, and unassisted novice operator remain separate qualification work. [RC 3 notes](../RELEASE_0.9.0-rc.3.md) · [Release evidence](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.3)

## Published RC 2

**DiskTest 0.9.0 RC 2 is published and independently verified**, from exact commit `78ca6ece36e40464babc7e9bd76958fb7a380866`. Actual CPython 3.8.18/3.12.16/3.15.2 each passed 1,778 methods, 43 CLI scenarios and 4,328 package checks with zero failures/errors/skips; release CI completed 61 native disposable-file checks. Fresh public downloads matched their checksums and an independent exact-source rebuild; fresh extracted-package and disposable installer checks passed. See [RC2 publication verification](RC2-PUBLICATION-VERIFICATION.md), [recovery state](RC2-WORK.md), the retained 172-run four-mode output audit and regenerated gallery. The RC 1 results below remain historical evidence for the immutable RC 1 release. Physical and unassisted-operator qualification remain open; stable remains 0.8.5.

## Published RC 1 evidence

Updated **4 December 2026 (AEDT)** after public-download verification. **0.9.0-rc.1 is published**, with exact source `257e718aa019cae839d88c14adf098da449c8e70` and runtime SHA-256 `ce840803ca88d1757f99c7f19de1782fc64bf2d0396de3d81032a0d0a5d61d42`. The [publication report](PUBLICATION-VERIFICATION.md) and [independent verification receipt](receipts/publication-verification.json) record actual release, tag, download and product-routing checks.

The published [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.1/VALIDATION.json) is the authoritative final DiskTest software record; the companion has its own [COMPANION_VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/adaptive-lsblk-v2.0.0/COMPANION_VALIDATION.json). Both were downloaded, checked against their public checksums, and independently revalidated against exact source. A later documentation commit does not alter the immutable published package or transfer its qualification to modified runtime code. Historical preparation and failed receipts retain their original identities.

## Earlier RC qualification gates

| Gate | Verified status | Continuing boundary |
| --- | --- | --- |
| G0 — Intake | Complete | Actual refs and original requirements reconciled; recoverable development history preserved |
| G1 — Core correctness | Passed at exact publication source | Mixed-cause, closure, custody, typed-stop and terminal-accounting outcomes retained on all three interpreters |
| G2 — Core behavior | Passed at exact publication source | Strict completion provenance, recovery, settings migration and policy/adapter/remedy outcomes retained |
| G3 — Interface and installation | Passed at exact publication source | Actual PTY/shell/installer and product tests, current source-bound gallery, separate ownership and rollback checks retained |
| G4 — Candidate software | **Complete for 0.9.0-rc.1** | Actual 3.8.18/3.12.16/3.15.2 suites/CLI, native regular-file checks, extracted packages and paired measurements are in the public attachment |
| G5 — Named hardware and operators | **Open and unperformed** | Authorized expendable targets on named benches plus recorded unassisted operator tasks appropriate to the intended claims |
| G6 — Candidate publication | **Complete and independently verified** | Exact source/tags/assets/receipts, public downloaded bytes, package reproduction and unchanged latest-stable routing checked; stable 0.9.0 promotion remains pending |

## Final publication-source evidence

| Check | Verified result | Scope |
| --- | --- | --- |
| Complete suite | **1,755 methods passed on each of CPython 3.8.18, 3.12.16 and 3.15.2**; zero failures/errors/skips and unchanged inputs | Same declared method catalog executed independently on three interpreters |
| Synthetic CLI | **43/43 scenarios on each interpreter** | Actual processes and synthetic hardware; no physical commands |
| Native harness | **61 checks, 68 command executions**, no unavailable prerequisite | Actual native commands on disposable regular files, with executable hashes and outputs retained |
| Extracted packages | **3,821 checks on each interpreter**, **674 payload files** verified | Exact release package integrity and safe CLI execution |
| Independent public download | Exact independent rebuild and receipt validation; a fresh **3,821-check** extracted-package run passed on CPython 3.12.16 | Actual public ZIP and attachments, separately retrieved after publication |
| Independent companion | **120/120 methods** on CPython 3.12.16, zero failures/errors/skips, unchanged inputs | Public archives independently rebuilt; original ZIP and all 30 members byte-exact |
| Product routing | Both published tags at `257e718`; latest stable remains **v0.8.5** | Candidate remains prerelease; companion retains its separate product/version |

See the publication report for exact asset hashes, workflow links, full receipt references, measured overhead and verification distinctions. Counts from different harnesses overlap and must not be added as independent tests. The 65-session/157-image gallery is retained source-bound terminal evidence, not a human usability trial.

## Historical local preparation evidence

The following local results predate publication. They remain useful preparation evidence at `300057205fbaafbd04225aed2aa7f2b2d2b7fb8a`; its complete tree was verified equivalent to canonical remote `9821a509ade5c191052635f60ecda298a1d294ab`. The final release-source records above supersede their pending publication status, not their measured outcomes.

| Check | Recorded outcome | Boundary |
| --- | --- | --- |
| Complete DiskTest suite | **1,755/1,755 methods**, zero failures/errors/skips, actual CPython **3.12.16**, **163.568 seconds**, unchanged inputs | Retains every method outcome and runtime/support/test/tool/document/fixture hash map |
| CLI matrix | **43/43 scenarios passed**, unchanged runtime/harness | Actual CLI processes with synthetic hardware; exact argv and captured-buffer hashes retained |
| Current terminal gallery | **65 sessions, 157 images, 494 prompt frames**; **1,098 checks across 450 artifact files** passed | Unchanged runtime/generators; full manifest and verifier retained; no physical or unassisted operator claim |
| Source-tree verification | **1,124 checks passed**, bound to the 1,755-method suite receipt | Its checksum field explicitly says source-tree check only; it does not certify an extracted or downloaded release ZIP |
| Software-to-physical traceability | **19 cases, 190 mapped checks, 56 unique executed methods** | **Zero physical checks executed** and no physical release approval; counts overlap the main suite |
| Paired software profile | **Five fixed cases**, five paired repetitions per source/case after warm-up, exact **0.8.5** baseline | Full raw samples, host, CPU/RSS/output/wall-time data and limits retained; no hardware throughput measured or performance gate applied |
| Independent Adaptive LSBLK qualification | **120/120 methods**, zero failures/errors/skips, actual CPython **3.12.16**, **17.666 seconds**, unchanged inputs | Separate product/source at `7f4633b9a07d040118eb03d4371f1f8f1370eba7`; all outcomes and source hashes retained |

The [local summary](receipts/final-local-software-qualification.json) embeds the original parsed receipts and their original byte hashes. Paths inside those receipts identify the preparation environment. Counts from the suite, gallery, source verifier and traceability map overlap and must not be added as independent test methods. The final publication attachments record the actual release-source results and package identities.

## External qualification still required

No physical disk target or named workshop/controller configuration was authorized or accessed during this development session. No unassisted operator study was performed. Native tests used disposable regular files and actual owned processes. Simulated storage fixtures exercise classification, policy, command building, evidence and UI; they do not establish device/cache/controller behavior.

Use [PHYSICAL_QUALIFICATION.md](../PHYSICAL_QUALIFICATION.md) and its retained template to record exact package/runtime hashes, host/interpreter/tool versions, controller/transport, verified target identity/geometry, intended procedure, approved effects and the actual outcome. The owner must identify expendable media and authorize destructive cases. Relevant coverage includes the ordinary HDD/SSD procedures, actual persistence/verification semantics, permitted protocol/backend/sector combinations, interruption and target-use changes, local lease contention, logging/report delivery and the stated limits of any firmware activity.

For operator qualification, record representative users performing target selection/identity comparison, identifying destructive effects and required evidence, selecting the independent recording level or None, editing coverage, returning from nested views, changing drive, approving exactly the displayed scope, interrupting safely, and interpreting/saving the result. Retain task errors, assistance, confusion and actual outcomes. PTY automation and screenshots establish program behavior/layout; they do not establish tutorial-free usability or population accuracy.

## Historical RC1 release disposition

The authorized **software prerelease is delivered and verified** with G5 explicitly open. Its branch is `release/disktest-0.9.0-rc.1`, its immutable tag is `v0.9.0-rc.1`, and the publisher used `make_latest=false`. Latest stable remains 0.8.5. Stable 0.9.0 promotion must wait for the applicable external qualification and validation of the distinct stable source; do not merge into automatic stable publication prematurely.

Adaptive LSBLK is also published and verified with its independent distribution identity and tag `adaptive-lsblk-v2.0.0`. Its exact original runtime/archive/member bytes remain intact. It does not replace DiskTest assets or latest-stable routing. All actual downloads and source identities are recorded in the [publication report](PUBLICATION-VERIFICATION.md).
