# DiskTest 0.9.0 RC 3 publication verification

DiskTest 0.9.0 RC 3 was published on 5 December 2026 at 22:36:46 AEDT. The candidate workflow passed, and a second client downloaded and checked all seven public assets. The latest stable release at verification was **v0.8.5**. [Release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.3) · [Candidate workflow](https://github.com/Julesc013/disktest/actions/runs/47514735938) · [Independent verification receipt](rc3/receipts/publication-verification.json)

## Source and routing

| Item | Verified identity |
| --- | --- |
| Tag | `v0.9.0-rc.3` |
| Release commit and candidate branch | [`d1015f08dddd`](https://github.com/Julesc013/disktest/commit/d1015f08dddd9c60c0c54335c12881382d926b56) |
| Git tree | `761a21985ae5e2bef32acbbb304ed3fd75642698` |
| SHA-256 of the complete authored runtime | `839047b8e02327ea827943f752923ccd56972efaacd4f7aab40c9eaf20402e16` |
| Stable main | [`bb5dda89f516`](https://github.com/Julesc013/disktest/commit/bb5dda89f516231fb27edff3dd56f7c3e63a52c2) |

The public release is marked as a prerelease. Its title, target commit and release notes match the committed source. The tag and `release/disktest-0.9.0-rc.3` resolved to the same commit when checked. This development checkpoint follows the tag.

## Qualification at the released commit

| Interpreter | Regression methods | Synthetic CLI scenarios | Extracted-package checks | Failures / errors / skips |
| --- | ---: | ---: | ---: | --- |
| CPython 3.8.18 | 1,858 | 43 | 4,649 | 0 / 0 / 0 |
| CPython 3.12.16 | 1,858 | 43 | 4,649 | 0 / 0 / 0 |
| CPython 3.15.2 | 1,858 | 43 | 4,649 | 0 / 0 / 0 |

Native utilities completed **61 checks across 68 command invocations** on disposable regular files. All required native routes were available. The hosted comparison against RC 2 passed its elapsed-time and peak-memory limits across five workflows and 100 measured fresh processes. Warm-ups are excluded from that count. [Exact-source software and environment receipts](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.3/VALIDATION.json) · [Additional workload measurements](rc3/receipts/rc3-resource-checks.json)

Seven Linux userspaces passed the source, portable and managed routes. They were Debian 13 slim, Ubuntu 24.04, Arch Linux base, Fedora 44, Rocky Linux 9, Alpine 3.23 and the extracted SystemRescue 13.03 release filesystem. The public receipt lists the image identities. The A-G13 unassisted novice trial and G5 workshop qualification remain open. Physical disks, controller and firmware behavior, and booted rescue media require bench evidence. [Support matrix](../SUPPORT_MATRIX.md) · [Terminal gallery](../TERMINAL_GALLERY.md)

## Independent public downloads

Every asset matched GitHub's size and SHA-256 metadata. The six entries in `SHA256SUMS` passed. A separate exact-commit build reproduced the source ZIP, portable pyz, Python sdist, wheel and delivery manifest byte for byte.

The freshly downloaded ZIP passed its CRC check and **4,649 extracted-package checks** on CPython 3.12.16. Its manifest verified **841 payload files**. Source, portable and managed installations each returned the release version and completed a synthetic SATA SSD inspection. Managed install preview, apply and uninstall passed in a temporary prefix. Building the downloaded sdist offline reproduced the wheel byte for byte. The downloaded wheel installed in a temporary virtual environment, completed its synthetic inspection and uninstalled. These checks completed on 5 December 2026 at 22:37:56 AEDT.

| Download | Bytes | SHA-256 |
| --- | ---: | --- |
| `DELIVERY_MANIFEST.json` | 2,253 | `ca0e93c580705ad1091a989b290e1a89ad318377c4a99ae54a9a08cd589724b2` |
| `DiskTest-0.9.0-rc.3-python.zip` | 36,458,414 | `732c5640164ecc55c0daf258125c9d666fa6749abf4f14df6eca2aab7b89411c` |
| `DiskTest-0.9.0-rc.3.pyz` | 994,708 | `8768c247a3abd526d427a0d86823f726551529d648bb804ee236595ee83c3d3b` |
| `SHA256SUMS` | 550 | `e43763caed06daf6d8546e4f816b8d91bee62bd6d2469c8538db9db0d3169afc` |
| `VALIDATION.json` | 4,243,843 | `dfeeb01a1b171fc7567ad83a60a144d59ac16fe7704ebda91403ef52d8421a9e` |
| `disktest-0.9.0rc3-py3-none-any.whl` | 1,017,681 | `0027298abad8c5b23c7ae98079cfbcd3b8e3b69ed0bd983ab119c4aa07ad1eb7` |
| `disktest-0.9.0rc3.tar.gz` | 266,507 | `3ab4a9c22a91b6eb341cc4bec6d00dbc7434e993b18cd937c382f63eeb417a3d` |

[Operator release notes](../RELEASE_0.9.0-rc.3.md) · [Installation](../INSTALLATION.md) · [Implementation and original findings](rc3/IMPLEMENTATION-WORK.md)
