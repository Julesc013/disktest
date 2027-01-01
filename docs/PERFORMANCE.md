# Performance evidence

**31 December 2026 AEDT.** At [60e7f233](https://github.com/Julesc013/disktest/commit/60e7f2338acfba10fe02b1d1c45a9327b1a556d3), `python3 -IB -m unittest discover -s tests/engine -t . -v` under Python 3.12.16 took 17.776 seconds including process startup. Child maximum resident set size was 68,584 KiB, measured with Linux `getrusage(RUSAGE_CHILDREN)` in a fresh parent. This is a suite high-water mark. No peak memory for a full workshop order is inferred. 103 tests passed with only B15 deferred. The application and source launcher contained 2,177 lines including comments and blanks.

The [file process probe](../tests/engine/fixtures/parallel_probe.py) at [8dee2f82](https://github.com/Julesc013/disktest/commit/8dee2f82c78f4ca32f81cbe8e57a3c18ee1f9c16) reported the following elapsed times on this development host. Every process reached its transfer rendezvous before any completed. Each used a private file and confirmed its bytes and transcript. These are single measurements of a small integration workload.

| Processes | Aggregate transfer bytes | Seconds |
| ---: | ---: | ---: |
| 1 | 2,097,664 | 0.53 |
| 8 | 16,781,312 | 1.55 |
| 11 | 23,074,304 | 1.96 |
| 16 | 33,562,624 | 2.14 |

## How much work sits between a name and a test

At the [RC25 release input](https://github.com/Julesc013/disktest/commit/ecbe45493d3aac892c8764345a51524c28f0d44c) the direct path is `cli.read_target`, `device.resolve`, `device.inspect_use`, `health.observe`, the order and policy decision, `cli.review`, `device.prepare` and `procedure.execute`. An information request finishes at inspection. Approval comes before releasing any mount. The checks repeated after approval cover changing facts such as disk identity, local use, mount IDs and writers. A previous observation cannot safely substitute for those checks.

The [RC23 picker](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/picker.py#L68-L101) collected the fleet and called `admissions(topology)`. A permission error there constructed an empty inventory and attached the same exclusion to every path. That is one code path to an empty list. It cannot explain every field failure. An [approved RC23 order](WORK_0.9.0.md#where-the-orders-diverge) got through selection and failed later. RC25 removes the picker as a prerequisite. It still looks at the system where needed to find backing, current use and alternate paths.

| Application snapshot | Python files | Lines | Function definitions | If statements and conditional expressions |
| --- | ---: | ---: | ---: | ---: |
| RC13 | 74 | 36,167 | 1,376 | 6,546 |
| RC23 | 74 | 23,740 | 1,250 | 3,926 |
| RC24 | 15 | 1,986 | 101 | 324 |
| RC25 | 15 | 2,305 | 117 | 381 |
| [RC26 reviewed input](https://github.com/Julesc013/disktest/tree/7725bc350a6e0c64b20f4ed50b07fac99cbe27fc) | 15 | 2,514 | 129 | 431 |

For each tag count `run.py` and all Python files under `source/disktest/`. Include comments and blanks, parse with Python `ast`, count `FunctionDef` and `AsyncFunctionDef`, and separately count `If` and `IfExp`. Exclude tests, documentation, installer and companion. These counts measure syntax. They do not measure executed paths or assign a complexity score. The generations ship different features. In RC25 `health.parse_page` contains 31 of the conditional nodes including its nested parser, `Commands.run` contains 29, and `cli.intake` contains 25. Keep conflicting-field cases, child settlement and renewed approval as separate test boundaries.

**Account for setup separately.** RC26 also has one 62-line entry router and five setup modules totalling 977 lines, giving 3,553 lines with the application by this measure. The application grew by 209 lines since RC25. When reviewing a change, show the count alongside the new decisions, extra probes or waits, and the duplicate paths it retires. A smaller application that shifts work to an uncounted launcher is still work to maintain.

### How many observations repeat

A recorded RC23 order contains two diagnostic support replies, SAS batches of 15 and six replies, four activity records, two review events and one incomplete exit. Those are log entries at different levels. They cannot establish exact OS command counts. See the [field comparison](WORK_0.9.0.md#where-the-orders-diverge) for timing and the last confirmed event.

For RC25 call [journey](../tests/engine/test_workshop_journey.py) seven times per row and population, each in a new temporary directory with the mounted fixture. Subtract the first debug timestamp from `order-outcome.monotonic_ns` and take the median. These 63 scripted Linux runs all made one direct selection, one simulated preparation, initial and final health observations and a completed order on a disposable 2,097,664-byte file. Each run used a fresh path and the real file transfer. Mock replies exercise the query choices and contain no serial requiring a further identity confirmation. A physical order can issue additional calls.

| Simulated target on SAS HBA | SMART calls per order | 1 entry, ms | 11 entries, ms | 24 entries, ms |
| --- | ---: | ---: | ---: | ---: |
| SAS HDD | 2 | 222.60 | 216.51 | 35.67 |
| SAS SSD missing endurance | 4 | 210.30 | 213.49 | 220.04 |
| SATA SSD | 2 | 210.59 | 216.12 | 221.68 |

The two extra SAS SSD queries were for missing health evidence. Adding peers in this fixture never increased the number of SMART queries. Timing varied widely, including a 15.03–258.61 ms range for the 24-entry HDD runs. These measurements include scheduling, file work and logging. They cannot predict physical speed or show that a larger population runs faster.

Run `python3 -IB tests/engine/fixtures/order_cost.py` for a [reproduction](../tests/engine/fixtures/order_cost.py). A second series reproduced the probe counts and required all 63 completed assessments. The helper-only controls use a child that closes both output pipes, waits 20 ms and exits with either zero or five. Median elapsed times were 215.82 and 215.50 ms over seven executions each. Both statuses were preserved. Once the pipes close, [the helper loop](../source/disktest/command.py) can sleep 100 ms and then wait up to another 100 ms in the selector. Any future change to that loop must retain control handling, correct exit codes and group settlement. This experiment measures a specific software delay. It does not establish an HBA bottleneck.

### Interrupt response and actual settlement

On 31 December 2026 AEDT, a local Python 3.12.16 test loaded the [command runner](../source/disktest/command.py) from each downloaded RC25 package inside an echoing pseudo-terminal. The temporary helper wrote a readiness marker and slept. Ten helpers per package accepted termination. Two per package ignored the first termination signal. Each trial sent Ctrl+C after the marker, waited for the displayed Skip choice, then sent S and Enter. Intervals use the parent’s monotonic clock and exclude application startup. The [control tests](../tests/engine/test_command.py) also cover a late answer and an open descendant pipe.

| Helper | Trials | Ctrl+C to choice, median (ms) | Skip to acknowledgement, median (ms) | Skip to settled return, observed range (ms) |
| --- | ---: | ---: | ---: | ---: |
| Accepted termination | 20 | 101.18 | 100.62 | 96.57–106.06 |
| Ignored first signal | 4 | 101.00 | 100.50 | 2,110.53–2,118.33 |

`Stopping` acknowledges the request. It does not certify that a process has exited or that a device has flushed. The delayed helpers returned only after the runner’s two-second escalation interval. These observations involved no drive I/O and provide no upper bound for blocked kernel work. See [the actual guest transfer checks](0.9.0/QUALIFICATION-STATUS.md#rc25-post-publication-checks).

### Release job cost

The [RC25 publication run](https://github.com/Julesc013/disktest/actions/runs/52821720537) used fresh Ubuntu workers. GNU time measured the discovery command, including startup. Each run reported 127 passes and one planned B15 skip. These are whole test-suite high-water marks, unsuitable for sizing one order or estimating drive throughput.

| Python | Wall time (s) | User time (s) | Maximum RSS (KiB) |
| --- | ---: | ---: | ---: |
| 3.11 | 18.89 | 0.95 | 73,848 |
| 3.12 | 19.95 | 1.41 | 79,052 |
| 3.13 | 20.18 | 1.46 | 98,756 |
| 3.14 | 22.84 | 1.74 | 121,404 |

## Earlier measurements

[One measured run on 311b582f](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293522) took 14.27 seconds and 43,364 KiB maximum resident memory for the full Python 3.12 suite invocation, including process startup. Heterogeneous CI load and test scheduling affect this number. It does not predict physical throughput.

[The isolated station](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293477) showed ten small independent orders completing before one throttled order. In-process tests separately hold a simulated flush open while peers use real regular files. The long transfer uses one dd process per order. Each write completion waits for the selected descriptor. No application-wide job lock or global cache drop.

Use the timing output and guest console for the exact release input. Physical bandwidth sharing, HBA queueing, firmware recovery time, sustained thermal behaviour, terminal latency and overnight capacity require [workshop evidence](PHYSICAL_QUALIFICATION.md).

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/PERFORMANCE.md)
