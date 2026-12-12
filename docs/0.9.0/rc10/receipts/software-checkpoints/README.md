# Intermediate exact-input offline suite receipts — 12 December 2026

These are actual unmodified machine receipts from the local CPython 3.12.16 offline harness; no physical target. All three test input sets remained unchanged; the exact outcome listing is complete and unique. The source hash field alone identifies the common launcher rather than all runtime bytes; use the embedded runtime/test/fixture hashes and Git tree.

| Git source (local, same tree remotely) | Methods | Passed | Failed methods | Failure entries | Errors | Skips |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [8166fb3](8166fb3.json), remote 20ac3f6 | 2,423 | 2,405 | 4 | 5 | 0 | 14 |
| [764425b](764425b.json), remote 449a737 | 2,455 | 2,441 | 0 | 0 | 0 | 14 |
| [e317223](e317223.json), exact tested runtime tree a8015259 | 2,463 | 2,449 | 0 | 0 | 0 | 14 |

Executed `python3 -B tests/run_suite_08.py --report-json <scratch-receipt>`. The earlier failed entries and corrective replay are explained in [the actual failed-run summary](../2026-12-12-integrated-8166fb3.md). Both later suites finished with zero failed/error methods. Their 14 skips individually identify missing native Flexible I/O Tester; those tests were not performed. No bypass or synthetic substitution for that executable, native worker behavior, physical tests or hosted interpreter/userspace matrices.

- 8166fb3 machine receipt SHA-256: `c5d3527cbf6ce20b2e1ebf0e4e980be7f31264caec2bd8ce0d4775dad924ed16`.
- 764425b machine receipt SHA-256: `674a7283e6d7dbc0edd89e4bf4f9274b47ca3d3db4bd9df2f1696625a3a99870`.
- e317223 machine receipt SHA-256: `89310f2b401d4391bfd23c29686a643906644ddee540c714cd16b4b1e142fadf`; 272.678 seconds, runtime tree SHA-256 `a39114c0cac1f14863d1b7f078953533b0d2d7e2c5044d9371fae5eecb99c9b1`, matching the passing applied performance and exact captures.

Separately, current integrated source 6365372 (remote f5783d3) passed 51/51 actual synthetic CLI scenarios under the stricter recovered-verdict verifier, source unchanged. Its preceding 31863ad check passed 49/51 and failed the two legacy clean-PASS expectations despite correct exit zero; these were corrected with independent positive and negative proof controls. Full final exact-source qualification is still required. None of these receipts seal a gate.
