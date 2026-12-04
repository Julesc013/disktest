# DiskTest 0.9 evidence and remedy implementation checkpoint

## R3-01: corrected-behavior regressions recorded

Parent checkpoint: `dc0117619f7166b33929b17ec4bb6906f1b13c5a`. Working branch: `work/0.9-evidence`. Production runtime remains the supplied 0.8.5 bytes, SHA256 `61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`.

**Intentionally red; not release eligible.** Seven new synthetic regression methods ran: two passed and five failed, with 11 failing subtest/assertion entries, zero errors and zero skips. The failures positively exercise the three original async mixed-fault variants, four optional NVMe fault mixtures, partial/unknown async output, omitted closure events and closure of an unrelated finding. The pure optional formatting recovery and existing blocked optional faults remain positive controls. All native process creation is forbidden in this test module.

Command: `python3 -B -m unittest discover -s tests -p test_remedies_09.py -v`. The source-bound compact receipt is [receipts/r3-01-red.json](receipts/r3-01-red.json). Full development output is retained in ignored `evidence/r3-01-red.txt`. No physical block device was accessed and no production behavior changed in this checkpoint.

Next: R3-02 common cause preservation, admission for required/optional alternatives, and exact cause-specific finding closure. Preserve the current guarded cleanup and useful capability-only recovery. The worker/control and typed terminal-event increments are developed separately; this evidence branch must not claim the whole G1 gate is closed by its own tests.

## R3-02: mixed causes, common admission and exact closure

The seven red regression methods now pass, with four further boundary methods. All material command causes survive message order. Both optional NVMe formatting and async-read alternatives use the same fail-closed admission guard, including command identity, partial capture, timeout/skip, typed stop, pending/unknown actor activity and Runner custody. Async fallback additionally requires a known pre-transfer engine rejection and empty or valid zero-transfer final evidence; an unrelated permission failure does not qualify. It revalidates the target before the unchanged read range.

Original failure evidence includes exact argv/status, bounded raw streams, all causes and available command provenance. A successful equivalent read closes its own finding only after exact read coverage validates. The ledger records the closure event and rejects compatibility closure of a path/media cause and repeated closure. Thermal and existing-firmware-operation transitions now use that ledger rather than editing summary dictionaries directly. Optional unsupported-report and kernel syntax admissions also apply the common guard. Existing optional execution fixtures were corrected to return the actual attempted argv, and their bounded two-alternative control now exercises real recognized syntax transitions.

Fresh focused verification: **102 methods passed, zero failures/errors/skips**, CPython 3.12.16, 16.007 seconds, input hashes unchanged during the run. Scope: remedies, diagnostic helpers, execution pipeline, provenance/ledger, thermal behavior and common-procedure qualification. Receipt: [receipts/r3-02-focused.json](receipts/r3-02-focused.json). Native execution remains forbidden in the new remedy corpus; adjacent pipeline tests use owned disposable workers only. No physical target was accessed.

This is not a release qualification. Runtime ownership/typed termination are still a separate integration. R3-05 observation identity and R3-06 shared mode/budget remain next; notably this checkpoint does not claim consistent Ask/zero allowance across every recovery route. R3-07 will extend the common assessment with canonical dispositions and validate completion provenance.

## Shared assessment interface (R3-07 foundation)

The report/UI integration can now use `outcome_assessment(outcome)`, returning the immutable `OutcomeAssessment` saved by `Execution.conclude()`. It contains `disposition`, `exit_code`, friendly `verdict`, `required_missing`, `unresolved_findings` and `open_notices`. `Outcome.disposition` carries the same stable code. `outcome_exit()` reads this assessment; editing friendly headings cannot change an executed result or exit status. The explicit legacy adapter preserves externally observable meanings for older manually constructed `Outcome(verdict=...)` values. Execution interruption now has an explicit disposition rather than relying on its display string.

Verified with `PYTHONPATH=tests python3 -B -m unittest test_assessment_09 test_runtime_083 -v`: **33 passed, zero failures/errors/skips**, CPython 3.12.16, 0.120 seconds. This small interface increment was extracted ahead of the remaining provenance/recovery work to unblock parallel report and UI integration. It does not complete the full R3-07 record/completion contract.

## R3-06 foundation: one controller, optional syntax and async read

`RecoveryController` now owns each original failure/target route, one explicit Ask decision, the unchanged per-route retries preference and shared `min(16, 8 * retries)` allowance. Auto never asks. Unattended Ask, Stop, zero and exhaustion deny optional dispatch. Route changes cannot reset an original failure's allowance. The controller reserves immediately before dispatch, releases only a refusal before command launch, consumes attempted launches including failure, and records each decision/reservation/attempt in `Outcome.recovery_events`.

The actual optional NVMe and async-read routes use this controller. A compatible engine applies to later unattempted ranges as initial selection; those ranges are not retries of the first range. Their eligibility and exact completion checks remain unchanged. Verified with `PYTHONPATH=tests python3 -B -m unittest test_recovery_09 test_remedies_09 test_execution_05 -q`: **31 passed, zero failures/errors/skips**, CPython 3.12.16, 3.988 seconds. Six mode/budget cases exercise each actual fallback, including accepted/declined Ask and unattended Ask. Reservation refusal versus attempted failure and shared/route exhaustion have separate controls.

Still open in R3-06: wire the same controller before discovery, across SMART/inventory/kernel fallbacks, waiting/rechecks, independent continuation and post-stop investigation; then verify every actual route. No claim of complete shared recovery policy is made at this foundation checkpoint. Runner terminal integration precedes observation-cache and contextual multi-command dispatch edits.

## R3-05: captured observations and target attribution

Each terminal command now has an invocation-unique command ID and an immutable `TargetContext` containing the observed identity/epoch, endpoint scope, geometry and available use-state snapshot. Initial reference-only context is explicitly unverified. `Runner.observations` retains original status, capture start/end, completeness, process/stop facts, tool provenance and a raw-response hash/retention descriptor. `Runner.observation_events` records optional-query recovery and any later terminal-output annotation without creating a second command.

Pending diagnostics are keyed by observation identity. The same observation is presented once; identical text from another command or target epoch remains distinct. Replay labels the actual capture time/context and original status, issues no command even when Runner is blocked, and never borrows current time/target if provenance was absent. Early synthetic cache entries receive their actual terminal provenance. A recovered optional SMART page has a compact explanation while its original command/status and resolution link remain retained. Initial/final SMART displays identify their captured observation. Planned-command presentation remains with the UI workstream.

Fresh source-bound receipt [receipts/r3-05-focused.json](receipts/r3-05-focused.json): **87 methods ran, 85 passed, two native fio methods skipped**, zero failures/errors, CPython 3.12.16, 4.704 seconds; input hashes unchanged. The two skips reflect the native tool-root environment not being selected in this focused run and are not passing evidence. The separately owned native matrix covers those gates. The five new observation methods positively cover blocked/no-log replay, changed epochs, repeated presentation, missing provenance and recovered cause history. Two old display assertions now validate the earlier terminal-provenance boundary required by R3-04 while preserving exact raw-body/newline checks.

Next: complete all R3-06 routes, then strict cause/completion provenance and recovery-settings compatibility. No physical target I/O or release claim is made by this checkpoint.
