# Performance evidence

[One measured run on 311b582f](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293522) took 14.27 seconds and 43,364 KiB maximum resident memory for the full Python 3.12 suite invocation, including process startup. Heterogeneous CI load and test scheduling affect this number. It does not predict physical throughput.

[The isolated station](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293477) showed ten small independent orders completing before one throttled order. In-process tests separately hold a simulated flush open while peers use real regular files. The long transfer uses one dd process per order. Each write completion waits for the selected descriptor. No application-wide job lock or global cache drop.

Use the timing output and guest console for the exact release input. Physical bandwidth sharing, HBA queueing, firmware recovery time, sustained thermal behaviour, terminal latency and overnight capacity require [workshop evidence](PHYSICAL_QUALIFICATION.md).

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/PERFORMANCE.md)
