# DiskTest 0.9 RC26

DiskTest runs one Linux storage qualification order from a local Python file. The [published RC26 files](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.26) are for supervised evaluation on a dedicated station. The development checkout includes subsequent setup changes and retains the RC26 version until the next candidate. Type a device directly. No menu or installation is required.

**Use inspection first.** Both Read and Zero orders erase data. Read writes a verification sample and ordinarily replaces the partition table, creates a temporary filesystem and removes it. Only `--inspect` requests information alone. Never run an order against a device whose contents must survive.

## Run one local copy

Use a trusted local checkout or extract the source ZIP. From its directory, check the version and inspect a named disk.

```sh
python3 -IBS run.py --version
sudo python3 -IBS run.py --inspect /dev/sdX
```

Alternatively, use only the portable file.

```sh
python3 -IBS DiskTest-0.9.0-rc.26.pyz --version
sudo python3 -IBS DiskTest-0.9.0-rc.26.pyz --inspect
```

Replace `sdX` with the intended whole disk. A bare name, an absolute device path, or `--device` uses the same input. Omit the name to type it at the prompt. Check the version printed by the exact file. An existing `disktest` shell command might still point to an older installation.

Inspection reports the available identity, capacity, mounts and health. On a potential test disk it also checks the programs the order needs. Elevated inspection looks for current local writers. Stop if the label, unit serial or independent controller mapping disagrees. Inspection does not reserve a disk. Use the exact same file for the order.

**No setup, internet, checksum download or prior installation is needed.** Use a local Linux system with Python 3.11–3.14, GNU coreutils, util-linux including mount and blkid, e2fsprogs, a working sudo environment or administrator account, procfs, sysfs and kernel disk sequence support. Have smartmontools available. Additional read-only sources include sg3-utils, nvme-cli and mmc-utils where applicable. Missing health information is reported. A drive with no usable telemetry requires a separate decision to continue.

## Optional offline setup

From the extracted source use `python3 -IBS run.py setup --user`. The portable file takes the same arguments. For the standalone setup ZIP use `python3 -IBS DiskTest-0.9.0-rc.26-setup.zip --user`. The ZIP starts setup by default. Check the proposed prefix and version. Use [the offline guide](docs/INSTALLATION.md) for system installation, a movable prefix, setup-only updates, rollback, repair and uninstall. Keep the software and its logs on independent storage. Use trusted administrator-controlled software for privileged orders.

## Start a destructive order

Use a dedicated, disposable disk with exclusive ownership. Keep the program, logs and working directory on different storage. Stop external automounters and concurrent storage managers. Do not test storage shared with another host or accessible through an unaccounted alternate path. A local device lock cannot exclude a second computer.

```sh
sudo python3 -IBS DiskTest-0.9.0-rc.26.pyz
```

1. Type the whole device. Inspect its identity, byte capacity, mounted volumes and available health.
2. Enter the Quality Order reference and order brand. Choose whether to save the human transcript.
3. Review the complete plan. The default is a persisted zero write for rotational media and a read with destructive verification for nonrotational media. Select `--mode read` or `--mode zero` explicitly if required. Inspect the chosen mode, particularly on bridges and arrays.
4. Start defaults to No. After Yes, DiskTest rechecks the named device and any reported SMART unit serial before releasing mounts. One Yes approves releasing the listed data mounts and erasing the named disk. A refusal makes no changes to that disk. E edits the order and A starts another inspection. DiskTest never automatically remounts ordinary data volumes or disables swap.
5. Ctrl+C during the test opens status and controls. R or Enter resumes. An unrecognised reply asks again. Ordinary Skip omits a step after settlement. The first long Skip defers the balance and the second omits it. End settles current work and goes to assessment. An unresponsive kernel operation can delay settlement. Never unplug the disk while work is outstanding.

Live root, home, boot, EFI and active swap members are inspection-only. A former operating system or unused EFI signature alone does not exclude a disk. Ambiguous identity, competing use, missing authority and unsafe geometry are reported separately. Do not override a suspected system overlap.

## Read the result

Read both **Drive** and **Order**. A qualifying verified sample can earn PASS with limited coverage even if the long operation was interrupted. Missing health carries a separate warning. A warning for absent health means that firmware condition remains unknown. PASS does not assert sanitisation or completion of an omitted operation. Exit 0 means complete with PASS, 1 indicates an adverse drive result and 2 indicates stopped or incomplete work. Information-only requests have their own successful exit.

The assessment lists the sample, temporary layout when applicable, long transfer and remaining interval. For example, `[512, 4096)` means byte 512 through byte 4095 have no confirmed long coverage. If removal is unconfirmed, inspect the remaining layout before reusing the disk.

The session directory is printed after target resolution and again at close when available. With sudo the default is `/var/log/disktest/`. Use `--log-dir PATH` to select another private location outside the target. Keep `debug.jsonl` private. It includes device and order information. The optional `order.log` retains the same human lines displayed during the run. Terminal colour and transient progress are separate. No session clears scrollback.

## Development and evidence

[Work queue](https://github.com/Julesc013/disktest/blob/dev/TODO.md) · [Source](https://github.com/Julesc013/disktest/tree/dev/source/disktest) · [Qualification](https://github.com/Julesc013/disktest/blob/dev/docs/0.9.0/QUALIFICATION-STATUS.md) · [Releases](https://github.com/Julesc013/disktest/releases)

Run the ordinary tests from a repository checkout. They use disposable files and synthetic observations. The separate guest runs only against file-backed emulated disks. A virtual test cannot establish compatibility with a particular workstation, HBA or firmware.

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -IBS tools/direct_archive.py dist
```

Earlier setup, menu, settings, upgrade, wheel and demo instructions apply to their original releases. The [RC23 tree and tests](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.23) remain available for comparison. Use the separate [Adaptive LSBLK 2.3.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) and [DiskTwin 0.5.0](https://github.com/Julesc013/disktest/releases/tag/disktwin-v0.5.0) downloads for those commands. The legacy companion in the DiskTest development tree belongs to the frozen 2.0 archive. Each product runs and installs on its own.
