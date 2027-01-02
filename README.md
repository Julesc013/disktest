# DiskTest

**Development branch · planning only.** The [new outlines and test inputs](https://github.com/Julesc013/disktest/tree/1c25af47d520f7f4fee2e7d3c8d3a974fb8a66c9/direct) live under `direct/`. Start with [the queue](TODO.md#next-action) and [checkout instructions](docs/0.9.0/rc14/HANDOFF.md#restart-checkout). The repository-root launcher and guide below still describe RC23. No new disk-testing build has been released.

[Latest stable download](https://github.com/Julesc013/disktest/releases/latest) · [Stable user guide](https://github.com/Julesc013/disktest/blob/367e59f98f16512a678aa194628821c87a4e5681/README.md) · [All releases](https://github.com/Julesc013/disktest/releases)

**DiskTest 0.9 RC23 for Linux** · [Quick start](docs/QUICKSTART.md) · [Installation](docs/INSTALLATION.md) · [Supported drives](docs/SUPPORT_MATRIX.md) · [Operator guides](docs/README.md) · [Downloads](https://github.com/Julesc013/disktest/releases)

DiskTest checks the condition of a drive and records exactly what the order proved. An ordinary HDD defaults to a full zero pass. An eligible SSD defaults to a full read. You can choose Read, Write, Verify or a supported firmware self-test in the preview.

**Approving a physical order can erase data, including during Read or Extended SMART.** Every qualification needs a verified write sample. For metadata only, use inventory. Use `--demo` for a fictional rehearsal.

## Start from one download

In a Linux terminal run `python3 -IBS DiskTest-0.9.0-rc.23.pyz` from the download directory. For the installer ZIP or source archive, extract it and run `python3 -IBS run.py` inside the folder. The same command works from a checkout. Choose a fictional drive, inventory, settings, physical selection or setup. Only system installation and physical selection require administrator approval.

To [install or update](docs/INSTALLATION.md) use the new download's menu or append `setup --scope user` or `setup --scope system`. Use the new copy first when an older installer refuses the update. An installed RC23 accepts `disktest setup PATH` and `disktest update PATH`. No separate checksum download is needed.

On the approval screen, Change lets you revise the plan. Cancel discards those edits. Recheck the overwrite warning each time. At review, compare the approved work with the confirmed byte counts. A **Sample + health only** result leaves the long operation unfinished. See [how to read a result](docs/QUICKSTART.md#decide-what-you-can-sign-off).

## Select a physical drive

Run `sudo /usr/local/bin/disktest` from a technician terminal. Only eligible drives appear. An unambiguous number can select immediately. Use Enter for an ambiguous number or after arrows, a short name or a listed path. See [picker troubleshooting](docs/QUICKSTART.md#if-the-picker-stops). Check the model, serial and capacity against the label. If prompted on a dedicated station, type `setup` to review the local adapters for this boot. Confirm only the approved connections. Setup rescans without starting an order. Check [exclusions](docs/SUPPORT_MATRIX.md) if the drive is absent. [Upgrade an existing system installation](docs/INSTALLATION.md#upgrade-a-workshop-station).

The temporary physical route verifies the local program online and starts a private system copy for the session. Both routes require a [designated station](docs/INSTALLATION.md#workshop-station-checklist). Software checks use synthetic observations, disposable files and virtual hardware. Physical compatibility remains unverified.

Choose literal [order and brand defaults](source/disktest/README.md#order-and-brand-defaults) with `--settings --edit`. The order starts with editable `QO`. The default reference format accepts free text.

## Try it without a drive

As an ordinary user in the checkout or the extracted installer ZIP, use a Python 3 interpreter with isolated startup.

```sh
python3 -IBS run.py --version
python3 -IBS run.py --help
python3 -IBS run.py --demo
```

The guided run uses a disposable file and fictional hardware responses. Select the listed drive. Edit the white `QO` prefill with Backspace and the cursor keys, or press Enter for an optional blank reference and again to accept an unambiguous observed maker. At `Yes │ [No] │ Change │ Exit`, Enter on No leaves the screen unchanged. Left then Enter approves the displayed rehearsal. Right then Enter opens Change. On Verify, Write and Compare each progress from 0 to 100% against their own confirmed bytes. To run a fictional order without prompts, choose a workload and print its report.

```sh
python3 -IBS run.py --scripted verify --report
python3 -IBS run.py --fixture sas-direct --scripted write --tail-sample --report
python3 -IBS run.py --fixture sas-direct-ssd --scripted read --report
python3 -IBS run.py --fixture sas-direct-pi2 --scripted verify --tail-sample --report
```

The direct examples issue real aligned I/O against a private file. Their controller, namespace, firmware and telemetry are simulated. The guided interface supports Ctrl+C for a live assessment and controls. A condition grade and procedure completion are separate. A sample-based PASS retains its omitted work and never certifies a zeroed disk.

Orders and metadata inventory automatically retain a private diagnostic under `~/.local/state/disktest/logs` for an ordinary account unless XDG or a saved override selects another path. Zstandard level 3 is preferred, with gzip fallback. Operator text logging remains an independent option. See [controls, colours and recovery](source/disktest/README.md#scrolling-console-and-automatic-diagnostics).

## Inspect Linux metadata

```sh
python3 -IBS run.py --inventory
python3 -IBS run.py --inventory --json
```

Inventory reads Linux block and SCSI metadata without opening a disk. A unit without a block queue can still appear with unknown geometry. Look for warnings about an incomplete list. If an attachment changes, rescan before relying on its details. NVMe namespace IDs appear alongside their observed parent. A disk name, an ID or a reported protection type never authorises a command. Inventory accepts no target path and cannot be combined with a simulated order.

## Save settings or a report

```sh
python3 -IBS run.py --settings
python3 -IBS run.py --settings --help
python3 -IBS run.py --settings --edit --preview
python3 -IBS run.py --settings --display normal --record verbose --log-directory "$HOME" --preview
python3 -IBS run.py --scripted read --save-report --keep-state
```

Preferences default to `~/.config/disktest/preferences.json` and respect `XDG_CONFIG_HOME`. The application keeps compatible preferences through an upgrade. It never saves drive selection or consent. In the editor use Up and Down to select a field, Left and Right to change choices and Enter to edit a path. Remove `--preview` to save with Apply. Use [settings and private output](source/disktest/README.md#settings-and-private-output) for portable, per-user and system installations. A default scripted order keeps only its private diagnostic archive after a successful close.

A requested report failure returns status 3 for a scripted order. The condition grade, full coverage and delivery status are separate. See [save and verify a report](docs/QUICKSTART.md#try-a-fictional-drive) for a complete example. A direct SAS fixture also needs `--keep-native` to retain its replies.

## Development

[Application source](source/disktest) · [Active regression tests](tests/engine) · [Engineering results](docs/WORK_0.9.0.md) · [Recovery](docs/0.9.0/rc14/HANDOFF.md)

```sh
python3 -IB -m unittest discover -s tests/engine -t . -v
python3 -B -m tests.engine.measure_workshop
```

For release scope and remaining work, use the [work queue](TODO.md). [Adaptive LSBLK](https://github.com/Julesc013/disktest/blob/alsblk-v2.3.0/docs/alsblk/README.md) has its own [2.3.0 downloads](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0). The [standalone program](source/alsblk/alsblk.py) and setup ZIP work without DiskTest.
