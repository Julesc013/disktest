DiskTest performs fewer full station inspections before showing a test plan. When a mount table is unreadable or malformed, check the reported file and refresh the drive list. On small screens, type a setting and its value, then Apply or Cancel. Verbose recordings now include recent edits and refusals as well as the approved plan.

## Upgrade and run

For RC15, RC16, RC17 or a new station, use the [RC18 installer](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.18/docs/INSTALLATION.md#first-workshop-system-installation). The same block handles a fresh installation and an upgrade. No separate checksum file is needed. Check the destination before typing `APPLY`. Then run `sudo /usr/local/bin/disktest` in a technician terminal.

Once installed, use `disktest status`, `disktest doctor --smoke` or `disktest upgrade PATH`. A specific release, Python ZIP, source ZIP, trusted directory or matching portable can select the input. The [installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.18/docs/INSTALLATION.md#upgrade-a-workshop-station) explains online checks and offline use. The previous command still works.

- Use the arrows, a list number, a name such as `sda`, a listed path such as `/dev/sda` or an unambiguous prefix. Press Enter to select. With no eligible drive, Enter refreshes. Normal and Concise replace the previous list on a capable terminal. Verbose retains each scan.
- If offered, use `setup` to designate dedicated local adapters for this boot. Use `hidden` to inspect exclusions or type the device name. A refusal during inspection returns to a fresh selection.
- **Use disposable drives only.** Check the model, serial, capacity and write scope before approving. The ordinary HDD Auto plan writes zeros across the drive. Read and Extended SMART can overwrite sample blocks.
- Ctrl-C opens the running controls. When Skip is offered, `s` skips the current step. An eligible HDD can pass on a verified sample and final health with the full pass explicitly incomplete. Skipping cannot erase a fault or count untouched sectors.

## Read the result

After Change, review the overwrite warning again. Cancel keeps the last accepted plan. Use Save log before approval if you need an operator copy. Verify shows the extent separately from the combined write and read volume.

At closeout, compare the verified sample size with the separate long-pass counts. Read can report zero bytes written in the long pass even after writing and verifying a sample. Check any outstanding ranges and final health. Pending or remapped sector changes appear even if the media error total is unchanged. Declining a retry restores the previous verified assessment when the attachment remains valid.

## Scope

A complete host mount table can account for an empty view under a restricted service root. Unresolved use still blocks access. On an isolated station, DiskTest checks the full host around a group of read-only health queries and checks the device guard and pinned handles for each command.

A busy host can still exceed the eight-second limit for a single consistent task observation. DiskTest discards the late view. Let the host settle before refreshing. The whole inspection can take longer than eight seconds.

Physical testing still requires a [supported direct connection](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.18/docs/SUPPORT_MATRIX.md). NVMe, network, Fibre Channel and multipath visibility does not imply permission to test them. Software checks use simulated hosts, disposable images and virtual controllers. Physical compatibility remains unverified.
