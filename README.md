# DiskTest

DiskTest helps a Linux workshop answer three questions about a drive: **Which drive am I testing? What will the test do to it? What did it actually pass?** It checks what the system can see, shows the proposed operations for your approval, and records completed checks, failures and anything it could not verify.

[Download the application used in these examples](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6) · [All releases](https://github.com/Julesc013/disktest/releases) · [Quick start](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/QUICKSTART.md) · [Installation](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/INSTALLATION.md)

## Start with a download

Try the simulator first. You need Linux and Python 3.8 or newer. You can do this without connecting a test drive, installing DiskTest or using administrator privileges.

1. Open the download linked above. Under **Assets**, download the file ending in `.pyz` and the file named `SHA256SUMS` into the same empty folder.
2. Open a terminal in that folder. Run the commands below in order. Continue only if the checksum reports **OK** for the downloaded application.
3. In the simulation, open **Details** to inspect the proposed work. Choose **Start** to see the simulated procedure, or **Quit** to leave. The example uses a fictional hard drive and disables file logging.

```sh
sha256sum --ignore-missing -c SHA256SUMS
python3 -I -S DiskTest-0.9.0-rc.6.pyz --simulate sata-hdd --interactive --no-log
```

![DiskTest options and review in an 80-column terminal](https://raw.githubusercontent.com/Julesc013/disktest/v0.9.0-rc.6/docs/images/keyboard-80x24-options.png)

The review screen shows the selected target, proposed work and available controls. [More terminal examples](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/TERMINAL_GALLERY.md).

## One procedure adapted to the drive

**A normal real-drive procedure can erase all data on the selected drive.** The full-device workload is only one part of the plan. Even a drive with a full-read default can receive writes during temporary partition, filesystem or sample checks.

| Drive or selection | Usual full-device operation | Other work or restrictions |
| --- | --- | --- |
| Ordinary generic HDD | Full persisted zero write | Health, supported self-test, temporary metadata/filesystem, verified samples and cleanup |
| Generic SATA/SAS/NVMe SSD | Full logical read | Health, supported self-test, temporary metadata and verified samples; final discard is opt-in |
| Ordinary HP/HPE | Full logical read by workshop default | Common applicable work; explicitly selected or required eligible HDD zeroing remains available |
| Preserve data | Eligible full logical read | Read-only observations; no host writes, firmware-test starts, discard or detach |
| EMC/Sun/3PAR specialist | Eligible full logical read | Preserve contents/configuration, retain observations and intended-system acceptance obligations |
| Active, conflicting, unsupported or unsafe endpoint | Supported observations where safe | Explicit hold or handoff with missing coverage explained |

## Review, control and record

1. **Prepare the bench.** Follow the [system installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/INSTALLATION.md#first-workshop-system-installation) for a trusted administrator-owned installation. Confirm which physical drive is expendable, which changes are authorized and where its log will be kept. Choose a log destination on separate storage.
2. **Select the target.** Start the installed workshop command with `sudo /usr/local/bin/disktest`. Choose the log level and compare the listed model, serial and capacity with the physical label. No drive is selected by default.
3. **Read the proposed work.** Open **Details** for commands and required checks. **Options** changes settings. If the drive must retain its contents, select **Preserve data** and review the resulting restrictions. Leave Start at **No** whenever the target or scope is uncertain.
4. **Watch and finish.** Ctrl+C opens the control view. Check the reported worker state before taking further action. At the end, read **Result**, **Why** and **Next**, including any missing checks. Save the qualification report if required.

[Workshop procedure](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/WORKSHOP_PROCEDURE.md) · [Physical qualification](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/PHYSICAL_QUALIFICATION.md) · [Settings and policy](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/SETTINGS_AND_POLICY.md)

## Understand the result

| Result | What to do with it |
| --- | --- |
| PASS — procedure completed | Review the evidence for the approved procedure and apply your deployment acceptance criteria. |
| FAIL DRIVE | Record the demonstrated fault and follow your workshop's fault disposition. |
| HOLD | Read the missing requirement, conflicting observation or current-use restriction before deciding on further work. |
| TRANSFER | Hand the evidence to the intended system or specialist. The summary distinguishes diagnostic observations from completed local checks. |
| STOPPED UNSAFE | Read the hazard and resolve it before attempting another procedure. |

## Choose how to use it

| I want to… | Use |
| --- | --- |
| Try DiskTest on one machine | The single-file `.pyz` shown above. It contains the application and uses the host Python interpreter. |
| Read the source or run without installing | Extract the complete source ZIP. Keep `disktest.py` beside `disktest_core/`. Run the launcher from that directory. |
| Install a workshop command | Use `install.py` from the verified source ZIP. It previews by default. The installation guide covers user, system, custom and portable prefixes, upgrades, rollback and removal. Elevated runs require administrator-controlled code and interpreter paths. |
| Use Python packaging | Use the wheel in an ordinary user virtual environment, or build the wheel offline from the source distribution. The wheel's console entry refuses elevated use. |

## Discover and configure

Run `--help` for commands, `--doctor --no-log` for the host tool inventory, or `--list-scenarios --no-log` for other simulations. Supply those arguments after the same Python interpreter and archive name used above. Real operations use the applicable installed Linux utilities. [Support matrix](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/SUPPORT_MATRIX.md) · [Diagnostics and limits](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/DIAGNOSTICS_AND_LIMITS.md).

## Display, activity logs and recovery

Screen detail and file recording are independent. Choose **Debug** logging for detailed workshop feedback, **Verbose** for a complete human-readable record, or **None** for no activity file. Concise and Normal logs are summaries. Recovery can reuse reviewed settings in a fresh run. It requires fresh target approval and starts with no inherited coverage. [Recovery guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/RUN_RECOVERY.md).

## Documentation and development

[Architecture](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/ARCHITECTURE.md) · [Release evidence](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/0.9.0/QUALIFICATION-STATUS.md) · [Roadmap](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/ROADMAP.md) · [Contributing](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/CONTRIBUTING.md) · [Report an issue](https://github.com/Julesc013/disktest/issues)

For a bug report, include the program version, Linux and controller details, expected and observed behavior, and a redacted log. Replace real serial numbers with consistent aliases so observations can still be matched to the same drive.

### License

No license file is currently included. Licensing terms have not been declared.
