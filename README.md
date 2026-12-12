# DiskTest

DiskTest is a Linux workshop drive-testing and qualification tool. It identifies the selected drive, explains what it will do before starting, and records what the drive actually passed or failed. It adapts its procedure to the drive, controller, intended system and permitted operations.

[Downloads](https://github.com/Julesc013/disktest/releases) · [Quick start](docs/QUICKSTART.md) · [Installation](docs/INSTALLATION.md) · [Support matrix](docs/SUPPORT_MATRIX.md)

**Development status:** RC9 failed workshop field acceptance; its automated/public-delivery verification was not physical acceptance. The development branch contains [RC10 corrective implementations](docs/0.9.0/rc10/IMPLEMENTATION-STATUS-2026-12-12.md), but RC10 is not yet released or workshop-qualified. Consult the [resumed engineering report](docs/0.9.0/rc10/RESUMED-ENGINEERING-REPORT-2026-12-12.md), [final exact-source evidence](docs/0.9.0/rc10/FINAL-LOCAL-QUALIFICATION-c0adea1.md) and the [current qualification record](docs/0.9.0/QUALIFICATION-STATUS.md) and use the version-specific documentation packaged with an existing published release.

## Try it without a disk

Download the single-file Python archive (`.pyz`) and `SHA256SUMS` from the same release into an empty folder. On Linux with Python 3.8 or newer, open a terminal in that folder and check the archive before running it. Continue only if the downloaded archive reports **OK**.

```sh
sha256sum --ignore-missing -c SHA256SUMS
python3 -I -S ./DiskTest-*.pyz --simulate sata-hdd --interactive --no-log
```

The simulator uses a fictional drive and makes no hardware changes. Open **Details** to inspect the plan, **Options** to change preferences, and **Start** to run it. [More terminal examples](docs/TERMINAL_GALLERY.md).

[Inspect the actual text-only terminal tour and reproduction commands.](docs/TERMINAL_GALLERY.md)

## What DiskTest tests

**Ordinary drive testing can erase all data on the selected disk, even if its full-device step is a read.** The proposed procedure shows every permitted operation before approval.

| Drive or selection | Usual full-device operation |
| --- | --- |
| Ordinary generic HDD | Persisted zero write |
| Ordinary SATA/SAS/NVMe SSD | Full logical read |
| Ordinary HP/HPE | Full logical read by default; an explicitly authorized HDD zero write remains available |
| Preserve data | Eligible full logical read; no host writes, firmware-test starts, discard or detach |
| EMC/Sun/3PAR specialist | Permitted observations and eligible full logical read only; separate intended-system acceptance |
| Protected, locked, incompatible or unsafe target | Only permitted information gathering; no unauthorized active test |

Ordinary procedures add the applicable health observations, self-tests, temporary filesystem checks and verified samples. Exact checkpoint recovery and targeted retests help resolve interruptions or errors without inventing coverage. See the [workshop procedure](docs/WORKSHOP_PROCEDURE.md) for the complete sequence and the [recovery guide](docs/RUN_RECOVERY.md) for its limits.

## Test a real drive

1. Use the [administrator-managed installation](docs/INSTALLATION.md#first-workshop-system-installation) and an authorized expendable drive. Keep evidence on separate storage.
2. Run `sudo /usr/local/bin/disktest`, choose your log level and select the drive only after matching its physical model, serial and capacity.
3. Review the work order and **Details**. Select **Preserve data** when appropriate. Do not start if the target, permissions or effects are uncertain.
4. Read **Result**, **Why** and **Next** after the run. Ctrl+C opens the control view; check actual worker settlement before removing a drive.

| Result | What to do |
| --- | --- |
| **PASS** | Required technical checks completed; apply any separate deployment acceptance criteria. |
| **FAIL** | A demonstrated drive fault; keep it out of service and follow the workshop failure disposition. |
| **HOLD** | Neither PASS nor FAIL is established; follow the specific remaining evidence or connection instructions. |
| **STOP** | Active testing is unsuitable or unsafe on this route; preserve the evidence and follow the stated specialist or safety action. Permitted information and local checks may already be complete. |

For multiple approved disks, see [parallel bench testing](docs/WORKSHOP_PROCEDURE.md#parallel-bench-testing). The physical qualification and company acceptance requirements are separate from software delivery.

## Display and recording

The screen and activity file use the same transcript renderer and independent level choices. Normal is the default display. The optional operator activity file is off by default; choose a level or supply an explicit destination to enable recording. A separate private Debug journal records each meaningful invocation even if the operator file is disabled.

| Level | What you see and record |
| --- | --- |
| None | No routine display or operator file, as selected; essential interactive controls and the private Debug journal remain. |
| Concise | Selected drive, reviewed procedure, every stage and progress milestone, important findings, coverage and actionable result. |
| Normal | Concise plus disk-relevant native commands and results. Full-surface operations group repeated successful checkpoints into a single task; material failures remain visible. |
| Verbose | Human-readable technical activity: every actual native command and meaningful result, with repeat observations compacted within a task; structured data uses labelled rows. |
| Debug | Complete ordered machine events, exact argv, observed raw bytes and internal decisions (JSONL). |

Colour and live progress are terminal presentation. A full-surface task redraws one overall progress row; ordinary human files retain the settled task and material changes rather than every native transfer tick. `--log-history display` additionally selects settled logical buffer retention for other progress. Neither mode rewrites a file. The private Debug journal always retains the full machine event history.

Ordinary startup uses the system's native `lsblk` and falls back to bounded kernel inventory if it cannot obtain a usable listing. Numbered choices exclude observed mounted/mapped, read-only and uncertain disks. Exact references remain available for independent identity and safety checks. Review the full selected identity independently. When recording is enabled, the default per-drive activity file is written in the verified operator’s home, for example `~/QO123456_DELL_MODEL_SERIAL.log.txt`. Enter a work-order reference when prompted or supply `--work-order QO123456`; an unavailable reference becomes `NO-ORDER`. Choose a safe destination on separate host storage. The selected default-named activity file opens when the job starts; backing out of an unopened draft does not create another file. Existing files are never overwritten. Requested report and recovery names share its identity stem and ordinary default exports go directly to the verified home. Private Debug journals remain in `~/.local/state/disktest/logs/` (or applicable XDG state location; direct root uses `/var/log/disktest/`). `--no-log` disables only the optional operator file and its automatic recovery companion. Help and version remain file-free. For unattended testing, leave stage pauses off and use Auto recovery. Brief verified read-only target contention can clear through bounded fresh checks, while persistent or unsafe ownership remains restrictive. Completed exact payload evidence is kept separately from required persistence. See [run recovery](docs/RUN_RECOVERY.md).

## Run, install or develop

| Distribution | Use |
| --- | --- |
| Python archive (.pyz) | Portable single-file application; uses the host Python interpreter |
| Installable ZIP | Complete source, documentation, verification tools and managed installer |
| Wheel (.whl) | Ordinary-user Python virtual environment |
| Python source (.tar.zst) | Extract and rebuild or inspect the ordinary Python project |

See the [installation guide](docs/INSTALLATION.md) for verified downloads and setup, status, doctor, upgrade, cleanup, recover, rollback and removal. Real work uses applicable installed Linux storage utilities. `--help` explains commands, `--doctor --no-log` checks the host tools without choosing a disk, and `--list-scenarios --no-log` lists safe simulations.

## Further information

[Settings and policy](docs/SETTINGS_AND_POLICY.md) · [Diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md) · [Physical qualification](docs/PHYSICAL_QUALIFICATION.md) · [Qualification status](docs/0.9.0/QUALIFICATION-STATUS.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md)

[Report an issue](https://github.com/Julesc013/disktest/issues) with the version, Linux/controller details, expected and observed behavior, and a redacted log. Preserve consistent aliases for drive identities. No license terms have yet been declared.
