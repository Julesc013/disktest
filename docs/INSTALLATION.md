# Run DiskTest offline

## Choose a distribution

Choose one [RC24 release](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.24) asset. The `.pyz` is a single runnable Python file. The source ZIP extracts to `run.py`, the application and the operator guide. A checkout at the release tag also runs from the root. No DiskTest installation, package manager, online activation, GitHub account, companion tool or separate hash file is required to use the program. Only run trusted software with administrator privileges. Optional `SHA256SUMS` checks file consistency against a trusted copy.

```sh
python3 -IBS DiskTest-0.9.0-rc.24.pyz --version
python3 -IBS run.py --version
```

Use the command matching the selected distribution. Confirm it reports `DiskTest 0.9.0-rc.24`. For physical inspection use [the quick start](QUICKSTART.md). The application does not silently elevate your account or install a system command. The earlier management scripts do not activate this application. To remove a standalone copy, retain any needed logs separately and remove only that copy.

## Workshop station checklist

- Use a dedicated Linux host with kernel disk sequence support, sysfs and procfs, administrator privileges, the ability to create a private mount namespace and ext4 support. Use Python 3.11 or newer, GNU coreutils including dd, util-linux including mount, umount and blkid, and e2fsprogs. Prepare these from trusted system media before going offline.
- Install smartmontools for general observations. The additional native probes are supplied by sg3-utils, nvme-cli and mmc-utils as appropriate. Missing health is reported and can require a separate decision.
- Disable uncontrolled automounting and storage management externally. Establish ownership of the whole device, other paths, live OS storage and all active users. Do not run destructive operations through an unverified bridge, remote session or shared LUN.
- Keep the program, current directory and logs outside the target. Verify space for retained evidence. Read the [order procedure](WORKSHOP_PROCEDURE.md), [limits](SUPPORT_MATRIX.md) and [first evaluation](PHYSICAL_QUALIFICATION.md). Both long modes include destructive writes.

## Install the independent companion

Adaptive LSBLK is optional and has its own unchanged [2.0.0 distribution](../releases/alsblk/2.0.0). The repository's legacy installer can preview an independent installation from the original archive. In a full checkout use `python3 -IBS install.py --product lsblk-auto --lsblk-package releases/alsblk/2.0.0/lsblk-auto-2.0.zip`. This management path has no role in DiskTest RC24 device selection. Use the guide at the exact earlier tag for older managed products.

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/INSTALLATION.md)
