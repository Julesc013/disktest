# Installation, compatibility and operating instructions

Independent reviewer `/root/delivery_rc16` examined [7dbb4554](https://github.com/Julesc013/disktest/commit/7dbb4554b65b413a9b316841b23f23b200c5eab5), tree `deb0e27b1ee454f1da24ea985d4c73c37ae966ec`. The final local comparison covered 1,416 tracked files and 25,315,936 bytes with Git identities and file modes checked. It included the 78 runtime inputs and 786 suite inputs outside the runtime.

## G6 · Packages and upgrade

**G6 passed.** The reviewer independently rebuilt the exact private installer using 1,382 package members from the frozen Git tree, with their recorded modes, release manifest, checksums and timestamp. Its 6,663,694 bytes matched `b5057389f1baa513980954856ba73d7fddf51b437f6a4e5525443a41bc8248fe`. This digest identifies a review build. Use the published download checksum to install the release. The portable archive, source archive and wheel also reproduced. All twelve Linux results agreed on the four package identities, all 78 runtime hashes and the 9,615-byte delivery manifest.

In a temporary user prefix the reviewer tested the published RC15 predecessor and a local RC15 installation with the [RPC repair](https://github.com/Julesc013/disktest/commit/9f4095b8f5881b2c1e5af3bfe6c160c91b7719a0). Each supported cancellation, APPLY, the smoke check, rollback, reapplication, repeated setup, five fictional orders, refusal cases and uninstall with preferences preserved. Seven changed archives or selections were refused before staging. An in-memory download test accepted the exact tag and matching package and rejected thirteen changes. The [interactive installer trial](https://github.com/Julesc013/disktest/actions/runs/52444427439) separately downloaded the published RC15 ZIP, rejected a bad digest, confirmed Enter kept RC15 active and verified that APPLY selected the reviewed RC16 build.

The [delivery job](https://github.com/Julesc013/disktest/actions/runs/52444377326/job/162235068061) covered RC4 and RC15 lifecycles with thirteen transitions and eight reports each. Six changed controls were refused. Prior publication checks covered 61 assets across RC7–15, including tag, branch, stable and main references and eighteen altered RC15 metadata controls.

```bash
d=$(mktemp -d)
python3 -B tools/build_formats.py --output-dir "$d/dist" --expect-version 0.9.0-rc.16
python3 -IB tests/engine/measure_delivery.py --downloads "$d/dist"
python3 -IBS tools/test_qualification.py
python3 -B .github/check_qualification.py
python3 -B tools/check_public_markdown.py --version 0.9.0-rc.16
python3 -B -m unittest -v tests.engine.test_{application,install_locations,installer_closure,installed_orders,operator_entry,rehearsal,operator_guides,candidate_history,lineage,delivery_links}
python3 -B -m unittest tests.engine.test_{console,delivery_result,terminal_width,held_terminals,operator_io,operator_fields,operator_files,operator_account}
```

## G9 · Guides and terminal checks

**G9 passed.** The reviewer resolved 1,630 relative references across 65 guides, four tag links and three anchors against the frozen package paths. Both installer walkthroughs and the POSIX Read example worked under a private account. Incorrect checksums and source selections were refused. Two groups passed 52 and 44 methods in 105.888 and 61.364 seconds, without skips. The local eight-screen capture covered 51,057 bytes and twelve adverse controls. The hosted terminal job independently checked 50,975 bytes of screen material. The [operator review](operator.md) notes the small-terminal limits.

| Reviewer exercise | Wall seconds | User seconds | System seconds | Peak child RSS in KiB |
| --- | ---: | ---: | ---: | ---: |
| Package checks | 138.336 | 111.471 | 15.258 | 41,500 |
| Exact ZIP install and walkthroughs | 77.969 | 64.082 | 14.119 | 103,408 |
| Local terminal captures | 54.499 | 39.639 | 8.034 | 35,028 |
| Hosted delivery, operator and Linux replay | 144.154 | 132.792 | 9.177 | 27,544 |
| CLI on Python 3.12.16 | 31.323 | 26.005 | 4.075 | 27,700 |
| CLI on Python 3.13.5 | 29.117 | 24.702 | 3.834 | 28,356 |

**Guide recheck passed.** The same reviewer checked the two updated contribution lines and the terminal size advice against this source. The only guide additions were the recommendation to use 60×24 or larger and the actions to take if a plan is unclear. The recheck covered whitespace, public Markdown, six guide and link tests, all 1,630 relative targets, four tag links and the unchanged runtime. Reviewed SHA-256 values are `1f567d564484e3283fd137a34749c16ddaf4c4263e4ac7683cf23a310102cac9` for the quick start and `1ab13433a74b1b05d47ec044c919b454ea0cf4bfeba3fec8c9a26edf2287934d` for the contribution guide.

## G7 · Compatibility

Each local interpreter produced seven verified reports, rejected seven edited reports and refused six invalid invocations. Twenty-three changed CLI receipts failed independently. The reviewer obtained all twelve Linux results, independently replayed all 144 reports against the identical reconstructed portable application and rejected twelve altered results.

The hosted results included 11,988 successful method executions across nine interpreters. There were no skips, failures or errors. All nine ordered lists of 1,332 methods matched, with SHA-256 `64131bc7038ff105870c7076d93a500ad7a45a484f0ecf903caad739f26f5af3` over 141,802 bytes. Each record covered 78 runtime inputs, 528 tests, 89 tools, one installer, 138 documents and 30 fixtures or configuration files. Python 3.16 is an experimental lane.

The reviewer checked the frozen commit, API sizes and digests of all 36 original uploads. The original ZIP files totalled 1,919,085 bytes, with 46 members and 9,718,286 bytes after expansion. The sorted list of `<hex>  <name>.zip` lines with LF endings had SHA-256 `b7e661520ea9614363a32f79200147a636fd4c9d6ba5b384a91418bd1f77bb7d`. Separate sessions and hashes covered 144 userspace and 63 interpreter reports. The ten order, eleven recovery and seventeen transport guests replayed. Six altered guest records, fourteen changed summaries and a changed capacity journal with updated checksums were refused. The local receipt and application CLI group passed eleven methods in 72.717 seconds. The supplementary CLI, guest and method checks took 49.383 seconds and 28,012 KiB peak child RSS. Reconstructing the aggregate took 1.384 seconds and 34,260 KiB.

**G7 passed.** The [application run](https://github.com/Julesc013/disktest/actions/runs/52444377326) completed all 31 jobs. The four new station mount and retry cases passed on each interpreter. UBI 8, 9 and 10 lacked fio and e2fsprogs from the enabled repositories. SystemRescue ran as an extracted userspace. Native ext4 coverage came from the interpreter jobs.

Including both aggregate uploads, 38 ZIPs totalled 2,672,140 bytes. The reconstructed matrix matched all 2,154,826 bytes with SHA-256 `08a3b1b439e454a959e668fc1bed85aa6bf1a83d3a180d359df3e748d4acb428`. The independent calculation of all seven private file identities matched the hosted assembly, including the 2,140,991-byte validation record and checksum file. Their SHA-256 values were `fa6bd2d6bb18a128f8894664ad426e8a275075b6a73a2e5762a3b61d0ae3d151` and `2f90287f60c09c0f1be7efc826d960b88b727d82139fc2e3529aea4cf1e390a0`. The final check with fourteen altered controls took 1.553 seconds with 40,760 KiB peak RSS.

The reviewer replayed the [additional kernel trial](https://github.com/Julesc013/disktest/actions/runs/52445059985/job/162237217945) from the first `DISKTEST BEGIN` through the last `DISKTEST VERIFIED`. The 9,025-byte console after removal of timestamps and normalisation to LF had SHA-256 `7e70eac97fb23342b174bd2677e5e441e6c5fd5a86b2cbcd5651d6e57f2a448e`. Each of the ten boot records bound both service mounts, the RC15 refusal and preserved RC16 evidence. Seven complete images matched. Five changed transcripts failed review.
