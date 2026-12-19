# Offline RC14 development

These are synthetic engineering cases for [W14-01 and W14-02](../TODO.md). There is no device executor, product launcher, production policy or permission to run on hardware. The [four traces](checks/test_journeys.py) describe externally observable choices. The bench models tiny durable samples in memory and larger transfers symbolically. Thresholds in [trial.json](checks/trial.json) are invented test inputs for Q1–Q3 and have no workshop authority.

From the repository root run the following command with a standard Python interpreter.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
```

The [earlier design examples](../docs/0.9.0/rc14/ACCEPTANCE.md) remain independent. A01 compares an approved sample before the zero. A02 is the regression with a temporary label. It must reach an independent raw read once safe. A03 separately exercises an eight-block gap in a full zero and a one-block read incident at 11 TB. A04 loses the original permission and only monitors the returning drive. Both a mid-run change of identity and a missing write barrier must prevent PASS.

## What runs

[Admission](intake.py) turns the inspection and order into a [validated preview](policy.py). A deliberate start creates one [session](session.py). Each choice names the work, reason, range and earliest eligible time where applicable. The session correlates a report with its active ticket and binding. [Surface work](surface.py) preserves the completed prefix, defers disputed ranges and schedules challenges. [Coverage](coverage.py) keeps historical reads, writes, persistence and comparisons distinct. The [recording bench](checks/bench.py) is the only executor here. It implements no Linux commands.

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

1. Exercise multiple persistent errors, neighbouring spans, changed evidence, expiring approvals and late controls. A repeated read failure at one location must not starve another gap. Include a worker that has yet to settle when the operator ends or reopens the review.
2. Introduce target custody, alias exclusion and proof of safe re-entry on an original target. A new device at the old node receives no authority. Establish which effects a failed command actually applied before any reissue.
3. Split real protocol decoding from test-only facts. The two health routes in these tests are labels for independent simulated responses. No SMART, sense or vendor page has been decoded by this model. Add real providers only behind their own adverse inputs and independent checks.
4. Keep the [open decisions](../docs/0.9.0/rc14/DECISIONS.md) explicit. Physical approval, destination evidence, durable logging, policy updates, the full operator review, fragmentation bounds and native multi-process scheduling are outside this result.
