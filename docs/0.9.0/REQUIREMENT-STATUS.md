# DiskTest 0.9 live requirement and evidence map

The [live CSV](requirement-status.csv) maps **all 129 unique R3 requirement IDs** to source anchors, named software coverage, explicit dispositions and remaining evidence. It is separate from the immutable [planning register](planning/requirements.csv), whose original requirements, acceptance text and planning statuses remain unchanged.

The initial map was prepared from integration commit `7f9641a`; its strict completion and settings-compatibility references were updated after inspecting integrated core commit `034c1cadaeda67dc560a5914aad1c4298b0a505b`. It is an implementation/verification checklist, **not a completed qualification receipt**. Referenced module paths and searchable source symbols were checked for existence; the mapped suites locate relevant coverage for the acceptance review. They have not been rerun by this documentation change. A source anchor or test name cannot itself close an acceptance requirement, and an earlier passing receipt cannot qualify later modified source.

## How to use the CSV

| Column | Meaning |
| --- | --- |
| `id`, `priority`, `scope`, `requirement`, `r3_steps` | Exact retained planning identity, disposition and work-package assignment |
| `implementation_status` | Mapped source, active integration, explicit conditional/deferred choice, documentation change, or outstanding qualification/publication |
| `implementation_refs` | Repository-relative files and searchable symbols; references after a colon are source-navigation anchors |
| `software_test_refs` | Existing named test modules or harnesses covering the relevant contract; not a claim that every acceptance clause has already passed |
| `pending_refs` | Prepared integration references which must be confirmed in the candidate tree before claiming coverage |
| `software_verification` | `exact_candidate_run_pending` until a current-source receipt demonstrates the named checks; non-automated process/operator work is identified separately |
| `remaining_gate` | Required candidate run, publication verification or explicitly unperformed external task |
| `disposition_notes` | Implemented behavior, limits, retained requirements and the concrete unfinished boundary |

`mapped` means a concrete implementation and relevant existing coverage have been located. It does not mean every cross-cutting acceptance clause is closed. The strict terminal-source completion/finding and supported settings-version changes are now mapped to integrated code and named coverage; no row remains `integration_pending` at this checkpoint. `qualification_pending` and `publication_pending` are execution work, not permission to skip it. External hardware/operator rows remain unperformed until actual observations are recorded.

The register contains **121 required rows, seven conditional rows and one deferred feature row**. The [conditional-scope record](CONDITIONAL-SCOPE.md) gives each optional extension an explicit supported/disabled disposition and preserves its required existing boundaries. In particular, the existing bounded diagnostic reread remains enabled under its contract; new NVMe/HBA adapters, resource scheduling, block-node locking and physical automation are not silently advertised.

## Integrated core and focused evidence

Strict completion and closure work for DT090-008, DT090-011, DT090-014, DT090-015, DT090-017, DT090-018, AM090-007 and AM090-016 is integrated at `034c1ca`. [Completion tests](../../tests/test_completion_09.py) now cover owned unchanged terminal observations, target epoch/geometry, exact aligned ranges, duplicate/wrong-operation credit, ordered persistence barriers, public-projection tampering, cause-specific closure and positive complete procedures. Fresh discovery can explicitly attribute an earlier protocol-incomplete capture only after verifying the unchanged kernel scope/geometry and retained native identity; original capture context remains intact.

Settings-only recovery for DT090-036 and SYN090-009 now accepts only the exact current runtime and the reviewed complete 0.8.5 settings shape. [Recovery tests](../../tests/test_recovery_085.py) include `test_known_085_settings_migrate_without_retry_or_authority_reinterpretation`, `test_unreviewed_old_future_and_candidate_versions_are_rejected` and `test_legacy_migration_rejects_missing_or_added_fields`. Migration preserves retry/Auto/Ask/Stop selections, initializes the new input mode to Auto, explains the current uniform allowance and clears prior authority, used budgets and coverage. Target/session changes and late saving keep their separate contracts.

The retained focused preparation receipts record **558 methods passed on each actual interpreter, Python 3.8.20 and 3.12.16**, with zero failure/error/skip entries and unchanged source/test inputs: [Python 3.8.20](receipts/r3-07-recovered-python3.8.20.json) and [Python 3.12.16](receipts/r3-07-recovered-python3.12.16.json). Their runtime SHA-256 is `62a76b094603f6b4ee30a25aa36ba2fddf445b80b9ed5f4d3f366d82dcb7c9e1`. These validate the recorded focused preparation source. They do not replace the complete current integrated candidate suite, the third interpreter, native/CLI/capture/package/profile gates, or physical/operator evidence. All live CSV `software_verification` values therefore retain their pending exact-candidate status.

## Closing a row

After the candidate source is frozen, use [the qualification status](QUALIFICATION-STATUS.md) and the permanent validation attachment to record exact commit/runtime/test/tool identities, actual pass/fail/skip counts and source stability. For each affected row, confirm that its named test coverage actually reaches the relevant positive and disqualifying branches. Add any concrete missing acceptance case before marking the software requirement verified.

Run the full Python 3.8/3.12/3.15 matrix and source-bound CLI, native disposable-file, terminal capture, installer/product, paired-performance and package checks required by the applicable gates. Final capture review must use the current runtime and current capture tools. Original failing receipts and source labels remain unchanged.

Publication rows close only after the public tag, source, downloadable archive, checksums, validation attachment and latest-product routing have been checked. Named hardware and unassisted operator rows require actual authorized bench/task observations. Their absence leaves G5 open while completed software may proceed through the explicitly labeled candidate route; it does not stop the remaining software work or turn a simulated result into physical evidence.

The root [development checkpoint](../WORK_0.9.0.md) records the next active action. This map intentionally does not embed the SHA of its own containing commit; Git history binds the document, and external receipts bind the candidate that was actually executed.
