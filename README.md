# DiskTest

**An adaptive Linux drive-testing and qualification workflow.**

DiskTest identifies a drive, checks its current state and permitted operations,
builds an applicable procedure, and records what actually completed. It uses
native Linux storage utilities through one reviewed workflow, with explicit
target approval, independently checked effects and evidence-backed results.

[Downloads](https://github.com/Julesc013/disktest/releases) · [Quick start](docs/QUICKSTART.md) · [Installation](docs/INSTALLATION.md) · [Support](docs/SUPPORT_MATRIX.md) · [Terminal gallery](docs/TERMINAL_GALLERY.md)

![DiskTest options and review in an 80-column terminal](docs/images/keyboard-80x24-options.png)

Actual application output using synthetic hardware. Demonstrations establish
software behavior, not the safety or acceptance of an individual physical drive.

## Try DiskTest without a drive

DiskTest requires Linux and Python 3.8 or later; its Python runtime uses the
standard library. Use a security-maintained interpreter where available. Native
storage tools are needed for actual operations, not for the built-in simulator.

For the smallest download, choose the portable Python archive (`.pyz`) from
[Downloads](https://github.com/Julesc013/disktest/releases). Verify its checksum;
you may then rename that verified file to `disktest.pyz` for these examples:

```sh
python3 -I -S disktest.pyz --simulate sata-hdd --interactive --no-log
```

Inspect an SSD plan without running a test:

```sh
python3 -I -S disktest.pyz --simulate sata-ssd --plan-only --no-log
```

Simulation never operates on real storage targets. The same review, settings,
navigation and result contracts are exercised by its synthetic backend.

For readable source and the installer, extract the complete source ZIP, open
a terminal in its extracted folder and substitute `disktest.py` in those
commands. Keep the launcher and `disktest_core/` directory together.

## Choose how to use DiskTest

Choose a specific download and follow its included [installation guide](docs/INSTALLATION.md).
Verify the asset's SHA-256 against the corresponding entry in `SHA256SUMS`.
The release page provides the exact filenames, source identity and validation
record.

| Distribution | Use | Effects of setup |
| --- | --- | --- |
| Full source ZIP | Extract the complete folder and run `python3 -I -S disktest.py`. Includes installer, guides, fixtures and development resources. | No installation; keep the launcher and its package together. |
| Portable Python archive (`.pyz`) | Run the downloaded archive with `python3 -I -S` and its full path. | One file, no extraction or install. Requires Python and the applicable native tools. |
| Managed command | Extract the source ZIP and use `install.py` to preview and install into a user, custom, portable or system prefix. | Records owned files, version and transaction history; shell activation is optional. |
| Python wheel | Install the local wheel into an ordinary user virtual environment with pip. | Managed by that environment's package manager; elevated console use is refused. |
| Source distribution | Build the corresponding wheel offline with a local packaging frontend. | Python packaging/development; not a standalone privileged installer. |

For example, preview and install a command for your own account:

```sh
python3 -I -S install.py --scope user
python3 -I -S install.py --scope user --apply
"$HOME/.local/bin/disktest" --version
```

The first invocation is read-only; apply performs the displayed changes.
The command is under `PREFIX/bin/disktest`. The user prefix defaults to
`~/.local`, and the system prefix defaults to `/usr/local`. Use a custom or
portable prefix to select a different directory. The independent Adaptive
LSBLK companion is optional. DiskTest installation never silently replaces it.

For a permanent workshop installation, an administrator should verify the
source and place it in administrator-controlled paths, preview a system
installation with `sudo /usr/bin/python3 -I -S install.py --scope system`,
then add `--apply` only after review. DiskTest does not add setuid helpers,
sudoers entries or automatic updates. Do not elevate a user-writable launcher,
source/archive, interpreter, shell hook or virtual environment.
The [first system installation example](docs/INSTALLATION.md#first-workshop-system-installation)
shows the complete staging, preview and installation commands.

## Discover and configure

Substitute your chosen entry point for `disktest`:

```sh
disktest --help
disktest --doctor --no-log
disktest --doctor-json --output normal --no-log
disktest --list-scenarios --no-log
disktest catalog steps --no-log
disktest config show --json --no-log
disktest config template --no-log > preferences.json
disktest config validate --preferences-file preferences.json --json --no-log
```

These helpers do not start a drive procedure. The doctor reports observed tool
presence, options and versions; it is not proof of an operation's usability
on a particular target. Use an unused filename for the template (shell redirection creates or
replaces the named file). Configuration templates contain preferences, not saved
authority. A policy file can constrain work and add requirements, not execute
arbitrary commands or override independent safety gates.

### Native utilities

On Debian and Ubuntu, typical packages are:

| Purpose | Packages |
| --- | --- |
| Identity, health, ownership and basic I/O | `smartmontools`, `util-linux`, `psmisc`, `coreutils` |
| Samples, temporary filesystem and workloads | `fio`, `parted`, `e2fsprogs`, `udev` |
| Protocol-specific tools | `sg3-utils`, `hdparm`, `nvme-cli` |

`fio` means the Flexible I/O Tester. DiskTest chooses eligible backends and
explains unavailable requirements. It does not install missing tools,
silently substitute a strict requested engine, or treat a reported capability
as proof of completed I/O. See [diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md).

## One adaptive procedure

**Normal qualification can erase all data.** In particular, an ordinary HDD
defaults to a full persisted zero write. A full-read default does not by itself
make an ordinary procedure non-destructive: temporary metadata and sample writes
may still be planned.

| Drive/condition | Typical full-device workload | Other applicable work |
| --- | --- | --- |
| Ordinary generic HDD | Full persisted zero write | Health, applicable short self-test, temporary GPT/filesystem and verified samples, cleanup |
| Generic SATA/SAS/NVMe SSD | Full logical read | Health, applicable self-test, temporary metadata and verified samples, cleanup |
| Ordinary HP/HPE | Full logical read by workshop default | Common applicable work; eligible explicitly selected/required HDD zeroing remains available through ordinary gates |
| Preserve data selected | Eligible full logical read | Read-only observations; no host writes, firmware-test starts, discard or detach |
| EMC/Sun/3PAR specialist | Eligible full logical read | Baseline and final observations only; preserve contents/configuration and retain intended-system acceptance |
| Unsupported, conflicting, active or unsafe endpoint | Supported observations only where safe | Explicit hold or handoff; no guessed coverage or unsafe format change |

The proposal depends on actual media, interface, capacity, geometry, security,
ownership, tool capability and policy. Ordinary HP/HPE branding is not a
write prohibition; explicit 3PAR evidence takes specialist precedence. A
reviewed exact-part classification can be offered by trusted policy, but
changes neither the underlying observations nor independent effect authority.
Selecting **Preserve data** or `--preserve-data` does not waive an omitted
requirement or certify a drive.

Sample and temporary-partition limits default to 1 GiB and are bounded by
the actual aligned range. Full HDD readback/compare, final SSD discard and
thermal intervention are separate choices; they are off by default. The
applicable short and conditional extended firmware tests do not substitute
for missing required host coverage. DiskTest does not change sector format,
disable protection information, unlock encryption, sanitize or repair firmware.
Unsupported logical endpoints receive useful permitted observations and an
explicit coverage limit.

## Run an authorized workshop procedure

For the administrator-managed command, launch:

```sh
sudo /usr/local/bin/disktest
```

1. Choose the independent activity-log level and destination.
2. Review the advisory inventory, select the exact target and compare its
   physical label, model, serial and capacity. No device is preselected.
   Mounted, system, active and unresolved-use targets are technical holds.
3. Complete the actual order, part, intended-system and required-coverage
   checks. Review data/layout warnings. An unrecognized signature is not proof
   that a disk is empty.
4. Review the proposed required, optional, unavailable and prohibited steps.
   Options changes settings; Details shows why and the exact planned commands.
   Changing target or material scope requires new approval.
5. Explicitly approve the exact permitted procedure only if authorized. Start
   defaults to No; declining to quit returns to the pending decision without
   starting work.

To inspect the plan for a verified physical device without starting tests,
replace both placeholders with the actual stable device reference and serial:

```sh
sudo /usr/local/bin/disktest \
  --device /dev/disk/by-id/REPLACE_WITH_DRIVE_ID \
  --expect-serial REPLACE_WITH_SERIAL \
  --plan-only --no-log
```

Plan-only performs supported read-only discovery; it does not start self-tests,
workloads, formatting, discard or removal. Follow the [workshop procedure](docs/WORKSHOP_PROCEDURE.md)
and review the [physical acceptance requirements](docs/PHYSICAL_QUALIFICATION.md).
A displayed proposal, unattended `--yes`, or advisory listing is never
permission to bypass target, effect, range, use or custody checks.

### Review and interruption controls

| Action | Purpose |
| --- | --- |
| Options | Test coverage, run behavior, display/recording and advanced step controls |
| Details | Plan, exact commands, retained observations, supported rechecks and exceptions |
| Preserve data | Review a restricted nonmutating proposal; no earlier approval is retained |
| Change drive | Complete the old target session and begin fresh selection/review |
| Help, Back (0), Escape | Explain or return from the current menu without authorizing work |
| Quit | Protected default-No confirmation |

The ordinary interface displays actions and defaults. Arrow/Tab focus and
mnemonics require deliberate Enter selection; blank Enter in line mode uses
the displayed default. No is the default at new approval and quit decisions.
An already approved completed-stage pause can use Enter to continue.

During a workload Ctrl+C opens the current status/control view. It retains the
last observed progress, actor/attempt identity, deadlines and recording status.
Repeated Ctrl+C refreshes the same controls. A continuing, blocked or unknown
worker is not reported as safely paused or settled. No subsequent conflicting
work starts while ownership is unresolved. Userspace suspension does not
cancel queued hardware I/O or establish persistence.

## Display, activity logs and recovery

Display and file recording are independent. Normal display is the everyday
view; Concise reduces secondary detail without discarding required warnings.
Verbose presents complete native streams and event context in readable form;
Debug uses machine-readable JSONL. Debug stdout is separate from a single
JSON document and interactive controls require an explicit separate terminal.

Log choices are **None, Concise, Normal, Verbose and Debug**. Recording is
enabled by default for meaningful invocations; `config show` explains the
resolved default and preference origin. Help/version stay file-free.
Choose None or `--no-log` for no activity file or automatic recovery record.
Logs use a verified account's protected state directory (direct root uses
`/var/log/disktest`); `--log PATH` chooses an eligible new destination.
Existing files are not silently overwritten. Log destination and backing must
remain safe for the selected target. Qualification report export is opt-in.

For bare human launches, the advisory inventory defaults to available
Adaptive LSBLK, then stock lsblk, then bounded kernel metadata. Explicit
`--inventory auto|adaptive|stock|kernel|custom|none` changes the provider.
The default is five seconds per route; custom accepts literal JSON argv.
An unresolved provider prevents fallback or target continuation. The
independent target selector never trusts the advisory table as authority.

After interruption DiskTest may offer to reuse settings from a matching
unfinished record. It prepares a **fresh** reviewed plan; it never imports past
approval, worker ownership, completed coverage or an automatic write retry.
Earlier changes to the disk are not rolled back. See [run recovery](docs/RUN_RECOVERY.md).

## Interpret the result

| Disposition | Meaning |
| --- | --- |
| PASS — procedure completed | Required technical evidence for the approved procedure is established; deployment acceptance is separate. |
| FAIL DRIVE | Established evidence indicates an unacceptable device condition. |
| HOLD | A path, current-use, incomplete or contradictory requirement/evidence prevents qualification. |
| TRANSFER — diagnostics only | Useful observations retained; compatible intended environment or backend remains needed. |
| TRANSFER — local checks completed | Required permitted local work completed; specialist intended-system acceptance remains pending. Not PASS. |
| STOPPED UNSAFE | A specific hazard stopped progression. |

Result / Why / Next, achieved and missing coverage, retained observations,
and journal/report delivery are reported separately. A write is not readback;
reported in-flight bytes are not completed coverage. The exit-code contract
distinguishes PASS (0), HOLD (3), information/transfer (4), interruption/decline
(130), and failure/hazard/not-started (2). Informational routes may also return
0; automation must interpret the route and disposition together.

## Documentation

| Guide | Contents |
| --- | --- |
| [Quick start](docs/QUICKSTART.md) | First safe run, installation choices and normal workflow |
| [Installation and lifecycle](docs/INSTALLATION.md) | PATH, preview/apply, configuration, upgrade, rollback, removal and companion |
| [Workshop procedure](docs/WORKSHOP_PROCEDURE.md) | Drive handling, reviewed scope and evidence |
| [Settings and policy](docs/SETTINGS_AND_POLICY.md) | CLI, preferences, work requirements and exceptions |
| [Diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md) | Geometry, tools, recovery and unsupported operations |
| [Run recovery](docs/RUN_RECOVERY.md) | Pause, quit, fresh approval and saved selections |
| [Terminal gallery](docs/TERMINAL_GALLERY.md) | Actual synthetic and disposable-process screenshots, buffers and examples |
| [Support matrix](docs/SUPPORT_MATRIX.md) | Declared runtime, tool, platform and device boundaries |
| [Physical qualification](docs/PHYSICAL_QUALIFICATION.md) | Named hardware/bench acceptance; software tests do not establish it |
| [Architecture](docs/ARCHITECTURE.md) | Source ownership, safety and evidence contracts |
| [Qualification and release evidence](docs/0.9.0/QUALIFICATION-STATUS.md) | Exact tested source, validation results and limitations |
| [Roadmap](docs/ROADMAP.md) | Practical qualification and future work |
| [Contributing](CONTRIBUTING.md) | Reproducible tests, building, development and reporting defects |

DiskTest's launcher and `disktest_core/` form the shared authored runtime.
The source distribution includes the offline regression and release-build
tools. Report reproducible issues with the exact program version, environment,
command and redacted logs through [GitHub Issues](https://github.com/Julesc013/disktest/issues).

### License

No license file is currently included; licensing terms have not been declared.
