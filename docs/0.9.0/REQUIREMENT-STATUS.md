# DiskTest 0.9 live requirement and evidence map

**RC10 entry point.** Use the [unified specification and acceptance register](rc10/README.md#acceptance-register) for the current overhaul and [qualification status](QUALIFICATION-STATUS.md) for tested inputs. Revision 2 adds R10-31–38 and [T10-51–58](rc10/CONTINUATION-VALIDATION.md#revision-2-fixtures) for temperature, settings, side effects, continued progress, storage, result consistency and production errors. The earlier tables and CSV retain the interpretation and evidence from their original revisions.

## Earlier RC6 work and published RC5 disposition — 9 December 2026

The [RC5 integrated review](rc5/RC5-CLOSEOUT-20261208.md) adds RC5 disposition
and review references to all 129 original [rows](requirement-status.csv) and
172 [inherited rows](rc5/traceability.csv). The
[review matrix](rc5/receipts/qualification-7e0b6d4/review-matrix.json.gz)
contains named actually executed method witnesses, work and fixture
dispositions; earlier RC1/RC4 columns retain historical meaning. Physical,
operator and conditional exclusions remain explicit. RC5 publication and G10
are complete at `f97f8f3`; the [original public-download receipt](rc5/receipts/publication-f97f8f3/README.md)
is retained. The [RC6 plan](rc6/PLAN.md) and [status](rc6/STATUS.md)
track new findings and their actual verification. Earlier mappings below
retain their original source and scope.

---

The [live CSV](requirement-status.csv) maps **all 129 unique R3 requirement IDs** to source anchors, named software coverage, explicit dispositions and remaining evidence. It is separate from the immutable [planning register](planning/requirements.csv), whose original requirements, acceptance text and planning statuses remain unchanged.

## Historical RC5 planning register

[RC5 work items (51)](rc5/work-items.csv) · [Prior traceability (172)](rc5/traceability.csv) · [Screen/state coverage (82)](rc5/screens.csv) · [RC5 acceptance and next actions](rc5/PLAN.md).

The new trace maps every original 129 ID, 22 RC3 findings, 14 amendment decisions and seven RC4 work packages without overwriting their historical dispositions. It also records deliberate amendments to earlier Linux-only target-free scope and default-on recording coverage. At that planning checkpoint only R5-G0 was complete. The later RC5 integrated review and public release closed the candidate software and publication gates; stable qualification remains open. The older CSV below still records the source owners at RC4 and historical qualification; it is not evidence of RC5 implementation. Update the new ledger against actual changed code, tests and exact-source receipts, then reconcile live source-owner mappings.

## Prior RC4 map

Every original ID is retained. The current `implementation_refs` now names the actual module owner. The removed `completed_host_coverage` fallback is replaced by the owned evidence-ledger decision. The added `rc4_state` and `rc4_evidence_refs` distinguish current source mapping, reviewed exclusions, documentation and unperformed external tasks. Release-specific proof comes from the [RC4 attachment](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.4/VALIDATION.json) and [RC4 audit and plan](rc4/REPORT-AND-PLAN.md); the independent companion keeps its own immutable verification. The earlier `software_verification`, `publication_verification`, `publication_evidence_refs` and `remaining_gate` columns retain their historical RC1 checkpoint meanings. The released attachment and subsequent dev receipt establish actual RC4 results; source-map presence alone is not a test result.

## Historical RC1 reconciliation

**The 0.9.0-rc.1 candidate is published and its G4 software and G6 candidate-publication evidence is verified.** Both the DiskTest candidate and independent Adaptive LSBLK 2.0.0 distribution bind source commit `257e718aa019cae839d88c14adf098da449c8e70`, tree `ca0db26deec018fd2236ea23132e4496171a7b1a`. The DiskTest runtime SHA-256 is `ce840803ca88d1757f99c7f19de1782fc64bf2d0396de3d81032a0d0a5d61d42`. Named hardware and unassisted operator qualification, **G5, remains open and unperformed**; stable 0.9.0 is not qualified by these software results.

The [publication verification report](PUBLICATION-VERIFICATION.md), [DiskTest public-asset receipt](receipts/publication-verification.json) and [independent companion receipt](receipts/companion-publication-verification.json) retain the delivery checks. The published [DiskTest VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.1/VALIDATION.json) and [COMPANION_VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/adaptive-lsblk-v2.0.0/COMPANION_VALIDATION.json) remain the authoritative source-bound software records. Later documentation reconciliation does not change the immutable publication source or retest its runtime.

The earlier local verification checkpoint `300057205fbaafbd04225aed2aa7f2b2d2b7fb8a` and companion preparation source `7f4633b9a07d040118eb03d4371f1f8f1370eba7` retain their original labels and receipts below and in the CSV. New publication columns distinguish the actual release checks from those historical runs. This map records evidence for each requirement; a passing module or publication check does not prove every cross-cutting acceptance clause, enable a disabled extension or supply external observations.

## How to use the CSV

| Column | Meaning |
| --- | --- |
| `id`, `priority`, `scope`, `requirement`, `r3_steps` | Exact retained planning identity, disposition and work-package assignment |
| `implementation_status` | Mapped source, explicit conditional/deferred choice, documentation change, verified candidate-software/publication obligation, or an unperformed external task |
| `implementation_refs` | Repository-relative files and searchable symbols; references after a colon are source-navigation anchors |
| `software_test_refs` | Named test modules or harnesses covering the relevant contract; mapped DiskTest methods/modules were checked against the historical local catalog and all three actual publication catalogs |
| `pending_refs` | Prepared integration references, if any, which need confirmation before claiming coverage; empty at this checkpoint |
| `software_verification` | Unchanged historical local suite, gallery or paired-profile label; this column is not relabeled as a release-source execution |
| `publication_verification` | Actual release-source evidence status, limited to mapped software, supported/disabled boundaries, publication checks or the explicit lack of external evidence |
| `publication_evidence_refs` | Repository-relative public-verification report and product receipts, plus the immutable public validation attachment appropriate to the row |
| `remaining_gate` | Unperformed external tasks, conditional/deferred boundaries or ongoing review duties after the recorded G4/G6 candidate checks |
| `disposition_notes` | Implemented behavior, limits, retained requirements and the concrete unfinished boundary |
| `rc4_state`, `rc4_evidence_refs` | Current-owner mapping and candidate evidence boundary; released method results and external-gate dispositions remain independently checkable |

`mapped` still means a concrete implementation and relevant coverage have been located. `local_suite_passed_3000572` and its gallery/profile/companion variants retain their historical meanings. The new `mapped_tests_passed_release_matrix_257e718` status means every mapped DiskTest test module or named method was found in the passing catalog of **each actual publication interpreter**; it is not blanket closure of every requirement clause. Companion variants additionally reference the separate 120-method companion receipt at that same source. `candidate_software_verified` and `candidate_publication_verified` replace the former receipt-gated implementation labels only where those specific software or delivery checks have now occurred. External hardware/operator rows remain `external_not_performed`; conditional and deferred implementation statuses are unchanged.

The register contains **121 required rows, seven conditional rows and one deferred feature row**. The [conditional-scope record](CONDITIONAL-SCOPE.md) gives each optional extension an explicit supported/disabled disposition and preserves its required existing boundaries. In particular, the existing bounded diagnostic reread remains enabled under its contract; new NVMe/HBA adapters, resource scheduling, block-node locking and physical automation are not silently advertised.

## Integrated core and focused evidence

Strict completion and closure work for DT090-008, DT090-011, DT090-014, DT090-015, DT090-017, DT090-018, AM090-007 and AM090-016 is integrated at `034c1ca`. [Completion tests](../../tests/test_completion_09.py) now cover owned unchanged terminal observations, target epoch/geometry, exact aligned ranges, duplicate/wrong-operation credit, ordered persistence barriers, public-projection tampering, cause-specific closure and positive complete procedures. Fresh discovery can explicitly attribute an earlier protocol-incomplete capture only after verifying the unchanged kernel scope/geometry and retained native identity; original capture context remains intact.

Settings-only recovery for DT090-036 and SYN090-009 now accepts only the exact current runtime and the reviewed complete 0.8.5 settings shape. [Recovery tests](../../tests/test_recovery_085.py) include `test_known_085_settings_migrate_without_retry_or_authority_reinterpretation`, `test_unreviewed_old_future_and_candidate_versions_are_rejected` and `test_legacy_migration_rejects_missing_or_added_fields`. Migration preserves retry/Auto/Ask/Stop selections, initializes the new input mode to Auto, explains the current uniform allowance and clears prior authority, used budgets and coverage. Target/session changes and late saving keep their separate contracts.

The retained focused preparation receipts record **558 methods passed on each actual interpreter, Python 3.8.20 and 3.12.16**, with zero failure/error/skip entries and unchanged source/test inputs: [Python 3.8.20](receipts/r3-07-recovered-python3.8.20.json) and [Python 3.12.16](receipts/r3-07-recovered-python3.12.16.json). Their runtime SHA-256 is `62a76b094603f6b4ee30a25aa36ba2fddf445b80b9ed5f4d3f366d82dcb7c9e1`. They remain historical focused evidence for that preparation source; the later complete local run has its own source identity and outcomes.

## Executed local verification

The following local checks bind the `3000572` runtime identified above. The [final local software summary](receipts/final-local-software-qualification.json) retains their source identities, exact results and original receipt hashes. [Qualification status](QUALIFICATION-STATUS.md) records the release disposition and final publication evidence.

| Evidence | Executed result and scope |
| --- | --- |
| Complete local suite | **1,755/1,755 methods passed** on actual CPython **3.12.16**, zero failures/errors/skips, unchanged runtime/test/tool/fixture inputs. Receipt validation matched the complete current catalog; every mapped DiskTest test method/module is present. |
| Current terminal gallery | **65 sessions, 157 images and 494 prompt frames**; **1,098 verification checks across 450 artifact files** passed. Runtime and capture generators remained unchanged. These are executed synthetic terminal sessions, not unassisted operator or physical-media trials. |
| CLI behavior | **43 scenarios passed** in actual CLI processes with synthetic hardware, unchanged runtime and harness. |
| Paired software profile | The current runtime and exact **0.8.5** baseline were measured in alternating paired order, **five repetitions per source/case** after warm-up. The receipt retains host, wall time, per-child CPU, peak RSS, output measurements and variation. No disk-throughput or hardware-speedup claim follows. |

The independent Adaptive LSBLK qualification at commit `7f4633b9a07d040118eb03d4371f1f8f1370eba7` passed **120/120 methods** on CPython **3.12.16**, zero failures/errors/skips and unchanged source inputs. Its own receipt binds the frozen renderer and installer/launcher checks; it does not borrow the DiskTest runtime identity or claim physical qualification. The local summary retains both products' separate evidence.

## Verified publication-source software and delivery

The [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/47283440728) completed successfully for `257e718aa019cae839d88c14adf098da449c8e70`. Its published validation attachment records the following actual checks. These categories overlap and must not be added together as a count of independent tests.

| Evidence | Publication-source result |
| --- | --- |
| Full suite | **1,755 methods passed on each of CPython 3.8.18, 3.12.16 and 3.15.2**; zero failures, errors or skips; recorded inputs unchanged. Every mapped DiskTest module/named method in this CSV is present in each passing catalog. |
| CLI processes | **43 synthetic-hardware scenarios passed per interpreter**; source and harness unchanged. |
| Extracted package | **3,821 verification checks passed per interpreter**. Independent public-download verification rebuilt the ZIP and checked the downloaded/extracted payload, including its **674 manifested payload files**. |
| Native regular-file harness | **61 checks passed** using actual native tools and disposable ordinary files; no physical-media qualification. |
| Terminal and profile evidence | Publication-source validation checks the retained runtime/generator-bound gallery and includes the executed same-host profile. The earlier gallery and paired-profile preparation receipts keep their own identities; no new operator study or disk-throughput result is implied. |
| Independent companion | **120 methods passed** on CPython **3.12.16** at the same source, with zero failures, errors or skips and unchanged inputs. Public-download checks matched rebuilt assets, the original ZIP and all **30 original members**. |

The DiskTest public ZIP SHA-256 is `ecdcf02fdf6260d3d593833d70988aa80c25083ff066c446942f3564bf4c6366`. The independent [companion workflow](https://github.com/Julesc013/disktest/actions/runs/47283443932) published distribution `2.0.0` around unchanged runtime `2.0`. Product-specific receipts record exact source/tag/asset/checksum agreement and separate publication routes; neither release replaces the repository's stable latest pointer. Public tag and asset verification closes the recorded **G6 candidate delivery**, not stable-promotion G5.

## Remaining qualification and scope boundaries

**G5 remains open and unperformed.** DT090-048, AM090-034 and AM090-035 retain their explicit `external_not_performed` status because named authorized hardware and unassisted operator observations have not occurred. AL090-30 and SYN090-011 now record completed candidate delivery while retaining the external gate. The [physical qualification guide](../PHYSICAL_QUALIFICATION.md) defines the missing bench evidence.

All seven conditional dispositions and the deferred feature boundary remain unchanged. Published tests qualify the retained software paths and their restrictions; they do not enable disabled NVMe/HBA query extensions, scheduling, cooperative block-node locks or physical automation. The existing bounded diagnostic reread remains the specifically supported route. Performance evidence remains software-only and does not imply faster disks.

Retain original failing receipts and their source labels. For each later acceptance review, confirm that named coverage reaches both the positive and disqualifying branches; a source anchor, passing module or public download alone does not prove broader hardware support or human comprehension. Any later runtime/package change needs its own applicable source-bound checks.

The root [development checkpoint](../WORK_0.9.0.md) records the next active action. This map intentionally does not embed the SHA of its own containing commit; Git history binds the document, and external receipts bind the candidate that was actually executed.
