# DiskTest 0.9 RC28

DiskTest runs one Linux drive qualification order per process. Use [RC28](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.28) for supervised evaluation on a dedicated station. Use one terminal per device. There is no background queue or automatic restart.

**Use inspection first.** Both Read and Zero orders erase data. Read writes a verification sample and ordinarily replaces the partition table, creates a temporary filesystem and removes it. Only `--inspect` requests information alone. Never run an order against a device whose contents must survive.

## Run one local copy

Use a trusted local checkout or extract the source ZIP. From its directory, check the version and inspect a named disk.

```sh
python3 -IBS run.py --version
sudo python3 -IBS run.py --inspect /dev/sdX
```

Alternatively, use only the portable file.

```sh
python3 -IBS DiskTest-0.9.0-rc.28.pyz --version
sudo python3 -IBS DiskTest-0.9.0-rc.28.pyz --inspect
```

Replace `sdX` with the intended whole disk. A name, absolute path or `--device` bypasses the list. With no device, a capable terminal starts at Refresh. Small terminals, redirected input or failed discovery use a direct name prompt. Verify the version printed by the exact file.

## Choose a drive

| Key | Action |
| --- | --- |
| Down or Up | Move between Refresh and the listed drives. Down from Refresh focuses the first numbered drive, or the first visible row if none are numbered. |
| Left or Right | Return to Refresh or focus the last visible row with an empty input. |
| Digits then Enter | Choose the displayed number. Type the full number, including for drives 10 and above. |
| Name then Enter | Choose a kernel name or absolute device path. Use `/dev/` before a name beginning with a shortcut. |
| H | Reveal mounted disks and other hidden devices, including inspection-only rows. Existing numbers stay put. |
| R or Enter on Refresh | Read a fresh inventory. A number belongs to its current table only. |
| Q or Ctrl+C | Cancel selection. No order starts. |

The table groups disks by observed host family, then controller, reported location and device name. The order is SAS, SCSI, Fibre Channel, direct ATA, NVMe, iSCSI, MMC and USB. A SATA drive on a SAS HBA stays with that HBA. Link reports the available drive protocol. Rate describes the observed interface. A missing value appears as a dash. A slot, bay or PHY is a reported location. Check the physical connection independently. H reveals mounted data disks, virtual, unknown, protected and unresolved entries. A mounted data disk can still be selected for review. Remote storage with unresolved ownership is inspection only. A dash in the number column means inspection only. A number never certifies that a disk is safe. Reload the list after connecting or removing disks.

The table is left aligned. Wider terminals add fields inside their groups. Use `--display-width 100` for a narrower view. A tilde marks shortening. Below 52 columns or eight rows the program asks for a name.

Inspection reports the available identity, capacity, mounts and health. On a potential test disk it also checks the programs the order needs. Elevated inspection looks for current local writers. Stop if the label, unit serial or independent controller mapping disagrees. Inspection does not reserve a disk. Use the exact same file for the order.

**No setup, internet, checksum download or prior installation is needed.** Use a local Linux system with Python 3.11–3.14, GNU coreutils, util-linux including mount and blkid, e2fsprogs, a working sudo environment or administrator account, procfs, sysfs and kernel disk sequence support. Have smartmontools available. Additional read-only sources include sg3-utils, nvme-cli and mmc-utils where applicable. Missing health information is reported. A drive with no usable telemetry requires a separate decision to continue.

## Optional offline setup

**Setup 2.0.** Use a free destination or update a compatible RC27 installation with a trusted local RC28 package. RC26 and earlier installations cannot upgrade in place. Keep earlier software and logs separate.

From the extracted source use `python3 -IBS run.py setup --user`. The portable file takes the same arguments. For the standalone setup ZIP use `python3 -IBS DiskTest-0.9.0-rc.28-setup.zip --user`. The ZIP starts setup by default. Check the proposed prefix and version. Use [the offline guide](docs/INSTALLATION.md) for system installation, a movable prefix, setup-only updates, rollback, repair and uninstall. Keep the software and its logs on independent storage. Use trusted administrator-controlled software for privileged orders.

## Start a destructive order

Use a dedicated, disposable disk with exclusive ownership. Keep the program, logs and working directory on different storage. Stop external automounters and concurrent storage managers. Do not test storage shared with another host or accessible through an unaccounted alternate path. A local device lock cannot exclude a second computer.

```sh
sudo python3 -IBS DiskTest-0.9.0-rc.28.pyz
```

1. Select or type the whole device. Inspect its identity, byte capacity, mounted volumes and available health.
2. Enter the Quality Order reference and order brand. Check the test log path. Enter accepts `Save test log [Y/n]`. N declines only this file.
3. Review the complete plan. The default is a persisted zero write for rotational media and a read with destructive verification for nonrotational media. Select `--mode read` or `--mode zero` explicitly if required. Inspect the chosen mode, particularly on bridges and arrays.
4. Start defaults to No. After Yes, DiskTest rechecks the named device and any reported SMART unit serial before releasing mounts. One Yes approves releasing the listed data mounts and erasing the named disk. A refusal makes no changes to that disk. Use ↑ and ↓ to focus a field, Enter to replace text and ← or → to change test logging or the long operation. S returns to the Start row. Type Y then Enter there to approve. C changes drives before Start. In the plain prompt use E to re-enter the details and C to change drives. DiskTest never automatically remounts ordinary data volumes or disables swap.
5. Ctrl+C during the test opens status and controls. R or Enter resumes. An unrecognised reply asks again. Ordinary Skip omits a step after settlement. The first long Skip defers the balance and the second omits it. End settles current work and goes to assessment. An unresponsive kernel operation can delay settlement. Never unplug the disk while work is outstanding.

Live root, home, boot, EFI and active swap members are inspection-only. A former operating system or unused EFI signature alone does not exclude a disk. Ambiguous identity, competing use, missing authority and unsafe geometry are reported separately. Do not override a suspected system overlap.

## Read the result

Read both **Drive** and **Order**. A qualifying verified sample can earn PASS with limited coverage even if the long operation was interrupted. Missing health carries a separate warning. A warning for absent health means that firmware condition remains unknown. PASS does not assert sanitisation or completion of an omitted operation. Exit 0 means complete with PASS, 1 indicates an adverse drive result and 2 indicates stopped or incomplete work. Information-only requests have their own successful exit.

The assessment lists the sample, temporary layout when applicable, long transfer and remaining interval. For example, `[512, 4096)` means byte 512 through byte 4095 have no confirmed long coverage. If removal is unconfirmed, inspect the remaining layout before reusing the disk.

The session directory is printed after target resolution and again at close when available. With sudo the default is `/var/log/disktest/`. Use `--log-dir PATH` to select another private location outside the target. Keep `debug.jsonl` private. It includes device and order information. The test log `order.log` saves the final picker window once, followed by the same durable facts, wrapped to 80 columns. The debug log starts automatically and records private diagnostics even when you decline the test log. Terminal colour and transient progress are separate. No session clears scrollback.

## Development and evidence

[Work queue](https://github.com/Julesc013/disktest/blob/dev/TODO.md) · [Source](https://github.com/Julesc013/disktest/tree/dev/source/disktest) · [Qualification](https://github.com/Julesc013/disktest/blob/dev/docs/0.9.0/QUALIFICATION-STATUS.md) · [Releases](https://github.com/Julesc013/disktest/releases)

Run the ordinary tests from a repository checkout. They use disposable files and synthetic observations. The separate guest runs only against file-backed emulated disks. A virtual test cannot establish compatibility with a particular workstation, HBA or firmware.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -IBS tools/direct_archive.py dist
```

Earlier setup, menu, settings, upgrade, wheel and demo instructions apply to their original releases. The [RC23 tree and tests](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.23) remain available for comparison. Use the separate [Adaptive LSBLK 2.3.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) and [DiskTwin 0.5.0](https://github.com/Julesc013/disktest/releases/tag/disktwin-v0.5.0) downloads for those commands. The legacy companion in the DiskTest development tree belongs to the frozen 2.0 archive. Each product runs and installs on its own.
