# DiskTest

**A reviewed Linux drive-testing workflow, delivered as one Python file.**

DiskTest identifies a drive, checks whether it can be tested safely, builds an applicable procedure, and records what actually completed. It combines native Linux storage utilities with explicit target approval, exact byte accounting, and a readable final disposition.

[Download 0.8.2](https://github.com/Julesc013/disktest/releases/tag/v0.8.2) · [Workshop procedure](docs/WORKSHOP_PROCEDURE.md) · [Settings and policy](docs/SETTINGS_AND_POLICY.md) · [Contributing](CONTRIBUTING.md)

**Status:** 0.8.2 is a supervised bench candidate. Automated tests and simulations validate software behavior; physical-drive, controller, and intended-system qualification remain separate. See [qualification scope](docs/PHYSICAL_QUALIFICATION.md).

![DiskTest optional settings in an 80-column terminal](docs/images/settings-80x24.png)

Actual terminal output from a synthetic HDD session at readable display detail.
[Plan](docs/images/plan-80x24.png) · [Work-order check](docs/images/work-order-80x24.png) · [40-column settings](docs/images/settings-40x24.png) · [Capture provenance](docs/images/startup-manifest.json)

## Try it without a disk

DiskTest runs on **Linux with Python 3.8+ and the standard library**. Real procedures also require the native utilities for the selected operations. Simulation uses an in-memory backend and does not run disk commands.

```sh
python3 -I disktest.py --simulate sata-hdd --interactive --no-log
```

For a noninteractive view of the generated SSD procedure:

```sh
python3 -I disktest.py --simulate sata-ssd --plan-only --no-log
```

Useful discovery commands:

```sh
python3 -I disktest.py --doctor
python3 -I disktest.py --list-scenarios
python3 -I disktest.py --help
```

`--doctor` checks the host and installed command capabilities without selecting or opening a target. It does not install software.

## What DiskTest does

- **One procedure derived from the drive.** Device identity, media, geometry, available evidence, tools, and applicable restrictions determine the plan.
- **A review before execution.** Inspect the target, planned operations, required evidence, destructive effects, and exact commands before choosing to start.
- **Explicit coverage.** A completed write is not presented as a readback. Missing, skipped, or interrupted required work prevents a full technical PASS.
- **Native evidence with a concise interface.** Important SMART and command results remain visible; optional logs retain independently selected detail.
- **Bounded recovery.** Known read-only diagnostic alternatives can recover missing observations. Ambiguous writes are not blindly retried.
- **One deployable file.** No Python package installation, service, database, network connection, or adjacent fixture directory is required at runtime.

## Install

Download the **DiskTest 0.8.2 (python)** ZIP from the [release page](https://github.com/Julesc013/disktest/releases/tag/v0.8.2). Its portable filename is `DiskTest-0.8.2-python.zip`. Extract it and work from the directory containing `disktest.py`. Check the published `SHA256SUMS` before installation.

With the ZIP, `VALIDATION.json` and the release's `SHA256SUMS` in the same directory:

```sh
sha256sum -c SHA256SUMS
unzip DiskTest-0.8.2-python.zip
cd DiskTest-0.8.2-python
```

For a permanent privileged installation, use an administrator-owned path whose parent directories are not writable by ordinary users:

```sh
sudo install -d -o root -g root -m 0755 /usr/local/lib/disktest
sudo install -o root -g root -m 0755 disktest.py /usr/local/lib/disktest/disktest.py
```

An optional shell alias is:

```sh
alias disktest='sudo python3 -I /usr/local/lib/disktest/disktest.py'
```

Use the Python interpreter from bash, zsh, or sh; do not invoke the file as `sh disktest.py`. The `-I` option isolates Python from user-specific import paths and environment settings.

### Native utilities

Run `--doctor` on each bench to check what is available. A missing tool affects the operations that depend on it; availability alone does not establish hardware compatibility.

| Purpose | Typical Debian/Ubuntu packages |
|---|---|
| Identity, health, ownership, and basic I/O | `smartmontools`, `util-linux`, `psmisc`, `coreutils` |
| Workloads and temporary filesystem checks | `fio`, `parted`, `e2fsprogs`, `udev` |
| Protocol-specific observations and operations | `sg3-utils`, `hdparm`, `nvme-cli` |

`fio` means the **Flexible I/O Tester**. Tool versions and supported options are checked where they affect execution; DiskTest does not install packages or accept arbitrary replacement commands from policy files.

## Run a real procedure

**Normal HDD and SSD qualification is destructive.** HDD testing includes a full zero write. SSD testing includes temporary partition/filesystem changes and bounded write-and-compare samples, even though its full-device pass is a read. Use only the intended expendable target after reviewing its actual plan.

Launch the installed wizard:

```sh
sudo python3 -I /usr/local/lib/disktest/disktest.py
```

1. Enter the exact device reference and compare its model, serial, capacity, and physical label.
2. Select optional logging and review the generated procedure.
3. Confirm the work-order, part, intended-system, and required-coverage checks.
4. Make any needed changes through `edit` or `settings`; review the resulting plan again.
5. Deliberately choose **yes** at Start. **Enter means no.**

To inspect a real target without executing its test procedure, replace both placeholders with verified values:

```sh
sudo python3 -I /usr/local/lib/disktest/disktest.py \
  --device /dev/disk/by-id/REPLACE_WITH_DRIVE_ID \
  --expect-serial REPLACE_WITH_SERIAL \
  --plan-only --no-log
```

`--plan-only` performs read-only discovery and stops before tests, self-tests, writes, formatting, discard, or removal. It is different from running a procedure whose full-device workload happens to be a read.

For unattended invocations, `--yes` accepts the displayed plan only. Work-order confirmation, exact identity, destructive authorization where applicable, and all execution gates still apply. See [settings and policy](docs/SETTINGS_AND_POLICY.md) before constructing automation.

## Default coverage

The plan is authoritative for the selected target. These are the ordinary defaults, before capability restrictions and work-order requirements are applied.

| Target | Full-device workload | Other applicable work |
|---|---|---|
| HDD | One persisted zero write | Initial/final health, short self-test, temporary GPT/ext4 check, bounded comparison samples, cleanup |
| SATA/SAS/NVMe SSD | One logical read | Initial/final health, applicable short self-test, temporary metadata, bounded comparison samples, cleanup |
| HP/HPE under the retained workshop restriction | Permitted full read | Permitted metadata checks; no payload sample/zero writes or discard |
| Unknown media or write-protected target | Supported read/diagnostic work | No inferred write permission; unmet original requirements remain visible |
| Restricted specialist target or unusable/conflicting endpoint | Supported information collection | Explicit restriction, missing evidence, or destination-system handoff |

Extended self-tests, HDD full readback/comparison, final SSD discard, and temperature safeguards are **off by default**. Sample and temporary-partition limits default to **1 GiB**; actual ranges are derived from the target and validated for alignment and bounds. Temperatures are recorded even when temperature safeguards are off.

Sector compatibility depends on the actual Linux endpoint and validated backend. Logical data blocks, physical sectors, native capacity, and protection metadata are treated separately. DiskTest does not convert sector formats, disable protection information, unlock encryption, sanitize, or change firmware to make a drive testable. See [diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md).

## Review controls and presentation

| Control | Purpose |
|---|---|
| `commands` | Show the exact planned command arguments |
| `edit` | Change individual operations and their supported parameters |
| `settings` | Adjust test, timing, display, logging-detail, and recovery preferences |
| `investigate` | Recheck supported evidence before deciding how to proceed |
| `exceptions` | Review explicitly eligible, scoped exceptions; hard restrictions remain binding |
| `back` | Return to target selection, or end a target-bound logged invocation |

In **0.8.2**, settings use unnumbered group headings and numbered editable controls. **`0 — Return to plan` is separate and is the Enter default.** The opening plan and work-order checks use compact summaries and stronger emphasis. Status words accompany color, and text wraps for narrower terminals.

The normal display includes key native evidence and results. Use `--output readable` for summaries, `--output native` for more human-readable diagnostics, or `--output debug` for raw structured responses and repeated probes. Use `--color never --progress plain` for a basic terminal or an append-only transcript.

File logging is **opt-in** and separate from display detail. When enabled, it defaults to `debug`; the suggested new filename is `BRAND_MODEL_SERIAL.log.txt`. Existing files are not overwritten. Logs are evidence, not resumable checkpoints. With logging off, save the terminal buffer yourself.

## Interpret the result

| Disposition | Meaning |
|---|---|
| **PASS — PROCEDURE COMPLETED** | The required technical evidence for this approved procedure is established. Separate deployment/work-order acceptance still applies. |
| **FAIL DRIVE** | The evaluated evidence establishes an unacceptable device condition. |
| **HOLD CONNECTION** | A relevant path or transport issue prevents qualification. |
| **HOLD INCOMPLETE** | Required work or evidence is missing, contradictory, or interrupted. |
| **TRANSFER — DIAGNOSTICS ONLY** | The invocation did not qualify the drive; use the identified environment or resolve the stated restriction. |
| **STOPPED UNSAFE** | A specific live hazard stopped progression. |

Exit codes are `0` for technical PASS, `3` for HOLD/limited results, `4` for information/transfer, `130` for interruption or explicit decline, and `2` for failed, hazardous, or not-started conditions. Informational commands such as `--plan-only` may also return `0`; automation must distinguish the command's purpose and final disposition.

Ctrl+C requests an action menu when an interactive terminal is available. Host workloads, metadata operations, and firmware self-tests have different interruption boundaries. Skipping or cancelling never counts incomplete work as completed coverage.

Separate instances can operate on independent eligible targets. Local leases protect target aliases and relevant controller/namespace scope, and remain held while owned workers can affect the target. They do not reserve hardware against another host or an unrelated privileged process. Userspace deadlines cannot guarantee immediate termination of kernel-blocked I/O.

## Documentation and development

| Resource | Contents |
|---|---|
| [Workshop procedure](docs/WORKSHOP_PROCEDURE.md) | Sequential operator workflow and evidence requirements |
| [Settings and policy](docs/SETTINGS_AND_POLICY.md) | CLI controls, typed preferences, restrictions, and exceptions |
| [Architecture](docs/ARCHITECTURE.md) | Runtime responsibilities and authority boundaries |
| [Diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md) | Recovery behavior, geometry, and unsupported claims |
| [Physical qualification](docs/PHYSICAL_QUALIFICATION.md) | Hardware validation still required for a deployment |
| [0.8.2 release notes](docs/RELEASE_0.8.2.md) | Recovery provenance, interface changes, and release validation scope |
| [Recovery record](docs/RECOVERY.md) | Recovered source identity and treatment of public fixtures |
| [Contributing](CONTRIBUTING.md) | Development workflow, tests, and review expectations |

The complete runtime is `disktest.py`; `tests/` and `tools/` are development resources. Run the offline suite from a checkout:

```sh
python3 -B tests/run_suite_08.py --report-json /tmp/disktest-suite.json
```

The suite exercises synthetic hardware/topology, subprocess supervision, terminal interaction, and disposable regular files. It does not qualify physical disks. Native-tool and preview tests have their own dependencies and scopes; missing dependencies must remain visible in results.

Build the release package from a clean, validated checkout:

```sh
python3 -B tools/build_release.py --output-dir dist
```

Development proceeds on **`dev`**. Reviewed, validated changes merge into **`main`**, and release tags identify the source used for the attached package. Report reproducible problems through [GitHub Issues](https://github.com/Julesc013/disktest/issues), including the version, command, environment, and redacted evidence.

### License

No license file is currently included. Licensing terms have not been declared by this release.
