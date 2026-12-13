# RC10 investigation audit

**13 December 2026 AEDT · Reproduced on [a508242](https://github.com/Julesc013/disktest/tree/a508242ff87987456cb3ad7bef53efe286c966e4).** The working hypothesis was that the procedure sometimes gives up while useful, authorized tests remain. We reproduced this in the actual executor with scripted simulated drives. The production runtime has not changed in this audit. The [qualification report](QUALIFICATION-a508242.md) remains valid for the implementation and expectations it actually tested.

## The decision that needs changing

The earlier report treated withholding credit for 54 contradictory reports as a successful end state. That result establishes resistance to a false PASS. It leaves a second question unanswered. After withholding that credit, did the program check its own evidence, establish what happened, investigate the cause and finish every obligation it could still safely meet?

The earlier [postmortem](POSTMORTEM-AND-PLAN.md) had already identified this class of problem in R10-13 through R10-19. RC10 now recovers some transient reads, handles selected barriers and can complete independent work in specific cases. The unresolved issue is who owns the next action after any of those particular handlers runs out of ideas.

## Reproduction on three simulated devices

Run from a clean checkout containing the [scheduling probe](../../../tests/probe_rc10_continuation.py). It drives the actual plan builder, executor and ledger using the existing simulated session and read-fault fixtures. It forbids subprocess creation. It has no device argument. No drive, original workshop command or physical fault is used.

```sh
python3 -B tests/probe_rc10_continuation.py
```

Ten schedules × three device cases × two fault types produce 60 rows. Six additional control settings on each device produce 18 more. Two complete repetitions produced byte-identical JSON Lines, SHA-256 `e595ae036897552f0d48d9e226d6adf1a0e770d4940e06815ff01d74a97f6f65`. The checksum describes the observed run. A corrected implementation should change it.

The fixture drive has 2,147,484,160 bytes. The simulated fault is at byte 1,610,612,736. The fixtures are an HPE HDD, SATA SSD and NVMe SSD. F indicates injected generic EIO or a credible status-zero short transfer whenever the read intersects that address. S lets that request run normally. Unspecified later hits succeed. An asterisk fails every hit. An off-window request does not consume a letter. The application cannot see the schedule. The probe records which hits were reached, the requested ranges, stage-specific evidence, incident counters and disposition.

| Injected sequence | Observed hitting requests | Result across six combinations | What this establishes |
| --- | --- | --- | --- |
| Clean | S | 6 PASS | Healthy controls reach the normal end. |
| F | FSSS | 6 PASS | One transient error recovers. |
| FF | FFSSS | 6 PASS | One unsuccessful confirmation can recover. |
| FFF | FFF | 6 HOLD | The next hitting request would have succeeded in the fixture. None was sent. |
| FFFF | FFF | 6 HOLD | The program never reaches the fourth injected error. |
| FSF | FSFSSS | 6 PASS | A failure between early successes resets the streak. |
| FSSF | FSSF | 6 HOLD | Failure on the later confirmation ends the route. All six miss the complete read obligation and none completes post-checks. |
| FSSSF | FSSS | 6 PASS | The later scheduled recurrence remains unobserved. This exposes a limit of the sampling design. It does not prove a failure was ignored. |
| FFSSF | FFSSF | 6 HOLD | A delayed failure after a prior failed confirmation also ends the route. |
| Persistent | FFF | 6 HOLD | A generic persistent error is indistinguishable from FFF at the point where testing ends. |

The 60 default rows split 30 PASS and 30 HOLD. The 18 controls also held. Stop mode and noninteractive Ask never authorize a replacement. Zero rounds, one round and zero total recovery time prevent sufficient reproof. Preserve mode can complete the read without satisfying the additional generic procedure requirements. None of the 78 rows set the media failure flag or spent an incident write. Normal authorized simulated procedure samples are distinct from an incident write. These deliberately selected inputs cannot estimate workshop failure rates.

### What happens in the FFF case

For HPE HDD reads and the two SSD EIO routes, four of six runs leave a single 4,194,304-byte hole. The HPE read proves [0, 1,610,612,736) and [1,614,807,040, 2,147,484,160). The SSD reader also handles its separate final 512 bytes. These four cases spend four of ten configured investigation rounds, execute the conditional extended self-test and post, and never put the hole back on the schedule. A fresh proof of that interval could change the verdict. A successful extended test on its own cannot close it.

For the two SSD short-completion cases there is no explicit fio request address. The original 2 GiB command is the recheck scope. The application spends two rounds, stops before the final 512-byte request and leaves all 2,147,484,160 bytes of the read obligation unproved. The completed byte count cannot identify a defective sector or authorize a repair. The program can instead split and prove aligned read-only subranges independently where allowed.

### What happens in the FSSF case

The HPE path conducts two successful 4 MiB checks, reads both outside ranges and then encounters the final injected fault. It spends five rounds. The two SSD EIO paths also spend five. The two SSD short cases spend three and have no narrower window. All six finish with zero current read-stage coverage. For the four localized cases, successful surrounding results are held in a temporary list pending the final check. This describes withheld stage credit. It does not mean their raw observations disappeared. A redesign must retain independently valid subproofs and invalidate them only where later evidence demands it.

### Why another fixed retry count cannot solve this

FFF and persistent failure give exactly the same observed hitting requests. They require additional evidence to distinguish. Conversely FSSSF illustrates that no finite clean sequence can rule out all future faults. Raising the counter alone moves the boundary, may waste hours on an uninformative command and does nothing to fix early stage exit or missing continuation. Decide on new observations, changed conditions, remaining obligations and the cost and risk of each next action. A device verdict describes the agreed qualification criteria over the observations actually obtained.

## Current source ownership and specific failure exits

The links below pin the observations to the reviewed commit. Names and line references describe this revision only.

| Owner | What already works | Where progress can be lost |
| --- | --- | --- |
| [Plan](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/plan_model.py#L632) and [operation registry](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/operation_catalog.py) | One policy, trusted operation builders, approved plan digest, effects and prerequisites. | A list of first attempts does not represent unfinished intervals, changed prerequisites or deferred proof. |
| [Execution loop](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/execution_flow.py#L2248) | Revalidates the plan, handles optional and conditional steps and records terminal events once. | The loop walks forward. A missing prerequisite is recorded as NOT RUN. Many exceptions leave the loop. A step key can only receive one terminal event, so simply jumping backward would corrupt stage semantics. |
| [Independent continuation](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/execution_flow.py#L2072) | Specific read-only capability rejections can leave an unmet requirement and permit independent stages. | An unknown or partial effect, mixed fault or late proof gap has no corresponding general rescheduling path. Do not simply broaden this Boolean predicate. |
| [Fault route](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/execution_flow.py#L1375) | Attempts same-mode reproof, conditional local correction, range completion, later verification and fresh health. | Two failed early confirmations break the local loop. A failed remainder or later confirmation returns before the accumulated replacements are recorded. |
| [Hole handling](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/execution_flow.py#L1293) | Eligible disjoint reads can be credited. | Only the two sides of the current request are considered. A second bad span exits. There is no durable due time or queue entry for the original missing range. |
| [Recovery routes](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/recovery_control.py), [budget](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/incidents.py), [local correction](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/local_remedy.py) | Check permission, time, repeated commands, ownership, precise effects and write proof. | Limits and return types describe one local attempt. A declined or exhausted remedy can end investigation of a different question. A positive remaining count alone never authorizes a write. |
| [Terminal investigation](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/execution_flow.py#L2421) | Checks custody, can investigate an address or health, gathers useful diagnostics. | Called after unwinding the procedure. An address route can short-circuit other queries. `diagnostic_reads` defaults to two, and success does not return the missing obligation to execution. |
| [Proof and assessment](https://github.com/Julesc013/disktest/blob/a508242ff87987456cb3ad7bef53efe286c966e4/disktest_core/evidence_ledger.py#L884) | Strong individual completion checks and independent incident closure rules prevent invented credit. | Open notices can depend on matching message text. Global unsafe, media, thermal and path flags participate in a priority chain. The assessor has no proof that the action set is exhausted. |
| [Delivery](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/engine.py), [history](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/job_history.py) and [reporting](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/reporting.py) | Required history, separate optional export, settings-only recovery and human guidance exist. | The final summary is invoked in executor finalization, while required history closes in the caller. Several actionable instructions exist only as text. The first public definitive result needs a durable commit boundary. |

The code already has the right owners for native work, identity, approvals and evidence. Preserve those owners. Introduce one scheduling decision between a settled observation and the next dispatch, and require independently checked reasons for finality.

## Cross-check against the ordinary CLI

A fresh run of `python3 -B tools/validate_cli08.py --output-dir /tmp/disktest-cli-baseline` reproduced 51 expected software results on the unchanged source. The set contains 22 PASS, 21 HOLD, three FAIL and five STOP. Twenty HOLDs use exit 3, the interrupted case uses 130, and identity STOP shares exit 2 with three FAILs. Those are fixture outcomes rather than a measured production distribution. The published [51-case table](QUALIFICATION-a508242.md#expected-outcomes-of-all-51-built-in-scenarios) contains the detailed labels.

- `write-local-fault` issued two 4 MiB candidate rereads at 1 GiB after a failed zero write. It recommended checking the connection. The read results cannot reconstruct what the write changed or prove a cable defect. Treat the failed write and the possible path issue as separate questions.
- `flush-error` displayed 2,147,484,160 written bytes and 1,073,741,824 persisted bytes in the aggregate. Disjoint earlier samples must never stand in for the missing barrier on the relevant zero-write generation.
- `crc-error` observed a rise in ATA attribute 199 after the full zero write and barrier. A physical cable change cannot be automated. Fresh path, controller and affected-obligation assessment can be.
- `nvme-temperature` displayed a complete logical read and an active temperature warning. The next action belongs to an automatic monitored cooldown and refreshed health decision whenever authorized.
- `write-growing-fault` reported new pending media and failed. A later success must never silently discard that fact. `discard-error` retained prior test evidence but left the selected final operation unproved. Its destructive effect must be reconciled separately.

The historical source includes a workshop-shaped [ENODATA reproduction](../../../tests/test_rc10_field_extent.py) with 13 previously accepted 16 GiB extents and a 92 MiB observation in the fourteenth. Preserve the verified 208 GiB. A progress count inside the failed request supplies no additional completion. This audit used the repository's sanitized tests and prior aggregate evidence, without newly processing raw customer logs.

## Exhaustive eight-request input sweep

The follow-up sweep used all 256 strings of length eight over S and F for each of the same six device and signal pairs. Its observation model is deliberately narrow. Each letter controls the next request touching the same suspected byte. All other commands retain their ordinary simulated behaviour. The first implementation of the sweep used three separate Python processes and preserved scenario order. No physical device was involved.

```sh
python3 -B tests/probe_rc10_continuation.py --sweep
```

The output has 1,536 rows, SHA-256 `3cc61167074e549d28b24e8623740c8059db2ab5b180a2ddab027fc957e60569`. For reproduction classify the unreached suffix using `schedule[len(observed_hits):]`. Count observed paths by the tuple of scenario, signal and observed hits. That leaves 11 hitting-request patterns per pair and 66 distinct combinations. Many scripts are observationally identical. The input count is not the number of different failure mechanisms.

| Observations reached | Disposition | Scripted inputs | What remained |
| --- | --- | ---: | --- |
| S | PASS | 768 | Normal first read. The other seven scripted hits were never required. Exclude these rows from recovery analysis. |
| FSSS, FFSSS, FSFSSS | PASS | 168 | In 150 the unobserved suffix contains at least one F. In 18 it contains only S. |
| FFF, FSSF, FSFF, FFSF, FSFSF, FFSSF, FSFSSF | HOLD | 600 | In 42 the unobserved suffix contains only S. In 558 at least one further F was scheduled. |

Among the 600 HOLD rows, 288 retained a 4 MiB gap and completed post. The other 312 retained no accepted read-stage bytes and did not complete post. All 936 PASS rows had zero missing read bytes and post completion. No injected schedule set the media failure flag or spent an incident write. None of those counts establishes a real device failure rate.

**How to use these results.** The 42 all-success suffixes are concrete opportunities to demonstrate renewed investigation. Verify actual eligibility and budget for each, including whether there is enough budget to finish the required proof. The other 558 held schedules cannot be declared permanently bad from that prefix. The 150 later scripted failures are challenges for delayed rechecking, not 150 proven false positives. A new classifier must not read the future script, retry indefinitely or create a rule that always probes exactly eight times. Retain a separate known-good and known-bad ground truth model for actual false-positive and false-negative testing.

## Final health and shared load

**13 December 2026 AEDT · [6b1fd6d](https://github.com/Julesc013/disktest/tree/6b1fd6d94d75650b87f509eb1a870383e3fecb16) · Python 3.12.16.** These are baseline observations for the [unified specification](README.md#acceptance-register). Only the simulated runner was used for the health probes. A completed stage with an identifier does not by itself prove freshness.

### Post coverage

Replayed the 51 cases named in the CLI validator through the existing in-process simulation session. Every plan contained `post`. All exit codes matched the old expectations. The rows group cases by their legacy expected labels, with unsafe stop grouped under STOP.

| Existing class | Cases | COMPLETE with health source ID | LIMITED without ID | Never entered post |
| --- | ---: | ---: | ---: | ---: |
| PASS | 22 | 22 | 0 | 0 |
| FAIL | 3 | 0 | 0 | 3 |
| HOLD including cancellation | 21 | 15 | 2 | 4 |
| STOP including identity loss | 5 | 4 | 0 | 1 |
| Total | 51 | 41 | 2 | 8 |

The two limited cases were `nvme-permission-denied` and `usb-limited`. No post attempt was recorded for `medium-error`, `ata-pending`, `write-growing-fault`, `flush-error`, `diagnostic-command-gap`, `write-local-fault`, `cancel` or `identity-change`. Cancellation and target replacement must not issue unauthorized commands. Some other outcomes may have preflight restrictions or diagnostic samples outside the stage. Require an individual disposition and evidence for every case rather than assuming eight missed checks could all safely run.

### A stale final source after new work

The [post handler](https://github.com/Julesc013/disktest/blob/6b1fd6d94d75650b87f509eb1a870383e3fecb16/disktest_core/execution_flow.py#L1545-L1606) takes a SMART source, calls [addressed investigation](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2587-L2607), and records the earlier source in stage proof. The [diagnostic gate](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2520-L2546) can replace the mutable final-health value. In the synthetic CRC case below, a new address-bearing record triggered two diagnostic reads. The post proof still referenced a 32 °C observation while `outcome.final_health` reported 39 °C. Both controls stayed at 32 °C with no diagnostic rereads. This demonstrates inconsistent evidence selection inside a connection hold. It did not produce a false PASS. The temperature change is a test marker.

Reproduce both observations from the pinned checkout. The assertions verify fixture isolation and report the baseline. Future acceptance must verify the action history and freshness of the selected source independently.

```sh
PYTHONPATH=tests:tools:. python3 -B - <<'PY'
from collections import Counter
import json
from unittest.mock import patch
from disktest_core import result_model, simulation
from test_evidence_07 import session
from validate_cli08 import EXPECTED

class Late(simulation.SimRunner):
    def telemetry(self, advance=True):
        obj = super().telemetry(advance)
        changed = self.bulk_written and self.scenario == "crc-error"
        fault = {"error_number": 10, "error_description": "UNC at LBA = 0x20 = 32"}
        obj["ata_smart_error_log"] = {"extended": {
            "count": 10 if changed else 9, "table": [fault] if changed else []}}
        if any(a[0] == "dd" and "of=/dev/null" in a for a in self.history):
            obj["temperature"]["current"] = 39
        return obj

with patch("subprocess.Popen", side_effect=AssertionError("Simulation only")):
    counts = Counter()
    for name, (code, label) in EXPECTED.items():
        out, runner, _, engine = session(name, accept_optional_smart_gap=True,
                                          discard=name == "discard-error")
        assert runner.simulated and not out.internal_errors
        assert result_model.outcome_exit(out) == code
        assert any(s.key == "post" for s in engine.plan)
        proof = engine.evidence._stages.get("post", {}).get("details", {})
        phase = next((r["status"] for r in out.stage_results if r["key"] == "post"), None)
        group = "STOP" if label.startswith("STOP") else label.split()[0]
        counts[group, phase, bool(proof.get("health_source_id"))] += 1
        if "post" not in engine._stage_attempts:
            print("No post attempt", name)
    print(counts)
    for name, cls in (("crc-error", simulation.SimRunner), ("sata-hdd", Late),
                      ("crc-error", Late)):
        out, runner, _, engine = session(name, runner_class=cls)
        assert runner.simulated and not out.internal_errors
        sid = engine.evidence._stages["post"]["details"]["health_source_id"]
        source = runner._terminal_sources[sid]
        reads = sum(a[0] == "dd" and "of=/dev/null" in a for a in runner.history)
        print(name, cls.__name__, out.disposition, reads,
              json.loads(source.stdout)["temperature"]["current"],
              out.final_health["temperature"])
PY
```

### Concurrency evidence and limitations

The local [four-process CLI harness](../../../tools/validate_cli08.py#L192-L215) exceeded its unchanged 30-second subprocess deadline twice on the `nvme-legacy-dell` fixture. Last recorded checkpoint starts were 33 and 59 of 117. Both journals showed progress close to interruption. All 51 cases passed a separate serial comparison with the same per-case timeout and expected-output checks. The Dell case took 24.7 seconds in that comparison. The [hosted run](https://github.com/Julesc013/disktest/actions/runs/49081578230) passed all 23 jobs, including the same harness on Python 3.12.16. These results do not identify the cause of the local slowdown.

A separate measurement launched eight independent copies of that simulated CLI case at a common barrier with a 300-second external observation limit. All passed in 89.5–102.1 seconds. Each had an independently closed journal with 4,104 consecutive entries and 117 checkpoint starts covering a simulated 2,000,000,000,000 bytes. The eight processes overlapped for 89.5 seconds. The largest observed interval between successive checkpoint starts in any of the eight was 2.34 seconds rounded. This longer observation preserves the original failures. It demonstrates neither real throughput nor controller behaviour.

Retain the [earlier mixed batches](OVERNIGHT.md#eight-jobs-at-a-time) separately. T10-46 and T10-49 must distinguish time in the queue, actual stalls, healthy progress and a failed observer. Capture a timeout record even when a worker has to be stopped, settle every child and keep all peer results. Do not resolve the defect just by extending the test deadline.

## Revision 2 baseline

**13 December 2026 AEDT · [8bc8d3f](https://github.com/Julesc013/disktest/tree/8bc8d3f343358383264dc0b350f855dddc0b032d) · Python 3.12.16.** The [23-job workflow](https://github.com/Julesc013/disktest/actions/runs/49089739647) and [preflight](https://github.com/Julesc013/disktest/actions/runs/49089739663) passed on this input. These tests use the original expectations. Run each block below from the pinned repository root as an ordinary user. No target hardware or live client data is required.

**Existing evidence.** Rechecked the private RC9 derived indexes against the [workshop analysis](SOURCE-AUDIT-AND-VALIDATION.md#1-evidence-reconciliation). Nine sessions account for 8,181 events, 538 command lifecycles and 1,076 recorded stream checks. Of 11 stage terminals, six completed, four stopped at baseline and one stopped at read. There was no post terminal. The indexes report matched sizes and hashes. This check did not re-decode the original streams. Keep the eight wizard jobs separate from the doctor call. Retain the [synthetic extent counterpart](../../../tests/test_rc10_field_extent.py) for the verified 208 GiB prefix and disputed 92 MiB.

**Separate synthetic archive.** Checked the sizes and SHA-256 of all 51 CLI text captures against the retained `e317223324dd842e88b3600c8127aa95881e1432` manifest. The result cards showed 22 PASS, 3 FAIL, 5 STOP and 21 HOLD. The archive and the current simulation share the thermal split below. These logged outcomes are historical evidence, never a new classification oracle. No private log, captured identifier or original command is needed in the public fixtures.

**Fresh post replay.** The [51-case and late-read probe](#a-stale-final-source-after-new-work) repeated the 41 complete with source, two limited without source and eight unattempted results, including all three FAIL cases. Two later diagnostic reads again produced 32 °C in the cited source and 39 °C in the mutable result. The two controls remained at 32 °C. This discrepancy concerns observation identity irrespective of the measured value.

### Accounting for the ten missing post proofs

On the same simulated inputs, five of the eight cases with no post attempt still populated `outcome.final_health`. [Read-only investigation](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2444-L2508) can set that field before further diagnostics. Presence alone does not prove identity, completeness or ordering. For reproduction, add `print(name, phase, bool(out.final_health), out.disposition)` after the `phase` assignment in the [existing loop](#a-stale-final-source-after-new-work). The last column is the required T10-44 test, not a conclusion that a live command was safe.

| Fixture | Last observed stage result | Final field populated | Required disposition of the post obligation |
| --- | --- | --- | --- |
| `medium-error` | Read stopped | No | Keep the pending-sector evidence. Settle the read, test compatible ranges, then collect current health even on a confirmed failure. |
| `ata-pending` | No stage result | Yes | Preserve the adverse initial count. Bind any permitted fresh final observation explicitly. Identify each restricted workload independently. |
| `write-growing-fault` | Zero stopped | Yes | Retain new adverse evidence. Reconcile the partial effect and collect again after all material work. Never clear growth by rewriting. |
| `write-local-fault` | Zero stopped | Yes | Track disputed bytes, isolate path and target evidence, and finish authorized work before binding post. A diagnostic snapshot gives no write credit. |
| `flush-error` | Zero stopped | Yes | Preserve the persistence gap. Collect post after the final barrier investigation. A clean report cannot settle a failed flush. |
| `diagnostic-command-gap` | No stage result | No | Try every admitted independent health role. Record attempted but unavailable with its receipts if none succeeds. A command error alone is no device restriction. |
| `cancel` | Read interrupted | Yes | [The fixture interrupts a child](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/simulation.py#L311-L314). Test a settled interruption separately from confirmed operator quit. Resume eligible work in the first case. In the second, respect withdrawn permission and record what was prohibited. |
| `identity-change` | Prepare stopped | No | Fence immediately. Record post prohibited on the replacement and retain the last original observation and any unsettled effects. |
| `nvme-permission-denied` | Post limited | Yes | Seek permitted same-scope health sources without escalation. Report missing mandatory evidence separately from authorized inventory. |
| `usb-limited` | Post limited | Yes | Use supported bridge roles only. Retain diagnostic limitations if complete same-device proof remains unavailable. |

For any reused observation, prove that it satisfies every post predicate and follows the last material action. Recollect on a valid binding if that proof fails. An empty final field, a changed path and a limited diagnostic result are different evidence states.

### Thermal decisions

Ran the six fixtures below twice with zero waiting to isolate the guard. On this runtime `0` means off and `None` selects auto. Zero cooling is an explicit test override. All six off-mode jobs had a post source. Compare [the legacy expectation](../../../tools/validate_cli08.py#L44-L45) with [R10-31–32](README.md#bench-temperature).

| Simulated cases | Peak | Guard off | Explicit auto, no waiting |
| --- | ---: | --- | --- |
| `sata-hdd`, `sata-ssd`, `nvme-ssd` | 32 °C | All PASS, no thermal warnings | All PASS |
| `hot-hdd` | 65 °C | PASS, 2,147,484,160 persisted bytes, zero thermal warning entries | Thermal HOLD, no post source |
| `hot-ssd` | 85 °C | PASS, 2,147,484,160 read bytes, zero thermal warning entries | Thermal HOLD, no post source |
| `nvme-temperature` | 88 °C | Thermal HOLD, 2,147,484,160 read bytes, two identical thermal warning entries | Thermal HOLD, no post source |

[The simulator](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/simulation.py#L237-L246) sets `passed=false`, a thermal-only `critical_warning=2` and [smartctl status 8](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/simulation.py#L275-L281). [Execution](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L244-L275) sets a global flag even with the guard off. [Assessment](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/evidence_ledger.py#L900-L913) and [approved removal](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/execution_flow.py#L2049-L2054) consult it. The two entries are in the outcome list, not a count of independent events. Review [incident proof](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/evidence_ledger.py#L486-L495) and [correction gates](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/local_remedy.py#L164-L183) too. These are source dependencies. The narrow correction route excludes NVMe. No removal or corrective write was demonstrated by this thermal probe.

The decoder-only control injects a conflicting selected SCSI metric. Both temperature fields and the verify counter produced a generic contradiction warning. [Discovery](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/linux_discovery.py#L119-L137) ordinarily supplements absent roles. This constructed input tests the decoder in isolation. It does not establish that discovery produced the conflict in a live job.

```sh
PYTHONPATH=tests:. python3 -B - <<'PY'
from unittest.mock import patch
from test_evidence_07 import session
from disktest_core import result_model, health_observation, disk_health

with patch("subprocess.Popen", side_effect=AssertionError("simulation only")):
    for name in ("sata-hdd", "hot-hdd", "sata-ssd", "hot-ssd", "nvme-ssd", "nvme-temperature"):
        for guard in (0, None):
            out, runner, _, ex = session(name, max_temperature=guard, cooldown_seconds=0)
            assert runner.simulated and not out.internal_errors
            print(name, guard, out.disposition, result_model.outcome_exit(out), out.peak_temperature,
                  out.thermal_fault, out.read_bytes, out.persisted_bytes,
                  ex.evidence._stages.get("post",{}).get("details",{}).get("health_source_id","-"),
                  [w for w in out.warnings if "temperatur" in w.lower()], len(out.warnings))
for key, val in (("temperature",33),("temperature_trip",61),("scsi_uncorrected_verify",3)):
    data = {"temperature":{"current":32,"drive_trip":60},"scsi_error_counter_log":{"verify":{"total_uncorrected_errors":0}},
            "smart_status":{"passed":True}}
    base = health_observation.decode_health(data)
    after = health_observation.decode_health(dict(data, _disktest_scsi_metrics={key: val}))
    print(key, disk_health.compare_health(base, after))
PY
```

### Settings restoration

[The restoration function](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/saved_settings.py#L302-L355) preserved current Ask, zero retries and zero regions. In three independently constructed proposals it replaced explicitly selected temperature settings with historical choices in **both directions**. Off became 61 °C, Auto became off and 60 °C became off. It also replaced cooling 0 → 900 s, stall 120 → 300 s, target watch 5 → 15 s, firmware polling 28 → 30 s, workload timeout 1,200 → automatic and self-test timeout 900 → automatic. Approval and destructive authority remained cleared. This is a proposed settings change before [fresh review](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/engine.py#L152-L210), not a demonstrated unapproved dispatch.

With no selection and with an explicit `fault_regions=32`, the [template](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/settings.py#L510-L538) produced identical preferences containing 32 and the [recovery serializer](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/saved_settings.py#L128-L149) produced identical records omitting `fault_limits`. Neither representation distinguishes intent. This matters when the new Auto policy stops using an inherited lifetime region cap.

```sh
PYTHONPATH=tests:. python3 -B - <<'PY'
from disktest_core import models, saved_settings, settings
from test_rc10_restore_limits import RestoreLimitTests

case = RestoreLimitTests()
case.setUp()
for selected, prior in (("off", 61), ("auto", 0), ("60", 0)):
    now = case.cli(max_temperature=selected, cooldown_seconds=0, retries=0,
                   stall_seconds=120, watch_seconds=5, timeout=1200, selftest_timeout=900,
                   poll_seconds=28, fault_regions=0, recovery="ask")
    old = case.record(max_temperature=prior)
    result = saved_settings.restore_recovery_settings(now, case.device, old)
    print(selected, [(k, getattr(now,k),getattr(result,k), result._selection_origins.get(k)) for k in sorted(now._selection_origins)])
    assert not result.approved_plan_digest and not result.allow_destructive
a, b = models.Config(), models.Config()
settings.record_origin(b,"fault_regions","invocation")
for fn in (lambda c: settings.preference_template(c, {}, set(c._selection_origins)),
           saved_settings.recovery_settings):
    x, y = fn(a), fn(b)
    print(x == y, x.get("preferences", {}).get("fault_regions"), x.get("fault_limits"))
PY
```

### Publication before mandatory close

Extended the observation in [the current close test](../../../tests/test_rc10_job_finalization.py) to capture the ordered terminal output and inspect any exported assessment. Each row used a fresh temporary directory and the simulated SATA SSD. The injected exceptions are software tests. No actual power loss or storage-device failure was induced.

| Injected cut | Visible terminal results in order | Last job record | JSON assessment | Process exit |
| --- | --- | --- | --- | ---: |
| None | PASS | `job.close` | `pass` | 0 |
| Before appending `job.close` | PASS then HOLD | `stage.terminal` | No file | 2 |
| Before writing the private Debug closing event | PASS then HOLD | `job.close` | `pass` | 2 |

[Execution returns before job close and report delivery](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/engine.py#L917-L930). [Invocation journal closure](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/engine.py#L1043-L1068) can still change the exit and emit a second result. The Debug case leaves an apparently passing export after a mandatory delivery failure. This is a demonstrated contradiction in publication, not evidence of a defective simulated drive. Test [the new commit boundary](README.md#durable-evidence-and-one-decision) against all three controls.

```sh
PYTHONPATH=tests:. python3 -B - <<'PY'
import json, subprocess, sys
from test_rc10_state import RC10StateTests, ROOT

script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from disktest_core import engine, job_history, journal, runtime_errors
append = job_history.JobHistory._append
close = journal.EvidenceLog._write_close_content
def job(self, kind, payload, **options):
    if sys.argv[2] == "job" and kind == "job.close":
        raise runtime_errors.CheckError("Injected job.close failure")
    return append(self, kind, payload, **options)
def debug(self):
    if sys.argv[2] == "debug" and self.role == "internal-debug":
        raise runtime_errors.CheckError("Injected Debug close failure")
    return close(self)
with patch.object(job_history.JobHistory, "_append", job), patch.object(journal.EvidenceLog, "_write_close_content", debug):
    sys.exit(engine.main(sys.argv[3:]))
"""
for cut in ("none", "job", "debug"):
    case = RC10StateTests()
    case.setUp()
    try:
        report = case.root / "report.json"
        command = [sys.executable, "-I", "-S", "-B", "-c", script, str(ROOT), cut,
                   "--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive",
                   "--no-log", "--color", "never", "--report", str(report)]
        run = subprocess.run(command, cwd=case.root, env=case.env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=90)
        rows = [s for s in run.stdout.splitlines() if s.startswith(("PASS", "HOLD", "Result:", "LOG FINALIZATION FAILED", "Required job state failed"))]
        saved = json.loads(report.read_text())["assessment"]["disposition"] if report.exists() else "-"
        tip = [json.loads(f.read_text().splitlines()[-1])["kind"] for f in case.root.rglob("*.job.jsonl")]
        print(cut, run.returncode, saved, tip, rows,flush=True)
        assert cut == "none" or "Injected " in run.stdout
    finally:
        case.doCleanups()
PY
```

### Capacity review

[Job history](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/job_history.py#L23-L25) caps individual records at 512 KiB, a file at 128 MiB and its count at 100,000. [Append](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/job_history.py#L150-L169) refuses a record over any bound. [The location check](https://github.com/Julesc013/disktest/blob/75ff83f658c1d18e058910787a3d6544b6b2f268/disktest_core/job_history.py#L182-L196) also tests available space on physical runs. A long investigation could reach an internal limit with free disk space remaining. This is a source-based risk. No exhaustion time or physical limit was measured. Retain bounded parsing and test rollover and close capacity under T10-56.
