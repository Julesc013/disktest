# Fresh DiskTest evidence and fallback audit

**Review date: 4 December 2026 (AEDT). Status: planning evidence; no production runtime edit, repository commit, merge, release, physical block-device I/O or physical qualification.** The supplied baseline runtime is 734,667 bytes and SHA256 `61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`. All source references below are to `review/baseline/DiskTest-0.8.5-python/disktest.py`, unless stated otherwise. Line references describe these exact supplied bytes and are not a claim about a later branch.

## Outcome

The existing async-read false-PASS counterexamples and amendment recovery/provenance defects reproduce against the supplied 0.8.5 archive. A **second false-PASS route is freshly demonstrated in optional NVMe diagnostic fallback**: it resolves a finding already classified as a possible path/media fault after a successful syntax-only retry. The final procedure becomes PASS and later synthetic metadata/payload operations occur. Fixing classifier precedence in the async-read path cannot fix this optional path; that classifier is already correct in the new cases.

The fresh complete existing suite is **not green in this extraction location**: 1,536 test methods executed, 1,533 passed, one failed and two skipped. The failure exposes a long-path command rendering problem. The two skipped native fio methods were separately rerun successfully by the runtime review; these are distinct runs and must not be represented as a single zero-skip passing suite.

Current no-cleanup-after-uncertain-stop behavior passed fresh synthetic boundary checks and should be preserved. Mandatory cleanup is an acceptance requirement, not unconditional permission to write after custody or worker completion becomes uncertain.

## Fresh verification ledger

| Activity | Fresh result | Evidence and limit |
| --- | --- | --- |
| Full existing offline suite | 1,536 methods; 1,533 passed, one failed, two skipped; zero errors; 103.320 s | `offline-suite.json` and `offline-suite.txt`. CPython 3.12.16; synthetic fixtures, subprocess/PTY workers and disposable regular files; not a multi-interpreter CI run. Source/tests/fixtures unchanged. |
| Known mixed access/initialisation/EIO cases, auto | Both false-PASS cases reproduced | `mixed-access-auto.json`. Existing handoff reproduction script, synthetic async-fallback fixture. |
| Same known cases, stop | Both suppress psync fallback and remain non-PASS | `mixed-access-stop.json`. Limited mitigation only, not a correction of classification. |
| Existing amendment adjacent-contract observations | All 13 observation cases exercised | `adjacent-contracts.json`. Six full synthetic recovery procedures, five optional query cases, two presentation/provenance cases. These are counterexample observations, not 13 passing release criteria. Native `Popen` forbidden. |
| New optional mixed-fault fallback observations | Four false-PASS cases, one successful pure-compatibility control, two correctly blocked controls | `optional-mixed-faults.json` and `reproduce_optional_mixed_faults.py`. Full synthetic nvme-ssd procedures; exactly one injection per case; native `Popen` forbidden. |
| Nonroot command rendering isolation | Actual nested path fails existing method; short mocked path passes | `nonroot-command-wrap.json` and `reproduce_nonroot_command_wrap.py`. Discovery, native execution and prompts mocked and asserted unused. |
| Cleanup boundary preservation | Three uncertain-stop cases issue no later mutating commands and cannot PASS; clean control completes cleanup and PASS | `cleanup-boundaries.json` and `reproduce_cleanup_boundaries.py`. Synthetic stops after scratch preparation and before first sample workload. |

The full suite started at `2026-12-04T02:43:30+00:00` and finished at `2026-12-04T02:45:13+00:00`. The method outcomes are complete and unique in its receipt. The failure was `test_ux_regressions.TranscriptUX.test_nonroot_stops_before_questions_or_probe_and_gives_quoted_invocation`; the skipped methods were `test_runner_07.InterruptPTYTests.test_native_fio_read_pause_resume_exact_coverage` and `test_runner_07.InterruptPTYTests.test_native_fio_stream_live_progress_and_bounded_final_document`. Both skips state that a recognized native Flexible I/O Tester with status-interval support was unavailable in the harness's expected locations. The runtime review subsequently ran exactly those two existing methods with its local fio-3.39 build and recorded 2/2 passes in 9.297 s under `review/fresh/runtime/native-existing-tests.txt`. Consult that review for the build identity and limits; the older native pause assertions do not establish that actual worker I/O stopped.

## E1 — P0: an optional syntax retry can close a real fault finding

### Demonstrated inputs and outputs

Each case starts the ordinary synthetic `nvme-ssd` procedure with recovery auto. The first optional `nvme id-ctrl /dev/nvme7 -H` result is changed to status 1, empty stdout and `id-ctrl: unknown option -H` followed by one additional line. This is a synthetic adversarial mixture, not a claim about a physical NVMe controller or the frequency of this exact native output. Native execution is forbidden throughout.

| Additional line | `command_failure_kind()` | Compatible retry? | Final result |
| --- | --- | --- | --- |
| None — positive control | capability | Yes | PASS, exit 0 |
| `Connection reset` | path-or-media | Yes | **PASS, exit 0** |
| `Transport error` | path-or-media | Yes | **PASS, exit 0** |
| `Medium error` | path-or-media | Yes | **PASS, exit 0** |
| `Unrecovered read` | path-or-media | Yes | **PASS, exit 0** |
| `Input/output error` — blocked control | path-or-media | No | HOLD CONNECTION, exit 3 |
| `Operation not permitted` — blocked control | access | No | HOLD INCOMPLETE, exit 3 |

The initial failed query, flagless replacement and later ordinary post-test query are distinct entries. A later ordinary query is not counted as a second injection. The report retains `history_index`, every injected response, the fallback proposal, relevant command history, findings, completed steps, final coverage and later metadata/payload/deallocation argv.

### Why it happens

1. `command_failure_kind()`, lines 735–750, recognizes each of the four new fault lines as `path-or-media`. Unlike the older async-access issue, this first classification does not lose the fault.
2. `Execution.optional()`, lines 10028–10054, creates a finding with that category in `investigating` state, then asks the independent `readonly_diagnostic_fallback()` helper for a retry before latching the original result's fault status.
3. `readonly_diagnostic_fallback()`, lines 3049–3135, uses its own narrower exclusion expressions. The exclusions cover Input/output error and access denial, but do not exclude the four demonstrated recognized fault phrases. Its additional warning-line check only blocks the relevant explicit warning/error/fatal-colon forms; these bare fault lines pass through.
4. The replacement optional query succeeds. `Execution.optional()`, lines 10067–10088, inspects the final replacement result, not the original one, for path/media status. It then calls `resolve_finding()` with the generic reason that an equivalent compatible read-only report succeeded.
5. The original finding retains category `path-or-media`, original argv/status and an event history, but its state becomes `resolved`. `Outcome.path_fault` remains false, all mandatory steps complete and `EvidenceLedger.assess()` permits PASS.

For the Connection reset case, F001 transitions from `investigating` to `resolved`; its closure event references the successful flagless command. The raw input remains in the reproduction receipt. The finding's own evidence field contains argv/status but no raw-output reference. This is **invalid semantic closure**, not literal deletion of every original record or proof that an evidence file was corrupted.

The loop's use of the official finding transition API is therefore necessary but insufficient. The async route also needs repair for bypassing that API; the optional route demonstrates that a recorded closure event can still be false.

### Required plan correction

Make a shared remedy admission decision consume the complete original command result and cause set before any alternate is attempted. Preserve monotonic disqualifying evidence independently of whether an optional query is required for qualification. A formatting compatibility result may close only the specifically identified formatting/capability issue. It cannot close a path/media finding simply because a different command later succeeds. A mixed response should either create multiple linked findings or one finding with independently resolvable causes; the original non-capability cause remains active until an appropriate, explicit diagnostic rule establishes its disposition.

Add this optional-query family beside the existing async-read family to the first red/green correction checkpoint. Keep all controls. Require zero further workload or cleanup mutation after an unresolved initial baseline path/media condition, zero false PASS, intact original cause/event provenance, no required-evidence loss, and a positive pure-compatibility fallback. Do not solve it by globally disabling optional diagnostics or all supported recovery.

The static scope observation is also relevant: the optional helper is deliberately limited to reviewed NVMe Identify/log forms; the problem occurs inside that permitted scope. It is not arbitrary command execution or a new write backend.

## E2 — P1: ordinary result wrapping corrupts copyable invocations

The full suite's only failure is reproducible from the actual extracted path. A nonroot startup produces:

```text
Next:      sudo python3
           /workspace/scratch/1bb0f35b12b0/review/baseline/DiskTest-0.8.5-pyth
           on/disktest.py nvme0n1 --interactive --color never
```

The output contains emitted newline bytes, not merely the terminal's visual soft wrapping. Copying the displayed command lines after removing the prose label does not reproduce the intended argument vector: a newline separates the interpreter command from the script, and another newline splits the script's pathname into separate tokens. The existing assertion for `sudo python3 ` is layout-sensitive and is what fails, but the exact stdout shows a separate genuine usability defect beyond a brittle substring assertion.

The isolated observation sets only the loaded module's `__file__` path to `/tmp/disktest.py` as a control; that method passes and the pathname is unbroken. This does not patch the production runtime or claim that a shorter checkout fixes the long-path behavior. Both cases return the correct nonroot exit code 2 and issue zero probes, native runs or questions.

The command is correctly assembled with `shlex.join()` in `main()`, lines 12204–12209. `UI.result()`, lines 2639–2653, then passes it through ordinary `UI.field()`, lines 2605–2626, whose general text wrapping inserts whitespace and splits long tokens through `wrap_cells()`, line 2302 onward.

The 0.9 plan needs a distinct rendering contract for a copyable command. Prefer the installed launcher when that exact invocation is valid. If displaying a source-path command, preserve argument boundaries and shell quoting; use a deliberate shell-safe multiline form or a clearly defined width exception for unbreakable tokens. Do not choose a cosmetic width cap that silently changes the command. Terminal prose wrapping and exact command rendering must be different operations. Add long install paths, spaces, non-ASCII path characters, quotes/metacharacters, and narrow/plain output to the relevant regression matrix. Tests should validate token/copy semantics in addition to the presence of a phrase.

## E3 — Preserve the existing cleanup safety boundary

Fresh controls stopped the synthetic workflow after successful scratch preparation, before the first sample write, with either an ownership failure, identity change, or supervisor-blocked reason. The runner records the precise boundary. All three cases retained `prepare` as completed, `teardown` as incomplete, a non-PASS result and the state:

> mutation attempted; previous contents may have changed; completion/cleanup not yet established; incomplete operation: partial changes possible; no rollback

No later command had metadata, payload-write or deallocation effects. The ownership and identity cases became STOPPED UNSAFE; the supervisor case became HOLD INCOMPLETE. The clean control completed teardown and passed. These are narrow software controls for existing behavior, not proof of physical quiescence.

`Execution.teardown()`, lines 10311–10333, gates its cleanup work. `Execution.execute()`, lines 10798–10939, does not invoke teardown unconditionally from its exception/finally blocks. `investigate()`, line 10953 onward, explicitly discloses that no automatic cleanup/reset/format/write retry occurs and suppresses extra diagnostics for a blocked supervisor/output failure. Preserve these facts when unifying the workflow.

The revised specification should distinguish **cleanup required for qualification**, **cleanup currently authorized**, and **cleanup verified complete**. If custody or activity is unknown, keep cleanup pending and explain the possible modifications and safe prerequisite for a fresh procedure. Do not turn a new “finish all mandatory stages” dispatcher into unconditional finally-block metadata writes. A skipped mutating stage's existing resume/persistence path also requires a fresh gate and must not bypass newly typed stop conditions.

## Confirmed inherited counterexamples and implications

The two old mixed async-access/EIO cases again end PASS in auto mode and remain non-PASS in stop mode. Preserve both the mixed-path control and the legitimate async capability-only positive route. The remediation must protect every actual transition, not rely on rearranging one regex.

The 13 adjacent-contract observations again establish: ask mode is bypassed by optional-query and async-read compatibility alternatives; the async-read fallback ignores zero retry budget and does not debit the shared positive budget; cached diagnostic output can be displayed with a new timestamp without issuing another native command; and diagnostic cache deduplication omits observation provenance/context. These observations remain distinct from the new optional-fault PASS defect.

Recovery semantics should retain the amendment's explicit normal-backend-selection versus recovery-after-failure distinction. Reserve/debit optional retry budgets at a shared boundary; exclude mandatory safety/control work from optional retry budgets. A single decision object should carry the action class, causes, forbidden conditions, required target state, effect/range scope, completion predicate, approval requirement and budget debit. A shared object is useful only if callers cannot resolve findings or start their own fallback before it runs.

No new defect was established by speculative concern about unsupported controller scope or every possible command parser input. Broader faults remain design risks until a demonstrated path is added. These tests cannot determine whether the historical field PID belonged to fio, nor whether a real drive was defective.

## Implementation and release placement

1. Before broad UX/refactoring, add the old and new mixed-fault counterexamples, worker-containment counterexamples from the runtime review, and their positive controls as explicit red regressions. Mark that checkpoint unreleasable.
2. Correct cause preservation, effect/admission boundaries and cause-specific closure across required and optional operations. Rerun focused tests with actual branch/injection assertions.
3. Consolidate ask/stop/auto and budgets after the false-PASS path is closed. Preserve cleanup's non-waivable custody boundary.
4. Correct command rendering alongside the 0.9 interaction model; keep the exact-path full-suite failure as a portability/usability regression.
5. Run the full suite from the actual candidate checkout/artifact location and record every skip/failure. Supplement any environment-specific native cases explicitly; do not report a historical green receipt as the new candidate's result.
6. Rebuild and qualify exact committed source before publication. This review changes no production artifact and does not qualify workshop hardware.
