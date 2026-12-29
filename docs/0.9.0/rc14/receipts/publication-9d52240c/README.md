# DiskTest 0.9 RC15 public delivery

**G10 passed.** GitHub published [v0.9.0-rc.15](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.15) at 2026-12-29 13:54:48 AEDT as a prerelease. The [tag](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.15) and `release/disktest-0.9.0-rc.15` both resolve to [9d52240c](https://github.com/Julesc013/disktest/commit/9d52240cc18a4c16b79e86676a89d9a2988d95ba). The stable release remains [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). [Main](https://github.com/Julesc013/disktest/commit/367e59f98f16512a678aa194628821c87a4e5681) remained unchanged.

[Publication receipt](candidate-publication.json) · [Public verification](postpublication-verification.json) · [Delivery and archive identities](delivery.json) · [G1–G9 software review](../06dad1c0/README.md)

## Release checks

1. The [readiness run](https://github.com/Julesc013/disktest/actions/runs/52417433789) checked the nine independent decisions on the sealed source. The [31 application jobs](https://github.com/Julesc013/disktest/actions/runs/52417399098) and [preflight](https://github.com/Julesc013/disktest/actions/runs/52417399083) passed before the branch was created.
2. All 33 jobs in the [release workflow](https://github.com/Julesc013/disktest/actions/runs/52426715130) passed. Application verification included 1,327 tests on each of nine Python versions, 63 command-line reports, 144 Linux environment reports, 38 virtual boots and 73 terminal pairs. Publication checked the rehearsed assets. A separate job downloaded every public asset anonymously, rebuilt the distributions and checked the release again.
3. A [second download check](https://github.com/Julesc013/disktest/actions/runs/52437300355) compared every file with GitHub, the rehearsal and both publication records. It checked the identities of the original archives. This folder retains the two public receipts byte for byte and the rehearsal result with its archive and file digests. A separate comparison found the earlier 28 releases and 131 assets unchanged by identifier, name, size and digest.

## Installation and first use

The [prepublication upgrade trial](https://github.com/Julesc013/disktest/actions/runs/52407275894) installed the published RC14 ZIP in a temporary ordinary account prefix. A wrong digest was refused. Enter retained RC14 and APPLY activated the prepared RC15 build. After publication, the second download check installed the original RC14 ZIP again. Its shortcut refused the RC15 download without prerelease permission and kept RC14 active. The exact tag and checksum with permission installed RC15 and passed the smoke check. Four unsupported or incomplete invocations produced no order. The installed command could still run an explicit rehearsal.

The public Python ZIP produced reports for fictional Read, Write, Extended SMART, Verify and Auto orders. Each report matched its own journal. The verifier rejected five truncated reports and 10 reports paired with other orders.

The [installed guest tests](../06dad1c0/README.md#what-reached-the-virtual-disk) exercised the administrator-owned system upgrade and the physical selector on emulated drives, including a boot with no initiator list. They checked every sector of a 32 MiB Read and the complete contents after Write. Neither the guest nor the temporary installation measures physical compatibility.

## Published files

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [DELIVERY_MANIFEST.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/DELIVERY_MANIFEST.json) | 9,615 | `853956b945a8be71e3b8c1667395a897d1eb56395048897150d1058d968a8bda` |
| [DiskTest-0.9.0-rc.15-python.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/DiskTest-0.9.0-rc.15-python.zip) | 6,640,484 | `bfef1784559fa332885fb063ece0b4e93645f596c9505c4f611981e6ea3dd8ed` |
| [DiskTest-0.9.0-rc.15.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/DiskTest-0.9.0-rc.15.pyz) | 334,458 | `2fe57bcd16ce4eca66a781088f8a5f15d0cad4ceb210ea3ca29a6e7ee0dc0ff3` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/SHA256SUMS) | 555 | `4feb8ca5d23db4413b7f296ddae243f442df0ea64caa27d35f706142693c0a38` |
| [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/VALIDATION.json) | 2,140,986 | `54fa1718e133206e99a456f131144863b81ba3ce7d73c4c93aa43018e63f9161` |
| [disktest-0.9.0rc15-py3-none-any.whl](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/disktest-0.9.0rc15-py3-none-any.whl) | 340,521 | `e1b0537058ff014e9416e2b4c7bf81a1a5eed4f609334529ad75df1f804965cd` |
| [disktest-0.9.0rc15.tar.zst](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.15/disktest-0.9.0rc15.tar.zst) | 238,929 | `5abbd65c65bc1b7d460b392611bc3fbe72d675f31365dfd03bb7fcb4de2fc6e1` |

`SHA256SUMS` covers the other six files. The four distributions and the delivery manifest matched the separate readiness build. The validation and checksum files belong to this release run.

## Field limits

No physical drive, controller, technician or company qualification was performed. **Even Read and Extended SMART can overwrite approved samples.** Use only disposable drives on an authorised station. See the [station checklist](../../../../INSTALLATION.md#workshop-station-checklist) and [supported connections](../../../../SUPPORT_MATRIX.md). Keep private evidence off the target. Preserve the tag, branch and published files. [Stable acceptance](../../../STABLE-ACCEPTANCE.md) requires separate evidence.
