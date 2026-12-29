A Skip entered as a comparison finishes can no longer skip the whole-drive pass that follows it. If the step changes while the controls are open, DiskTest asks you to choose again. End remains available. Ctrl+C during a settings edit discards the draft and returns to the plan for fresh approval.

During interactive setup, if DiskTest cannot open a requested log or report folder before approval, fix the folder and choose Retry, use Change to revise the settings, or Exit. Check the destination again on the plan. Your home folder must permit access and file creation. DiskTest never drops a requested copy on your behalf. A changed destination after approval or loss of the private evidence channel can still stop a run.

Scripted reports retain their stdout result if the optional file copy fails. Check the exit status and delivery warning separately from the drive grade.

## Upgrade and run

For RC15, RC16, RC17, RC18 or a new station, use the [RC19 installer](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.19/docs/INSTALLATION.md#first-workshop-system-installation). The same block handles a fresh installation and an upgrade. No separate checksum file is needed. Check the destination before typing `APPLY`. Then run `sudo /usr/local/bin/disktest` in a technician terminal.

Once installed, use `disktest status`, `disktest doctor --smoke` or `disktest upgrade PATH`. A specific release, Python ZIP, source ZIP, trusted directory or matching portable can select the input. The [installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.19/docs/INSTALLATION.md#upgrade-a-workshop-station) explains online checks and offline use. The previous command still works.

- Use the arrows, a list number, a name such as `sda`, a listed path such as `/dev/sda` or an unambiguous prefix. Press Enter to select. With no eligible drive, Enter refreshes. Normal and Concise replace the previous list on a capable terminal. Verbose retains each scan.
- If offered, use `setup` to designate dedicated local adapters for this boot. Use `hidden` to inspect exclusions or type the device name. A refusal during inspection returns to a fresh selection.
- **Use disposable drives only.** Check the model, serial, capacity and write scope before approving. The ordinary HDD Auto plan writes zeros across the drive. Read and Extended SMART can overwrite sample blocks.
- Ctrl-C opens the running controls. When Skip is offered, check the step first. Type `s` to skip it. An eligible HDD can pass on a verified sample and final health with the full pass explicitly incomplete. Skipping cannot erase a fault or count untouched sectors.

A pause during a direct sample comparison now accepts a delayed reply. If the step changes, finish reading the new controls before typing again. Queued Skip commands cannot act on the new pass. DiskTest discards unfinished text when it renews the offer.

## Understand a wait

The progress line gives a reason and a Ctrl+C reminder. Open the controls to see which capability is missing or how many extra sample blocks would be required. Resume allows automatic capability checks. Waiting cannot extend a write allowance. End run requests a review after outstanding effects settle.

When a drive has a confirmed failure, DiskTest can return it for review after final health even if you skipped a wear, setup or firmware check. The omitted checks stay visible. Missing or conflicting health data can still prevent a grade.

## Read the result

After Change, review the overwrite warning again. Cancel keeps the last accepted plan. Use Save log before approval if you need an operator copy. Verify shows the extent separately from the combined write and read volume.

At closeout, compare the verified sample size with the separate long-pass counts. Read can report zero bytes written in the long pass even after writing and verifying a sample. Check any outstanding ranges and final health. Pending or remapped sector changes appear even if the media error total is unchanged. Declining a retry restores the previous verified assessment when the attachment remains valid.

## Scope

A complete host mount table can account for an empty view under a restricted service root. Unresolved use still blocks access. On an isolated station, DiskTest checks the full host around a group of read-only health queries and checks the device guard and pinned handles for each command.

A busy host can still exceed the eight-second limit for a single consistent task observation. DiskTest discards the late view. Let the host settle before refreshing. The whole inspection can take longer than eight seconds.

Physical testing still requires a [supported direct connection](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.19/docs/SUPPORT_MATRIX.md). NVMe, network, Fibre Channel and multipath visibility does not imply permission to test them. Software checks use simulated hosts, disposable images and virtual controllers. Physical compatibility remains unverified.
