# DiskTest 0.9 candidate: verified publication

Verified on **4 December 2026 (AEDT)**. DiskTest **0.9.0-rc.1** and the independent **Adaptive LSBLK 2.0.0** distribution are published from commit `257e718aa019cae839d88c14adf098da449c8e70`, tree `ca0db26deec018fd2236ea23132e4496171a7b1a`. The interrupted development session's workflows finished successfully. This recovery checked their actual results, downloaded the public assets, and independently verified them; it did not repeat or relabel the earlier development runs.

## Published products

| Product | Public release | Published time | Source workflow |
| --- | --- | --- | --- |
| DiskTest software candidate | [0.9.0-rc.1](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.1) | 4 December 2026, 17:49:43 AEDT | [Candidate validation and publication](https://github.com/Julesc013/disktest/actions/runs/47283440728) |
| Independent Adaptive LSBLK distribution | [2.0.0, original runtime 2.0](https://github.com/Julesc013/disktest/releases/tag/adaptive-lsblk-v2.0.0) | 4 December 2026, 17:43:57 AEDT | [Companion qualification and publication](https://github.com/Julesc013/disktest/actions/runs/47283443932) |

Both tags resolve to the source commit above. DiskTest is explicitly a prerelease. Both product publishers used `make_latest=false`, and a fresh read of GitHub's latest-release endpoint confirmed **v0.8.5** remains latest. `main` remains at `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`. The two release branches retain their immutable publication source. Subsequent recovery/documentation commits on `dev` do not replace either release's source or assets.

The initial plan is preserved in [commit dc011761](https://github.com/Julesc013/disktest/commit/dc0117619f7166b33929b17ec4bb6906f1b13c5a). The candidate contains **55 commits after the 0.8.5 baseline**, including explicitly failing regression checkpoints and their later repairs. Historical failures remain recorded as failures.

## Exact candidate validation

The public [VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.1/VALIDATION.json) binds the exact commit, package, runtime, interpreter versions, complete method outcomes, fixtures and harnesses. Its runtime SHA-256 is `ce840803ca88d1757f99c7f19de1782fc64bf2d0396de3d81032a0d0a5d61d42`.

| Actual CPython version | Suite methods | Failures / errors / skips | Synthetic CLI scenarios | Extracted package checks |
| --- | ---: | --- | ---: | ---: |
| 3.8.18 | 1,755 passed | 0 / 0 / 0 | 43 passed | 3,821 passed |
| 3.12.16 | 1,755 passed | 0 / 0 / 0 | 43 passed | 3,821 passed |
| 3.15.2 | 1,755 passed | 0 / 0 / 0 | 43 passed | 3,821 passed |

Every suite records unchanged source/test/tool/fixture inputs and a complete unique outcome catalog. These are the same 1,755 methods exercised on three interpreters, not 5,265 distinct test methods. The package checks verify **674 payload files** and exercise eight safe runtime CLI paths per interpreter. Counts across suites, packages and traceability maps overlap.

The 3.12 publication job also passed **61 native checks across 68 command executions** on disposable regular files, with no unavailable prerequisite. The actual native executable hashes and outputs are retained in the validation attachment. The independent companion's [COMPANION_VALIDATION.json](https://github.com/Julesc013/disktest/releases/download/adaptive-lsblk-v2.0.0/COMPANION_VALIDATION.json) records **120/120 methods** on CPython **3.12.16**, zero failures/errors/skips and unchanged inputs.

The current terminal evidence contains **65 sessions, 157 images and 494 prompt frames**, including one authentic historical comparison. The [gallery guide](../TERMINAL_GALLERY.md) distinguishes captured behavior, automated checks and the scope of visual inspection. Screenshots and PTY tests are not unassisted operator qualification.

## Independent public-download checks

The [publication receipt](receipts/publication-verification.json), [fresh extracted-package receipt](receipts/public-download-package-verification.json), and [companion receipt](receipts/companion-publication-verification.json) retain the recovery verification.

The recovery downloaded all three DiskTest assets and all four companion assets from their public release URLs. Their byte lengths and SHA-256 values match GitHub's asset metadata. The selected exact-source publication preflight independently rebuilt the DiskTest ZIP and both companion archives, compared the downloaded bytes, and revalidated the embedded receipt catalogs and source identities. The downloaded checksum files contain exactly the corresponding product assets.

After CRC and path checks, the downloaded DiskTest ZIP was extracted into a new directory. A fresh CPython 3.12.16 execution of `tools/verify_release08.py` against that directory passed **3,821 checks**, including all 674 payload hashes, the source-bound suite receipt and the actual safe CLI paths. This is a new downloaded-package check; the three full suites above are the published CI runs.

A separate [downloaded-installer smoke check](receipts/public-download-install-smoke.json) exercised six actual commands in a fresh disposable custom prefix: preview, apply, installed version, installed synthetic SSD plan, uninstall preview and uninstall apply. All returned zero with empty stderr. Preview created no destination, the installed runtime matched the download, and uninstall removed the owned entry/runtime/product manifest. Exact outputs and hashes are retained, including an earlier audit-only capitalization assertion and its cleanup; no product defect was found. No shell startup or system/user installation was changed.

The independent companion check also verified every original member against the frozen identity catalog, the support package's payload manifest, and equality of the original ZIP to the archive supplied in the consolidated handoff. All **30 original members** and the original archive remain byte-exact. Installer support is packaged outside those original members.

| Public archive | Bytes | SHA-256 |
| --- | ---: | --- |
| [DiskTest-0.9.0-rc.1-python.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.1/DiskTest-0.9.0-rc.1-python.zip) | 28,154,150 | `ecdcf02fdf6260d3d593833d70988aa80c25083ff066c446942f3564bf4c6366` |
| [Adaptive-LSBLK-2.0.0-installer.zip](https://github.com/Julesc013/disktest/releases/download/adaptive-lsblk-v2.0.0/Adaptive-LSBLK-2.0.0-installer.zip) | 271,321 | `f2c7087baecc124f5d8b8036f136f924517b289a34411a3a35448b214a36b574` |
| [lsblk-auto-2.0.zip](https://github.com/Julesc013/disktest/releases/download/adaptive-lsblk-v2.0.0/lsblk-auto-2.0.zip) | 207,518 | `7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367` |

## Measured performance and limits

The publication workflow measured five fixed synthetic workflows against the exact 0.8.5 baseline, with five paired repetitions per source/case after warm-up. On that CI host, baseline median wall times were **0.191–0.249 seconds** and candidate medians were **0.234–0.316 seconds**. The per-case increases were **0.044–0.067 seconds**, or approximately **23–28%**. Median peak RSS increased by approximately **13.5–14.3 MiB**. The full raw samples, host and measurement definitions are in `VALIDATION.json`.

These measurements show added software startup/workflow overhead on that host. They do not show a speed improvement, disk throughput, or a bound for a workshop system. No performance threshold was imposed or retroactively invented. Earlier local profiles remain separate measurements from a different host/run.

## Remaining release boundary

**G1–G4 and candidate G6 are satisfied by the published software evidence and verified downloads. G5 remains open and unperformed.** No named physical-drive/controller qualification or unfamiliar-operator study was performed. The [qualification status](QUALIFICATION-STATUS.md) and [physical procedure](../PHYSICAL_QUALIFICATION.md) describe the required observations.

Stable 0.9.0 promotion therefore remains pending. Qualify the released candidate on authorized expendable media and record representative unassisted tasks; fix any demonstrated defects on `dev` and release a new candidate if required. Once the applicable external gates pass, prepare the stable version and notes, regenerate affected evidence, validate that exact source, and merge through the reviewed stable publication route. A changed version/source needs its own applicable validation; the current tag and assets must not be overwritten.

The existing open license decision and missing authentic 0.6.0/0.7.0 sources remain separate owner/source-recovery matters. No license grant, historical source, physical result or stable-release acceptance was invented to complete this candidate.
