# DiskTest

**An adaptive Linux drive-testing and qualification workflow.**

DiskTest identifies a drive, checks its current state, builds an applicable procedure and records what actually completed. Native Linux storage tools work through one reviewed interface with explicit target approval, checked operation effects and clear results.

[Downloads](https://github.com/Julesc013/disktest/releases) · [Quick start](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/QUICKSTART.md) · [Installation](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/INSTALLATION.md) · [Support](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/SUPPORT_MATRIX.md) · [Terminal gallery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/TERMINAL_GALLERY.md)

![DiskTest options and review in an 80-column terminal](https://raw.githubusercontent.com/Julesc013/disktest/v0.9.0-rc.6/docs/images/keyboard-80x24-options.png)

Actual application output using synthetic hardware. The gallery demonstrates software behavior; it does not establish acceptance of a physical drive.

## Start with a download

Use a complete release download for the workflow described here. Its linked guides match that download; files on a selected repository branch may differ. Linux and Python 3.8 or newer are required. Prefer a maintained interpreter. The application uses the Python standard library. Real storage work also requires the native utilities applicable to the selected procedure.

**For a first try, download the single-file Python archive (`.pyz`).** Compare its SHA-256 with the matching entry in the release's `SHA256SUMS`. You can then name the verified file `disktest.pyz` and keep it in a folder such as `~/Tools/DiskTest/`. Open a terminal in that folder and run:

```sh
python3 -I -S disktest.pyz --simulate sata-hdd --interactive --no-log
```

Inspect an SSD plan without running the simulated procedure:

```sh
python3 -I -S disktest.pyz --simulate sata-ssd --plan-only --no-log
```

Simulation does not access real drives. These examples disable activity-file recording. The archive contains the application, not a Python interpreter.

## Choose how to use it

| Route | How to run it | Benefits and local effects |
| --- | --- | --- |
| Single-file portable | Run the verified `.pyz` with `python3 -I -S` and its filename or quoted full path. | One file, no extraction, installation or PATH change. Requires Python and applicable native tools. |
| Portable source folder | Extract the entire source ZIP; from that folder run `python3 -I -S disktest.py`. | Readable source, installer, guides and retained evidence. Keep `disktest.py` beside `disktest_core/`; the launcher alone is not the application. |
| Command for your account | From extracted source, preview `python3 -I -S install.py --scope user`, then repeat with `--apply`. Run `"$HOME/.local/bin/disktest"`. | Owned installation under `~/.local`, with status, upgrade, rollback and removal. No administrator authority is granted. |
| Custom or movable folder | Add `--scope custom --prefix "$HOME/Scripts/disktools"`, or use `--scope portable` with that prefix; preview, then add `--apply`. | Run `"$HOME/Scripts/disktools/bin/disktest"`. Portable installations can move on the same host while their recorded interpreter remains available; optional absolute shell hooks need reactivation. |
| Workshop system command | In a verified administrator-controlled source directory, preview `sudo /usr/bin/python3 -I -S install.py --scope system`, then repeat with `--apply`. | Installs under `/usr/local`; run `sudo /usr/local/bin/disktest` for authorized real work. No setuid helper, sudoers entry or automatic updater. |
| Python virtual environment | Install the downloaded wheel with the environment's `python -m pip install --no-index --no-deps WHEEL_FILE`. | Ordinary isolated Python package; pip owns its lifecycle. Its console refuses elevated use. |
| Build from Python source | Use the source distribution with a local packaging frontend to build a wheel offline. | Compact application/build source; building writes a wheel without installing it. Full operator guides and the managed installer come in the source ZIP. |

The release page supplies exact asset names, checksum commands and copyable examples. The [installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/INSTALLATION.md) covers first-time system setup, PATH, shell activation, upgrades, status, rollback and removal. Installer previews are read-only; `--apply` performs the displayed changes. Portable execution can still write activity logs when recording is enabled. Use administrator-controlled code and interpreter paths for elevated work; do not elevate a user-writable installation or environment.

Adaptive LSBLK is an optional independent companion. DiskTest can use an existing supported inventory provider, stock `lsblk` or kernel observations. It never silently replaces the companion or installs native packages.

## One procedure adapted to the drive

**Normal qualification can erase all data.** A full-read workload does not by itself make the whole procedure non-destructive: applicable temporary metadata, filesystem and sample writes can still be included. Review the actual plan.

| Drive or selected scope | Typical full-device work | Other applicable work |
| --- | --- | --- |
| Ordinary generic HDD | Full persisted zero write | Health, supported self-test, temporary metadata/filesystem, verified samples and cleanup |
| Generic SATA/SAS/NVMe SSD | Full logical read | Health, supported self-test, temporary metadata and verified samples; final discard is opt-in |
| Ordinary HP/HPE | Full logical read by workshop default | Common applicable work; explicitly selected or required eligible HDD zeroing remains available |
| Preserve data | Eligible full logical read | Read-only observations; no host writes, firmware-test starts, discard or detach |
| EMC/Sun/3PAR specialist | Eligible full logical read | Preserve contents/configuration, retain observations and intended-system acceptance obligations |
| Active, conflicting, unsupported or unsafe endpoint | Supported observations where safe | Explicit hold or handoff with missing coverage explained |

Identity, geometry, media, security, current use, tool capabilities and work requirements determine the proposal. Ordinary HP/HPE branding is not a write prohibition; explicit 3PAR evidence takes specialist precedence. Selecting preservation never waives an unmet requirement. DiskTest does not change sector format, disable protection information, unlock encryption or repair firmware.

For a trusted system installation, `sudo /usr/local/bin/disktest` starts the reviewed workshop flow. Select the exact target and compare its physical label, serial and capacity. Check the work order, data/layout warnings, proposed operations and required evidence before approving. No drive is preselected; Start defaults to No. Mounted, system, active and unresolved-use targets remain technical holds. See the [workshop procedure](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/WORKSHOP_PROCEDURE.md).

## Review, control and record

Options changes the proposed coverage and run settings. Details explains the plan, exact commands and retained observations. Help explains the current choice; Back returns to the previous view. Changing the target or material scope requires new approval.

During work, Ctrl+C opens the current status/control view with observed progress, activity and recording state. Repeated Ctrl+C retains those controls. A continuing or unresolved worker is not described as safely paused. Required ownership remains held until the actual activity can be accounted for.

Display and file recording are independent. Log choices are **None, Concise, Normal, Verbose and Debug**. Meaningful invocations enable recording by default; choose None or `--no-log` to disable it. Help and version queries create no activity file. Log destinations must remain safe for the selected drive. Qualification-report export is optional.

Recovery can reuse reviewed settings in a fresh run. It never imports earlier approval, worker ownership or completed coverage, and it does not undo earlier changes to a drive. See [run recovery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/RUN_RECOVERY.md).

## Discover and configure

From the folder containing the verified single-file archive:

```sh
python3 -I -S disktest.pyz --help
python3 -I -S disktest.pyz --doctor --no-log
python3 -I -S disktest.pyz --list-scenarios --no-log
python3 -I -S disktest.pyz config show --json --no-log
```

These helpers do not start a drive procedure. The doctor reports observed tool presence and capabilities; those observations do not prove suitability for a particular target. Typical Linux tools include `smartmontools`, `util-linux`, `coreutils`, `fio` (Flexible I/O Tester), `parted`, `e2fsprogs`, `sg3-utils`, `hdparm` and `nvme-cli`. The applicable subset depends on the procedure. See [settings and policy](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/SETTINGS_AND_POLICY.md) and [diagnostics and limits](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/DIAGNOSTICS_AND_LIMITS.md).

## Understand the result

| Disposition | Meaning |
| --- | --- |
| PASS — procedure completed | Required technical evidence for the approved procedure is established; deployment acceptance is separate. |
| FAIL DRIVE | Established evidence indicates an unacceptable device condition. |
| HOLD | Missing, contradictory or incomplete evidence, current use or another restriction prevents qualification. |
| TRANSFER — diagnostics only | Useful observations retained; a compatible intended environment or backend is still needed. |
| TRANSFER — local checks completed | Required permitted local work completed; specialist intended-system acceptance remains pending. |
| STOPPED UNSAFE | A specific hazard stopped progression. |

The summary separates the result, its cause, next action, achieved/missing coverage and recording delivery. A completed write is not a readback; progress bytes are not completed coverage. Automated software, simulation and regular- file tests do not establish physical controller, cache, firmware or operator acceptance. The selected release includes its exact validation record.

## Documentation and development

[Quick start](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/QUICKSTART.md) · [Installation and lifecycle](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/INSTALLATION.md) · [Support matrix](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/SUPPORT_MATRIX.md) · [Physical qualification](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/PHYSICAL_QUALIFICATION.md) · [Architecture](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/ARCHITECTURE.md) · [Roadmap](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/ROADMAP.md) · [Contributing](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/CONTRIBUTING.md)

Report reproducible defects through [GitHub Issues](https://github.com/Julesc013/disktest/issues) with the exact program version, environment, command and redacted logs.

### License

No license file is currently included; licensing terms have not been declared.
