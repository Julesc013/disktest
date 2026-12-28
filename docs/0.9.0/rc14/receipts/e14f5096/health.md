# DiskTest 0.9.0 RC14 independent review of requests, selection and operation

**G2, G3 and G4 pass for the assigned software scope.** Reviewer `/root/health_audit` independently reviewed [e14f509689269b357596b4b5562ab0afccf4a279](https://github.com/Julesc013/disktest/commit/e14f509689269b357596b4b5562ab0afccf4a279) on 28 December 2026. I made no changes to the application or repository. I verified 322 input blobs against the frozen local Git checkout, recomputed the schema 1 runtime manifest over 78 files and checked the inputs again after execution. Runtime SHA-256 is `71216907e037afd3c1698d3bb08d71e90a0e9726afe7b2eea0605433bfe9305b`.

| Gate | Independent decision | Basis |
| --- | --- | --- |
| G2 requests and settings | PASS | Fresh tests covered saved settings, migration, path and permission checks, invalid requests, profile precedence and interactive edits. Earlier preference evidence applies to the unchanged settings code. |
| G3 startup and selection | PASS | Single-port acceptance, two-port refusal, discovery, managed picker, operator identity, new leases and changed identity all had positive and adverse coverage. The corrected guide links to the reviewed Git file while the guest test stays outside the distribution. |
| G4 operation and custody | PASS | Independent scripted I/O verified SAT command order, bounded recovery in the tested transient cases and refusal of contradictory evidence. Station checks preserved observed rollback until a new hold. Hosted tests covered delayed operations, retry, review and exact regular-file boundaries. |

## Independent controls on the frozen revision

- A fresh Linux lease accepted a single SAS target with a nonzero error counter. It refused an additional quiet port at each of two rates without changing the accepted counters. The sequence 8 → 7 → 8 retained the rollback warning. Two new holds began with fresh observations. Two attempted nested holds were refused while retaining the original observations. The lifetime checks never opened the image for I/O or changed its bytes.
- Ten managed SATA Read trials used independent command tracking. All 27 complete measurements matched the recorded order of IDENTIFY, SMART data, SMART status, statistics pages 1, 3, 4 and 6, then another IDENTIFY. Nine interrupted or rejected batches stopped at the expected observation. The clean run and five transient omissions passed with verified reports, one surface read and one approved sample write apiece. The five gaps included two I/O errors, a short page and two zero-byte monitor replies.
- A pending-sector change preceding a missing page, two closing identity substitutions and a missing closing identity all remained ungraded. Replacement at baseline caused zero writes. My initial test assertion treated an empty IDENTIFY like an unavailable monitor page. DiskTest correctly refused it. I corrected that assertion and reran all ten trials without changing the product.

The final six local groups ran on Python 3.12.16. All 115 repository test methods passed without skips. The separate lease and SAT controls recorded 11 observations and ten trial results. The groups used 573.088 aggregate elapsed seconds, up to 55,624 KiB observed child RSS and 27,564 captured output bytes. These overlapping run costs exclude the superseded assertion run. Its evidence remains in the private manifest.

## Hosted evidence inspected

The [failing ordering check](https://github.com/Julesc013/disktest/actions/runs/52253655327) showed Python 3.8.20 issuing the second IDENTIFY before the statistics pages on both subcases. The 3.12 control passed. The [correction run](https://github.com/Julesc013/disktest/actions/runs/52254096199) passed the issue-order method and five follow-up tests on each interpreter. I matched the nine original [development suite receipts](https://github.com/Julesc013/disktest/actions/runs/52254185965) to their downloaded ZIP members and checked the application and test hashes. On every interpreter from Python 3.8.20 through 3.16.0a2 the same 1,299 distinct methods passed with zero errors, failures or skips. Each receipt bound the exact commit, all 78 runtime files and 229 engine test and fixture files. I checked the affected methods in all nine job logs. Matrix assembly and release rehearsal are separate checks.

I checked 29 successful command records in the [supplemental run](https://github.com/Julesc013/disktest/actions/runs/52254134765) against both the commit and runtime digest. The [regular-file boundary run](https://github.com/Julesc013/disktest/actions/runs/52257977324) had 72 distinct cells across three simulated profiles, Read and Write, 512-byte and 4,096-byte sectors, and sizes one sector below, at and one sector above 64 MiB and 1 GiB. Every record reported complete coverage and exact observed bytes. Each write total included its two approved sample sectors. All 72 report digests were distinct and every altered grade was rejected. The [publication preflight](https://github.com/Julesc013/disktest/actions/runs/52254185890) recorded an absent release and zero persistent mutations.

## Reproduction and prior evidence

Run these focused repository checks from the candidate root with an isolated user home and disposable fixtures. The independent lifetime and SAT scripts extended the same controls with per-command observations.

```sh
python3 -B -m unittest -v tests.engine.test_delivery_links tests.engine.test_installed_orders tests.engine.test_defaults tests.engine.test_site_rules tests.engine.test_settings_menu tests.engine.test_discovery
python3 -B -m unittest -v tests.engine.test_sat_order tests.engine.test_sat tests.engine.test_health_gaps
python3 -B -m unittest -v tests.engine.test_link_recovery tests.engine.test_sas_link tests.engine.test_station_recheck tests.engine.test_sas_activity tests.engine.test_inflight.PanelInput
python3 -B -m unittest -v tests.engine.test_station_picker tests.engine.test_operator_account
```

The [four-commit comparison](https://github.com/Julesc013/disktest/compare/7c550a64d65786640e07ffd3efa7111d16fa5d95...e14f509689269b357596b4b5562ab0afccf4a279) changed two runtime files, three test files and one guide. The earlier settings and terminal input controls support the unchanged code only. The earlier runtime digest and device results were superseded. Earlier hashes are from the prior review record. The earlier scratch bundle was unavailable for another local verification.

| Record | SHA-256 |
| --- | --- |
| Prior review on `7c550a64d65786640e07ffd3efa7111d16fa5d95` | `4dceb1d433825800699ee8c8c1b99889d6f3670302e9b9598666fbf10198cbab` |
| Prior bundle checksum manifest | `efe83de0942ec1cfdd3a4852ef704a66fe65c0487c39ce04f42ce81d63c01033` |
| Current independent run summaries | `83e5d83893dba916ec8f7059691349beb51bb574484ee2bf015c82e167f1ef65` |
| Current SAT order traces | `2d939c2d0fe52e5651ddfdd7ca0be780a6855bffeb2305b271ed55b21bc219b7` |
| Current private input, script and output checksum manifest | `d2953e768770e230b8bdc00fac70d6e163a9c62b2bcb4bec758cacfc13bc799c` |

The nine-receipt comparison and local evidence are bound together by verification manifest SHA-256 `73581014e3b04b45eb507ec07273baaef690a4a63d35d27692edb19eb8d934ad`.

The scope covers the tested software on synthetic devices, temporary regular files and private terminals. Hosted virtual-machine results were inspected through logs. Physical drives, controller-specific behaviour, power loss, deployment and publication remain outside this review.
