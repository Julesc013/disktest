Run `sudo /usr/local/bin/disktest` on a managed Linux station to select a **physical drive**. The previous release opened a fictional 16 KiB drive with that command. A PASS on that fixture says nothing about the connected disks. The physical picker now shows **PHYSICAL DRIVES** and never substitutes a demonstration when a drive is unavailable.

**Use a disposable target. Even Read and Extended SMART can overwrite data during a sample.** Check the serial, capacity, proposed writes and final layout before approving an order. The ordinary HDD Auto plan writes zeros across the drive.

## Upgrade and start

1. Use the [one-command system upgrade](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.15/docs/INSTALLATION.md#upgrade-a-workshop-station) with the SHA-256 of `DiskTest-0.9.0-rc.15-python.zip`. For a new installation follow the [first installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.15/docs/INSTALLATION.md#first-workshop-system-installation).
2. Check `/usr/local/bin/disktest --version` and open the physical picker from a technician terminal. The previous `--workshop` option also works.
3. When offered, type `setup` to review local adapters for this boot. Confirm only authorised, dedicated adapters by number. Setup rescans without starting a test or replacing an existing designation.
4. An empty picker shows exclusions. Use `hidden` to inspect excluded devices alongside eligible drives, `refresh` to rescan and `exit` to leave. Use `disktest --inventory` for metadata or `disktest --demo` for a fictional order.

## Supported connections

The [station requirements](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.15/docs/INSTALLATION.md#workshop-station-checklist) and [connection limits](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.15/docs/SUPPORT_MATRIX.md) still apply. The physical selector supports single-port direct SAS hard disks, qualifying SATA hard disks attached through a SAS adapter and a limited SAS SSD profile. Inventory visibility alone does not establish eligibility.

The software checks use fictional inputs, disposable files and emulated controllers. Physical drive, controller and firmware compatibility still require field evaluation.
