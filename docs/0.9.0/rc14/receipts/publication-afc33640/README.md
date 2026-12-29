# DiskTest 0.9 RC18 public delivery

**G10 passed.** GitHub published [v0.9.0-rc.18](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.18) on 30 December 2026 at 03:53:01 AEDT as a prerelease. The public tag and main both resolved to [afc33640](https://github.com/Julesc013/disktest/commit/afc3364070cf15d91c1fee1544459ab5254437a6) at verification. [v0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) remained the latest stable release.

[Software review](../9d1b20da/README.md) · [Publisher receipt](candidate-publication.json) · [Fresh downloads](postpublication-verification.json) · [Independent check](g10-independent.json) · [Checks and measurements](delivery.json) · [Installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.18/docs/INSTALLATION.md)

## From review to download

1. Three reviewers approved nine decisions on [9d1b20da](https://github.com/Julesc013/disktest/commit/9d1b20da92f4d4b50e3e591ded12da8c68329fdd) after corrections. The [remaining changes](https://github.com/Julesc013/disktest/compare/9d1b20da92f4d4b50e3e591ded12da8c68329fdd...afc3364070cf15d91c1fee1544459ab5254437a6) added evidence, updated documentation and sealed the register. The separate RC17 comparison rerun recorded 1,368 tests, three local skips, 3,921.4 seconds, 187,356 KiB peak child RSS and 248,488 output bytes.
2. The sealed commit passed [publication preflight](https://github.com/Julesc013/disktest/actions/runs/52541651265) and all 31 jobs in [development verification](https://github.com/Julesc013/disktest/actions/runs/52541651115) before main advanced. The local rebuild matched all four software packages and the validation file byte for byte. Its Zstandard 1.5.7 version string accounts for the remaining manifest and checksum index differences from the hosted 1.6.0 build.
3. All 33 [candidate jobs](https://github.com/Julesc013/disktest/actions/runs/52554606312) passed on the same commit. The workflow reran 1,389 test methods on each of nine Python versions, verified 63 command-line reports and 144 Linux environment reports, checked 73 terminal pairs and ran 38 virtual boots. The four distributions and the delivery manifest matched the sealed development build. The validation record and checksum index identify the publication run.
4. A separate job downloaded all seven files anonymously and rebuilt and checked the distributions. The ZIP, portable, wheel and source formats each produced two expected PASS results and one expected STOP. The downloaded installer completed managed transitions from RC4, RC15, RC16 and RC17 with eight matched reports each.
5. The live asset IDs, byte counts and digests match the download receipt. All seven digests match the rehearsal for this publication. Separate checks before and after promotion matched the stable release, RC7 through RC17, their historical branch tips and the earlier RC17 branch. The [download record](postpublication-verification.json) also covers the RC5 preservation check. The [separate comparison](delivery.json) includes the RC17 row omitted from the original download record.

## Comparing versions

| Since | Commits through RC18 | What changed |
| --- | ---: | --- |
| [RC14](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.14...v0.9.0-rc.18) | 116 | The managed system command opens physical selection. Linux RPC and NFS control mounts are recognised. The following two rows describe the later changes. |
| [RC16](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.16...v0.9.0-rc.18) | 96 | Incomplete inspections keep detected names visible. Refusals identify the affected input and allow a fresh selection. The installer accepts explicit sources and supports recovery and rollback. |
| [RC17](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.17...v0.9.0-rc.18) | 36 | Initial inspection uses fewer full surveys. Approval repeats the current overwrite warning. Results distinguish samples, full-pass work, traffic, unfinished bytes and health changes. |

These ranges overlap and include tests, documentation and release work. See the [measurements and limitations](../9d1b20da/README.md#before-the-first-order) for the simulated inspection times and the one expired observation under the heaviest RC18 load.

## Published files

| Download | Bytes | SHA-256 |
| --- | ---: | --- |
| [DELIVERY_MANIFEST.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/DELIVERY_MANIFEST.json) | 9,615 | `de8ec3f9b75fb4ef9f6c3d14e46557d3efc08b9d53cf1a88dbb8e9f49b1422c2` |
| [DiskTest-0.9.0-rc.18-python.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/DiskTest-0.9.0-rc.18-python.zip) | 6,946,547 | `764d8eaceb70ca970ac586f11d5e5f581d2f69e13df91433800a55c7cabb2db5` |
| [DiskTest-0.9.0-rc.18.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/DiskTest-0.9.0-rc.18.pyz) | 342,470 | `70b2eab94b805626a96c62928fb0b41d72d54dab28a6fc4c18ad33b72e321e1f` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/SHA256SUMS) | 555 | `43d0a27418ec075a68181c15b7d49a11cc9e8416d50894764219d87675dcba64` |
| [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/VALIDATION.json) | 2,143,620 | `e3062ba7f00ae3e870ced938a0b3ed6daac1449fec92cbf125df3919b62e51c6` |
| [disktest-0.9.0rc18-py3-none-any.whl](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/disktest-0.9.0rc18-py3-none-any.whl) | 348,889 | `d569c3430b0cdbba087a2afd670e2955e5314914991f1482d977fe8c8c029f53` |
| [disktest-0.9.0rc18.tar.zst](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.18/disktest-0.9.0rc18.tar.zst) | 245,397 | `48f36bb1624d3115824f579a728fff6953ada52b8e47bd4ecbd9c13a857b775d` |

The checksum index covers the other six files. For the release decision, run `python3 -B tools/release_readiness.py --check` from a clean checkout of the [tag](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.18). This postpublication record changes tracked inputs on dev, where the development register is open.

## Scope

The original workshop station was unavailable. Testing used fictional orders, disposable images and virtual controllers. A late host observation can still prevent selection. Read and Extended SMART can overwrite sample blocks. Use only authorised disposable targets. [Physical, operator and company acceptance](../../../STABLE-ACCEPTANCE.md) remain open.
