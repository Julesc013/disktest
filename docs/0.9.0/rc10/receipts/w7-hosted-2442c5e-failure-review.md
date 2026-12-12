# RC10 W7 hosted failure review — 12 December 2026 AEDT

Recovered remote development source `2442c5ee2e928ecab471bfdeae5c36d7b9bc9d9f` (tree `52a9456f39ffe4fb27230add53b5b85d3fa0e0f8`) from a fresh checkout. [Verify 48948691438](https://github.com/Julesc013/disktest/actions/runs/48948691438) failed; [publication preflight 48948691494](https://github.com/Julesc013/disktest/actions/runs/48948691494) passed without publishing. Of nine interpreter lanes, seven succeeded (including preview); Python 3.9 and 3.12 failed for different reasons. All twelve named Linux userspaces succeeded. Evidence assembly was skipped. The successful preflight is not release readiness.

## Python 3.9 — nondeterministic completion observation

[Job 150550566699](https://github.com/Julesc013/disktest/actions/runs/48948691438/job/150550566699) executed 2,463 methods in 598.833 seconds, one failure, no errors; the inputs remained unchanged. `test_completed_leader_keeps_custody_and_reports_known_attempt_and_log_path` at `tests/test_rc5_pause_status.py:162` awaited `Worker state: completed`, but the fixture ended its 0.35-second lifetime before the terminal-control menu was observed. The actual relevant output (disposable worker paths and identifiers elided) is:

```text
WORKER_READY [fixture PID]
^C
python: waiting for native result; output age 0.2s; elapsed 0.2s; ETA unknown
WORKER_DONE [fixture PID]
Exit status: 0 | elapsed 0.384s
```

`FINAL_RESULT` reported exit 0, actor `terminated`, `interrupted=false`, `pause_requested=false`, `pause_seconds=0`. This does not demonstrate a menu opening before the leader exits. The test must establish the ordering with a bounded, externally released disposable worker, observe the actual menu before allowing exit, and retain the actual custody, journal, result settlement and pause assertions. Do not treat an already finished operation as a suspended worker or simply retry away the failure. The precise timing of the original signal delivery is not recoverable from these logs alone.

## Python 3.12 — incorrectly bound S58 semantic marker

[Job 150550566726](https://github.com/Julesc013/disktest/actions/runs/48948691438/job/150550566726) completed 2,463 methods in 430.806 seconds, zero failures/errors/skips, all inputs unchanged, and passed its 51 actual synthetic CLI cases. Native-files, profile, administrator lifecycle and assembly were not reached because text acceptance failed: `ValueError: Semantic markers missing from the actual viewport/transcript prefix: S58/native-dd-80x40-running.viewport.txt`.

Downloaded the actual [validation-3.12 artifact 16606696836](https://github.com/Julesc013/disktest/actions/runs/48948691438/artifacts/16606696836); ZIP SHA-256 `8102028c957768955bfc345790468ec94c88912e277aac2ffb9a2325d12c2ea3`, 3,052 entries, 362,000,570 expanded bytes. The independently inspected 131 startup, 19 control and 138 route cases contained the registered frames. An exhaustive marker scan (matching each token both in the actual viewport and its raw transcript prefix, with declared version substitution and whitespace normalization) found exactly one mismatched binding among 422: the health-summary token `Unchanged at zero` was attached to live GNU dd progress, where no drive health is established. The real provisional viewport contains `B reported; result pending`, `no increase` and `ETA unknown`; the actual paused frame contains `not accepted coverage` and `ownership retained`. The actual `hdd-80x50-conclusion.viewport.txt` contains `Health: before → after`, `Unchanged at zero: ATA 5 raw, ATA 187 raw, ATA 197 raw, ATA 198 raw, ATA 199 raw`, and `PASS — Required tests completed`. Move the misplaced health assertion to that real conclusion, preserving provisional and final distinctions. Add explicit actual paused-coverage evidence. Do not remove requirements simply to make the verifier pass. All 82 map rows remain open pending source-bound review; this is not a complete screen or physical operator receipt.

No physical target, privileged host installation, release branch or tag was touched. Next: correct these finite witnesses on the work branch, rerun relevant native/PTY controls and semantic verification, integrate and launch fresh hosted exact-source Verify.

## Focused correction — new work ref, not reclassified old run

The new independent map test failed before the change exactly at the wrongly placed `Unchanged at zero`. Corrected the binding and added the separate native paused-frame witness without deleting the health fact. Against the downloaded exact predecessor catalogs, `python3 -B tools/check_screen_coverage_rc5.py --text-evidence <artifact>/text-acceptance` now verifies 82 represented registered states and 423 semantic bindings. The rows remain open for detailed review; this is not a final current capture.

Renamed the evidence-only fixture option to `controlled_release`. The completed-leader test deliberately waits 0.60 seconds after the real ready marker (exceeding the original 0.35-second lifetime), then opens actual Ctrl+C controls, observes waiting and retained ownership, and releases the still-running worker while control is open. The finite worker/command limits are 20/25 seconds. Only then may `Worker state: completed` appear. All original actual lock contention, no result before Resume, recorded attempt/journal identity and normal settlement assertions remain. The production supervisor is unchanged. The initial strengthened assertion incorrectly expected a combined heartbeat rather than the actual separate waiting/ownership rows; replaced it with separate exact field witnesses.

`PYTHONPATH=tests python3 -B -m unittest -v test_rc10_delivery test_rc5_pause_status test_rc5_control_capture test_rc5_control_verification test_rc10_ui`: **63/63 passed** in 21.849 seconds, Python 3.12.16, no failures/errors/skips. This closes the reproduced map defect and the specific test fixture ordering problem locally; actual hosted Python 3.9, full current terminal evidence, native/full software, profile, privileged lifecycle and physical/operator gates remain distinct. Next independently check exact correction-range disclosure and review the 82 screen rows before the decisive hosted run.
