# DiskTest

DiskTest is a Linux terminal application for testing storage drives. It identifies the selected drive, builds a procedure for its hardware and intended use, and reports what was verified, what failed and what still needs attention.

[Downloads](https://github.com/Julesc013/disktest/releases) · [Quick start](docs/QUICKSTART.md) · [Installation](docs/INSTALLATION.md) · [Supported hardware and tools](docs/SUPPORT_MATRIX.md)

**A normal test can erase data, even when the full-drive step is a read.** Try the simulator first. Only test an authorized drive after checking its physical label, current use and proposed operations.

## Try it without a drive

Use Linux and Python 3.8 or later with zlib support. Download the **portable `.pyz`** and **`SHA256SUMS`** from the same trusted release into an empty directory. In that directory, run:

```sh
sha256sum --ignore-missing -c SHA256SUMS &&
python3 -I -S ./DiskTest-*.pyz --simulate sata-hdd --interactive --no-log
```

Check that the archive reports **OK**. The simulation uses a fictional drive. Open **Details** to see the operations, **Options** to adjust the plan, then **Start** to try it. Ctrl+C opens the controls during a run. Check the worker status before disconnecting any real drive.

## Install or move it

| Goal | What to use |
| --- | --- |
| Run without installing | Move the verified `.pyz` anywhere and run it with Python. |
| Install for your account | Extract the verified **`-python.zip`** and run the guided setup below from the extracted folder. |
| Install for a workshop | Follow the [administrator installation](docs/INSTALLATION.md#first-workshop-system-installation). Never elevate a script in a user-writable download directory. |
| Move a managed installation | Choose a [portable prefix](docs/INSTALLATION.md#local-installation) and move the whole folder while idle. |
| Develop or use a virtual environment | See the [wheel and source options](docs/INSTALLATION.md#choose-a-distribution) and [contributor guide](CONTRIBUTING.md). |

```sh
python3 -I -S install.py setup --scope user
```

Review the destination and type `APPLY` to install. Enter cancels. Check the installed command with `"$HOME/.local/bin/disktest" --version`. Use `--doctor --no-log` to check available host tools. Installation does not select a disk.

## Test and interpret a drive

1. Use a trusted system installation. Run `sudo /usr/local/bin/disktest`, then match the model, serial and capacity to the physical drive. Keep evidence on separate host storage.
2. Review every step. Ordinary HDDs usually receive a full zero write. SSDs and ordinary HP/HPE drives default to a full read. Other steps may write samples or create a temporary filesystem. Choose **Preserve data** to exclude writes. Specialist drives have separate restrictions.
3. Read **Result**, **Why** and **Next** together. A single I/O error does not establish a defective drive.

| Result | Meaning |
| --- | --- |
| **PASS** | Required checks completed. Apply any separate deployment criteria. |
| **FAIL** | Evidence established a drive fault. Keep it out of service. |
| **DISKTEST ERROR** | DiskTest could not complete or deliver the requested assessment. Keep the evidence and investigate the reported cause. |
| **STOP** | The current setup or target cannot proceed safely under this procedure. |

For a qualification, wait for the result after **Finalizing evidence**. A completed step or a prepared job file cannot release stock. The screen and optional activity file have independent detail levels. The activity file defaults to off. `--no-log` still keeps private diagnostic and job records. Redact identifiers and personal paths before [reporting a problem](https://github.com/Julesc013/disktest/issues).

[Procedure and parallel testing](docs/WORKSHOP_PROCEDURE.md) · [Recovery](docs/RUN_RECOVERY.md) · [Settings and logs](docs/SETTINGS_AND_POLICY.md) · [Diagnostics](docs/DIAGNOSTICS_AND_LIMITS.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md)

No license terms have been declared.
