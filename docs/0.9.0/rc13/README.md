# One DiskTest procedure · RC13 engineering decision

**Historical input.** The [RC13 archive](receipts/archive-f57a36cc/README.md) failed qualification. These instructions and dates describe development before the archive. Follow the [RC14 plan](../rc14/README.md) for current work.

**Use the [implementation specification](WORKSHOP-PLAN.md) for new work.** The [queue](../../../TODO.md) tracks integration and the [checkpoint](../../WORK_0.9.0.md) gives the first failing fixture. Use the [test map](TRACEABILITY.csv) and [verification protocol](ACCEPTANCE.md) together. RC12 acceptance is suspended. RC13 is unreleased.

[Eight field orders](FIELD-REVIEW.md) · [Controller design history](DESIGN.md) · [Cleanup proof findings](ACCEPTANCE.md#cleanup-proof-challenge)

## Earlier engineering evidence

The [first controller slice](https://github.com/Julesc013/disktest/commit/62d938c4e55f08a8aaaf0c077c8f5f8870fae5cc) has passed two independent, scoped engineering rechecks. The partial corrections during development also generated new failing witnesses. These checks grant no release approval.

**16 December 2026 AEDT. Suspend acceptance on RC12.** Preserve both the exact delivered build and any full Debug journals. Set aside earlier passes pending review. A simulated drive produced a failing health report followed by a healthy report during the final check. RC12 printed the failure and returned PASS. This affected both FAST and FULL. It does not prove a physical drive was misclassified. RC13 is development work. This record grants no physical or release approval.

## Second correction after the full report sweep

**Historical correction at [9952cb0c](https://github.com/Julesc013/disktest/commit/9952cb0cbbc8b34b972861d846341556c8960020).** After the targeted recheck passed, injecting one adverse report at every SMART position in turn uncovered earlier discovery losses on [66140b9e](https://github.com/Julesc013/disktest/commit/66140b9e143f8de7b018676b36dcffa404be2592). Nine of the 80 deliberately adverse jobs passed. That observation supersedes the narrower confidence in the first slice. The corrections now include intake, both partition refreshes and checks before starting an operation. The [expanded test](ACCEPTANCE.md#position-by-position-health-test) is part of the ordinary suite. A test-only observation can falsify the implementation without estimating the frequency on a physical controller.

## Reasons to change the design

The package at `08935e5118e73eed58fedba7ead2b222895d0c62` passed the existing 51 synthetic CLI scenarios again. Eight simulated generic fixtures with Skip and FAST allowed reached first-attempt FAST. All eight corresponding FULL-required controls withheld approval. Those tests did not ask what happens when only the first of two current reports changes.

Two independent reviews found these falsifiable defects. Reproduce against the frozen source or its runtime-identical development successor `66c02fd87aa9de27f973a9a00af25caeabccf5e4`. Only the device and its responses are simulated.

| Intervention | Released behaviour | Required invariant |
| --- | --- | --- |
| First post report fails, second healthy | PASS, including a live Retry offer | An attributable rejection survives any later healthy report and cannot reopen workload. |
| Four pending sectors in only the first post report | FAST | Keep baseline, source, counter change and final observation. |
| New ATA CRC count in only the first report | FAST | Retain a connection finding separately from media health. |
| Different serial on either report | Safe stop | Never charge one drive for another drive's response. |
| Two settled empty deadlines on the final read with the default budget | HOLD before the third query. Retaining the first result externally changes it to FAST. | The route owns its original evidence until it ends. Object lifetime cannot choose the result. |

## Scope

The [published RC12 evidence](../rc12/receipts/publication-08935e5/README.md) remains immutable. Reproduce the findings above on the identified source and repeat their controls on current dev. A previous scoped review grants no approval for a successor. Only the active specification and checklist assign future work.
