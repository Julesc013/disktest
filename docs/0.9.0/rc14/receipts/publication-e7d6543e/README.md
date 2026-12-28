# DiskTest 0.9 RC14 public delivery

**G10 passed.** GitHub published [v0.9.0-rc.14](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.14) at 2026-12-29 06:18:58 AEDT as a prerelease. The [tag](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.14) and `release/disktest-0.9.0-rc.14` resolve to [e7d6543e](https://github.com/Julesc013/disktest/commit/e7d6543e1805d2fcb1d8da092d28b7f2e39a2127). The stable release remains [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). The [main branch](https://github.com/Julesc013/disktest/commit/367e59f98f16512a678aa194628821c87a4e5681) was unchanged.

[Publication receipt](candidate-publication.json) · [Public verification](postpublication-verification.json) · [Archive identities and delivery details](delivery.json) · [G1–G9 software review](../6eec4298/README.md)

## Verification

1. The [readiness check](https://github.com/Julesc013/disktest/actions/runs/52343142868) verified all nine review decisions against the sealed revision. Its [application run](https://github.com/Julesc013/disktest/actions/runs/52343285122) and [publication preflight](https://github.com/Julesc013/disktest/actions/runs/52343285123) passed before the release branch was created.
2. All 33 jobs in the [candidate run](https://github.com/Julesc013/disktest/actions/runs/52355460041) passed. The application ran 1,322 tests on each of nine Python versions without skips. The run checked 63 command-line reports and 144 reports from twelve Linux environments. It also exercised 38 virtual boots and 73 terminal pairs. The publisher rebuilt the seven files and compared the checksums with the rehearsal before publishing.
3. A separate job downloaded every asset anonymously, checked the tag and GitHub digests, rebuilt the distributions and exercised the delivered files. It checked earlier release records and confirmed that the tag still pointed to the approved source after verification.
4. A [second download check](https://github.com/Julesc013/disktest/actions/runs/52367935881) compared the seven public files against the rehearsal, publication and verification records. It also checked the original archive sizes and SHA-256 values against GitHub. The two JSON receipts here are the original files from those archives. The [delivery details](delivery.json) retain the archive identifiers, file hashes and rehearsal result after the hosted archives expire.

## Installer and report check

The [prepublication trial](https://github.com/Julesc013/disktest/actions/runs/52360549619) and the check on the downloaded installer each used a fresh temporary directory. Read, Write, Extended SMART, Verify and Auto ran on fictional drives. All five reports matched their own journals. The public ZIP rejected five truncated reports and 10 reports paired with a different order. These checks exercised the documented offline entry and required no administrator access.

## Published files

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [DELIVERY_MANIFEST.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/DELIVERY_MANIFEST.json) | 9,615 | `ba92a5b9a38ef9c5efcaefbf1d2133ba536599a24f0d51b67ea74701ab4a829b` |
| [DiskTest-0.9.0-rc.14-python.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/DiskTest-0.9.0-rc.14-python.zip) | 6,583,708 | `7ad063b56d38d26edb7d429b3aa0fbd6a07e9e9e3fd7488e661f92fdf46d1bc2` |
| [DiskTest-0.9.0-rc.14.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/DiskTest-0.9.0-rc.14.pyz) | 332,829 | `b71a0dab9d7db49e3cee9514cf0e4ea7044a4532b004e0a4cae5cff53d756c51` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/SHA256SUMS) | 555 | `ae580aea99bd9dd9d386ef56d8784f28651a94045a568bf4546aed1e332b64b1` |
| [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/VALIDATION.json) | 2,140,989 | `c3cd9ce444a22399a01f88191223e7a4ad1a930ac2bd4fdb65554564e03f0aec` |
| [disktest-0.9.0rc14-py3-none-any.whl](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/disktest-0.9.0rc14-py3-none-any.whl) | 338,659 | `fc826d99ef0fe0dcf0de918df892ac7363bb230d92a1e176671184eca58786b2` |
| [disktest-0.9.0rc14.tar.zst](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.14/disktest-0.9.0rc14.tar.zst) | 237,866 | `b4eb85205df1dd70f51ac1a6b793e332d04de4b847e812d59c9d447e41664590` |

`SHA256SUMS` covers the six other files. Compare its own digest with the table before using it. The four distributions and delivery manifest matched the separate readiness build. The validation and checksum files are specific to the candidate run.

## Workshop boundary

Software checks used simulated drives, disposable files and virtual machines. No physical drive, adapter, operator or company qualification was performed. **Even Read and Extended SMART can write destructive samples.** Use a disposable target on an authorised station and inspect every proposed effect. Follow the [station checklist](../../../../INSTALLATION.md#workshop-station-checklist) and [connection limits](../../../../SUPPORT_MATRIX.md). Retain private job evidence and operator reports off the target.

Keep the tag, branch and files unchanged. A material correction requires another candidate. [Physical and stable acceptance](../../../STABLE-ACCEPTANCE.md) remain separate.
