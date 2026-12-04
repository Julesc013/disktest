# DiskTest

**A reviewed Linux drive-testing workflow, delivered as one Python file.**

DiskTest identifies a drive, checks whether it can be tested safely, builds an applicable procedure, and records what actually completed. It combines native Linux storage utilities with explicit target approval, exact byte accounting, and a readable final disposition.

[DiskTest 0.9.0 RC 2](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.2) · [Stable 0.8.5](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) · [Installation](docs/INSTALLATION.md) · [Support matrix](docs/SUPPORT_MATRIX.md) · [Candidate notes](docs/RELEASE_0.9.0-rc.2.md)

**Status:** **DiskTest 0.9.0 RC 2 (`0.9.0-rc.2`) is the current candidate.** It separates the visible choices from short questions and bracketed defaults, and refreshes the source-bound terminal examples. Exact-source automated qualification is recorded in the candidate's `VALIDATION.json` and [development checkpoint](docs/WORK_0.9.0.md). Named physical-device and unassisted operator qualification remain open; the candidate does not claim a completed stable 0.9.0 qualification. The published 0.8.5 stable release remains separate. See [qualification status](docs/0.9.0/QUALIFICATION-STATUS.md) for the current gates.

**In 0.9:** source-bound mixed-cause evidence and closure, one bounded recovery policy, explicit native process/custody contracts, fresh keyboard/line decisions, visible Options/Details/Change drive/Help/Quit, result-first output, optional qualification JSON and independent staged installation. The optional Adaptive LSBLK distribution preserves its original runtime and every original member. Logs and reports remain opt-in; saved settings confer no previous authority or coverage.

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

Download the candidate's `DiskTest-0.9.0-rc.2-python.zip`, `VALIDATION.json` and `SHA256SUMS` from its [exact release tag](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.2). Candidate assets become available only after that exact source passes its publication workflow. With the three files together:

```sh
sha256sum -c SHA256SUMS
unzip DiskTest-0.9.0-rc.2-python.zip
cd DiskTest-0.9.0-rc.2-python
python3 -I -S install.py --scope user
```

The installer previews selected files, provider references and optional shell edits. Add `--apply` to perform those actions. Custom Scripts directories, portable prefixes and explicit administrator-managed system installation are supported. For an administrator-managed installation, preview `sudo python3 -I -S install.py --scope system`, then repeat with `--apply` when the actions are appropriate. It does not add elevation to ordinary launch, edit sudoers or update tools at startup.

The installed executable is `PREFIX/bin/disktest`. User installation defaults to `~/.local`; system installation defaults to `/usr/local`. A bare interactive launch can show advisory inventory, while argument-bearing and noninteractive calls preserve the engine's original streams and status. `--disktest-shell bash|zsh|both` selects optional current-shell activation independently from companion activation. Existing aliases/functions and provider configuration remain intact. See [installation and rollback](docs/INSTALLATION.md) and [launcher boundaries](docs/LAUNCHER.md).

Direct single-file use remains supported with `python3 -I -S /trusted/path/disktest.py`. For elevated use, the runtime, interpreter and parent directories must be administrator controlled. Do not invoke Python source with `sh disktest.py`.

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
sudo /usr/local/bin/disktest
```

1. Enter the exact device reference and compare its model, serial, capacity, and physical label.
2. Select optional logging. If a recent matching run is found in that directory, choose whether to reuse its settings, then review the newly generated procedure.
3. Confirm the work-order, part, intended-system, and required-coverage checks. **No** also covers a check that is not yet established.
4. Use visible Options and Details to review settings, coverage and exact commands. Change drive starts a fresh target session. If a scoped continuation is offered, read its cause, changed operations and consequences.
5. Choose **Yes** to start the displayed procedure, including the stated exception when applicable. **No**, the initial default, does not start work and asks **Quit this run?**; Yes quits, while No returns to the decision. Accepting the exception is the Start approval; no second approval or typed reference follows.

To inspect a real target without executing its test procedure, replace both placeholders with verified values:

```sh
sudo /usr/local/bin/disktest \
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
| **Options** / `settings` | Three groups: Test coverage, Run behaviour, Display and recording; Advanced opens individual steps |
| **Details** / `commands` / `plan` | Show the procedure, retained evidence and exact planned command arguments |
| **Change drive** | Finalize the old target session and begin fresh discovery/approval/log/report context |
| **Help** | Explain the visible decision, defaults, effects and available controls |
| **Quit** | Open a protected default-No quit decision |
| `investigate` / `exceptions` | Review supported fresh evidence or explicitly eligible scoped exceptions |
| **Escape / Back** | Return one nested level; at root Review remain in Review with no approval |

Read the details and relevant warnings before the choices. The available actions appear once, either in the menu or immediately above the short question; the prompt shows the default in brackets. Numbered menus keep their labelled rows instead of repeating every number in the prompt. The same controls remain available in every display-detail level.

Keyboard and line modes use the same actions. In line mode, a blank Enter accepts the bracketed default. In keyboard mode, arrows/Tab change focus, the brackets identify that focused choice, and Enter selects it; typed mnemonics also require Enter. New approval questions start at No, and old queued input/paste cannot approve a later question. References to **No or Enter** in this guide mean the untouched No default, not a choice deliberately focused with the keyboard. `--input-mode line` selects the plain line interface. Only displayed enabled settings are selectable. Logging detail is inactive while logging is off, and test-setting changes invalidate affected approval. No material edit is hidden behind a stale menu number.

Changes are confirmed with their before/after value. Returning restores the parent context. Ordinary prose follows the terminal width up to 100 columns; exact copyable commands preserve bytes and quoting even when a token exceeds that width. The independent LSBLK display is not rewrapped. Optional pauses after completed stages use Enter to continue the already approved procedure.

### When a diagnostic cannot be recovered

DiskTest first tries supported read-only alternatives. If identity, geometry, current ownership, required security observations and current activity are independently established, an eligible missing-health condition can receive a scoped continuation. After the work-order check, a compact review explains what happened, why the normal procedure is restricted, which operations will change and the remaining consequences. **Yes** approves the stated exception and starts that exact procedure. **No or Enter grants nothing** and opens the quit question; declining to quit returns to this decision. There is no numeric selection for a single case, repeated risk acknowledgement, typed reference or second Start question. The record identifies the current operator choice and verified target; it does not claim external company approval.

The `H-DIAGNOSTIC-EVIDENCE` exception authorizes only its listed host operations. It does not authorize firmware self-tests, discard or removal; it does not erase actual media/path faults or satisfy missing health requirements. Required evidence that remains missing produces a final **HOLD**, even after useful host testing completes. Identity changes, changed evidence or a materially changed plan require fresh review. See [the complete exception contract](docs/SETTINGS_AND_POLICY.md#implemented-exceptions).

The normal display includes bounded excerpts of key native evidence and results, with an explicit notice when detail is omitted. Use `--output readable` for summaries, `--output native` for complete human-readable diagnostics, or `--output debug` for raw structured responses and repeated probes. Use `--color never --progress plain` for a basic terminal or an append-only transcript. File detail is independent of this compact display.

File logging is **opt-in** and separate from display detail. When enabled, it defaults to `debug`; the suggested new filename is `BRAND_MODEL_SERIAL.log.txt`. Existing logs are not overwritten. An enabled log also allows a separate private `.recovery.json` record in the same checked directory. That record stores settings and progress context for a fresh run; it does not authorize continuing an old write or import old coverage. With logging off, there is no saved recovery. An explicit qualification export can still save retained structured evidence; it discloses unavailable earlier raw detail. Use `--report PATH` or the completed-run Save action. The versioned report shares the canonical assessment and remains separate from doctor JSON and private recovery. See [qualification reports](docs/QUALIFICATION_REPORT.md).

### Return after an interrupted run

In an interactive logged run, DiskTest checks only the selected log directory for a matching unfinished record updated within 24 hours. It shows the drive, record age and last recorded stage, then asks **Reuse these settings for a fresh run**. No or Enter keeps the current settings. Yes restores validated selections and derives a fresh procedure with new work-order, exception and Start approvals. Every selected stage starts afresh; earlier writes may have changed the drive and are not rolled back.

Use `--recover PATH` in an interactive terminal to review a particular `.recovery.json` record, including an older one. The observed stable identity, geometry, protection/security state and current policy must match. A filename or serial alone is insufficient. See [interruption and run recovery](docs/RUN_RECOVERY.md) for the supported boundaries and an example.

## Interpret the result

The final screen leads with **Result**, the cause, target, activity/custody, possible changes and achieved/missing coverage. A compact **Result / Next** footer follows optional detail. Readable mode keeps the ending concise while Details and an enabled log retain the fuller record. The canonical dispositions and exit codes remain in the audit record for automation:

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
| [0.9 candidate notes](docs/RELEASE_0.9.0-rc.2.md) | Implemented changes, exact assets and qualification limits |
| [Installation](docs/INSTALLATION.md) | Independent products, shell activation, preview, rollback and uninstall |
| [Qualification reports](docs/QUALIFICATION_REPORT.md) | Opt-in versioned evidence export and delivery boundaries |
| [0.9 development checkpoint](docs/WORK_0.9.0.md) | Recoverable progress, source-bound checks and remaining gates |
| [0.9 live requirement map](docs/0.9.0/REQUIREMENT-STATUS.md) | All 129 R3 IDs, implementation/test references and remaining verification |
| [0.9 conditional scope](docs/0.9.0/CONDITIONAL-SCOPE.md) | Explicit enabled/disabled choices for optional adapters and deferred backends |
| [0.8.5 release notes](docs/RELEASE_0.8.5.md) | Historical stable release behavior and validation |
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

Development proceeds on **`dev`**. Explicit candidate branches publish semantic prereleases only after exact-source software qualification, without changing the stable latest release. Reviewed stable promotion reaches **`main`** only after its applicable gates pass. Independent companion publication has its own tag, branch, assets and unchanged-latest rule. Release tags identify the source used for the attached package. Report reproducible problems through [GitHub Issues](https://github.com/Julesc013/disktest/issues), including the version, command, environment, and redacted evidence.

### License

No license file is currently included. Licensing terms have not been declared by this release.
