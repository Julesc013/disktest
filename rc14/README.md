# Offline RC14 development

These are synthetic engineering cases for [W14-01 and W14-02](../TODO.md). There is no device executor, product launcher, production policy or permission to run on hardware. The [four traces](checks/test_journeys.py) describe externally observable choices. The bench models tiny durable samples in memory and larger transfers symbolically. The synthetic [trial data](checks/trial.json) exercises the confirmed 50% used warning and 100% rejection. Recovery exposure remains editable. The fixture spare value, write allowances and mocked provider identities remain specific to the tests.

From the repository root run the following command with a standard Python interpreter.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
```

The [earlier design examples](../docs/0.9.0/rc14/ACCEPTANCE.md) remain independent. A01 compares an approved sample before the zero. A02 is the regression with a temporary label. It must reach an independent raw read once safe. A03 separately exercises an eight-block gap in a full zero and a one-block read incident at 11 TB. A04 loses the original permission and only monitors the returning drive. Both a mid-run change of identity and a missing write barrier must prevent PASS.

## What runs

[Admission](intake.py) turns the inspection and order into a [validated preview](policy.py). A deliberate start creates one [session](session.py). Each choice names the work, reason, range and earliest eligible time where applicable. The session correlates a report with its active ticket and binding. [Surface work](surface.py) preserves the completed prefix, defers disputed ranges and schedules challenges. [Coverage](coverage.py) keeps historical reads, writes, persistence and comparisons distinct. The [recording bench](checks/bench.py) is the only executor here. It implements no Linux commands.

## Measured 20 December 2026

The [model input](https://github.com/Julesc013/disktest/commit/c37106051737ce361e3b08b0190ca5e49b8194f3) has 77 test methods. Each passed on CPython 3.12.16 and 3.13.5. Monotonic elapsed seconds were 1.1543 and 1.0560 including process startup, with Linux wait4 CPU seconds 1.1450 and 1.0554, maximum RSS 16,640 and 17,976 KiB, zero filesystem output blocks and 11,307 captured bytes each. These are single local suite observations. They cannot estimate device throughput, product RAM or reliability.

| Evidence | What was observed |
| --- | --- |
| [First two-gap failure](https://github.com/Julesc013/disktest/commit/5edd5952ca1e38bfb769a91c207a6ac265424790) and [paired recovery tests](checks/test_progress.py) | All 435 pairs of interior blocks on a 32-block target, on each medium, in two conditions. Initially a persistent lower fault prevented service of the second region in 870 of 870 cases. All 29 adjacent persistent HDD cases also repeated the same request at least ten times at one virtual instant. The corrected model served the recoverable block in all 870, retained the bad region and kept all 870 both-clear controls. These are 32-choice witnesses, never a product retry limit. |
| [Range refinement](https://github.com/Julesc013/disktest/commit/0c1dc3f5936b67524674f1bec9ab4fdbbe7e2723) | A three-block read problem narrowing to any single block previously orphaned the original stability obligation. The model now challenges every part with exact coverage. A larger unfunded challenge stays visible. Independent, already-read sample and stability work can run during read backoff. A later clean recovery completes the case without duplicate writes. Empty zero prefixes no longer create phantom writes. |
| [Long step](checks/test_long_step.py) | Both media exercise Auto, Read, Write and Verify. Pattern comparison catches swapped adjacent blocks. A zero needs persistence. A read cannot pretend a residual label disappeared. The 64-block whole-write retry quota and 32-block SSD full-write example are artificial. Exhaustion shifts the zero fault to observation. Only the first 64 blocks are materialised in this toy bench. |
| [Health](checks/test_uncertainty.py) and [wear](checks/test_wear.py) | A regressing counter, partial initial report or doubtful adverse value cannot disappear on a subsequent clean reading. Early uncertain wear suppresses discard. The trial compares 30, 50, 80 and a maximum of 79, plus contradictory and saturated readings. It accepts only already-calibrated fields. |
| [Dispatch grid](checks/test_dispatch_grid.py) | Nine defined clean paths have 80 dispatch positions. Four binding changes before and during each give 640 adverse controls. Eighty temporary-busy cases introduce a second final health fault. Seventeen possible mutations remain protected through five virtual observations up to 63 hours. The earliest expectation wrongly required discard when a health delay had already exposed a failure. Corrected twins require suppression. |
| [Independent sessions](checks/test_fairness.py) | The selector works with 8, 12 and 16 interleaved jobs in both arrival orders and a held completion. The [separate process reference](../docs/0.9.0/rc14/BENCH.md) uses actual ordinary files and no model imports. Neither establishes real HBA fairness. |

The [twelve new control traces](../docs/0.9.0/rc14/cases/check_controls.py) cover 68 rows and reject 204 alterations in the design checker. They are outside the 77 model methods. Replaying their inputs against real session transitions is the next task.

## Measured 19 December 2026

Input [4730a00d](https://github.com/Julesc013/disktest/commit/4730a00d49b0d3cede8946ea4f0849474ab08cba) contains the tested model. [Original tests](https://github.com/Julesc013/disktest/commit/12dfd9a4370c5380ee9663e0553b639a65499107) came first. The checks below use artificial facts. They do not determine whether a real drive or controller works.

| Exercise | Observation |
| --- | --- |
| [A01–A04 timed comparison](checks/test_timed.py) | All 137 rows from 12 independently specified examples matched. A row is an observable response and can include several lower-level actions. The checks compare the first differing response and constrain actual methods, targets and extents. They do not render a UI. |
| [A02 HPE SSD](checks/test_journeys.py) | A non-medium increase after an approved label led to investigation and a full read. A busy actor prevented conflicting I/O. A separate confirmed media fault remained visible through later clean health. |
| [A03 range evidence](checks/test_ranges.py) | 20 toy examples and 2,160 seeded proof comparisons matched the independent set model. At 14 TB decimal, an isolated read error at 11 TB left a 512-byte hole. A separate full zero revisited eight 512-byte blocks. The simulated worker never requested the completed prefix again. |
| [A04 loss of custody](checks/test_timed.py) | The replacement received no inherited test. After the original returned and the old worker settled, the model requested fresh approval. This prefix ends before any destructive resumption. |
| [A12 and A21–A23](checks/test_fairness.py) | One unsupported page switched routes. Two unsupported routes still permitted independent work. Eight virtual sessions ran under six schedules in both arrival orders. With one long actor, seven siblings completed before it. [Host tests](../docs/0.9.0/rc14/BENCH.md) remain open. |
| [Late evidence](checks/test_recovery.py) | At virtual second 50,403 the path had been checked 845 times. One full read and one sample write had run. There was no grade or discard. With the next successful observation the deferred discard ran once, then fresh layout and health checks produced PASS. |
| [Grading](checks/test_decisions.py) | Full readback changes the HDD obligations. Growth survives a later clean summary. Unknown wear never supplies a missing value. All grading thresholds belong to this test profile only. |

One local process per interpreter ran 46 methods. Linux wait4 measured 0.211 seconds elapsed, 0.209 CPU seconds and 16,256 KiB peak RSS on CPython 3.12.16. CPython 3.13.5 measured 0.220 seconds elapsed, 0.220 CPU seconds and 17,408 KiB peak RSS. Both processes reported zero filesystem output blocks. These are single test-suite observations including imports, test data and the slow independent oracle. They do not estimate production memory, actual device bandwidth, permanent log size or overnight duration.

## Next tests

1. Implement the [control trace boundary](../docs/0.9.0/rc14/ACCEPTANCE.md#next-executable-boundary--20-december-2026-aedt) first. Prove actual actor status, control revision, settlement, common close, post collection and a safe new approval. The current returned-target path stops at requesting approval. The current unset-effect path can prove absence only.
2. Replace sticky synthetic flags with incident-specific evidence and [documented adjudication](../docs/0.9.0/rc14/ADJUDICATION.md). The immediate growth and comparison FAIL examples remain deliberately conservative synthetic witnesses. The current model cannot yet close a contested report using independent later disproof or a successful remap trial. Changing a label is insufficient.
3. Exercise actual multi-objective service. The two-gap correction covers selected surface and overlapping follow-up cases. Check fairness at every objective, including a scratch method that never becomes usable, a missing monitor route, authority changes and a late settlement. A labelled HDD Read currently waits for a blank end state. Implement a reviewed end-state method or rule out the plan at intake. A submitted fallback never earns a missing claim.
4. Add fresh binding, leases, active-use checks, real response decoders, off-target durable records, fragmentation limits, fault-aware supervision and physical qualification in the order defined by the [work queue](../TODO.md). A symbolic pattern, current-process preview identity and test plan digest cannot substitute for verified hardware.


## Asimov development checkpoint · 20 December 2026

The session now tracks typed operator requests, owned worker transitions, settled partial effects, revised approval and fresh health through interrupted and resumed work. The pure [remap assessor](assessment.py) covers attributable recovery evidence. Its provider receipts and scheduler connection remain open. The [disposable-file tests](checks/test_disposable_sessions.py) connect Session to owned fresh file extents and independently check bytes. Their health and layout reports are fixtures.

The [journal tests](checks/test_recorded_dispatch.py) cover optional injection of [the prototype evidence store](evidence.py) into the session. Intent is synced before dispatch and an attributable effect is recorded before credit. The prototype keeps an outstanding receipt when its store cannot settle. It still needs in-run recovery, a durable observation and decision stream, repeat workload measurements and an equivalent SQLite comparison.

There are 178 passing model methods on CPython 3.12.16 and 3.13.5, including independent file and journal checks. [Five independently authored control journeys](checks/test_control_traces.py) now replay 35 rows against Session. All effects match. Three responses remain under investigation. The other seven journeys still need a driver. [Linux snapshot rules](topology.py) and [two SAS log decoders](sas_logs.py) supply early typed boundaries using fixtures. The [current work log](../docs/WORK_0.9.0.md) carries the source-bound checkpoint and outstanding tests.
