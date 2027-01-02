# DiskTest 0.9.0 candidate qualification status

## RC28 public downloads

**3 January 2027 AEDT.** [RC28](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.28) is an evaluation release. [Reviewed source](https://github.com/Julesc013/disktest/commit/c72372e4a311b7440d0773cafea91c5ff0f0baac) passed [the direct software jobs](https://github.com/Julesc013/disktest/actions/runs/53339427195). The [sealed release](https://github.com/Julesc013/disktest/commit/861cc7975d6254663e3ca4faa8b50e2907cf9ff0) links [independent G1–G9 decisions](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/0.9.0/rc5/RELEASE-READINESS.json). [Publication](https://github.com/Julesc013/disktest/actions/runs/53341442079) repeated the checks. [G10](rc5/receipts/rc28/G10.txt) records the public download comparison.

Software trials used 217 checks per Python version, 188 per packaged form and an offline Linux guest. Inspect the six labelled terminal and test log pairs in the direct-guest console from the release run. The 100-column cases exercise both 4K SCSI and mounted USB. A warning about missing health means that measurement remains unknown. [Physical qualification](../PHYSICAL_QUALIFICATION.md) and [stable acceptance](STABLE-ACCEPTANCE.md) remain open.

## RC28 software review

Use the [release register](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/0.9.0/rc5/RELEASE-READINESS.json) at the exact tag for software decisions. The [offline guest](../../tests/engine/guest/exercise.py) compares the picker and direct requests on disposable emulated storage at five widths. Each full order requires actual GPT creation, an ext4 file comparison after remount, cleanup, confirmed transfer and assessment. It independently checks the saved 80-column test log against the diagnostic transcript. These are criteria for supervised evaluation. [Physical qualification](../PHYSICAL_QUALIFICATION.md) remains outstanding.

## RC27 software review

This is a supervised evaluation candidate. The [guest](../../tests/engine/guest/exercise.py) chooses actual numbers in three entries, checks H and live boot protection, changes the long operation and declines. A separate installed order must reach verified GPT and ext4 cleanup, full transfer and final assessment. [The software receipts](rc5/receipts/) bind decisions to their reviewed inputs. A checkout test count alone does not establish those results.

The [first picker run](https://github.com/Julesc013/disktest/actions/runs/53274279315) reached the guest completion marker and failed delivery verification because a required inspection and refusal message had been replaced. Keep both assertions and messages. Exclude that revision from promotion. Physical outcomes for the three pending Zero orders are unknown. No stable, operator or site approval is recorded here.

**Excluded review inputs.** [de852d5](https://github.com/Julesc013/disktest/commit/de852d5a4b6784ea8ea00ebef29f1da023684f3f) accepted a prefilled Start response on the plain terminal route and omitted a terminal test module in the curated source. [80f578a](https://github.com/Julesc013/disktest/commit/80f578acb41039ff53cd3d1a7039faf4fa0187ea) fixed those cases. An independent device review then reproduced a hidden live partition on both revisions when reading its sysfs marker failed. Do not qualify either revision. The [paired topology cases](../../tests/engine/test_picker.py) require the unknown observation to lose its number and prevent both destructive access and false cleanup credit. The [terminal controls](../../tests/engine/test_inline.py) require fresh consent even on small or plain terminals.

## RC27 public downloads

**2 January 2027 AEDT.** [RC27](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.27) is available for supervised evaluation. [G10](rc5/receipts/rc27/G10.txt) covers public delivery. The [release register](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.27/docs/0.9.0/rc5/RELEASE-READINESS.json) records the nine independent software decisions. The [development register](rc5/RELEASE-READINESS.json) is open for new work.

[Reviewed software](https://github.com/Julesc013/disktest/commit/adb951ef481ab964584ed1ae1b7668d4a7c35bd6) passed [six jobs](https://github.com/Julesc013/disktest/actions/runs/53276299963). See the [reproduction instructions and SHA-256 values](rc5/receipts/rc27/software-adb951ef.txt) and the independent [order](rc5/receipts/rc27/order-adb951ef.txt), [station](rc5/receipts/rc27/station-adb951ef.txt) and [delivery](rc5/receipts/rc27/delivery-adb951ef.txt) reviews. Only those records, their references and the register differ at [publication](https://github.com/Julesc013/disktest/commit/2ebffdf73d005d11477b6123fa1c772a55e2103c). [Development verification](https://github.com/Julesc013/disktest/actions/runs/53277130554), [preflight](https://github.com/Julesc013/disktest/actions/runs/53277130418) and the [release workflow](https://github.com/Julesc013/disktest/actions/runs/53277187692) passed. The tag and candidate branch have the same commit. Main stayed at the RC26 commit. A comparison of `git ls-remote --refs --tags origin` before and after publication showed all 48 existing tags unchanged and only the new RC27 tag added.

The release jobs ran 200 tests on each of Python 3.11–3.14 and 171 per distribution. The emulated Linux station exercised the real kernel and native tools on private backing files. It checked the numbered picker, hidden boot device, installed order, GPT and ext4 cleanup, concurrent controller activity, interruptions and failures. The publisher fetched the public files into a clean directory, compared all four assets, exercised the installed command and removed that copy. The [engineering record](../WORK_0.9.0.md#2-january-2027--rc27-implementation) covers the second rebuild and fresh installation checks.

[Physical evidence](../PHYSICAL_QUALIFICATION.md), operator acceptance and [G11](STABLE-ACCEPTANCE.md) remain open. No real drive, workshop timeline or production deployment is qualified by this release.

## RC26 software review

**1 January 2027 AEDT.** [RC26](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.26) is available for supervised trials. Use the [field controls](rc14/ACCEPTANCE.md#rc26-field-controls) for the order and [S01–S20](rc14/ACCEPTANCE.md#setup-acceptance) for distribution. The [published register](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.26/docs/0.9.0/rc5/RELEASE-READINESS.json) binds this revision. The [development register](rc5/RELEASE-READINESS.json) is open for future changes. Software review, owner approval, public delivery and physical acceptance are separate decisions.

**Revisions excluded from promotion.** The [first guest](https://github.com/Julesc013/disktest/actions/runs/52991797943) exposed a retry timing error after partial progress. [371f70fe](https://github.com/Julesc013/disktest/actions/runs/52992420991) corrected the error. All six [343eaafa jobs](https://github.com/Julesc013/disktest/actions/runs/52993853362) passed, including a complete installed synthetic order. Independent review still found control dispatch during revalidation, incomplete EFI matching, inconsistent health interpretation, diagnostic blind spots, package identity and repair defects. The [engineering record](../WORK_0.9.0.md#1-january-2027--rc26-field-corrections) describes the additional controls. Do not use these earlier artifacts for release.

**Second review.** [2a6d0fcf](https://github.com/Julesc013/disktest/commit/2a6d0fcf0cdbfddc0120d12120b7ff11c628a5fa) is also excluded. The G1 reviewer reordered a final observation and removed sample work from copies of successful records. The offline index still printed recorded PASS. The correction pairs sample write, target flush and readback within the operation and checks settlement before final health. The G9 reviewer also identified staging text that contradicted an unverified package. The new wording keeps staging separate from provenance and the operator guide names the tested Python range.

**Third review.** All six [f2b9b81f jobs](https://github.com/Julesc013/disktest/actions/runs/52997610321) passed. The independent setup reviewer then reproduced a fresh-prefix refusal with a common 0002 creation mask. The installer created writable directories that failed its own subsequent inspection. This input is excluded. S15 now pairs creation under 0002 with a pre-existing writable directory that must remain unchanged and blocked.

**Fourth review.** [c4b416ed](https://github.com/Julesc013/disktest/commit/c4b416ede00eea30ddbb49dd5a5a661bb7396d13) passed all nine software reviews. After [recording that evidence](https://github.com/Julesc013/disktest/commit/1c5a59fc6d201ee592f57b891a997ee772dfa501), a Python 3.13.5 run under a 0002 creation mask exposed two test fixtures that made group-writable prefixes for cases intended to test trusted siblings. The installer refused both correctly. The new fixtures create trusted directories explicitly. The adverse 0775 case still requires refusal. The Python 3.13 job now uses 0002. The direct workflow also updates its artifact uploader. Repeat independent review because the source ZIP includes the tests. The earlier decisions apply only to their original input.

**Forward update rehearsal.** The [earlier development input](https://github.com/Julesc013/disktest/commit/6d4e5cca721c9a806d171c3c76d7313107e9e0d4) is excluded. A synthetic newer release added a module loaded on demand. The older provider refused the new portable inventory but silently omitted the module from source inputs. The installed version command succeeded and the new command failed. A [first correction](https://github.com/Julesc013/disktest/commit/ad3a57cf84e6c232c045e4340fe5cc1e0a5b0ab6) caught Python modules. The independent delivery reviewer reproduced the same omission for a data file in a ZIP. S07 now exercises code and data in both package directories, from a checkout and a one-root ZIP. An incompatible input must leave the active pair untouched. Follow the [new media route](../INSTALLATION.md) for a different layout and retest the feature itself.

**What remains external.** The [guest](../../tests/engine/guest/exercise.py) uses emulated controllers and private backing files. Its command, kernel, failure and concurrency evidence cannot establish physical firmware compatibility. B15 is the [proposed picker comparison](rc14/ACCEPTANCE.md#rc27-proposed-comparison). G11 and A32 need [station evidence](../PHYSICAL_QUALIFICATION.md) and [stable acceptance](STABLE-ACCEPTANCE.md). The three anticipated HDD Zero records have not been evaluated. A recorded PASS alone cannot close the long write.

## RC26 public downloads

The [first publication attempt](https://github.com/Julesc013/disktest/actions/runs/53065938781) stopped before tag creation. All six application jobs had passed but the shared publisher still required an older feature branch convention. The [failing comparison](https://github.com/Julesc013/disktest/commit/a6f8ccb2f7dc5410a82be5cc42ec685217f0ecd6) used the direct release metadata with a simulated service. The correction adds only RC26 to the main route and checks the branch on every preparation. The three packages and checksums remained identical to [the earlier software build](rc5/receipts/rc26/software-7725bc35.txt).

[Reviewed source](https://github.com/Julesc013/disktest/commit/3c9c5f8962edb77e2398510246773caa896f5499) passed the [application matrix](https://github.com/Julesc013/disktest/actions/runs/53067119048). Review the [additional tests](rc5/receipts/rc26/software-3c9c5f89.txt) and independent [order](rc5/receipts/rc26/order-3c9c5f89.txt), [station](rc5/receipts/rc26/station-3c9c5f89.txt) and [delivery](rc5/receipts/rc26/delivery-3c9c5f89.txt) decisions. The [release commit](https://github.com/Julesc013/disktest/commit/54b0ff2f84d6f84e448dd512ce0fa3e187f64df6) includes those records and passed [verification](https://github.com/Julesc013/disktest/actions/runs/53068256054) and [preflight](https://github.com/Julesc013/disktest/actions/runs/53068256046).

Before advancing main we invoked the direct publisher with the complete register, actual files and a simulated GitHub repository. It refused a wrong branch, changed main revision, conflicting tag and changed asset digest. A fresh draft completed, a second call created no new commands and a partial draft resumed. The [commit archive](https://github.com/Julesc013/disktest/archive/54b0ff2f84d6f84e448dd512ce0fa3e187f64df6.zip) resolved to the same PYZ and rebuilt all three files in a temporary directory.

After [publication](https://github.com/Julesc013/disktest/actions/runs/53069040461) the independent [download review](rc5/receipts/rc26/G10.txt) checked the actual [RC26 files](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.26). The [prior public inventory](rc5/receipts/rc26/prior-public.json) records the comparison baseline. A separate clean download of the three distributions matched all reviewed bytes. Each installed at its own temporary prefix, passed a smoke check and comparison, refused a deliberately wrong expected digest and uninstalled. The [automatic source ZIP](https://github.com/Julesc013/disktest/archive/refs/tags/v0.9.0-rc.26.zip) identified the release commit, launched without Git, resolved to the same payload and rebuilt all three files. We also repeated the [228 file-backed cases](../WORK_0.9.0.md#1-january-2027--rc27-design-checks) using the public PYZ. The 133 approved and 95 inspection or refusal routes matched the earlier counts. The earlier timing record is separate from those counts.

Keep these post-publication records on dev. They do not change the tag, authorise a future candidate or close physical qualification.

## RC25 software review

**31 December 2026 AEDT.** This candidate tests the [direct Linux order](../../README.md) from the source ZIP and PYZ. The [review questions](#rc24-software-review) continue to apply to each new input. A prior decision or a passing development run cannot qualify a later revision. The [register](rc5/RELEASE-READINESS.json) at the exact release tag binds the independent decisions. Development uses an open register until review has finished.

[B01–B14](rc14/ACCEPTANCE.md#restart-examples) cover one typed target, use, health, authority, effects, settlement, delivery and operational limits. The [offline guest](../../tests/engine/guest/exercise.py) requires 27 independent order records, two interrupted orders within that set, eight concurrent synthetic SAS jobs, a separate group of eleven, real command execution and protected or changed-use controls. The [packaging check](../../tools/direct_publish.py) compares the guest archives against a clean build and rejects missing, duplicate or short SAS results.

**Rejected input.** [7eabe3ae](https://github.com/Julesc013/disktest/commit/7eabe3aee2bc727ab674df749babc29465724d71) passed the [software jobs](https://github.com/Julesc013/disktest/actions/runs/52813948564). The [independent station review](rc5/receipts/rc25/station-7eabe3ae.txt) found unmount and Resume races. The [reproductions and disposition](rc5/receipts/rc25/rejected-7eabe3ae.txt) also document grading and terminal evidence failures. Do not publish that revision. The repaired cases cover competing writers, mount identity, interrupted prompts, final End, cross-page thresholds and disputed counters.

**Second rejected input.** [3e0f6d2d](https://github.com/Julesc013/disktest/commit/3e0f6d2da129c89fd3114e97304880cc5a5a38b5) passed all six [CI jobs](https://github.com/Julesc013/disktest/actions/runs/52816410766). The [order review](rc5/receipts/rc25/order-3e0f6d2d.txt), [delivery review](rc5/receipts/rc25/delivery-3e0f6d2d.txt) and [cleanup reproduction](rc5/receipts/rc25/rejected-3e0f6d2d.txt) prevented publication. Recheck both stages of each GPT change, requested exports on cancelled orders, progress diagnostics and order-independent interpretation of repeated health values.

**Third rejected input.** [063fc59f](https://github.com/Julesc013/disktest/commit/063fc59f061b0943631180b3814db23b5061098c) passed the [guest and file jobs](https://github.com/Julesc013/disktest/actions/runs/52817657295) and [delivery review](rc5/receipts/rc25/delivery-063fc59f.txt). The [order review](rc5/receipts/rc25/order-063fc59f.txt) found that nested JSON values could compare equal despite carrying different types. The [station review](rc5/receipts/rc25/station-063fc59f.txt) reproduced a new filesystem signature under an unchanged partition table and a changed mount at a familiar path. The revised controls check both GPT regions, the signature area and the exact private mount through release. No earlier decision carries forward.

B15, G11 and A32 remain open. There is no numbered picker, managed installation, migration, physical validation or stable approval in this candidate. The [first bench protocol](../PHYSICAL_QUALIFICATION.md) requires one independently identified disposable target, a read-only inspection and a declined review before any locally authorised order.

## RC25 public downloads

**31 December 2026 AEDT.** [DiskTest 0.9 RC25](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.25) is a prerelease for supervised use on a dedicated station. [Exact release](https://github.com/Julesc013/disktest/commit/ecbe45493d3aac892c8764345a51524c28f0d44c) · [Independent decisions at the release tag](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.25/docs/0.9.0/rc5/RELEASE-READINESS.json) · [Public download verification](https://github.com/Julesc013/disktest/actions/runs/52821720537/job/163511144155) · [Independent G10 review](rc5/receipts/rc25/G10.txt).

The fourth [review input](https://github.com/Julesc013/disktest/actions/runs/52818840841) passed [order](rc5/receipts/rc25/order-a6121f1b.txt), [station](rc5/receipts/rc25/station-a6121f1b.txt) and [delivery](rc5/receipts/rc25/delivery-a6121f1b.txt) review. The seal adds only those reports, nine decisions and the register. [Development checks](https://github.com/Julesc013/disktest/actions/runs/52820501366), [preflight](https://github.com/Julesc013/disktest/actions/runs/52820501152) and the [publication workflow](https://github.com/Julesc013/disktest/actions/runs/52821720537) passed on that seal. Each publication suite on Python 3.11–3.14 recorded 127 passes and one B15 menu skip.

| Public asset | Bytes | SHA-256 |
| --- | ---: | --- |
| [DiskTest-0.9.0-rc.25-source.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.25/DiskTest-0.9.0-rc.25-source.zip) | 103,170 | `fd7cf4e78d6ec67261d2610c1e13fc2d010def1f7fa9d0e1b84e3ca28477573c` |
| [DiskTest-0.9.0-rc.25.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.25/DiskTest-0.9.0-rc.25.pyz) | 96,606 | `18353c6da92b63bf306485867e11074c0884e8159d6f23a4afeba2b5f827bdd4` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.25/SHA256SUMS) | 189 | `3c76c164e0766548779156dfc0ab54afdacd819eacfe82428326a34e8fbbe468` |

The three release assets downloaded separately through GitHub’s release page matched the build byte for byte. The [automatic source ZIP](https://github.com/Julesc013/disktest/archive/refs/tags/v0.9.0-rc.25.zip) also contained identical copies of all 16 files from the runnable ZIP. Across those two extracted trees and the PYZ, 48 data-free launch checks passed with Python 3.12 and 3.13, with and without `-IBS`, from an unrelated directory. Each combination checked version, help, empty input at inspection and empty input at ordinary startup. Neither blank response reached Start. This checks direct downloads and entry points, without touching a physical disk.

The [offline guest](https://github.com/Julesc013/disktest/actions/runs/52821720537/job/163508878675) checked both archive hashes. Its 27 assessed orders include two interruptions, eight overlapping orders on one emulated SAS controller and eleven jobs with one deliberately slow peer. The eight SAS orders accounted for 1,077,936,128 confirmed long bytes. Inspection, declined Start, active swap, a busy mount, a competing writer, alias contention and changed mounts were checked separately. Filesystem checks verified 16 file comparisons across remounts. A station snapshot cannot exclude another actor between observations. Disable automounters, exclude other writers and keep the station dedicated.

The [prior inventory](rc5/receipts/rc25/prior-public.json) covers 41 earlier releases and 207 asset entries. Their recorded GitHub identities, digests and sizes were unchanged. Stable remained v0.8.5. Development reopens the register after publication. Use the tagged register for RC25. Hardware behaviour, unattended testing, G11 and A32 remain unqualified.

### RC25 post-publication checks

The checks below use the same RC25 archive bytes as the public release. The additional tests and the [local event index](../../tools/order_index.py) belong to the development checkout. They do not change the downloaded program or qualify a physical workstation.

**First operator action.** [The complete no-argument run](https://github.com/Julesc013/disktest/actions/runs/52826991383/job/163526778700) entered an absolute path at the source prompt and typed eight distinct kernel names into eight portable sessions on one emulated SAS controller. It checked the target and proposed HDD mode before each Start. The eight sessions overlapped, compared the remounted files and verified all 1,077,936,128 long bytes against the actual zeroed devices. The [event reader](../DIAGNOSTICS_AND_LIMITS.md#find-a-stop-without-sending-a-log) indexed 45 guest sessions. The 29 assessments comprised 26 complete passes, two limited passes and one unresolved read error. Inspections and pre-assessment stops account for the remaining 16 sessions.

**Package origin.** The [expanded checks](https://github.com/Julesc013/disktest/actions/runs/52826991383) at [11302ed9](https://github.com/Julesc013/disktest/commit/11302ed9765578833bc51fc7795d852e178da556) passed 138 checks per Python version from 3.11 to 3.14, with B15 as the only skip. Each [archive replay](https://github.com/Julesc013/disktest/actions/runs/52826991383/job/163526777746) passed 132 checks plus the B15 skip, using 13 application modules from the checked archive. The six checkout-specific cases stay in the full suite. Replays against the browser downloads also passed. See [reproduction commands](../../tests/engine/README.md#test-the-downloaded-program).

[Return test](https://github.com/Julesc013/disktest/actions/runs/52825065873/job/163520228530) · [Injected read error and control orders](https://github.com/Julesc013/disktest/actions/runs/52825543316/job/163521869264). The latter guest includes the 25 original devices and a separate 32 MiB SCSI image. Linux returned EIO at 8 MiB before the order and successfully read the start and centre. All four orders below verified a sample and disclosed missing health data. These byte counts came from that run. Scheduling can change the interruption boundary.

| Operator action or event | Confirmed long bytes | Remaining bytes | Recorded drive result | Order |
| --- | ---: | ---: | --- | --- |
| End during read | 25,165,824 | 142,606,336 | PASS with limited coverage | Incomplete |
| Skip, return, Skip again | 50,331,648 | 117,440,512 | PASS with limited coverage | Incomplete |
| Skip, return, Resume | 167,772,160 | 0 | PASS | Complete |
| Read error, same fault on retry, End | 8,388,608 | 25,165,824 | Insufficient evidence | Incomplete |

In the completed return, the kernel trace showed a 25,165,824-byte prefix, a seek to that same position and a 142,606,336-byte remainder on the same device and descriptor. [The checker](../../tests/engine/guest/trace_guard.py) rejects gaps, overlap and joining different processes. The error case ran two real dd commands. The retry began at 8,388,608 and credited no additional bytes. DiskTest attempted to collect health after each failed attempt and again on End. A verified sample cannot clear an unresolved transfer error. The injected error came from the emulated block device. The cause of a real station error still requires diagnosis.

**Terminal check.** A separate local run loaded each public package in isolation with [file-backed device observations](../../tests/engine/bench.py), terminal echo and GNU dd. At 40, 80 and 132 columns with colour enabled and disabled, it declined, approved or edited then approved a named order. All 36 sessions matched durable terminal text to the human file and diagnostic human lines after removing style and transient carriage-return updates. Each declined 2,097,664-byte file stayed unchanged. Each approved zero order left exactly that many zero bytes. Two more 36-session runs varied `TERM=dumb` and the empty or nonempty value of `NO_COLOR`. All 108 sessions preserved the lines. This checks terminal output. Visual fit still depends on the actual terminal emulator.

**Adverse health and refusal controls.** A separate file-backed exercise crossed both downloaded runtimes, Read and Zero, and synthetic ATA, SCSI and NVMe observations. Each combination used nine cases. Across 108 cases, 24 orders passed with normal or explicitly unavailable telemetry, 12 returned FAIL for adverse health, 24 withheld a grade for unresolved evidence or changed identity and 48 did no preparation on inspection, refusal, live system storage or active swap. The assessment, long coverage and actual file contents were checked separately. The index located each recorded result or its absence. The responses here were constructed test data. Real firmware behaviour on the workshop station remains open.

## RC24 public downloads

**31 December 2026 AEDT.** [DiskTest 0.9 RC24](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.24) is a prerelease for supervised evaluation on a dedicated station. [Exact source](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.24) · [Release decisions](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.24/docs/0.9.0/rc5/RELEASE-READINESS.json) · [Candidate workflow](https://github.com/Julesc013/disktest/actions/runs/52775972945) · [Public delivery and independent G10](rc5/receipts/rc24/G10.txt).

The third review at [437fd73a](https://github.com/Julesc013/disktest/actions/runs/52774601330) passed [order and output](rc5/receipts/rc24/order-437fd73a.txt), [station](rc5/receipts/rc24/station-437fd73a.txt) and [delivery](rc5/receipts/rc24/delivery-437fd73a.txt). The [sealed revision](https://github.com/Julesc013/disktest/commit/11a9d4fa8cb56a92d3f567bf3351ef6c3ed2b693) adds only those decisions, their evidence and the register. Both [development qualification](https://github.com/Julesc013/disktest/actions/runs/52775436622) and [publication](https://github.com/Julesc013/disktest/actions/runs/52775972945) reproduced the payload. On each Python version from 3.11 through 3.14 the release suite recorded 74 passes and one planned B15 menu skip. The guest exercised real kernel operations on emulated SCSI devices only. G11, A32 and the [first supervised physical evaluation](../PHYSICAL_QUALIFICATION.md) remain open.

| Public asset | Bytes | SHA-256 |
| --- | ---: | --- |
| [DiskTest-0.9.0-rc.24-source.zip](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.24/DiskTest-0.9.0-rc.24-source.zip) | 87,637 | `43df5037504d14767da631a50cece7f5890855f252a630f6e110c562aa901c65` |
| [DiskTest-0.9.0-rc.24.pyz](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.24/DiskTest-0.9.0-rc.24.pyz) | 81,816 | `913cde1b59aecf7470796ff0b706afa9ab81c7da82e9591afe94982ebb2b6c07` |
| [SHA256SUMS](https://github.com/Julesc013/disktest/releases/download/v0.9.0-rc.24/SHA256SUMS) | 189 | `230892b4e59c33cf2e5fd0b231be86852bac4bc92ac05fe51e4b0ddaa4f93898` |

GitHub reported `immutable=false`. These hashes describe the public files at verification time. Each row of the [earlier inventory](rc5/receipts/rc24/prior-public.json) gives tag, release ID, prerelease flag and a list of asset names, IDs, digests and lengths. The prior 39 published releases retained the same IDs and prerelease status. All 202 earlier assets retained the same names, IDs, lengths and GitHub-reported digests. A [separate companion release](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.1.0) appeared during the development window on its own source. The latest stable DiskTest release remained [0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). This comparison used metadata for older releases. The candidate workflow freshly downloaded and compared the three RC24 files. The open register on `dev` is deliberate. The tag retains the sealed register for the exact published input.

## Post-release controller checks

The [first mixed boot](https://github.com/Julesc013/disktest/actions/runs/52777699892/job/163358321019) stopped before DiskTest started. Linux had enumerated the original SCSI devices and three additional controllers. The expected 132 MiB SAS member was missing. The [revised test](https://github.com/Julesc013/disktest/commit/6454afc34afab5e9c39520f3cd8a50e9438809fb) gave the emulated target an explicit WWN, ID and LUN, allowed more enumeration time and collected driver diagnostics. The experiment did not isolate which change resolved the missing unit.

[The next offline guest](https://github.com/Julesc013/disktest/actions/runs/52778113336/job/163359731064) recorded Fusion MPT SAS driver attachment, including PHY 0, and verified driver ancestry for all four paths. The PYZ and ZIP hashes matched the published files above. It ran the unmodified PYZ on each extra path with a full 64 MiB temporary GPT partition, ext4 file write, flush, unmount, remount, comparison, independent removal check, long operation and final assessment. The harness reads driver assignments from sysfs and allows Linux device letters to vary. All four orders finished with Drive PASS and Order Complete.

| Emulated Linux path | Long operation and confirmed bytes | Evidence reported by the guest |
| --- | ---: | --- |
| SAS1068 via `mptsas` | Zero · 138,412,032 | No initial or final health. Explicit Continue and missing-health warnings. |
| SATA via `ahci` | Zero · 142,606,336 | SMART status present. Missing pending and offline uncorrectable counts disclosed. |
| USB via `usb-storage` | Zero · 146,800,640 | Inspection left `/media/USB` mounted. Start listed and released it. Explicit Continue and missing-health warnings. |
| NVMe via `nvme` | Read · 150,994,944 | SMART status and controller counters returned. The destructive write sample stayed visible after the long read. |

### Eight overlapping SAS orders

[The 25-device guest](https://github.com/Julesc013/disktest/actions/runs/52779041768/job/163362912042) exercised [the same RC24 application](https://github.com/Julesc013/disktest/compare/11a9d4fa8cb56a92d3f567bf3351ef6c3ed2b693...14e8ae5a086281601bd24ad0dbd62329b42cdc12) on 14 virtio-scsi devices, eight SAS targets on one emulated LSI SAS1068, one SATA disk, one USB mass-storage disk and one NVMe namespace. The [selected console output](rc5/receipts/rc24/eight-sas.txt) records the matching archive hashes, PHY 0 through 7 on that HBA and per-order receipts. A PHY number alone cannot establish left-to-right bay order in a real chassis.

The [independent harness](https://github.com/Julesc013/disktest/blob/14e8ae5a086281601bd24ad0dbd62329b42cdc12/tests/engine/guest/exercise.py) placed a nonzero marker near each disk's end, beyond the sample and temporary filesystem. Eight distinct sudo sessions started Zero. All eight were active at the sample stage. Every order completed a remounted-file comparison, verified GPT and temporary partition removal, accounted for the entire target and retained a distinct transcript and diagnostics. The harness read and checked all 1,077,936,128 bytes across seven 128 MiB disks and one 132 MiB disk. Every initial and final SAS health observation reported missing telemetry. All eight explicitly continued and returned PASS with warnings. This establishes functional I/O for these emulated units. It cannot establish a real controller's handling of media errors, usable SMART counters or power loss.

The same run exercised long Skip twice, End, a busy mount, a second path to an already held device and a separate group where ten jobs completed before a throttled eleventh. The four Python lanes each ran 78 checks with B15 as the only skip. No application or launcher file changed after the release.

These are software observations under QEMU with isolated file-backed storage. The guest checks the entire zeroed extent for Zero. For Read it checks the retained sample and the confirmed byte receipt. A read receipt cannot certify full readback comparison or erasure. Values generated by an emulator do not qualify real firmware. The fixture coverage of other transports remains separate.

## RC24 software review

**31 December 2026 AEDT.** Direct orders from the offline source ZIP, a tagged checkout or a PYZ are the candidate scope. The former selector, upgrade and installer lifecycle, wheel, self-tests, previous settings and other interfaces are outside this release. Preserved historical results are evidence about the releases that produced them. They confer no acceptance on the direct application. The [implementation record](../WORK_0.9.0.md#31-december-2026--direct-linux-order) identifies the first successful journeys, failures and subsequent corrections.

[The six-job run at 311b582f](https://github.com/Julesc013/disktest/actions/runs/52770662441) is a development specimen. [The active qualification workflow](../../.github/workflows/direct-order.yml) reruns the matrix on each candidate input. The [release register](rc5/RELEASE-READINESS.json) must contain independent passed reviews before publishing. Its receipt hashes identify the exact source and scope. An open or stale register cannot authorise a new release.

**Rejected first freeze.** [83cda896](https://github.com/Julesc013/disktest/actions/runs/52772391940) completed all six hosted jobs. Independent [station review](rc5/receipts/rc24/station-83cda896.txt) rejected G4 because a later competing writer escaped a check. [Order review](rc5/receipts/rc24/order-83cda896.txt) rejected G1, G2 and G5 because a log failure could precede a write, a native error could disappear from the human transcript and a simultaneous End could conceal a failed transfer. [Distribution review](rc5/receipts/rc24/delivery-83cda896.txt) covered only that first input. The [red cases](https://github.com/Julesc013/disktest/commit/b107e586ee5b6559f3a6aec4a1c6b5c1331872ba) reproduce the failures. The corrected source requires independent decisions again.

**Rejected second freeze.** [40efdc57](https://github.com/Julesc013/disktest/actions/runs/52773337983) passed six hosted jobs and resolved the earlier failures. [Station](rc5/receipts/rc24/station-40efdc57.txt) and [distribution](rc5/receipts/rc24/delivery-40efdc57.txt) passed their checks. The [order review](rc5/receipts/rc24/order-40efdc57.txt) rejected G1. A terminal echo could precede the control prompt in the saved log, and the human log could miss the diagnostic failure warning. The [regressions](https://github.com/Julesc013/disktest/commit/1b63722de790c3899e6d544728bbc668d4235b9d) also cover a closed input stream at Start. The next revision records the question before the answer, retains an unanswered prompt and tells both surviving human outputs when diagnostic storage fails.

| Gate | RC24 question | Primary reproduction |
| --- | --- | --- |
| G1 · events and output | Are command, native reply, displayed result and durable evidence consistent, including delivery faults? | B05/B12, output and command controls, guest terminal |
| G2 · request and data | Do reference, order, reviewed mode, health, rules, edits and missing evidence have the specified consequences? | B01/B05/B06/B11, intake and known-answer cases |
| G3 · selection | Is direct inspection independent of a complete menu scan, with actual system, swap, use and identity protections? | B01–B04, Linux topology twins and boot, busy, swap and alias guest cases |
| G4 · operation and custody | Is each effect scoped, bound, accounted for and settled before a conflicting operation? | B04/B07/B08/B10/B13, real dd, GPT and ext4, adverse controls and guest trace |
| G5 · interface | Do approval, refusal, both Skips, End, control races and the final result remain visible and correct? | B06/B09/B11/B12, PTY controls and guest |
| G6 · delivery | Are both distributions self-contained, byte-reproduced and bound to the release? | B14, package test, independent rebuild, guest hashes, immutable publication transaction |
| G7 · compatibility | Is support restricted to the interpreters and operating environments actually exercised? | B01/B14, Python 3.11 through 3.14, Ubuntu hosted checks and offline Debian 13 guest |
| G8 · integration and cost | Can a complete order, rejected case, interruptions and parallel peers be distinguished on observed effects? | B01–B14, timed suite, eleven separate guest orders and adverse observations |
| G9 · operator evidence | Do instructions, transcript and limits reflect the actual product? | Current [guide](../../README.md), [sample](../TERMINAL_GALLERY.md), [station evaluation](../PHYSICAL_QUALIFICATION.md) and release body |

**Separate decisions.** G10 checks the actual public downloads after publication. G11 and A32 remain open. No operator, company, real drive or HBA acceptance is established here. Missing SMART evidence in the guest exercised an explicit Continue and warnings. Actual firmware attribution, a known failing physical drive, real contention, coverage across every adapter and overnight behaviour remain field work. The [B15 picker](rc14/ACCEPTANCE.md#restart-examples) stays deferred. Design examples and historical suites include more behaviours than this CLI candidate implements.

## RC20 public downloads

[RC20](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.20) passed the [33-job candidate workflow](https://github.com/Julesc013/disktest/actions/runs/52640440868) at [d32136ae](https://github.com/Julesc013/disktest/commit/d32136ae2fc656fc0ad548ba07356a4fcaa459a0). The [public verification and independent G10 decision](rc14/receipts/publication-d32136ae/README.md) cover all seven files. The interactive repeat includes an edited RC15 to RC20 upgrade. Physical, technician and stable acceptance remain open.

## RC20 software review

The [first review and recheck](rc14/receipts/69ef74f5/README.md) cover launch, installer ownership, changed predecessors, control delivery and partial failure. The [development workflow](https://github.com/Julesc013/disktest/actions/runs/52634201188) checks the frozen source before the sealed prerelease workflow repeats qualification. The temporary route was exercised with substituted administrator approval and a real pseudo-terminal. It has no physical qualification. The [existing station requirements](../INSTALLATION.md#workshop-station-checklist) still apply.

## RC19 software review

The [RC19 test scope](rc14/HANDOFF.md#rc19-verification) covers selection through closing health, interrupted settings, running controls, package launch and upgrades. Local checks use simulated stations, pseudo-terminals and disposable files. Hosted tests include isolated Linux guests. The [work queue](../../TODO.md#next-action) tracks decisions and publication. No physical drive, station or controller has been qualified by this work.

## RC18 delivery verified

[RC18](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.18) passed the [33-job release workflow](https://github.com/Julesc013/disktest/actions/runs/52554606312) and [public verification](rc14/receipts/publication-afc33640/README.md) on `afc33640`. Reproduce the sealed readiness check at the published tag. G11 remains open.

## DiskTest 0.9 RC18 · 30 December 2026 AEDT

The [reviewed source](rc14/receipts/9d1b20da/README.md) passed all nine prerelease checks and [hosted qualification](https://github.com/Julesc013/disktest/actions/runs/52528427770). After publication the candidate workflow checks the public downloads separately. Hardware, company and stable acceptance remain open.

## DiskTest 0.9 RC18 · Review scope

Use the [active queue](../../TODO.md#next-action) and [engineering record](../WORK_0.9.0.md#29-december-2026-aedt--rc18-engineering) for the software checks. RC18 requires fresh decisions and its own published-download check. The [RC17 release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.17) completed [verification](https://github.com/Julesc013/disktest/actions/runs/52507361982). No physical workshop result is implied.

## DiskTest 0.9 RC17 · 29 December 2026 AEDT

The [final RC17 application review](rc14/receipts/8a116fe7/README.md) covers 8a116fe7, including the revised installer, direct commands and scan evidence. The [31-job check](https://github.com/Julesc013/disktest/actions/runs/52493339634) completed on that revision. Physical qualification remains open.

[The first RC17 publication](https://github.com/Julesc013/disktest/actions/runs/52480631866) stopped at a diagnostic close test without tagging. The [additional installer and diagnostic changes](../WORK_0.9.0.md#29-december-2026-aedt--integration-before-the-rc17-tag) require a new review and an exact promotion from main. The following results describe the initial input only.

[Independent review](rc14/receipts/8a039609/README.md) passed for the [application](https://github.com/Julesc013/disktest/commit/8a0396090a5426e46d76c689e07a4929e44c2410). The [31 hosted jobs](https://github.com/Julesc013/disktest/actions/runs/52469771836) passed. The installed orders now run with RPC mounts and a service with an empty restricted mount table. Two separate eight-terminal batches verified full work, sample-based grades with partial coverage and an adverse media trend. The [measurements](rc14/receipts/8a039609/verification.json) explain the local encoder difference and three locally skipped ext4 tests.

The original station input is unknown. A new scan preserves available names when an unresolved host check blocks work. The [connection limits](../SUPPORT_MATRIX.md) and [load measurements](rc14/receipts/8a039609/station.md#what-can-still-be-slow) matter. Physical, operator and company qualification remain open.

[RC16 public delivery](rc14/receipts/publication-eb4113e0/README.md) passed its own release checks. The later workshop failure remains a separate field observation.

## DiskTest 0.9 RC16 · 29 December 2026 AEDT

[Independent software review](rc14/receipts/7dbb4554/README.md) passed for [7dbb4554](https://github.com/Julesc013/disktest/commit/7dbb4554b65b413a9b316841b23f23b200c5eab5). The [application suite](https://github.com/Julesc013/disktest/actions/runs/52444377326) and [archive replay](https://github.com/Julesc013/disktest/actions/runs/52453062550) cover nine interpreters, twelve Linux environments and 38 isolated boots. In [ten additional boots](https://github.com/Julesc013/disktest/actions/runs/52445059985) with both RPC services present, RC15 stopped all ten scans. RC16 kept the separate evidence device visible and reached all ten expected order or exclusion outcomes. Field compatibility and public delivery require their own checks.

RC15 reached the physical selector but failed before adapter setup on an ordinary Linux service mount. The [reproduction](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_station_mounts.py) adds anonymous `rpc_pipefs` and `nfsd` to a private station and separately tests active storage, invalid service identities and record placement. The [Linux RPC implementation](https://codebrowser.dev/linux/linux/net/sunrpc/rpc_pipe.c.html), [NFS server implementation](https://codebrowser.dev/linux/linux/fs/nfsd/nfsctl.c.html) and [superblock helpers](https://codebrowser.dev/linux/linux/fs/super.c.html) show why these specific kernel interfaces have anonymous device numbers. The [display regression](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_prompt_contract.py) captures real foreground terminal output at three widths. These are software checks. Field operation still requires a dedicated station and a disposable test drive.

## DiskTest 0.9 RC15 · 29 December 2026 AEDT

[v0.9.0-rc.15](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.15) passed [public delivery verification](rc14/receipts/publication-9d52240c/README.md). The [release run](https://github.com/Julesc013/disktest/actions/runs/52426715130) passed all 33 jobs. A [second anonymous download](https://github.com/Julesc013/disktest/actions/runs/52437300355) verified seven files and exercised the installed RC14 shortcut against the public RC15 ZIP. The managed physical entry has been exercised in isolated guests. Controller and firmware compatibility on a real station remain unverified.

The [independent software review](rc14/receipts/06dad1c0/README.md) covers [06dad1c0](https://github.com/Julesc013/disktest/commit/06dad1c00bc79643b98073f6e582929a589f03f2), the [full application run](https://github.com/Julesc013/disktest/actions/runs/52406537462) and a [separate rebuild](https://github.com/Julesc013/disktest/actions/runs/52416250281). The bare system command under sudo opened the physical selector in an isolated guest. The Read boot confirmed all 65,536 virtual sectors after initial setup. These results cover the tested software and emulated attachments. Release verification and physical field trials have distinct evidence.

## DiskTest 0.9 RC14 · 29 December 2026 AEDT

[v0.9.0-rc.14](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.14) passed [public delivery verification](rc14/receipts/publication-e7d6543e/README.md). The [candidate run](https://github.com/Julesc013/disktest/actions/runs/52355460041) verified the sealed source and seven downloads. This prerelease is ready for supervised field evaluation. Physical compatibility and stable acceptance remain open.

The [independent reviews](rc14/receipts/6eec4298/README.md) accepted the [application](https://github.com/Julesc013/disktest/commit/6eec429867701b895c68e83aa5ffdd29d694f916) for a software release candidate. The [application tests](https://github.com/Julesc013/disktest/actions/runs/52322560958), [supplemental checks](https://github.com/Julesc013/disktest/actions/runs/52322619815) and [fresh rebuild](https://github.com/Julesc013/disktest/actions/runs/52340853941) cover scripted orders, disposable files and emulated controllers. See the [current queue](../../TODO.md#next-action) for field work. Read and Extended SMART can overwrite data. Review the [station requirements](../INSTALLATION.md#workshop-station-checklist) and [eligible routes](../SUPPORT_MATRIX.md).

## DiskTest 0.9 RC14 · 28 December 2026 AEDT

The [software review](rc14/receipts/e14f5096/README.md) covers [e14f5096](https://github.com/Julesc013/disktest/commit/e14f509689269b357596b4b5562ab0afccf4a279) and the [associated application run](https://github.com/Julesc013/disktest/actions/runs/52254185965). Check the [readiness register](rc5/RELEASE-READINESS.json) and [current queue](../../TODO.md#next-action) at the exact revision proposed for publication. A software review cannot authorise publication or a hardware trial.

The [field review](../WORK_0.9.0.md#28-december-2026-aedt--healthy-drive-recovery-and-release-rehearsal) maps earlier incidents to the controls. Inspect the [supported station boundary](rc14/PROCEDURE.md#current-direct-sas-development-route) before interpreting a result. The tests used scripted observations, disposable files and virtual controllers. Principal reads and writes, firmware diagnostics, interruption and recovery each require their own evidence. Physical calibration and stable acceptance remain separate.

<details>
<summary>Prior RC14 development checkpoint</summary>

## DiskTest 0.9 RC14 · 27 December 2026 AEDT

**Offline evaluation only.** [Root queue](../../TODO.md) · [Current engineering checks](../WORK_0.9.0.md#27-december-2026-aedt--installed-output-and-order-replay) · [Acceptance cases](rc14/ACCEPTANCE.md) · [Delivery gates](rc14/HANDOFF.md#cutover-and-delivery). The authored launcher, managed installation and four development formats use the RC14 application. The public CLI supports fictional orders and metadata discovery. The inventory checks now cover separate scan and output failures, ASCII display and an unavailable warning channel. The internal installed order has exercised an emulated SAS device via a real Linux guest and foreground terminal. A separate read-only guest view checks temporary partitions on a disposable file. The [diagnostic observer](rc14/HANDOFF.md#current-checkpoint-and-next-integration) has survived 18 simulated short-test interruptions and a killed extended-test issuer. A fresh interpreter verifies the interrupted report. The [installed guest](https://github.com/Julesc013/disktest/actions/runs/51933936313) verified a killed issuer with one accepted active command and unchanged media. Later regular-file tests cover a synchronised receipt after both processes stop, partial writes and a replaced partition. The original evidence must still match. Six accelerated diagnostic runs verified PASS and FAIL after fresh final health. The [24 guest boots on 1006d02a](https://github.com/Julesc013/disktest/actions/runs/51940185104) also verified the healthy and failed orders, four pre-existing readers and a stopped writer before flush. The separate delayed path trials used synthetic SSD evidence. File stations now reject a returned evidence directory and transient command opens, including at final review. The [new file checks](../WORK_0.9.0.md#27-december-2026-aedt--direct-returns-and-partial-health) distinguish unissued writes from full returns with unconfirmed persistence. Independent SAS and SSD warnings survive scheduled retries. Where the target reports received blocks, an unexpected count now withdraws the next change even when the host counters agree. A matching count cannot prove exclusive use. File trials also cover late changes to the second port and a foreground interrupt during the closing observation. The independent receipt is rechecked after the closing observations. Six private file orders reproduced both diagnostic streams from the finished archive. The [28-profile run on 08bfb7d1](https://github.com/Julesc013/disktest/actions/runs/52087062140) completed 26 profiles and exposed an outdated monitor call in the remaining two. After the monitor repair, both installed inventories [lost their output](https://github.com/Julesc013/disktest/actions/runs/52092947748). With the inherited writer correction on 7b49963d, [all 28 profiles passed](https://github.com/Julesc013/disktest/actions/runs/52097807903), including both installed inventory and uninstall checks. The two stock controller surveys correctly excluded the supplied targets. Continuous writer exclusion, production device integration and final qualification are outstanding. The historical comparison is bound separately. All nine software gates remain open in the unsealed [register](rc5/RELEASE-READINESS.json). No physical testing or release has been approved.

</details>

<details>
<summary>Historical candidate decisions through RC13</summary>

## RC13 archived evaluation · 19 December 2026 AEDT

[Unmodified prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.13) at f57a36cc. [Candidate CI](https://github.com/Julesc013/disktest/actions/runs/50456687061) failed. The [independent archive review](rc13/receipts/archive-f57a36cc/README.md) accepted only simulation and comparison. Six public files matched. No passing validation receipt or unattended use approval exists. All nine normal software gates remain open. RC12 acceptance remains suspended.

## RC12 field evaluation · 16 December 2026 AEDT

[Eight approved orders closed](rc13/FIELD-REVIEW.md) with three confirmed interruptions, three cleanup deadline errors and two unresolved activity stops. No final health, drive qualification or demonstrated drive failure. RC12 remains unsuitable for sign-off. [RC13 corrective work](rc13/WORKSHOP-PLAN.md) is planned. No hardware or release approval follows.

## RC13 development · 16 December 2026 AEDT

[Engineering checks and field plan](rc13/ACCEPTANCE.md) record the corrected false passes and limited recovery and cleanup scope. All nine software gates are open. No RC13 release, physical approval or stable promotion.

## RC12 acceptance suspended · 16 December 2026 AEDT

Independent synthetic replays found [a false PASS on FAST and FULL](rc13/README.md). Neither class of result from that release is sufficient for sign-off. Retain existing reports for review. No physical misclassification has been established.

## RC12 supervised evaluation · 16 December 2026 AEDT

[Release and independent download checks](rc12/receipts/publication-08935e5/README.md) passed on `08935e51`. Six independent reviewers covered the nine software gates. All four payloads and the three verification assets were checked. This qualifies controlled software evaluation only. No physical drive, unattended session, operator acceptance or stable approval was obtained. [Outstanding work](../../TODO.md#rc12-execution-and-acceptance) includes failed prerequisites, uncertain effects, restart, measured endurance and field evaluation.

## RC12 development · 16 December 2026 AEDT

**Unreleased at this checkpoint.** The first reviewed source passed hosted checks but failed independent controls. Reassess every gate on the revised input. See the [implementation checkpoint](../WORK_0.9.0.md) and [required evidence](rc12/DELIVERY.md). Paired controls now cover live continuation, omitted firmware checks, late partition visibility, read-only verification deadlines and progress counter regression. The [mixed workshop replay](rc12/ACCEPTANCE.md#concurrent-workshop-replay) exercises simulated jobs with a real queue. Workshop acceptance, real endurance, complete operation coverage and independent publication review remain open. Do not infer a physical result from a simulation.

## RC11 workshop acceptance failed · 15 December 2026 AEDT

Eight drives, nine approved attempts including diagnostics, seven delivered decisions and two interrupted histories produced no qualified drives. This is a failure of workshop acceptance. It establishes no drive FAIL. Preserve the verified RC11 publication record below. Suspend unattended use and stable promotion. The [RC12 design](rc12/README.md) defines the successor requirements. Software, delivery, field and independent operator gates remain open for RC12.

## RC11 published · 15 December 2026 AEDT

The [release and download receipts](rc11/receipts/publication-0af9947/README.md) and [nine independent reviews](rc11/reviewed-gates/) qualify the [delivered prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.11) for a controlled workshop pilot. See [surface actions and grades](../SURFACE.md). Physical and operator acceptance are outstanding.

## RC11 development · 14 December 2026 AEDT

The [surface procedure](../SURFACE.md) and [acceptance register](rc11/README.md) describe the current changes. [RC10](rc10/receipts/publication-4b18af7/README.md) was the published workshop baseline. Its approvals apply only to its own source. Follow the [current checkpoint](../WORK_0.9.0.md) for RC11 verification.

## RC10 software integration · 14 December 2026 AEDT

Use [Revision 3 and the acceptance register](rc10/README.md#acceptance-register), [current work](../WORK_0.9.0.md) and the [release checklist](../../TODO.md). Previous qualification records apply only to their recorded source. The [independent software reviews](rc10/reviewed-gates/) cover the tested runtime. Check the [publication register](rc5/RELEASE-READINESS.json) against the exact seal commit.

| Decision | Current position |
| --- | --- |
| Can I try the software? | Use the [simulation](../QUICKSTART.md) on the current checkout. |
| Are the earlier failures covered? | Check the [original failures](rc10/POSTMORTEM-AND-PLAN.md#failure-register), current tests and linked checkpoint together. A passing transfer and a complete assessment are separate observations. |
| Can an RC be published? | Follow the [review and seal procedure](rc10/IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence) on the exact integrated commit. |
| Can I promote it to stable? | [Stable acceptance](STABLE-ACCEPTANCE.md) requires the workshop pilot on the delivered candidate and separate stable qualification. |

</details>

## Evidence for reviewers

Use the [engineering record](../WORK_0.9.0.md) to identify the tested input. Compare it with the subject of the [Verify workflow](https://github.com/Julesc013/disktest/actions/workflows/ci.yml?query=branch%3Adev). A green run confirms the automated checks for that commit. Release also requires a reviewed record for every applicable gate.

| Gates | What the reviewer checks | Starting point |
| --- | --- | --- |
| G1 | Raw events, ordered command receipts, journal integrity and final delivery | [Evidence and decisions](../QUALIFICATION_REPORT.md) |
| G2 | Settings, explicit choices, migration and permissions | [Settings and policy](../SETTINGS_AND_POLICY.md) |
| G3 | Target selection, identity, admission and activity | [Diagnostic roles](../DIAGNOSTICS_AND_LIMITS.md) |
| G4 | Operation order, worker custody, exact coverage, recovery and final health | [Recovery](../RUN_RECOVERY.md) and [operation contracts](rc10/CONTINUATION-PLAN.md#6-all-fourteen-registered-operations) |
| G5 | Review, consent, status and interrupt controls | [Interactive trial](../QUICKSTART.md#try-a-fictional-drive) |
| G6 | All package formats and installation, upgrade, rollback and removal | [Installation](../INSTALLATION.md) |
| G7 | Named Python versions, Linux userspaces and native tool limitations | [Support matrix](../SUPPORT_MATRIX.md) |
| G8 | Independent integration checks, timing, retained evidence and concurrency | [Performance](../PERFORMANCE.md) and [elapsed checks](../PERFORMANCE.md#read-the-progress-display) |
| G9 | Captured terminal output and current instructions | [Terminal review](../TERMINAL_GALLERY.md) and [guides](../README.md) |

The [readiness register](rc5/RELEASE-READINESS.json) contains the actual decisions. Follow the [publication sequence](rc10/IMPLEMENTATION-AND-DELIVERY.md#k-decision-and-exact-publication-sequence) to verify the sealed input. G10 checks all seven published downloads. The workshop pilot and G11 stable acceptance follow the prerelease.

[Qualification history](QUALIFICATION-HISTORY.md) preserves earlier measurements and decisions. [Engineering history](../WORK_0.9.0_HISTORY.md) records the implementation and its intermediate failures.
