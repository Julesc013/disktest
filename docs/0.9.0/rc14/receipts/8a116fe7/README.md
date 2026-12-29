# DiskTest 0.9 RC17 software review

[Application](https://github.com/Julesc013/disktest/commit/8a116fe7917361de8ade708a0e851fd15ca50c78) · [31 hosted jobs](https://github.com/Julesc013/disktest/actions/runs/52493339634) · [Publication preflight](https://github.com/Julesc013/disktest/actions/runs/52493339680) · [Measured results](verification.json) · [Previous review](../8a039609/README.md)

The first publication [stopped before tagging](https://github.com/Julesc013/disktest/actions/runs/52480631866/job/162354281330). A test gave a successful diagnostic close the same short deadline as an unresponsive writer. A deliberate 400 ms delay reproduced a missing path. The corrected test checks a valid close, a missing reply and an overdue process separately. Production deadlines did not change. The [field observations](../../../../WORK_0.9.0.md#29-december-2026-aedt--workshop-evidence-from-rc14-to-rc16) also changed the installer and private scan record before tagging.

At the final review, 117 of 135 remote branch tips were ancestors of the application, including the previous main. Comparing each of the other 18 to its merge base showed no additional change to `source/disktest`, `run.py`, `tools/disktest_launcher.py` or `install.py`. There were no open pull requests. The [main merge](https://github.com/Julesc013/disktest/commit/b849ccd3c4239e550e47d415582e5dd6639b2d17) kept the existing documentation history.

## Independent decisions

| Scope | Evidence | Result |
| --- | --- | --- |
| [G1](G1.json), [G5](G5.json), [G8](G8.json) | [Operator review](operator.md), [costs](operator.json), [picker redraws](screen.json) | Selection, cancellation, recovery and report checks passed. |
| [G2](G2.json), [G3](G3.json), [G4](G4.json) | [Station observations](station.json) | Source identity, current mount proof, changes in ownership and three synthetic 4 KiB sector orders passed. |
| [G6](G6.json), [G7](G7.json), [G9](G9.json) | [Delivery checks](delivery-local.json), [hosted reconciliation](G7-hosted.json) | Installation, rollback, packaging, interpreter compatibility, guide links and operator paths passed. |

The three reviewers checked `8a116fe7917361de8ade708a0e851fd15ca50c78`. All 78 runtime files and the installed launcher match [cd68bb3a](https://github.com/Julesc013/disktest/commit/cd68bb3a4df9fc72faf837d6f38d872c4bf1d169). This permits comparison with the earlier eight-terminal trials. The installer changed separately. The final review repeated the affected entry, installation and error cases. The helper names in the timing records identify independent probes. The maintained checks are in [the test suite](https://github.com/Julesc013/disktest/tree/8a116fe7917361de8ade708a0e851fd15ca50c78/tests/engine). No private workshop stream is included.

## What ran

- All nine hosted interpreters completed 1,368 tests each. Their logs include the version-substitution, multi-file loss, option-order and diagnostic-close cases. The 12 Linux user environments verified 144 reports and the interpreter jobs verified 63. The [hosted measurement](G7-hosted.json) records exactly what each environment could exercise.
- The 38 isolated Linux boots comprised ten orders, eleven recovery cases and seventeen transport cases. All ten order boots contained the RPC and NFS service mounts and an empty restricted task view. A virtual system upgraded from the RC16 manager, used `disktest status` and `disktest upgrade` in preview, rolled back and upgraded again. Bash, dash, Zsh and fish found the correct executable.
- The [independent controller](https://github.com/Julesc013/disktest/actions/runs/52493339634/job/162396912041) observed four reads of all 65,536 target sectors. Seven complete disk images matched after shutdown. Six expected PASS reports and one expected FAIL were accepted. The opposite grade was rejected in every case.
- The local run of `python3 -IB -m unittest discover -s tests/engine -t . -v` on the reviewed tree finished with `OK (skipped=3)` in 4848.850 seconds. It used 4765.931 CPU seconds, 183,348 KiB peak child RSS and produced 248,488 log bytes. The [record](verification.json) lists any skips separately. Earlier local runs and cancelled hosted revisions receive no credit for this input.
- The four software formats and validation data matched directly. The delivery manifest recorded a different local Zstandard version. Restoring the exact hosted manifest and rebuilding the checksum index reproduced the two remaining file identities. The final publication builds from the later seal, including its review records. Use the published digest for that ZIP.

## What the tests prevented

The initial updater could silently accept a second source, select the working directory for an empty argument or downgrade through `install`. A broken source tree could report success even without the workshop module. Changing the release label or deleting several files together could defeat the first corrections. The updated checks bind the selected release bytes independently of the label. The installer recognises the earlier internal custody layout explicitly. The reviewer exercised 600 missing or empty file cases, 28 historical layout controls and both successful and refused upgrades.

The picker test used 100 columns and 30 rows. Two refreshes after an unchanged refusal contributed zero full-row erases in Normal and Concise. Verbose retained the three scans. These observations cover the picker. The [display and log plan](https://github.com/Julesc013/disktest/blob/dev/TODO.md#operator-experience-after-the-station-repair) covers the other menus and result text.

## Limits

The supplied RC16 stream did not record the file or reason behind its first error. The empty task view reproduces the symptom. A busy station can still time out or have no supported attachment. See the [measured pressure case](../8a039609/station.md#what-can-still-be-slow) and [connection limits](../../../../SUPPORT_MATRIX.md). No real hardware, customer data or production acceptance was involved. A sample-based PASS cannot establish full surface coverage.
