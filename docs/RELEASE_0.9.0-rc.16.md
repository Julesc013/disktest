Linux stations with `rpc_pipefs` at `/run/rpc_pipefs` can now reach drive selection without removing the mount. RC15 stopped the entire scan on this kernel service. DiskTest also recognises the NFS server control filesystem. Both exceptions require the exact type and an anonymous major number of zero. Mounted targets stay excluded. An unresolved storage mount still stops the scan.

After a failed scan, choose Refresh with the arrow keys and Enter or type `r` and press Enter. Exit starts selected. Moving through a settings menu repaints changed rows. Typing an order keeps the field label in place.

**Use a disposable target. Even Read and Extended SMART can overwrite data during a sample.** Check the serial, capacity, proposed writes and final layout before approving an order. The ordinary HDD Auto plan writes zeros across the drive.

## Upgrade and start

1. Use the [one-command system upgrade](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.16/docs/INSTALLATION.md#upgrade-a-workshop-station) with the SHA-256 of `DiskTest-0.9.0-rc.16-python.zip`. For a new installation follow the [first installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.16/docs/INSTALLATION.md#first-workshop-system-installation).
2. Check `/usr/local/bin/disktest --version` and open the physical picker from a technician terminal. The previous `--workshop` option also works.
3. When offered, type `setup` to review local adapters for this boot. Confirm only authorised, dedicated adapters by number. Setup rescans without starting a test or replacing an existing designation.
4. An empty picker shows exclusions. Use `hidden` to inspect excluded devices alongside eligible drives, `refresh` to rescan and `exit` to leave. Use `disktest --inventory` for metadata or `disktest --demo` for a fictional order.

## Supported connections

The [station requirements](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.16/docs/INSTALLATION.md#workshop-station-checklist) and [connection limits](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.16/docs/SUPPORT_MATRIX.md) still apply. The physical selector supports single-port direct SAS hard disks, qualifying SATA hard disks attached through a SAS adapter and a limited SAS SSD profile. Inventory visibility alone does not establish eligibility.

The software checks use fictional inputs, disposable files and emulated controllers. Physical drive, controller and firmware compatibility still require field evaluation.
