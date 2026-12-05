# DiskTest 0.9.0 RC 2 — publication verification

**Published and independently verified on 4 December 2026 (AEDT).**
[DiskTest 0.9.0 RC 2](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.2)
was published at **23:04:56 AEDT**. The fresh public-download verification finished
at **23:06:41 AEDT**. This is the separately authorized software prerelease.

## Published source

| Identity | Verified value |
| --- | --- |
| Release title | DiskTest 0.9.0 RC 2 |
| Version / immutable tag | `0.9.0-rc.2` / `v0.9.0-rc.2` |
| Source commit | `78ca6ece36e40464babc7e9bd76958fb7a380866` |
| Source tree | `08d99026e6325acee0c879556c4582ece046b665` |
| Runtime SHA-256 | `13d0681c807627d29d5c6b451ff1ba04b4b43f02c069164e7301db27922b4feb` |
| Candidate branch | `release/disktest-0.9.0-rc.2`, at the same exact commit |
| Release state | Public, prerelease; exact requested title; notes match committed source |

The [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/47330083501)
completed successfully, including the combined evidence gate and immutable
publication. The public [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.2/VALIDATION.json)
binds the actual interpreter runs, native checks, package and source commit.

## Exact-source CI

| Actual interpreter | Passing methods | CLI scenarios | Extracted-package checks | Failures / errors / skips |
| --- | ---: | ---: | ---: | --- |
| CPython 3.8.18 | 1,778 | 43 | 4,328 | 0 / 0 / 0 |
| CPython 3.12.16 | 1,778 | 43 | 4,328 | 0 / 0 / 0 |
| CPython 3.15.2 | 1,778 | 43 | 4,328 | 0 / 0 / 0 |

Each suite records unchanged runtime, test and fixture bytes. Release CI also
completed **61 native disposable-file checks across 68 commands**, with no
unavailable native route. The local preparation receipt separately records 60
checks and its host's rejected io_uring setup; that local limitation was never
credited as a successful transfer.

The independent [output audit](receipts/rc2-output-audit/README.md) passed all
**172 actual CLI runs**: 43 scenarios at readable, normal, native and debug.
Core result facts were identical across all four modes. The regenerated
[terminal gallery](../TERMINAL_GALLERY.md) binds **75 PTY sessions, 181 images
and 566 prompt frames** to the exact current or explicitly pinned historical
source. This includes 74 RC2 sessions and one authentic 0.8.1 comparison.

## Public-download checks

The [fresh verification receipt](receipts/rc2-publication/publication-verification.json)
records new downloads from the official release URLs. All three asset sizes and
SHA-256 digests matched GitHub metadata. The downloaded checksum list binds
exactly the ZIP and validation attachment.

An independent build of the exact published commit reproduced the downloaded
ZIP byte for byte. The verifier revalidated all embedded interpreter receipts
against the exact source catalog and checked the published notes, tag, target,
archive CRC and bounded archive paths. A fresh extracted-package run passed
**4,328 checks**, covering **759 payload files**. All **six** installer smoke
commands passed in a disposable custom prefix, including installed version and
synthetic plan checks. No physical device or system/user installation was used.

| Public asset | Bytes | SHA-256 |
| --- | ---: | --- |
| `DiskTest-0.9.0-rc.2-python.zip` | 31,614,757 | `9779ed9d71df98cac1db44b65bfc2919f4d36a324d6bc8c4de16dd09704c988d` |
| `VALIDATION.json` | 3,839,357 | `a17a4ebd5b837092d71509afeea72786d52395dcd28198e90de85c4328479364` |
| `SHA256SUMS` | 179 | `58e3878f078fd477e301cb6234d927fed4fbc74c6cca73633210e7448d8ed948` |

The [retained verification bundle](receipts/rc2-publication/README.md) contains
the exact harness, fresh receipts/logs, member hashes and separate release-routing
observations. It complements the immutable public assets; it does not replace
their source identity or claim that CI suites were rerun during download review.

## Routing and recovery

Post-publication reads confirmed that the immutable tag and candidate branch
resolve to the published commit. `main` remains
`bb5dda89f516231fb27edff3dd56f7c3e63a52c2`, and latest stable remains **0.8.5**.
RC1 and Adaptive LSBLK 2.0.0 asset IDs, sizes and digests are unchanged.

Development and release preparation were recorded in 27 detailed commits on dev;
the following documentation commit records these fresh publication checks.
The release branch, tag and assets remain pinned. Any later runtime fix needs a
new candidate identity and fresh validation, rather than replacing RC2 assets.

**G5 remains open:** named physical-device/controller and unassisted-operator
qualification were not performed. Stable 0.9.0 promotion remains separate, with
the draft PR held for that work. See [RC2 recovery state](RC2-WORK.md) and
[qualification status](QUALIFICATION-STATUS.md).
