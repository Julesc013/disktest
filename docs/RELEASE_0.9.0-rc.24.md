Choose the single-file PYZ or extract the source ZIP. Both run locally on Linux without installing DiskTest, contacting a server, downloading a checksum file or changing an existing installation. This candidate is for controlled evaluation on a dedicated test station.

**Read and Zero both destroy data.** Only `--inspect` is the information-only route. Use a whole disposable disk that you own exclusively. Check the exact name and identity independently. Keep the working directory and log destination on another disk. Do not use shared storage or a machine with uncontrolled automounting or other writers.

## Inspect first

Replace `sdX` with the whole device, e.g. a Linux disk name or an NVMe namespace. Never copy a sample name as a real target. From the directory containing the portable file run the following.

```sh
python3 -IBS DiskTest-0.9.0-rc.24.pyz --version
sudo python3 -IBS DiskTest-0.9.0-rc.24.pyz --inspect /dev/sdX
```

With the extracted ZIP use `run.py` in place of the PYZ filename. An older installed `disktest` command may still launch a previous release.

## Start an order

```sh
sudo python3 -IBS DiskTest-0.9.0-rc.24.pyz
```

Type the whole device, enter the Quality Order and brand and choose whether to save the human log. Confirm the disk, data mounts and planned operations. Start defaults to No. Direct input replaces the old menu and cable question. The default long operation is Zero for rotational media and Read for nonrotational media. Both include a write and readback sample and, on sufficiently large devices, a temporary GPT and ext4 file exercise. The procedure does not certify secure erasure.

Ctrl+C opens status. The first long Skip defers the remaining range, the second omits it and End takes the order to assessment. Read the drive result alongside the order outcome and exact coverage. A verified sample may support PASS with **limited coverage** and a separate **no-health warning**. Neither means a full qualification was completed.

## Scope

Use Linux with disk sequence support, Python 3.11 or newer, GNU coreutils, util-linux, e2fsprogs, smartmontools and administrator privileges for physical operations. Missing health is disclosed. Active system and swap storage are inspection-only. Unproven ownership, conflicting identity or a busy volume can prevent a test.

The automated evidence covers disposable files and an offline Debian guest with emulated storage. No physical controller, drive model, workshop acceptance or stable release is certified by these results. This CLI candidate excludes the menu, management installer, migration and wheel. Adaptive LSBLK remains separate.

[Operator guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.24/README.md) · [Qualification and limits](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.24/docs/0.9.0/QUALIFICATION-STATUS.md)
