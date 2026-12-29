# DiskTest 0.9 RC16 software review

[Reviewed application](https://github.com/Julesc013/disktest/commit/7dbb4554b65b413a9b316841b23f23b200c5eab5) · [Application checks](https://github.com/Julesc013/disktest/actions/runs/52444377326) · [Interactive installer](https://github.com/Julesc013/disktest/actions/runs/52444427439) · [Independent rebuild](https://github.com/Julesc013/disktest/actions/runs/52453062550) · [Measurements](verification.json)

A workshop station reported that the mount at `/run/rpc_pipefs` prevented every drive from appearing. RC14 had opened a fictional order from the installed command. RC15 fixed that entry point but its minimal boot environment lacked this kernel service. RC15 treated the anonymous mount as unresolved storage and stopped before asking which adapters to use. Refresh read the same table. The old retry prompt also echoed arrow sequences as literal input.

The [mount regression](https://github.com/Julesc013/disktest/commit/89296b04a5750fd2dbf171f1c9cc97592b768270) and [display regression](https://github.com/Julesc013/disktest/commit/562e5902857f0d81a44ed1cd7b5f4fee2228f9d7) preceded each correction. The [scan change](https://github.com/Julesc013/disktest/commit/9f4095b8f5881b2c1e5af3bfe6c160c91b7719a0) recognises the exact filesystem types `rpc_pipefs` and `nfsd` with major zero. The minor and mount location can vary. Unknown backing and active storage still prevent unsafe selection. The [terminal change](https://github.com/Julesc013/disktest/commit/b85d353fa6562cc0d6f00ca53b8b5ee4c15e1167) keeps Exit as the first choice after a failed scan, permits arrow selection there and updates changed menu rows and typed fields.

## Independent reviews

| Subject | Accepted gates |
| --- | --- |
| [Evidence, controls and integration](operator.md) | [G1](G1.json), [G5](G5.json), [G8](G8.json) |
| [Settings, drive selection and ownership](station.md) | [G2](G2.json), [G3](G3.json), [G4](G4.json) |
| [Packaging, compatibility and instructions](delivery.md) | [G6](G6.json), [G7](G7.json), [G9](G9.json) |

All nine interpreters ran the same 1,332 methods. Twelve Linux environments supplied 144 reports and the CLI supplied 63. The replay checked the recorded methods, rejected modified evidence and reproduced seven files. The archive checksums here belong to the reviewed application. Use the published installer checksum for the release.

Local discovery used `python3 -IB -m unittest discover -s tests/engine -t . -v` on a partial mirror with Python 3.12.16. It passed 1,329 tests and skipped three native ext4 cases because e2fsprogs was unavailable. All three ran on each hosted interpreter. The local process took 3,401.96 seconds with 199,964 KiB peak child RSS and 241,944 bytes of captured output. Each review group records its own scope. Their counts overlap.

## What reached the virtual disk

The ordinary suite ran [ten order boots](https://github.com/Julesc013/disktest/actions/runs/52444377326/job/162234977733), [eleven recovery boots](https://github.com/Julesc013/disktest/actions/runs/52444377326/job/162234977787) and [seventeen transport boots](https://github.com/Julesc013/disktest/actions/runs/52444377326/job/162234977826). A [separate Debian trial](https://github.com/Julesc013/disktest/actions/runs/52445059985/job/162237217945) repeated the ten orders under Linux 6.12.122+deb13-amd64 with both RPC mounts in the guest. The [procedure](https://github.com/Julesc013/disktest/blob/098d347e4c4cc43dc9ce244c458d1baba5adb852/.github/workflows/measurement-review.yml) added guest modules and mounts without changing the runtime. The [first, shortened schedule](https://github.com/Julesc013/disktest/actions/runs/52444688719) failed the completeness check before boot. The complete schedule passed. See the [paired scan observations](rpc.json).

- RC15 rejected the real guest mount table on all ten boots. The guest assigned `0:27` to the RPC filesystem. The workshop reported `0:43`. RC16 retained evidence storage on `8:16` on all ten. The installed Read case started without a station policy, confirmed an adapter, selected the drive and obtained a separate order approval.
- Four reads reached all 65,536 sectors as observed by the virtual controller. After power down the full 32 MiB images matched the expected data in all seven admitted cases. Write replaced the initial partition table and nonzero payload with zeros. Each other admitted case changed the 512-byte sample. The firmware cases exercised both expected grades. Competing writes were refused during approval and review.
- The other three boots excluded an earlier writer, contradictory ATA register data and a second port. The test checked for those specific outcomes. No grade was required for an excluded drive.

## Screen and limits

An additional comparison ran 180 offline sessions per version at 60, 80 and 120 columns with all twelve interactive display and recording pairs. The five paths were Read, Write, Verify, Extended SMART and early End. Each version produced 144 fictional passes, 36 ungraded endings and 135 logs without terminal control sequences. Each report digest matched. For one Down key with colour, the old terminal emitted 512–516 bytes and erased 18 lines. RC16 sent 122 bytes with no full-line erase. The three order digits left one label instead of four. This measurement covers a stable window. A tiny window can still wrap a label or clip the panel. Use at least 60 columns and 24 rows. The [queue](../../../../../TODO.md#operator-experience-after-the-station-repair) separates the wider display and log work.

This review used private files and emulated drives. No physical controller, firmware or production drive was tested. Check the [station requirements](../../../../INSTALLATION.md#workshop-station-checklist) and [connection limits](../../../../SUPPORT_MATRIX.md). Use disposable targets only. Read and Extended SMART can also overwrite samples.
