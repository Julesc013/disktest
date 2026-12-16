# RC13 engineering checks and field evidence

The [RC12 hardware observations](FIELD-REVIEW.md) and [T13-01 through T13-22](WORKSHOP-PLAN.md) extend the engineering checks below. Preserve the first failed trace and independent refusal controls. These new cases are requirements. No RC13 physical result has been recorded.

**Development only.** Keep RC12 passes out of sign-off and preserve full logs. No actual drive has been evaluated by these engineering checks. Do not use an eligible FAST as a substitute for required FULL, secure erasure or company acceptance.

## Reproduce the software decision

Use a clean checkout. These checks use synthetic responses and disposable regular files. No physical device argument is needed. Retain the full method-level suite receipt and the exact source hash.

```sh
git rev-parse HEAD
PYTHONPATH=source:tests:tools:. python3 -B -m unittest test_rc13_observations test_rc13_procedure test_procedure_order test_health_deadline test_observation_recovery
python3 -I -S -B tools/verify/procedure.py
python3 -B tests/run_suite_08.py --report-json /tmp/disktest-rc13-suite.json
python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-rc13-cli
python3 -B tools/check_public_markdown.py --version 0.9.0-rc.13
```

The selector experiment constructs all fourteen obligations in reverse presentation order. Its independent reference distinguishes prior settlement from prior proof. It considers all 16,384 binary assignments of available proof, including deliberately impossible real-world combinations. It verifies 229,376 proposals, 16,384 assessment exits, 56,320 rejected attempts with missing prerequisites and fifteen positions for suspension, lost custody, observation and restricted cleanup. It has no device execution path. It does not prove all real-world interleavings, the correctness of an adapter or the truth of the underlying hardware.

## Position-by-position health test

The clean synthetic SATA HDD order with extended work skipped made 20 primary SMART queries in the measured fixture. Capture the clean count, change one response at a time and exercise each of the four fault families in `test_rc13_observations.DiscoveryEvidence.test_every_health_query_in_an_eligible_order_has_consequences`. If a command is added, the test includes the new position. A native response from the wrong target is tested separately.

| Injected once | Original passes out of 20 on 66140b9e | Required response |
| --- | ---: | --- |
| Current failed health | 2 | No PASS. Retain a bound rejection even if the next gate refuses work. |
| Four current pending sectors | 3 | No PASS. Retain the rejection even at intake. |
| ATA CRC count excursion | 2 | No PASS. Rising count means a path issue. A reset after intake leaves continuity uncertain. |
| Current I/O diagnostic with an otherwise successful response | 2 | No PASS. Preserve the conflicting evidence and prevent live continuation. |

The [intake and refresh witnesses](https://github.com/Julesc013/disktest/commit/94d4c80241ff81ce352e3352dc54e445a8e83ba0) and [guard refusal cases](https://github.com/Julesc013/disktest/commit/b8bb4364ad7e027a5fe444cb2d3d5d6686ceda59) are independent of the complete sweep. On the [second review input](https://github.com/Julesc013/disktest/commit/b83b97c0e30859919da04c42a1f090527b50eb69), the same four families yielded zero passes. All 40 attributable health and pending-sector failures were retained. Of the 20 CRC cases, 19 showed growth after baseline. The first-position case showed a later counter decrease. Of the 20 conflicting diagnostic cases, 17 were held, one was diagnostics-only and two still reached incomplete automation outcomes. The counter decrease also reached an incomplete outcome. The three incomplete outcomes prompted the separate preflight investigation below. None established a defective drive.

The second independent checks included 63 response cases. All 57 adverse controls withheld approval, further host work and live Retry. The six positive controls passed. Sixty cleanup records were unchanged. CLI and keyboard controls confirmed the initial rejection, the two refresh stops and an ordinary FAST followed by Retry and FULL. One additional firmware conflict was given an inconsistent status immediately before test initiation. The [last stop-kind correction](https://github.com/Julesc013/disktest/commit/9952cb0cbbc8b34b972861d846341556c8960020) preserves the refusal and identifies the active firmware task. An already changed layout can remain unverified after a new defect. Never assume cleanup succeeded from the drive grade.

### Initial health disputes

At [ff12a45a](https://github.com/Julesc013/disktest/commit/ff12a45af09ad59d7aab3e3dfd0ac0e6b78cd534), independent tracing showed that all three investigations identified a successful tool version probe as the original failure. In the fixture, intake was native command 1. The two conflicting reports arrived at commands 4 and 5. The first case showed ATA 199 decreasing from 1 at intake to 0 on the next query. That transition cannot establish growth or restore continuity. The other two showed an I/O diagnostic on an otherwise successful health query. No mutation or firmware start occurred. A later current observation established only the final check.

The [correction](https://github.com/Julesc013/disktest/commit/2d1be29a921ae2d2d0bcfe245d4593f39c1fe910) retains the initial and disputed native observation IDs, records an unresolved admission finding and attributes the investigation to the correct command. The before-testing restriction requires the ordered, attributable replies and a corroborated conflict, the reviewed plan, no material effect or unsettled actor, current final health and no competing fault. Test with a missing or later intake ID, identical IDs, uncertain effects, active worker and unrelated failure. A generic missing-proof error must remain visible when the explanation fails. Keep an attributable drive rejection, target stop, session failure and increasing connection count distinct.

A blocked order is still unfinished. In all three cases the eight obligations absent from the initial synthetic order remain absent. No extra retry, coverage or drive verdict follows. A later attempt would require proof that the original ambiguity is resolved or a fresh authorised baseline. The program cannot infer this from subsequent clean reports alone. Record the three unresolved orders in the denominator even if no generic automation error remains.

### Adapter and authorisation checks

An independent control with the Linux revalidation implementation over simulated discovery found a stricter stop. A sole hard diagnostic warning refused further access before consumer inspection and the controller blamed a version probe. [Preserve the hard stop](https://github.com/Julesc013/disktest/commit/15bbf8c19d9cc8b557046062c296abafe037d034) and retain the bound health report. The later final observation in a less restrictive simulation must never be inferred on that route. A changed identity cannot supply an admission finding for the original target.

The [hosted run](https://github.com/Julesc013/disktest/actions/runs/49664862428) also caught a regression when a previously authorised diagnostic limitation recurred at a partition refresh. That case stopped after preparation. [Use the same reviewed permission](https://github.com/Julesc013/disktest/commit/90df9fa5c0e7d565a3aa6c9605d4af60c9f3f6c9) as the fresh health query and require the discovered limitation to agree. The positive control completes the approved host coverage. The changed-query control starts neither formatting nor payload writes. A missing mandatory final diagnostic still leaves the command-gap fixture unqualified with an automation error. Never use an exception to authorise a new fault or manufacture a pass.

## Corrective witnesses

| Before correction | Expected after correction | Guard against a misleading green result |
| --- | --- | --- |
| [37391f97](https://github.com/Julesc013/disktest/commit/37391f977bc49f86d17043985a759126367a1d12) lost the first report or retry handle | Both positions retain the same rejection. Two empty replies can recover. | Reverse order, change serial, exhaust budget, check actual command counts, force garbage collection and test interruption. |
| [bd7eb231](https://github.com/Julesc013/disktest/commit/bd7eb2312e2085d1af949fb4009c9777d0ad2be6) accepted contradictions and lost cleanup | Withhold approval for conflicting evidence. Resume only verified cleanup and health after the precise read deadline case. | Preserve historical controls and connection classification. Fail a writer or fail cleanup inspection. No repeat of format or wipe. |
| [4a6a39bd](https://github.com/Julesc013/disktest/commit/4a6a39bded2317c9e54e1ee4fd60decd3e454de0) computed the reader budget before the last live check | At controller dispatch, a one-second budget with 980 ms of checking leaves 20 ms. | Preserve the lower-level clock cap. This is a controlled-clock boundary test. It did not measure an actual overrun. |
| [a3f19e98](https://github.com/Julesc013/disktest/commit/a3f19e98db135d3f38e03cdef7f3934747ee54f3) attempted final observation while a local actor was unsettled | No operation starts while an actor is unresolved. | Repeat with a native worker, firmware and a clean ordinary completion. |
| [954d6d34](https://github.com/Julesc013/disktest/commit/954d6d344319e737df36efd67654a85f3a27164e) admitted prior barriers, a shifted child, mixed timeout flags and current SCSI failure text | Reject all stale evidence, require current custody after flush and withhold both FAST and Retry. | Retain same-child positive control, ordered barriers, the healthy keyboard journey and a historical self-test row. |

### Independent engineering recheck

Two read-only reviewers independently exercised the [frozen first slice](https://github.com/Julesc013/disktest/tree/62d938c4e55f08a8aaaf0c077c8f5f8870fae5cc). The 14-case original oracle, 16-case conflicting-response oracle and 13 current or historical text checks passed. Four CLI exports and four terminal journeys were correlated on this input. The two current SCSI failure-prediction positions withheld qualification and Retry. Healthy and historical controls retained live continuation. A separate 60-case cleanup set and four chronological substitutions preserved the correct child and barrier controls. Eleven exhausted verification cases cleaned up and recorded current post evidence without accepting the missing check. Scope overlaps. Do not sum these counts as unique drives, independent fault draws or release approvals.

### What the next completed implementation must demonstrate

- **Order and return.** At every key inject failure before launch, after launch, after settlement, before proof acceptance and after proof. Check what is attempted next and what earlier work remains valid. Remove the cause after a later observation. A blanket stop, a silent skip and an unconditional retry all fail this test.
- **Command identity.** Compare actual arguments, endpoint, offset, length, effect, target and source order to the approved ceiling. Preserve exact interval unions and generations under interruption, partial writes, read disputes and repetition. A stable serial on a new instance never suffices.
- **Health.** Inject early-only, late-only, alternating and missing fields, native I/O diagnostics, historical records and contradictory status bits. Change identity before the same bad report. A clean subsequent reading cannot erase an earlier attributable rejection. Include temperature-only controls and vendor strings that resemble error messages.
- **Cleanup.** Cut the job between each metadata change, barrier, child refresh, wipe and inspection. Separate unchanged, absent, intended, conflicting and unknown layouts. No foreign child or new consumer may receive a cleanup effect. An uncertain write cannot become completed coverage. A missing inspection is never permission to issue another wipe.
- **Control and recovery.** Exercise the real keyboard, job history and exports together. Verify no orphan native or internal worker, no stale Retry preview and no second decision after an amendment, interruption, application crash, lost output, exhausted log storage or restart.
- **Concurrency.** Specify expected per-drive command sets first. Exercise one and multiple controllers, two aliases of one disk, competing firmware, a recording stall and a controller reset. Check unaffected jobs, wait times, fairness and isolation. Count the active drives during the overlap. Eight sequential jobs are not an eight-drive concurrent test.
- **Endurance.** Retain start, end and measured monotonic duration, interruption records, memory high-water marks, peak log rate, per-drive wait time, log storage, action counts and unresolved work over actual 12-hour and 63-hour sessions. Accelerated clocks, short waves and sums of concurrent job times cannot satisfy these runs.

## Workshop sequence after an eligible candidate is released

1. **Preserve any RC12 evidence.** Keep the exact package and digest, approved plan, order, full private Debug, job history, decision and any exported report. Set aside completed passes for review. Do not rely on the final card alone. If the target or state is uncertain, inspect first. No unattended rerun or automatic repair follows from an old record.
2. **Start with a known, expendable positive control.** Confirm the physical bay and full identity, verify the order allows FAST and review every proposed effect. Record the first invocation before trying again. Skip is an extended-surface choice. It leaves the normal destructive setup and samples enabled. On the first clean eligible attempt require one job, required checks, verified cleanup, fresh final evidence, a matching saved decision and the intended FAST outcome. Exit 5 is FAST. A non-zero shell status alone is not the diagnosis.
3. **Test the opposite condition.** Use a separate controlled order that requires FULL. A deliberately shortened run must never qualify it. A known adverse control must never pass. Keep changed-identity and interrupted-write fault injection in simulation until a disposable controlled bench protocol separately authorises them.
4. **Run the eight-drive supervised qualification.** Predeclare drive roles, independent expected limits, controllers, firmware and acceptance minimums. Capture actual command versions, topology and start times. Establish a short overlapping run first. Verify independent logs and decisions, safe controller pacing, final partition state, final health and no effects on any neighbour. Collect fresh activity evidence for ambiguous Samsung responses and actual HPE behaviour. Hardware evidence applies only to the tested combination.
5. **Evaluate the result against the declared scope.** Stop promotion on a false pass or failure, wrong target, unaccounted effect, orphan, corrupt decision, unexplained error or missing required observation. Keep the missing facts explicit. Separate station failure from drive failure. File a minimal, sanitised reproducer for each first divergence. Resume only when that witness is corrected and rechecked. Keep genuine overnight activity and stable acceptance separately gated.

### Per-order evidence to retain privately

| Before | During | After |
| --- | --- | --- |
| Build hash, operator, alias, controller and bay, stable identity and geometry, intended final state, selected procedure, minimum scope | Job and revision, first unexpected event and prior successful observation, actual commands and timestamps, interventions, pauses, retry counts, worker settlement and active firmware | Command and proof counts, interval gaps, cleanup state, health trend and final report IDs, disposition, next action, decision ID and matching export digest |

Use a stable pseudonym in shared summaries. Do not publish internal identifiers, native response bodies, raw journals, credentials or private logs. A review must be able to recover the exact private evidence from the owner's records.
