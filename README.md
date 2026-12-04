# DiskTest

**A reviewed Linux drive-testing workflow, delivered as one Python file.**

DiskTest identifies a drive, checks whether it can be tested safely, builds an applicable procedure, and records what actually completed. It combines native Linux storage utilities with explicit target approval, exact byte accounting, and a readable final disposition.

[Download 0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) · [Workshop procedure](docs/WORKSHOP_PROCEDURE.md) · [Support matrix](docs/SUPPORT_MATRIX.md) · [Release notes](docs/RELEASE_0.8.5.md) · [Contributing](CONTRIBUTING.md)

**Status:** 0.8.5 is the stable software release for supervised Linux Workshop/Lab use, with reproducible packages and source-bound validation receipts. Automated regressions, simulations and native regular-file checks validate the software; qualification of a workshop's drives, controllers and intended systems remains a separate recorded activity. The [support matrix](docs/SUPPORT_MATRIX.md) defines the implemented scope, and the [physical qualification guide](docs/PHYSICAL_QUALIFICATION.md) defines the bench evidence still needed.

**In 0.8.5:** eligible continuation uses one concise Yes/No decision. Yes approves the displayed scope and starts it; No or Enter opens a separate quit question, whose No default returns to the decision without starting work. Optional pauses between completed stages wait for Enter. Normal output fits within 100 columns, conclusions explain **Result / Why / Next**, and saved settings can be reviewed for a fresh run after an interruption. See the [patch work record](docs/WORK_0.8.5.md). The [0.8.4 field findings](docs/WORK_0.8.4.md) retain the diagnostic-recovery evidence behind this workflow.

![DiskTest optional settings in an 80-column terminal](docs/images/settings-80x24.png)

Actual terminal output from synthetic hardware; the normal procedure and approval prompts are real program paths.
[Plan](docs/images/hdd-80x50-plan.png) · [Work-order check](docs/images/hdd-80x50-work-order.png) · [40-column settings](docs/images/settings-40x24.png) · [Screenshot gallery](docs/TERMINAL_GALLERY.md) · [Capture provenance](docs/images/startup-manifest.json)

## Try it without a disk

DiskTest runs on **Linux with Python 3.8+ and the standard library**. Real procedures also require the native utilities for the selected operations. Simulation uses an in-memory backend and does not run disk commands.

The release validation matrix runs Python **3.8, 3.12 and 3.15**. Retained 3.8 compatibility supports older environments; use a security-maintained interpreter for a permanent workshop installation. The release receipt records the versions that actually executed.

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
python3 -I disktest.py --doctor-json
python3 -I disktest.py --list-scenarios
python3 -I disktest.py --help
```

`--doctor` inventories the host and installed command versions without selecting or opening a target. `--doctor-json` emits the same structured observations on stdout for a bench record or automation. A successful inventory command is not proof that all utilities or hardware are suitable for a particular plan. Neither command installs software.

## What DiskTest does

- **One procedure derived from the drive.** Device identity, media, geometry, available evidence, tools, and applicable restrictions determine the plan.
- **A review before execution.** Inspect the target, planned operations, required evidence, destructive effects, and exact commands before choosing to start.
- **Explicit coverage.** A completed write is not presented as a readback. Missing, skipped, or interrupted required work prevents a full technical PASS.
- **Native evidence with a concise interface.** Important SMART and command results remain visible; optional logs retain independently selected detail.
- **Bounded recovery.** Known read-only diagnostic alternatives can recover missing observations. Ambiguous writes are not blindly retried.
- **A practical restart after interruption.** With logging enabled, a matching saved record can restore reviewed settings for a newly approved procedure. Prior coverage and permission are never carried into the new run.
- **Useful work despite a known evidence gap.** An already-permitted independent read needs no override. When an eligible missing-health condition still blocks host testing, one scoped Yes/No decision can authorize the displayed workload while preserving the missing evidence and final HOLD.
- **Traceable evidence.** Each command retains its exact arguments, observed executable identity, version state and timing. Coverage, findings and final assessment remain separate from presentation.
- **One deployable file.** No Python package installation, service, database, network connection, or adjacent fixture directory is required at runtime.

## Install

Download the **DiskTest 0.8.5 (python)** ZIP from the [release page](https://github.com/Julesc013/disktest/releases/tag/v0.8.5). Its portable filename is `DiskTest-0.8.5-python.zip`. Extract it and work from the directory containing `disktest.py`. Check the published `SHA256SUMS` before installation.

With the ZIP, `VALIDATION.json` and the release's `SHA256SUMS` in the same directory:

```sh
sha256sum -c SHA256SUMS
unzip DiskTest-0.8.5-python.zip
cd DiskTest-0.8.5-python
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

**Normal HDD and SSD qualification is destructive.** An ordinary HDD procedure includes a full zero write. SSD and HP/HPE procedures default to a full read but still include applicable temporary partition/filesystem changes and bounded write-and-compare samples. Use only the intended expendable target after reviewing its actual plan.

Launch the installed wizard:

```sh
sudo python3 -I /usr/local/lib/disktest/disktest.py
```

1. Enter the exact device reference and compare its model, serial, capacity, and physical label.
2. Select optional logging. If a recent matching run is found in that directory, choose whether to reuse its settings, then review the newly generated procedure.
3. Confirm the work-order, part, intended-system, and required-coverage checks. **No** also covers a check that is not yet established.
4. Make any needed changes through `edit` or `settings`. If a scoped continuation is offered, read its cause, changed operations and consequences.
5. Choose **Yes** to start the displayed procedure, including the stated exception when applicable. **No or Enter does not start work** and asks **Quit this run?**; Yes quits, while No or Enter returns to the decision. Accepting the exception is the Start approval; no second approval or typed reference follows.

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
| Ordinary HDD | One persisted zero write | Initial/final health, short self-test, temporary GPT/ext4 check, bounded comparison samples, cleanup |
| SATA/SAS/NVMe SSD | One logical read | Initial/final health, applicable short self-test, temporary metadata, bounded comparison samples, cleanup |
| HP/HPE | One logical read under the supplied workshop default | Common applicable metadata, filesystem and front/tail sample checks; an explicit HDD full zero write remains available under ordinary approval and execution requirements |
| Unknown media or write-protected target | Supported read/diagnostic work | No inferred write permission; unmet original requirements remain visible |
| Restricted specialist target or unusable/conflicting endpoint | Supported information collection | Explicit restriction, missing evidence, or destination-system handoff |

The default short self-test setting includes a supported conditional extended test in the reviewed plan. It runs only when no full host pass completes and continued testing is permitted; successful full host coverage makes it **Not needed**. Explicit self-test and step selections remain binding, and firmware tests do not satisfy missing required host coverage. HDD full readback/comparison, final SSD discard, and temperature safeguards are **off by default**. Sample and temporary-partition limits default to **1 GiB**; actual ranges are derived from the target and validated for alignment and bounds. Temperatures are recorded even when temperature safeguards are off.

The HP/HPE full-read default is the operator's workshop policy, chosen to save time. It is not a manufacturer-wide write prohibition. HP/HPE metadata and sample writes use the common procedure, and eligible HP/HPE SSDs use the same opt-in discard rules as other SSDs. Explicit policy limits, preservation requirements and actual target/capability restrictions remain binding.

Sector compatibility depends on the actual Linux endpoint and validated backend. Logical data blocks, physical sectors, native capacity, and protection metadata are treated separately. DiskTest does not convert sector formats, disable protection information, unlock encryption, sanitize, or change firmware to make a drive testable. See [diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md).

## Review controls and presentation

| Control | Purpose |
|---|---|
| `commands` | Show the exact planned command arguments |
| `plan` | Redisplay the complete procedure after an editor or detail view |
| `edit` | Change individual operations and their supported parameters |
| `settings` | Adjust test, timing, display, logging-detail, and recovery preferences |
| `investigate` | Recheck supported evidence before deciding how to proceed |
| `exceptions` | Review explicitly eligible, scoped exceptions; hard restrictions remain binding |
| `back` | Return to target selection, or end a target-bound logged invocation |

Settings use unnumbered group headings and numbered editable controls. **`0 — Return to plan` is separate and is the Enter default.** Timing and read-performance settings open focused submenus. Changing one setting confirms that row; `menu` shows the complete settings again. Returning without a material change keeps the review compact; `plan` displays the full procedure on demand. Changes to approved effects require fresh approval. Binary questions show **Yes / No** with the Enter default identified; `y` and `n` are accepted. Status words accompany restrained color and emphasis. Program-composed output wraps to the terminal and is capped at 100 columns. Optional pauses after completed stages use **Enter to continue**, with no repeated Yes approval.

### When a diagnostic cannot be recovered

DiskTest first tries supported read-only alternatives. If identity, geometry, current ownership, required security observations and current activity are independently established, an eligible missing-health condition can receive a scoped continuation. After the work-order check, a compact review explains what happened, why the normal procedure is restricted, which operations will change and the remaining consequences. **Yes** approves the stated exception and starts that exact procedure. **No or Enter grants nothing** and opens the quit question; declining to quit returns to this decision. There is no numeric selection for a single case, repeated risk acknowledgement, typed reference or second Start question. The record identifies the current operator choice and verified target; it does not claim external company approval.

The `H-DIAGNOSTIC-EVIDENCE` exception authorizes only its listed host operations. It does not authorize firmware self-tests, discard or removal; it does not erase actual media/path faults or satisfy missing health requirements. Required evidence that remains missing produces a final **HOLD**, even after useful host testing completes. Identity changes, changed evidence or a materially changed plan require fresh review. See [the complete exception contract](docs/SETTINGS_AND_POLICY.md#implemented-exceptions).

The normal display includes bounded excerpts of key native evidence and results, with an explicit notice when detail is omitted. Use `--output readable` for summaries, `--output native` for complete human-readable diagnostics, or `--output debug` for raw structured responses and repeated probes. Use `--color never --progress plain` for a basic terminal or an append-only transcript. File detail is independent of this compact display.

File logging is **opt-in** and separate from display detail. When enabled, it defaults to `debug`; the suggested new filename is `BRAND_MODEL_SERIAL.log.txt`. Existing logs are not overwritten. An enabled log also allows a separate private `.recovery.json` record in the same checked directory. That record stores settings and progress context for a fresh run; it does not authorize continuing an old write or import old coverage. With logging off, there is no saved recovery; save the terminal buffer yourself.

### Return after an interrupted run

In an interactive logged run, DiskTest checks only the selected log directory for a matching unfinished record updated within 24 hours. It shows the drive, record age and last recorded stage, then asks **Reuse these settings for a fresh run**. No or Enter keeps the current settings. Yes restores validated selections and derives a fresh procedure with new work-order, exception and Start approvals. Every selected stage starts afresh; earlier writes may have changed the drive and are not rolled back.

Use `--recover PATH` in an interactive terminal to review a particular `.recovery.json` record, including an older one. The observed stable identity, geometry, protection/security state and current policy must match. A filename or serial alone is insufficient. See [interruption and run recovery](docs/RUN_RECOVERY.md) for the supported boundaries and an example.

## Interpret the result

The final screen ends with **Result**, a concrete **Why**, and the relevant **Next** action, keeping the conclusion visible after the coverage and health details. The canonical dispositions and exit codes remain in the audit record for automation:

| Disposition | Meaning |
|---|---|
| **PASS — PROCEDURE COMPLETED** | The required technical evidence for this approved procedure is established. Separate deployment/work-order acceptance still applies. |
| **FAIL DRIVE** | The evaluated evidence establishes an unacceptable device condition. |
| **HOLD CONNECTION** | A relevant path or transport issue prevents qualification. |
| **HOLD INCOMPLETE** | Required work or evidence is missing, contradictory, or interrupted. |
| **HOLD — DIAGNOSTICS ONLY** | A local access or evidence condition prevented active qualification. Resolve the stated condition or review an explicitly eligible scoped continuation. |
| **TRANSFER — DIAGNOSTICS ONLY** | An established specialist route or unsupported native format requires a suitable test environment/backend. |
| **STOPPED UNSAFE** | A specific live hazard stopped progression. |

Exit codes are `0` for technical PASS, `3` for HOLD/limited results, `4` for information/transfer, `130` for interruption or explicit decline, and `2` for failed, hazardous, or not-started conditions. Informational commands such as `--plan-only` may also return `0`; automation must distinguish the command's purpose and final disposition.

Ctrl+C opens safe interruption controls when an interactive terminal is available. Repeated Ctrl+C keeps those controls open. During a paused operation, **Resume this run** defaults to No; No or Enter opens **Quit this run?**, whose No default returns to Resume without restarting work. Yes at the quit question ends the run once the required worker state is established. Host workloads, metadata operations and firmware self-tests have different interruption boundaries. Skipping or quitting never counts incomplete work as completed coverage; loss of the terminal cannot become approval.

Separate instances can operate on independent eligible targets. Local leases protect target aliases and relevant controller/namespace scope, and remain held while owned workers can affect the target. They do not reserve hardware against another host or an unrelated privileged process. Userspace deadlines cannot guarantee immediate termination of kernel-blocked I/O.

## Documentation and development

| Resource | Contents |
|---|---|
| [Workshop procedure](docs/WORKSHOP_PROCEDURE.md) | Sequential operator workflow and evidence requirements |
| [Settings and policy](docs/SETTINGS_AND_POLICY.md) | CLI controls, typed preferences, restrictions, and exceptions |
| [Architecture](docs/ARCHITECTURE.md) | Runtime responsibilities and authority boundaries |
| [Terminal gallery](docs/TERMINAL_GALLERY.md) | Actual startup, settings, fault and conclusion screenshots with capture provenance |
| [Diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md) | Recovery behavior, geometry, and unsupported claims |
| [Interruption and run recovery](docs/RUN_RECOVERY.md) | Safe pause/quit controls and reuse of saved settings in a newly approved run |
| [Physical qualification](docs/PHYSICAL_QUALIFICATION.md) | Hardware validation still required for a deployment |
| [Qualification method and 0.8.3 baseline](docs/QUALIFICATION_0.8.3.md) | The 190-item checklist and evidence method; use the current release receipt for current executed results |
| [Support matrix](docs/SUPPORT_MATRIX.md) | Implemented protocols/effects, restrictions and explicitly unimplemented scope |
| [Performance methodology](docs/PERFORMANCE.md) | Source-bound software latency, CPU and memory comparison; no storage-throughput claim |
| [Maintenance and qualification roadmap](docs/ROADMAP.md) | Prioritized workshop checks, remaining engineering work and the evidence needed to close each item |
| [0.8.5 release notes](docs/RELEASE_0.8.5.md) | Single-decision continuation, readable results, interruption and recovery |
| [0.8.5 patch work record](docs/WORK_0.8.5.md) | Interaction changes, preserved authority boundaries, and verification method |
| [0.8.4 field findings](docs/WORK_0.8.4.md) | Demonstrated workshop refusals, corrected interpretations and remaining physical observations |
| [Historical source recovery record](docs/RECOVERY.md) | Recovered source identity and treatment of public fixtures |
| [Historical source archives](docs/HISTORY.md) | Authentic recovered versions, byte identities and missing originals |
| [Contributing](CONTRIBUTING.md) | Development workflow, tests, and review expectations |

The complete runtime is `disktest.py`; `tests/` and `tools/` are development resources. Run the offline suite from a checkout:

```sh
python3 -B tests/run_suite_08.py --report-json /tmp/disktest-suite.json
```

The suite exercises synthetic hardware/topology, subprocess supervision, terminal interaction, and disposable regular files. It does not qualify physical disks. Native-tool and preview tests have their own dependencies and scopes; missing dependencies must remain visible in results.

Generate the software qualification map from that exact receipt:

```sh
python3 -B tools/qualify_software083.py \
  --suite-report /tmp/disktest-suite.json \
  --output-json /tmp/disktest-qualification.json
```

Every referenced method must have passed against the same source, tests, tools and fixtures. The report preserves all physical results as `not_run`. Release publication requires complete passing method receipts and independently checks the CLI captures, package payload and qualification map. The downloadable `VALIDATION.json` retains those receipts after temporary CI artifacts expire.

Build the release package from a clean, validated checkout:

```sh
python3 -B tools/build_release.py --output-dir dist
```

Development proceeds on **`dev`**. Reviewed, validated changes merge into **`main`**, and release tags identify the source used for the attached package. Report reproducible problems through [GitHub Issues](https://github.com/Julesc013/disktest/issues), including the version, command, environment, and redacted evidence.

### License

No license file is currently included. Licensing terms have not been declared by this release.
