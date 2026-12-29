# Station settings, selection and ownership

Independent reviewer `/root/station_review` passed G2, G3 and G4 on [8a039609](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410). The [measurements](station.json) include full unittest commands, costs and receipt hashes. The checkout matched all 3,754 tracked blobs before and after testing. Compared with [183fe5fe](https://github.com/Julesc013/disktest/commit/183fe5fe2a9e2c31303ab30e5970eb7b2167bfe7), the only changes were five public RC16 records and two test files. All 78 runtime inputs, totalling 1,089,727 bytes, matched.

## What ran

The reviewer repeated both changed modules with `python3 -B -m unittest -v tests.engine.test_closing_inventory tests.engine.test_retired_group`. All ten methods passed in 106.226 test seconds on CPython 3.12.16. The earlier review of identical production code contributed 220 distinct passing methods in unchanged modules. Its groups covered settings (47), discovery and admission (88), operator interaction (43), late guard loss (1), custody (28), parallel orders (10) and launch (3). This yields 230 distinct methods across two records. The full hosted suite counts these methods separately.

| New run | Wall seconds | Peak child KiB | Log bytes |
| --- | ---: | ---: | ---: |
| Changed modules | 107.184 | 44,140 | 1,851 |
| Deadline boundaries | 3.078 | 32,008 | 368 |
| Process turnover | 0.733 | 32,248 | 298 |
| Guest-style roots | 1.972 | 31,964 | 100 |
| Refusal then success | 5.384 | 35,196 | 162 |
| Settings, dispatch and full orders | 26.213 | 36,620 | 932 |

## Decisions

**G2 passed.** All twelve display and recording combinations survived the settings checks. A 172-byte legacy file was retained. Eight authority fields, five malformed or unknown files and a stale save were refused.

**G3 passed.** A task departure with a fresh consistent inventory could produce a current row just below eight seconds. An intervening target mount still blocked selection. At exactly eight seconds and just above, discovery cleared its rows and the lease remained withdrawn. With RPC and NFS service mounts and a restricted child, complete rootfs and tmpfs views each yielded a row. Removing the independent root proof blocked admission. Two refused inspections and the following successful order had three distinct identities. The successful 4,988-byte report verified.

**G4 passed.** All twenty withdrawal cases on the matching runtime closed with a single custody record, no further writes, no grade and a verifiable incomplete report. The prior implementation also blocked writes, but left 16 tickets unsettled. A separate SATA CRC recheck covered late guard loss. The repeat rejected seven adverse baseline or dispatch changes before writing. Three full SAS Read, Write and Verify orders on 33 blocks of 4,096 bytes produced verified reports of 6,337, 6,998 and 7,560 bytes respectively.

## What can still be slow

A synthetic host added 1,024 tasks, 256 descriptor links per task and 188 mount rows per task. Under concurrent load one scan expired at 10.576 seconds. A separate run selected in 4.643 seconds and expired on a custody observation at 8.122 seconds. Once the competing review jobs had stopped, selection took 3.953 seconds and acquisition took 54.184 seconds across 12 complete observations. The eight-second deadline rejects a late observation when it returns. It cannot guarantee an eight-second response or bound total acquisition time. These are software measurements on generated files. The actual station, transport and physical workload remain unmeasured.
