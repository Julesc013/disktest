# Performance evidence

**31 December 2026 AEDT.** At [60e7f233](https://github.com/Julesc013/disktest/commit/60e7f2338acfba10fe02b1d1c45a9327b1a556d3), `python3 -IB -m unittest discover -s tests/engine -t . -v` under Python 3.12.16 took 17.776 seconds including process startup. Child maximum resident set size was 68,584 KiB, measured with Linux `getrusage(RUSAGE_CHILDREN)` in a fresh parent. This is a suite high-water mark. No peak memory for a full workshop order is inferred. 103 tests passed with only B15 deferred. The application and source launcher contained 2,177 lines including comments and blanks.

The [file process probe](../tests/engine/fixtures/parallel_probe.py) at [8dee2f82](https://github.com/Julesc013/disktest/commit/8dee2f82c78f4ca32f81cbe8e57a3c18ee1f9c16) reported the following elapsed times on this development host. Every process reached its transfer rendezvous before any completed. Each used a private file and confirmed its bytes and transcript. These are single measurements of a small integration workload.

| Processes | Aggregate transfer bytes | Seconds |
| ---: | ---: | ---: |
| 1 | 2,097,664 | 0.53 |
| 8 | 16,781,312 | 1.55 |
| 11 | 23,074,304 | 1.96 |
| 16 | 33,562,624 | 2.14 |

## Earlier measurements

[One measured run on 311b582f](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293522) took 14.27 seconds and 43,364 KiB maximum resident memory for the full Python 3.12 suite invocation, including process startup. Heterogeneous CI load and test scheduling affect this number. It does not predict physical throughput.

[The isolated station](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293477) showed ten small independent orders completing before one throttled order. In-process tests separately hold a simulated flush open while peers use real regular files. The long transfer uses one dd process per order. Each write completion waits for the selected descriptor. No application-wide job lock or global cache drop.

Use the timing output and guest console for the exact release input. Physical bandwidth sharing, HBA queueing, firmware recovery time, sustained thermal behaviour, terminal latency and overnight capacity require [workshop evidence](PHYSICAL_QUALIFICATION.md).

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/PERFORMANCE.md)
