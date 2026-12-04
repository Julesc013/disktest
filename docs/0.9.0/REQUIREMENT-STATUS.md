# DiskTest 0.9 live requirement and evidence map

The [live CSV](requirement-status.csv) maps **all 129 unique R3 requirement IDs** to source anchors, named software coverage, explicit dispositions and remaining evidence. It is separate from the immutable [planning register](planning/requirements.csv), whose original requirements, acceptance text and planning statuses remain unchanged.

The current local verification checkpoint is commit `300057205fbaafbd04225aed2aa7f2b2d2b7fb8a`, runtime SHA-256 `ce840803ca88d1757f99c7f19de1782fc64bf2d0396de3d81032a0d0a5d61d42`. The complete local suite and current terminal gallery passed on that source. The map now records those executed checks rather than treating every named test as awaiting its first run. It remains a traceability map: each published DiskTest asset's **`VALIDATION.json` is the authoritative final software completion record**, bound to the actual publication source, interpreter matrix and downloadable package.

## How to use the CSV

| Column | Meaning |
| --- | --- |
| `id`, `priority`, `scope`, `requirement`, `r3_steps` | Exact retained planning identity, disposition and work-package assignment |
| `implementation_status` | Mapped source, explicit conditional/deferred choice, documentation change, or a qualification/publication receipt gate |
| `implementation_refs` | Repository-relative files and searchable symbols; references after a colon are source-navigation anchors |
| `software_test_refs` | Named test modules or harnesses covering the relevant contract; mapped DiskTest methods/modules were checked against the executed local suite catalog |
| `pending_refs` | Prepared integration references, if any, which need confirmation before claiming coverage; empty at this checkpoint |
| `software_verification` | Executed local suite, gallery or paired-profile evidence at the recorded source; companion receipt requirements and non-automated work remain distinct |
| `remaining_gate` | Continuing release-source validation/publication requirement or explicitly unperformed external task; a required receipt is not a claim that it has already been produced |
| `disposition_notes` | Implemented behavior, limits, retained requirements and the concrete unfinished boundary |

`mapped` means a concrete implementation and relevant coverage have been located. `local_suite_passed_3000572` means the referenced DiskTest test methods/modules are present in the complete passing local catalog; it does not close every cross-cutting acceptance clause or claim a later source passed. Gallery/profile variants identify additional executed evidence below. The companion variant records both the DiskTest checkpoint and the independent companion run at `7f4633b`; companion publication separately requires `COMPANION_VALIDATION.json`. `qualification_receipt_gated` and `publication_receipt_gated` retain the required final checks without a global pending label that becomes stale after publication. External hardware/operator rows remain unperformed until actual observations are recorded.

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

## Publication and external completion

The local results above do not claim execution of the publication-source CI matrix. Release requires the actual Python **3.8/3.12/3.15** jobs and applicable source-bound CLI, native disposable-file, terminal capture, installer/product, paired-performance and package checks. The published `VALIDATION.json`, assembled from those executed receipts, records their exact source/input identities and outcomes. Verify that attachment against the published checksums and package; use it to determine final software completion rather than assuming a local pass applies to changed bytes. The independent companion asset uses `COMPANION_VALIDATION.json` and its own product checks.

Publication rows close only after the public tag, source, downloadable archive, checksums, validation attachment and latest-product routing agree. Retain original failing receipts and their source labels. For each acceptance review, confirm that named coverage reaches both the positive and disqualifying branches; a source anchor or test name alone is insufficient.

Named hardware and unassisted operator rows require actual authorized bench/task observations. **G5 remains open and unperformed.** Completed software may proceed through the explicitly labeled candidate route with that status; neither the local suite nor a final software receipt supplies physical or operator evidence.

The root [development checkpoint](../WORK_0.9.0.md) records the next active action. This map intentionally does not embed the SHA of its own containing commit; Git history binds the document, and external receipts bind the candidate that was actually executed.
