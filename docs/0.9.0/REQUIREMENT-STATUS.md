# DiskTest 0.9 live requirement and evidence map

The [live CSV](requirement-status.csv) maps **all 129 unique R3 requirement IDs** to source anchors, named software coverage, explicit dispositions and remaining evidence. It is separate from the immutable [planning register](planning/requirements.csv), whose original requirements, acceptance text and planning statuses remain unchanged.

This map was prepared from integration commit `7f9641a` and the surviving R3-07 development work. It is an implementation/verification checklist, **not a completed qualification receipt**. Referenced module paths and searchable source symbols were checked for existence; the mapped suites locate relevant coverage for the acceptance review. They have not been rerun by this documentation change. A source anchor or test name cannot itself close an acceptance requirement, and an earlier passing receipt cannot qualify later modified source.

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

`mapped` means a concrete implementation and relevant existing coverage have been located. It does not mean every cross-cutting acceptance clause is closed. `integration_pending` identifies stricter terminal-source completion/finding handling or settings-version compatibility that was still being integrated at this map's source checkpoint. `qualification_pending` and `publication_pending` are execution work, not permission to skip it. External hardware/operator rows remain unperformed until actual observations are recorded.

The register contains **121 required rows, seven conditional rows and one deferred feature row**. The [conditional-scope record](CONDITIONAL-SCOPE.md) gives each optional extension an explicit supported/disabled disposition and preserves its required existing boundaries. In particular, the existing bounded diagnostic reread remains enabled under its contract; new NVMe/HBA adapters, resource scheduling, block-node locking and physical automation are not silently advertised.

## Integration dependencies to settle before final verification

Strict completion and closure work affects DT090-008, DT090-011, DT090-014, DT090-015, DT090-017, DT090-018, AM090-007 and AM090-016. Integrate the prepared owned-terminal provenance tests and preserve positive ordinary HDD/SSD/HPE, diagnostic continuation, cooling, self-test and partial-range behavior. A stricter validator must not convert legitimate completed work into avoidable abandonment, or allow public projection edits to create completion.

Settings-only recovery affects DT090-036 and SYN090-009. Explicitly supported source versions must migrate with their known semantics; unsupported versions need actionable fresh-selection guidance. Root/session changes and late saving must retain their existing no-authority/no-coverage boundary. The core implementation work is testing current-version and reviewed 0.8.5 compatibility; update the live rows only after that implementation and its named tests are present in the integrated candidate.

## Closing a row

After the candidate source is frozen, use [the qualification status](QUALIFICATION-STATUS.md) and the permanent validation attachment to record exact commit/runtime/test/tool identities, actual pass/fail/skip counts and source stability. For each affected row, confirm that its named test coverage actually reaches the relevant positive and disqualifying branches. Add any concrete missing acceptance case before marking the software requirement verified.

Run the full Python 3.8/3.12/3.15 matrix and source-bound CLI, native disposable-file, terminal capture, installer/product, paired-performance and package checks required by the applicable gates. Final capture review must use the current runtime and current capture tools. Original failing receipts and source labels remain unchanged.

Publication rows close only after the public tag, source, downloadable archive, checksums, validation attachment and latest-product routing have been checked. Named hardware and unassisted operator rows require actual authorized bench/task observations. Their absence leaves G5 open while completed software may proceed through the explicitly labeled candidate route; it does not stop the remaining software work or turn a simulated result into physical evidence.

The root [development checkpoint](../WORK_0.9.0.md) records the next active action. This map intentionally does not embed the SHA of its own containing commit; Git history binds the document, and external receipts bind the candidate that was actually executed.
