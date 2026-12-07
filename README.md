# DiskTest

**A reviewed Linux drive-testing workflow, available as source, a portable archive or an installed command.**

DiskTest identifies a drive, checks whether it can be tested safely, builds an applicable procedure, and records what actually completed. It combines native Linux storage utilities with explicit target approval, exact byte accounting, and a readable final disposition.

[Releases](https://github.com/Julesc013/disktest/releases) · [Latest stable](https://github.com/Julesc013/disktest/releases/latest) · [Start here / quick start](docs/QUICKSTART.md) · [Installation](docs/INSTALLATION.md) · [Support matrix](docs/SUPPORT_MATRIX.md) · [Qualification status](docs/0.9.0/QUALIFICATION-STATUS.md)

Choose the stable release or an explicitly labelled release candidate. Each candidate's release page retains its exact-source evidence and distribution files. Software qualification is separate from physical-drive, controller and unassisted operator acceptance.

One protected activity journal can span selection retries. Every new target requires fresh identity, current-use checks and approval. Source, portable and installed entry points share the same application core; the independent Adaptive LSBLK companion retains its original bytes.

![DiskTest optional settings in an 80-column terminal](docs/images/settings-80x24.png)

Actual RC5 development output from synthetic hardware, bound to the recorded runtime and capture generator. It demonstrates real program paths, not physical-drive or unassisted usability acceptance. The full 82-state registered coverage map remains open; see the [completion plan](docs/0.9.0/rc5/COMPLETION-PLAN.md) and [TODO](TODO.md).
[Plan](docs/images/hdd-80x50-plan.png) · [Work-order check](docs/images/hdd-80x50-work-order.png) · [40-column settings](docs/images/settings-40x24.png) · [Screenshot gallery](docs/TERMINAL_GALLERY.md) · [Capture provenance](docs/images/startup-manifest.json)

## Try it without a disk

DiskTest runs on **Linux with Python 3.8+ and the standard library**. Real procedures also require the native utilities for the selected operations. Simulation uses an in-memory backend and does not run disk commands.

The published 0.9 RC4 release validation matrix ran full suites on Python **3.8, 3.12 and 3.15**. Retained 3.8 compatibility supports older environments; use a security-maintained interpreter for a permanent workshop installation. The release receipt records the versions that actually executed. The independently reviewed [RC5 development baseline at 692e634](docs/0.9.0/rc5/receipts/qualification-692e634/README.md) passed 2,128 methods on each of eight stable 3.8–3.15 series and a separate 3.16.0a2 preview, plus twelve named userspaces within their declared scopes. Later development changes need matching final receipts; this is not an RC5 release, hardware certification or proof that every accepted RC5 feature is complete.

```sh
python3 -I -S disktest.py --simulate sata-hdd --interactive --no-log
```

For a noninteractive view of the generated SSD procedure:

```sh
python3 -I -S disktest.py --simulate sata-ssd --plan-only --no-log
```

Useful discovery commands:

```sh
python3 -I -S disktest.py --doctor
python3 -I -S disktest.py --doctor-json --output normal --no-log
python3 -I -S disktest.py --list-scenarios
python3 -I -S disktest.py --help
```

`--doctor` inventories the host and installed command versions without selecting or opening a target. `--doctor-json --output normal --no-log` emits the structured observations on stdout for a bench record or automation. RC4 has a known conflicting verbose/debug selection issue; RC5 development corrects this by reserving document stdout for doctor JSON and rejecting simultaneous debug event output. See the [RC5 implementation status](docs/0.9.0/rc5/IMPLEMENTATION-STATUS.md). A successful inventory command is not proof that all utilities or hardware are suitable for a particular plan. Neither command installs software.

In RC5 development, `disktest config show --json --no-log` lists resolved persistent settings, origins, units, defaults and material scope; `disktest config validate --preferences-file PATH --json --no-log` validates a data-only preference file. `disktest config template --no-log` emits an editable, directly validatable JSON preference file, omitting an unset log level so release defaults can advance. These target-free helpers never select a device or import approval. JSON documents and debug JSONL are separate stdout representations.

## What DiskTest does

- **One procedure derived from the drive.** Device identity, media, geometry, available evidence, tools, and applicable restrictions determine the plan.
- **A review before execution.** Inspect the target, planned operations, required evidence, destructive effects, and exact commands before choosing to start.
- **Explicit coverage.** A completed write is not presented as a readback. Missing, skipped, or interrupted required work prevents a full technical PASS.
- **Native evidence with a concise interface.** Important SMART and command results remain visible; activity journals use independently selected detail.
- **Bounded recovery.** Known read-only diagnostic alternatives can recover missing observations. Ambiguous writes are not blindly retried.
- **A practical restart after interruption.** With logging enabled, a matching saved record can restore reviewed settings for a newly approved procedure. Prior coverage and permission are never carried into the new run.
- **Useful work despite a known evidence gap.** An already-permitted independent read needs no override. When an eligible missing-health condition still blocks host testing, one scoped Yes/No decision can authorize the displayed workload while preserving the missing evidence and final HOLD.
- **Traceable evidence.** Each command retains its exact arguments, observed executable identity, version state and timing. Coverage, findings and final assessment remain separate from presentation.
- **One deployable core, with a single-file portable option.** No Python package installation, service, database, network connection, or adjacent fixture directory is required at runtime.

## Install

Choose the exact release from [Releases](https://github.com/Julesc013/disktest/releases). For the managed installer, download its complete source ZIP. Verify the selected asset against the release's checksum list. To check the full release, put all distributed files and both manifests beside `SHA256SUMS`, then run `sha256sum -c SHA256SUMS`.

Extract the complete source ZIP, open a terminal in the extracted folder, then preview a user installation:

```sh
python3 -I -S install.py --scope user
```

The installer previews selected files, provider references and optional shell edits. Add `--apply` to perform those actions. Custom Scripts directories, portable prefixes and explicit administrator-managed system installation are supported. For an administrator-managed installation, preview `sudo python3 -I -S install.py --scope system`, then repeat with `--apply` when the actions are appropriate. It does not add elevation to ordinary launch, edit sudoers or update tools at startup.

The installed executable is `PREFIX/bin/disktest`. User installation defaults to `~/.local`; system installation defaults to `/usr/local`. A bare interactive launch selects its journal before the common Adaptive LSBLK → stock lsblk → kernel advisory listing and independently checked internal selector. RC5 development supports `--inventory auto|adaptive|stock|kernel|custom|none` and `--inventory-timeout SECONDS` (default 5; 0.1–30). No physical or simulated target is guessed. Redirected/exact unattended routes skip auto inventory. Managed installs can record `--no-inventory` or explicitly reset via `--inventory-mode auto`; old manifests cannot distinguish an intentional opt-out from their prior default. Use `--inventory custom --inventory-command '["/path/to/provider","literal argument"]'` for a custom listing. The common provider supervisor bounds captured output and waits for actual child settlement before trying another route. External providers run as an ordinary account, not with the engine’s elevated authority (direct root without an identified ordinary account uses stock/kernel instead). `--disktest-shell bash|zsh|both` selects optional current-shell activation independently from companion activation. Existing aliases/functions and provider configuration remain intact. See [installation and rollback](docs/INSTALLATION.md) and [launcher boundaries](docs/LAUNCHER.md).

Run the full extracted folder with `python3 -I -S /trusted/path/disktest.py` or the single portable file with `python3 -I -S /trusted/path/DiskTest-RELEASE.pyz`. Elevated runs require an administrator-controlled interpreter, runtime and parent directories.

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

1. Choose None, Concise, Normal, Verbose or Debug for the activity log and review its destination. The 0.9 operational default is Debug. Choose **None** to create no activity file or automatic recovery record.
2. Review the drive inventory and choose the exact device; no device is selected by default. Compare model, serial, capacity and physical label. Recognized layouts are warned about; active/mounted/system storage and unresolved current use are technical holds, not a double-Yes bypass. Review any matching recovery settings before approving a fresh procedure.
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
| Ordinary HP/HPE | One logical read under the supplied workshop default | Common applicable metadata, filesystem and front/tail sample checks; selected/required HDD full zeroing restored through ordinary independent gates; explicit 3PAR evidence selects preservation instead |
| Unknown media or write-protected target | Supported read/diagnostic work | No inferred write permission; unmet original requirements remain visible |
| EMC/Sun/3PAR specialist with an eligible ordinary block endpoint | One full logical read between baseline and final observations | Preserve contents/configuration; no firmware-test starts, metadata/sample writes, discard or detach; intended-system acceptance remains pending |
| Unusable/conflicting endpoint or independent hard restriction | Supported information collection | No guessed full read; retain the specific hold, missing coverage and next compatible route |

Where firmware tests are permitted, the default short self-test setting includes a supported conditional extended test in the reviewed plan. It runs only when no full host pass completes and continued testing is permitted; successful full host coverage makes it **Not needed**. Required and explicitly enabled steps remain binding, and firmware tests do not satisfy missing required host coverage. HDD full readback/comparison, final SSD discard, and temperature safeguards are **off by default**. Sample and temporary-partition limits default to **1 GiB**; actual ranges are derived from the target and validated for alignment and bounds. Temperatures are recorded even when temperature safeguards are off.

The HP/HPE full-read default is the operator's workshop policy, chosen to save time. It is not a manufacturer-wide write prohibition. HP/HPE metadata and sample writes use the common procedure, and eligible HP/HPE SSDs use the same opt-in discard rules as other SSDs. Explicit policy limits, preservation requirements and actual target/capability restrictions remain binding. The owner already authorized eligible selected/required HDD zeroing; the erroneous RC5 brand-only hold has been corrected with focused regression tests. The [adaptive procedure decisions](docs/0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md) describe specialist reads, classification, control and release boundaries. See the [policy reconciliation](docs/0.9.0/rc5/POLICY-RECONCILIATION.md).

The implemented specialist cap is exactly **baseline observations → full logical read → final observations**, subject to fresh identity, geometry, current-use and other ordinary gates. A completed local procedure returns **TRANSFER — LOCAL CHECKS COMPLETED** (`transfer-local`, exit 4), with intended-system acceptance still pending. Only those separately recorded destination obligations are deferred; other missing requirements or evidence remain HOLD, and actual faults retain precedence. A requested write, comparison, long/both self-test, enabled forbidden step, discard or detach cannot expand the cap. A required short test must currently be expressed as `--step short=on` or a site requirement: explicit `--self-test short` is indistinguishable from the release default until canonical selection origins are completed. Reviewed reclassification of an observed specialist-labelled generic part is still planned; `--brand` cannot erase specialist observations.

Sector compatibility depends on the actual Linux endpoint and validated backend. Logical data blocks, physical sectors, native capacity, and protection metadata are treated separately. Current checks validate consistent native SMART capacity fields, including an optional reported block count. A structured raw READ CAPACITY(16) decoder and a new unusual-format native surface reader remain unimplemented; a zero-capacity or unsupported endpoint receives useful supported observations and a coverage hold. DiskTest does not convert sector formats, disable protection information, unlock encryption, sanitize, or change firmware to make a drive testable. See [diagnostics and limits](docs/DIAGNOSTICS_AND_LIMITS.md).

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

Keyboard and line modes use the same actions. In line mode, a blank Enter accepts the bracketed default. In keyboard mode, arrows/Tab change focus, the brackets identify that focused choice, and Enter selects it; typed mnemonics also require Enter. New approval questions start at No, and old queued input/paste cannot approve a later question. References to **No or Enter** in this guide mean the untouched No default, not a choice deliberately focused with the keyboard. `--input-mode line` selects the plain line interface. Only displayed enabled settings are selectable. Selecting None disables activity-file recording, and test-setting changes invalidate affected approval. No material edit is hidden behind a stale menu number.

Changes are confirmed with their before/after value. Returning restores the parent context. Ordinary prose follows the terminal width up to 100 columns; exact copyable commands preserve bytes and quoting even when a token exceeds that width. The independent LSBLK display is not rewrapped. Optional pauses after completed stages use Enter to continue the already approved procedure.

### Progress and interruption status

RC5 development retains the latest native byte report during quiet intervals and shows output age separately from time without increasing byte progress. Ctrl+C opens the managed worker's status and controls, including command/attempt identity, observed PID/process group and task states, elapsed and confirmed-pause time, remaining command deadline, and recording state. Repeated Ctrl+C refreshes the same attempt. A continuing, kernel-blocked or unknown worker is not labelled as confirmed paused; a buffered journal is not labelled as an open file.

The structured `command.status` event and human view describe observations, not validated coverage or hardware quiescence. The display uses existing supervision observations instead of starting a new blocking scan. This is the implemented native-worker view; a simultaneous registry covering inventory providers, bounded I/O helpers, firmware and blocked journal operations remains unfinished. See the [implementation checkpoint](docs/0.9.0/rc5/IMPLEMENTATION-STATUS.md) for focused evidence and remaining scope.

### When a diagnostic cannot be recovered

DiskTest first tries supported read-only alternatives. If identity, geometry, current ownership, required security observations and current activity are independently established, an eligible missing-health condition can receive a scoped continuation. After the work-order check, a compact review explains what happened, why the normal procedure is restricted, which operations will change and the remaining consequences. **Yes** approves the stated exception and starts that exact procedure. **No or Enter grants nothing** and opens the quit question; declining to quit returns to this decision. There is no numeric selection for a single case, repeated risk acknowledgement, typed reference or second Start question. The record identifies the current operator choice and verified target; it does not claim external company approval.

The `H-DIAGNOSTIC-EVIDENCE` exception authorizes only its listed host operations. It does not authorize firmware self-tests, discard or removal; it does not erase actual media/path faults or satisfy missing health requirements. Required evidence that remains missing produces a final **HOLD**, even after useful host testing completes. Identity changes, changed evidence or a materially changed plan require fresh review. See [the complete exception contract](docs/SETTINGS_AND_POLICY.md#implemented-exceptions).

Normal display includes bounded excerpts of important native results. Concise keeps warnings, decisions and the result while reducing detail. Verbose shows typed events and complete native stdout/stderr once in event order, without repeating the metadata of already rendered human messages. A verbose file retains that additional semantic context. Debug emits JSONL. Use redirected stdout and an explicit --control-terminal for interactive debug.

Activity logging starts before target selection. In RC5 development, meaningful operations, simulations, doctor, catalog, configuration and policy helpers default to debug activity files. Help and version remain conventional file-free text helpers. An explicit or saved None remains an opt-out. Choose none, concise, normal, verbose or debug independently of display, or specify --log PATH. A verified ordinary account uses its XDG state directory, verified sudo uses the operator’s home state directory, and direct root uses /var/log/disktest. Journals get unique session names and private permissions. Unknown or shared physical backing holds target admission. Target-free helpers use separate held-directory checks without claiming physical-target separation; their journals cannot be reused for active target work. Qualification reports remain opt-in.

### Return after an interrupted run

In an interactive logged run, DiskTest checks only the selected log directory for a matching unfinished record updated within 24 hours. It shows the drive, record age and last recorded stage, then asks **Reuse these settings for a fresh run**. No or Enter keeps the current settings. Yes restores validated selections and derives a fresh procedure with new work-order, exception and Start approvals. Every selected stage starts afresh; earlier writes may have changed the drive and are not rolled back.

Use `--recover PATH` in an interactive terminal to review a particular `.recovery.json` record, including an older one. The observed stable identity, geometry, protection/security state and current policy must match. A filename or serial alone is insufficient. See [interruption and run recovery](docs/RUN_RECOVERY.md) for the supported boundaries and an example.

Explicit future stable 0.9.0/1.0.0 reader mappings are prepared and have focused settings-only tests. RC5 still rejects future stable records; the mappings do not change the current authored version or grant old approval, worker ownership or coverage. Distinct stable/1.0 package migration and rollback exercises remain part of [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md).

## Interpret the result

The final screen leads with **Result**, the cause, target, activity/custody, possible changes and achieved/missing coverage. A compact **Result / Next** footer follows optional detail. Concise display keeps the ending short while Details and an enabled log retain the fuller record. The canonical dispositions and exit codes remain in the audit record for automation:

| Disposition | Meaning |
|---|---|
| **PASS — PROCEDURE COMPLETED** | The required technical evidence for this approved procedure is established. Separate deployment/work-order acceptance still applies. |
| **FAIL DRIVE** | The evaluated evidence establishes an unacceptable device condition. |
| **HOLD CONNECTION** | A relevant path or transport issue prevents qualification. |
| **HOLD INCOMPLETE** | Required work or evidence is missing, contradictory, or interrupted. |
| **HOLD — DIAGNOSTICS ONLY** | A local access or evidence condition prevented active qualification. Resolve the stated condition or review an explicitly eligible scoped continuation. |
| **TRANSFER — DIAGNOSTICS ONLY** | Supported observations were retained, but an established specialist route or unsupported endpoint still requires a suitable environment/backend for local testing. |
| **TRANSFER — LOCAL CHECKS COMPLETED** | All required permitted local checks completed; separately recorded intended-system acceptance remains pending. This is `transfer-local`, exit 4, and is not PASS. |
| **STOPPED UNSAFE** | A specific live hazard stopped progression. |

Exit codes are `0` for technical PASS, `3` for HOLD/limited results, `4` for information/transfer, `130` for interruption or explicit decline, and `2` for failed, hazardous, or not-started conditions. Informational commands such as `--plan-only` may also return `0`; automation must distinguish the command's purpose and final disposition.

Ctrl+C opens safe interruption controls when an interactive terminal is available. Repeated Ctrl+C keeps those controls open. During a paused operation, **Resume this run** defaults to No; No or Enter opens **Quit this run?**, whose No default returns to Resume without restarting work. Yes at the quit question ends the run once the required worker state is established. Host workloads, metadata operations and firmware self-tests have different interruption boundaries. Skipping or quitting never counts incomplete work as completed coverage; loss of the terminal cannot become approval.

Separate instances can operate on independent eligible targets. Local leases protect target aliases and relevant controller/namespace scope, and remain held while owned workers can affect the target. They do not reserve hardware against another host or an unrelated privileged process. Userspace deadlines cannot guarantee immediate termination of kernel-blocked I/O.

## Documentation and development

| Resource | Contents |
|---|---|
| [Start here / quick start](docs/QUICKSTART.md) | Choose a package, try a simulation, install, troubleshoot, upgrade, roll back and customize |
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
| [Current development checkpoint and RC5 foundation](docs/0.9.0/rc5/README.md) | Active source audit, design and implementation plan; proposed features are not shipped until qualified |
| [Release history and evidence](docs/0.9.0/QUALIFICATION-STATUS.md) | Candidate identities, release notes, exact assets and qualification limits |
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

The source launcher is `disktest.py` and the authored application is `disktest_core/`; `tests/` and `tools/` are development resources. Run the offline suite from a checkout:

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
