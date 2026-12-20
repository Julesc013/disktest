# DiskTest

**DiskTest 0.9 development** · [Work plan and status](TODO.md) · [Implementation handoff](docs/0.9.0/rc14/HANDOFF.md) · [Changelog](CHANGELOG.md). RC14 is an [offline model](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md). This checkout still runs the [archived RC13 program](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.13), which failed qualification. The directions below describe that interface for simulation and comparison only. Do not use it on real drives.

DiskTest is a Linux terminal application for testing storage drives. It identifies the selected drive, builds a procedure for its hardware and intended use, and reports what was verified, what failed and what still needs attention.

[Downloads](https://github.com/Julesc013/disktest/releases) · [Quick start](docs/QUICKSTART.md) · [Installation](docs/INSTALLATION.md) · [Supported hardware and tools](docs/SUPPORT_MATRIX.md) · [All guides](docs/README.md)

**A normal test can erase data, even when the full-drive step is a read.** Try the simulator first. Only test an authorized drive after checking its physical label, current use and proposed operations.

## Try it without a drive

**Using the checkout or extracted installer ZIP?** Open a Linux terminal in the folder containing `run.py` and `install.py`. You need Python 3.8 or later with zlib support. Run the demo as your regular user. Keep the `source/` directory beside the two scripts.

```sh
python3 -I -S run.py --simulate sata-hdd --interactive --no-log
```

**Prefer one file?** Download the portable `.pyz` and `SHA256SUMS` from the same trusted [release](https://github.com/Julesc013/disktest/releases) into an empty directory. Check the download first. Continue only if the output names your exact `.pyz` file and reports `OK`.

```sh
sha256sum --ignore-missing -c SHA256SUMS
```

With just that one portable archive in the directory, start the demonstration.

```sh
python3 -I -S ./DiskTest-*.pyz --simulate sata-hdd --interactive --no-log
```

Look for **SIMULATION**. Select row **1**, confirm the fictional drive and keep its detected brand. At the [review screen](docs/QUICKSTART.md#walk-through-the-interactive-demo), open **Details** to examine the operations or **Options** to change the proposal. Choose **Yes** at **Start this procedure** to practise. Ctrl+C opens the controls during a run. Use **Quit** to leave. The final **Target** line identifies the simulation. A demo result says nothing about a physical drive.

### Choose the long step

Keep **Auto** for the ordinary full-drive procedure. To shorten a run, open **Options**, choose **Extended surface** in the coverage settings, then select **SMART Long** or **Skip**. Both retain the other applicable checks, including any approved writes. Read the displayed plan before Start. [The surface guide](docs/SURFACE.md) explains FAST, live progress, finishing a cycle and retrying outstanding checks.

### Useful commands from a checkout

| Task | Command |
| --- | --- |
| Preview an SSD procedure without running its tests | `python3 -I -S run.py --simulate sata-ssd --plan-only --no-log` |
| List the fictional drives and fault cases | `python3 -I -S run.py --list-scenarios` |
| See the operations and which ones change data | `python3 -I -S run.py --list-steps` |
| Check available host tools without choosing a drive | `python3 -I -S run.py --doctor --no-log` |

After installation, replace `python3 -I -S run.py` with `disktest`. Use `--help` for the full command reference. The optional operator log is off by default. DiskTest still writes private diagnostic records during these checks.

## Install or move it

| I want to… | Use |
| --- | --- |
| Run a demonstration without installing | Either command above. Keep the `.pyz` as one file or keep the complete source folder together. |
| Install for my account | Extract the verified **`-python.zip`**. Use the guided setup below. |
| Install on a workshop bench | Follow the [administrator instructions](docs/INSTALLATION.md#first-workshop-system-installation). Never elevate a downloaded script in a user-writable directory. |
| Move an installation | Choose a [portable prefix](docs/INSTALLATION.md#local-installation) and move the whole folder while idle. |
| Integrate DiskTest into an existing workflow | See [commands and settings](docs/SETTINGS_AND_POLICY.md), [job history](docs/RUN_RECOVERY.md) and the [qualification report](docs/QUALIFICATION_REPORT.md). |
| Work on the code | Use the [contributor guide](CONTRIBUTING.md). The wheel and `.tar.zst` are [Python packaging options](docs/INSTALLATION.md#choose-a-distribution). |

From the extracted installer folder, run the following as your regular user.

```sh
python3 -I -S install.py setup --scope user
```

Check the destination. Enter cancels the confirmation prompt. Type `APPLY` to install. Check the installed command and available host tools without selecting a disk.

```sh
"$HOME/.local/bin/disktest" --version
"$HOME/.local/bin/disktest" --doctor --no-log
```

## Test and interpret a drive

1. Use a trusted system installation. Run `sudo /usr/local/bin/disktest`, then match the model, serial and capacity to the physical drive. Keep evidence on separate host storage.
2. Review every step. Ordinary HDDs usually receive a full zero write. SSDs and ordinary HP/HPE drives default to a full read. Other steps may write samples or create a temporary filesystem. Choose **Preserve data** to exclude writes. Specialist drives have separate restrictions.
3. During a fault, check the active worker and the next action. Wait for the worker to settle before disconnecting a drive. A missing response, a percentage or an estimated finish time cannot establish safe removal.
4. Read **Result**, **Why** and **Next** together. A single I/O error calls for investigation. A health summary alone cannot confirm the full procedure.

| Result | Meaning |
| --- | --- |
| **PASS** | All required checks completed. Check the recorded action to distinguish a full read, persisted write and verified write. |
| **PASS · FAST** | The approved shorter procedure passed. Full surface coverage remains unproved. Use only for an order accepting FAST. |
| **CANCELLED** or **INCOMPLETE** | Setup ended without approval, or a session ended before qualification. Check the retained evidence for possible effects. |
| **DIAGNOSTICS COMPLETE** | The requested information was collected. The drive remains unqualified. |
| **BLOCKED** | A documented restriction or outstanding acceptance decision prevents qualification. Inspect the missing checks and next action. |
| **HOLD** | Set the drive aside. Review the missing requirement, failed observation or outstanding effect before any retry. |
| **FAIL** | Evidence established a drive fault. Keep it out of service. |
| **DISKTEST ERROR** | DiskTest could not complete or deliver the requested assessment. Keep the evidence and investigate the reported cause. |
| **STOP** | The current setup or target cannot proceed safely under this procedure. |

An eligible [open job](docs/SURFACE.md#continue-an-open-job) offers **Retry outstanding work**. Review the retained checks, missing ranges and effects. Choose **Go** to continue or **Back** to leave the job unchanged. **Done** closes it. **New test** starts fresh setup.

For a qualification, wait for the result after **Finalizing evidence**. A completed step or a prepared job file cannot release stock. The screen and optional activity file have independent detail levels. The activity file defaults to off. `--no-log` still keeps private diagnostic and job records. Redact identifiers and personal paths before [reporting a problem](https://github.com/Julesc013/disktest/issues).

[Procedure and parallel testing](docs/WORKSHOP_PROCEDURE.md) · [Recovery](docs/RUN_RECOVERY.md) · [Settings and logs](docs/SETTINGS_AND_POLICY.md) · [Diagnostics](docs/DIAGNOSTICS_AND_LIMITS.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md)

No license terms have been declared.
