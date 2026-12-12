# W2 intake red witness, 12 December 2026 AEDT

Pre-fix source: `6edb40049a7cc39f1e0315c314defee09bff0595`; Python 3.12.16. Fixture input is synthetic. Models, capacity, target IDs, paths and command results are fabricated, with ERC/attribute/SATA PHY line shapes derived from the documented field defect. No block device or real native command was opened. The selector used its displayed row and the real Linux discovery fixture. The diagnostic-only workflow used the production procedure with the independent simulator.

`python3 -B -m unittest discover -s tests -p 'test_rc10_intake.py' -v`

| Witness | Observed baseline |
| --- | --- |
| Reconciled short ATA model | IdentityConflict (model) after discovery correctly reported full model and no reasons |
| Changed identity and noncanonical prefix | PASS (negative control) |
| Earlier owned observation | FAIL, returned None after a later query replaced last result |
| Inventory-only procedure | FAIL, baseline STOPPED, Health assessment has no captured SMART observation |
| ATA ERC optional-role reconciliation | FAIL, zero-valued timeout and PHY context falsely classified as diagnostics |
| Uncorroborated/mixed SMART fault | PASS (negative control) |
| SCSI format/self-test/sanitize observations | ERROR in three subtests, missing independent activity category field |
| Unchanged ambiguous SCSI pair | FAIL, descriptor query repeated twice instead of one |

8 test methods, 2 pass, 4 failures, 4 errors (including three activity subtest errors). Every failure is an observed existing behavior or absent required contract; the suite imported and ran successfully. No physical qualification. Next implement identity relation, owned source lookup and baseline capture, exact optional ERC role with independent narrower core validation, and typed current sense/activity plus bounded alternate requery.

## W3/W4 focused follow-up

The real selected-row test accepts only the independently reconciled model relation. Changed or absent corroboration and changed geometry remain refusals. Diagnostic-only baseline and post evidence use the actual owned results; missing capture terminates the baseline as LIMITED and proceeds to post diagnostics. Machine comparison validates the selected health observation identity and raw decoded values. The original ATA red assertion reached and exposed a fixture expectation error after correction: ATA core is the explicit `-i -H -c -A -g security -l xerror,error -l xselftest,selftest` route, not SCSI's `-a`. The fixture checks the documented exact role rather than imposing SCSI syntax.

A private offline replay reassembled all 54 archived status-4 ATA SMART results and applied the new pure role classifier. All 54 identified the exact SCT ERC optional role with only that diagnostic remaining; no identifiers or native bytes were emitted. This is role recognition only. No actual independent narrower field response exists, and no health closure is credited on these original archives. The synthetic core cases exercise closure (matching clean core) and unresolved alternatives (wrong identity, new timeout, false capability, nonzero/mixed counters, checksum/transport fault). [smartmontools 7.4's ATA source](https://sources.debian.org/src/smartmontools/7.4-3/ataprint.cpp/) defines ERC support as bit 3 of the ATA SCT capability field and sets FAILSMART on the explicitly unsupported getter.

The SCSI decoder now reports separate self-test, readiness, exclusive format/sanitize/other operation, progress and descriptor facts. The exact ambiguous field envelope (fixed SKSV zero and descriptor types 02/03/80) remains HOLD. Fresh fixed observations continue, while an unsuccessful identical descriptor question is deferred for 60 seconds and invalidated by changed identity, sense/background/history; the deferred observation is referenced, never promoted to current idle. Known-active self-test and unknown exclusive operation remain separate. [T10 ASC/ASCQ assignments](https://www.t10.org/lists/asc-num.htm) define 04/04 format, 04/07 operation, 04/09 self-test, 04/1B sanitize. [smartmontools 7.4 NVMe commands](https://sources.debian.org/src/smartmontools/7.4-3/nvmecmds.cpp/) read SMART log page 02 under broadcast NSID, while [its NVMe presentation](https://sources.debian.org/src/smartmontools/7.4-3/nvmeprint.cpp/) identifies the selected namespace separately; explicit conflicting namespace identity and geometry are rejected and the health log is labelled controller-wide.

Focused W2–W4 current tests: 15 methods, all pass; prior SCSI sense (36), RC9 field diagnostics (21), ATA SMART recovery (40), identity (29), field parser (16), admission (41), field SMART (13), selection (7), completion (16), workflow (42) suites each passed their focused invocation on the relevant prior slice. These do not substitute for the exact integrated suite. Vendor-specific zero-progress semantics and physical known-idle/active controls remain open. The next work needs actual qualifying driver behavior, a new independently supported observation if available, or a truthful diagnostics-only disposition for unresolved activity.
