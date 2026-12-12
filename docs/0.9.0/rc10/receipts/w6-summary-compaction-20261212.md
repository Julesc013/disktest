# W6b Normal final-result compaction: exact local witnesses

Red checkpoint `83f7d23efac286c5e820f2c9dff49af1f566b8fa` (remote red verified before modifying implementation). Runtime original integrated source `8166fb3`. No physical device was accessed; no field or workshop acceptance claimed.

The correction moves only final-result presentation from execution's summary tail to the existing reporting owner. Normal no longer repeats each COMPLETE stage previously shown in the live timeline. Each stopped/limited/skipped/interrupted state remains explicit; not-run/not-needed stages remain grouped with names. Verbose and explicit Details retain every stage state and elapsed duration; the canonical event record retains the full detail. The final Why has one placement: exactly repeated category messages move to Verbose/Details. Distinct competing causes, warning/limitation state, native command results, incident state and findings remain. An unchanged known integer-zero health counter is grouped by label; changed, unavailable and important nonzero values remain explicit. No conclusion, coverage, command, gate, retry or observation is changed by these projections.

## Actual comparison

Fixed redirected Normal synthetic scenarios, same invocation flags, verified exit and final Result, pinned RC9 `6edb4004`, integrated baseline `8166fb3`, corrected slice. The retained tool `tools/measure_rc10_normal.py --root PATH` reproduces the metric with ordinary disposable synthetic state directories. The table gives word counts, not a comprehension claim. Exact native command lines and sampled progress rows are excluded from Normal prose. Scoped redundant words count only repeated COMPLETE stage titles in final summary, duplicate primary Why text already listed as Failure/Review/Limitation, and the repeated `0 → 0` comparison tokens. It does **not** count every conceivable redundant phrase or classify separate native observations as duplicates.

| Scenario | Exit (all 3) | RC9 Normal | Integrated before | Corrected Normal | RC9 summary | Corrected summary |
|---|---:|---:|---:|---:|---:|---:|
| sata-hdd | 0 | 971 | 1008 | 931 | 320 | 251 |
| hpe-hdd | 0 | 1057 | 1094 | 1011 | 337 | 262 |
| read-resume | 0 | 1170 | 1210 | 1127 | 368 | 296 |
| write-local-fault | 3 | 1123 | 1158 | 1072 | 416 | 336 |
| write-growing-fault | 2 | 1237 | 1272 | 1195 | 474 | 403 |
| medium-error | 2 | 1308 | 1315 | 1236 | 505 | 347 |
| crc-error | 3 | 1000 | 1036 | 953 | 346 | 269 |
| emc-520 | 4 | 1111 | 1108 | 1078 | 436 | 401 |
| missing-host-tools | 3 | 917 | 938 | 867 | 306 | 241 |
| diagnostic-command-gap | 3 | 1034 | 1052 | 1018 | 363 | 335 |
| nvme-ssd | 0 | 1120 | 1206 | 1129 | 337 | 268 |
| nvme-worn | 3 | 1168 | 1253 | 1162 | 362 | 277 |
| scsi-history | 3 | 1059 | 1095 | 1014 | 347 | 272 |
| **Total** | — | **14,275** | **14,745** | **13,793** | **4,917** | **3,958** |

This is 3.4% fewer total Normal words vs pinned RC9, 6.5% vs the immediately integrated source, and 19.5% fewer final-summary words. For the three explicitly defined redundant classes, pinned RC9 counted 643 words, integrated prechange 647 and corrected zero: 100% removal of those scoped duplicate patterns, exceeding the 25% reduction target **only for this measured subset**. Other repeated/protocol-specific prose and actual operator comprehension remain to be assessed on final integrated source, particularly a future locally remediated run. Do not infer 25% total-text reduction. All thirteen exits were unchanged; no physical verdict is thereby established.

## Tests and current PTY evidence

- 137 focused tests passed (`test_rc10_summary_compaction test_rc10_ui test_output_polish_081 test_display_05 test_display_06 test_rc8_transcript test_ui_09 test_completion_071`). After final compact-section/rollback wording refinement, 19 focused methods passed. The independent stale historical `test_display_071.SemanticPTYTests.test_actual_synthetic_cli_emits_semantic_styling_and_complete_conclusion` was corrected only after observing the actual source's successful clean PASS title, green role, exit 0, exact Why, existing full-readback limitation and Next. The old expectation ended with a period before the now-explicit `(clean)` qualifier. The strengthened actual PTY case passed.
- Final slice current-runtime digest: `6c2885bbc5089eea2ea69df87d1a2af226fca957c77f3925c5a1b70582d08689`. `capture_startup.py --text-only --case hdd-80x50 --case ssd-80x50 --case hdd-40x50 --case keyboard-80x24 --case media-error --case path-error --case settings-destinations --retain-failures` yielded 7 actual sessions, 62 prompts, 30 exact replayed text viewports, zero failures. Independently matched all 23 available mapped frame bindings, including the new 7 directory menu/review bindings, grouped health values, and explicit changed ATA 199 counter in path error. No existing map token with an available frame failed. The RC10 map remains explicitly open because complete final exact runtime startup/control/route catalogs are not yet available; the RC9 historical map is unchanged.
