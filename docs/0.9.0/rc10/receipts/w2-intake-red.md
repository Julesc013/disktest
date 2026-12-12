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
