# W7 interim integrated-source regression and delivery trial

This trial ran on a separate local worktree at commit
`36e7dd060dc1b053abe10a6ec1adcb810d5fbdf4`, tree
`91e6372122baffc1b3922a9c0424244751433ff1`, runtime tree SHA-256
`ade01fcac58ea3f28be5158fe463ef65139d76b9e4e95d1b158ab811a604b2fa`.
It predates later incident recovery, installer and state corrections and final
UI fixtures. It is not exact final-source qualification, a release approval,
or a physical workshop result.

| Command (isolated ordinary account) | Observed result |
| --- | --- |
| `python tests/run_suite_08.py --report-json ... --verbose` | Python 3.12.16; 2,395 methods, 2,373 passed, 8 failed methods (9 failure entries), 14 skipped, 0 errors. Unchanged input hashes; complete unique method outcomes. 283.214 seconds; suite receipt SHA-256 `9eb3ec71a751e42d569fd17c3c44b5cf7b8b34cac7ade14ef9a33acef6b6d865` |
| `python tools/check_public_markdown.py --version 0.9.0-rc.10` | Passed |
| `python tools/validate_cli08.py --output-dir ...` | 51/51 synthetic CLI cases, unchanged source |
| `python tools/verify_release08.py --root . --output ...` | 29 independent source checks passed, no suite receipt supplied |
| `python tools/build_formats.py --output-dir ...` | All four distributions built; source ZIP 121,117,780 bytes, SHA-256 `a9b52ddf6ba3c262ad7cedd20568537a60856a519deecdf1a28e61b0583883e5` |
| `python -m zipfile -e ...`, `python tools/verify_release08.py --root <extracted ZIP root> --output ...` | 12,066 package checks passed; no suite receipt supplied |
| `python tools/release_readiness.py --check` | Rejected missing/stale review fingerprint as intended; no gate sealed |

### Unsuccessful interim suite

Five known state-related methods (event producer inventory, dependency cycle,
profile path trust, selection origin and default late-report save) were referred
to the state owner. One required-write compatibility test failed before native
dispatch in two subtests and was referred to the exact-operation/proof owner.
The two remaining methods, raw RC8 field discovery replay and the standalone
replay subprocess, both exposed the same underlying missing observation.
All of these failures require final exact-source rerun; later focused fixes do
not retroactively make this suite pass. Fourteen skips reflect missing native
Flexible I/O Tester or status-interval capability; the local executor also has
no ext4 native toolset or sudo. Hosted native and administrator lanes remain
required.

### FIELD08-022 corrective witness

The retained anonymized extended SMART observation legitimately has exit
status zero but includes an SCT Feature Control command failure. RC10 asks for
a narrower independently checked response. No such response was recorded in
this historical corpus. The fixture originally refused all unmatched commands;
the new red regression demonstrated that exact failure (`1908e96`). An explicit
unavailable synthetic alternate then exposed a separate real safety defect:
the narrower query had failed, but its textual issue was not a typed admission
finding, so ordinary destructive operations were still offered.

The corrected discovery path retains `H-DIAGNOSTIC-COMMAND` for a failed or
declined alternate even where the original exit is zero. The existing
independent diagnostic exception gate remains required; it is not widened. The
historical fixture retains all five original observations and their digests,
labels only the synthetic unavailable response separately, and rejects every
other unmatched SMART query. Four complete historical responses continue to
produce useful workloads; FIELD08-022 retains identity, explicit evidence gap,
blocked workload and a diagnostic-only plan. This describes replay limits, not
a claim about the original physical device's condition.

After correction, the combined focused suite of field replay, standalone
replay, SMART, intake, SCSI, recovery, admission and probe tests passed 244/244.
No physical device was accessed. Final exact combined source must pass all
software and separate workshop gates.
