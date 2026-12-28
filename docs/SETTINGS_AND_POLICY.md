# Settings, policy and authorization — 0.9.0 candidate

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [settings and private output](../source/disktest/README.md#settings-and-private-output).

Use the [surface controls and results](SURFACE.md) for the extended workload. This guide also covers schema-4 preferences, [evidence directories](0.9.0/rc10/PRESENTATION-AND-PATHS.md) and [fault investigation limits](0.9.0/rc10/RECOVERY-AND-VERDICTS.md). A preference grants no permission to modify a drive.

There is one public workflow. The internal `inventory`, `read`, `metadata`, `hdd` and `ssd` scopes are implementation details, not a menu of competing procedures.

## Optional settings navigation

Open **Options** from Review. Its three numbered entries open short setting groups; the separate **Advanced** action opens individual steps and parameters. **0 — Back to Review** returns without approving the procedure. Each group has **0 — Back to Options**. In line mode, Enter chooses that safe Back action; keyboard mode highlights the focused action and Enter selects it.

| Options action | Settings shown inside the group |
|---|---|
| 1 — Test coverage | Self-tests; verified sample size; temporary partition; applicable full-read controls; final SSD discard where applicable; individual steps |
| 2 — Run behaviour | Pause after stages; timing / deadlines; automatic investigation; temperature safeguards |
| 3 — Display and recording | Display detail; activity log; progress display; terminal colour; input mode; qualification report; startup inventory; activity-file history |
| A — Advanced | Individual operation selections and typed parameters |

Each group's selectable numbers are generated from its currently visible rows. Follow the displayed label rather than a remembered global number. An inapplicable HDD discard row is absent, with no hidden selectable index. Required coverage shows its effective value and reason; for example, an independently required full read cannot be disabled by an ineffective preference. Timing / deadlines and SSD full-read performance open their own field menus. Nested Back or Escape returns one level; the individual-step editor also accepts the retained `done` alias. Escape at root Review remains in Review, and Escape at Quit declines quitting.

Each decision presents its details and relevant warnings before its available choices. The choices appear once, either in the printed menu or directly above the prompt. The prompt contains a short question and the default in brackets. Numbered menus retain their descriptive rows without repeating all numbers in the question. This layout applies at every display-detail level.

For example, the line-mode quit decision ends with these two lines after its explanation:

```text
Yes [y] | No [n]
Quit this run? [No]:
```

Binary decisions show **Yes / No** and accept `y` / `n`. Approval questions start at the bracketed **No** default. Work-order confirmation uses No when any check is unresolved; it does not offer a separate Unsure action with the same outcome. Declining work-order or Start approval asks **Quit this run?**, also default No. Declining to quit returns to the pending decision. Live Retry and Change show a separate preview with **Back** as the default. Only **Go** approves the displayed change. Preference editors retain their current value as the default. Optional stage pauses are acknowledgements: press Enter when ready to resume; q or Ctrl+C opens quit controls.

After one edit, a concise before/after message remains in the terminal history and the caller's group returns with focus on the edited row. **Details** exposes the plan, exact commands and captured observations; retained expert aliases include `settings`, `edit`, `plan` and `commands`. Each parameter has contextual help and is validated before applying the change, including cross-field and step-local combinations. Browsing inactive Log detail explains that recording is off and creates no file. Recording and qualification-report destinations require explicit selection.

`--input-mode auto|keyboard|line` selects input presentation. Supported interactive terminals accept arrows and Tab to move focus; mnemonic keys focus a choice, the brackets identify that focused choice, and Enter selects it. Plain line mode accepts the displayed choices; a blank Enter uses the bracketed default. References to **No or Enter** below mean the initial No default: after deliberate keyboard navigation, Enter selects the focused choice. New consequential decisions reset to their safe default and discard queued TTY submissions; bracketed paste cannot approve a later question. `--color never` disables colour without disabling otherwise supported keyboard controls.

A test-setting change refreshes the plan and invalidates applicable approval; a display-only change does not grant authority or enable logging. Required checks and cleanup remain enforced by the planner and executor. The frozen `SettingSpec` registry shares non-authority setting defaults, parsing, choices, preference eligibility and help across CLI and simple interactive editors. Authorization and conditional procedure selection remain explicit controls.

## Defaults and their purpose

| Setting | Default | Meaning |
|---|---|---|
| Start / scoped continuation | `no` | Yes approves the displayed procedure; No or Enter opens the quit question without starting work. |
| Quit this run? | `no` | Yes quits safely; No or Enter returns to the pending decision or Resume controls. |
| Reuse saved settings | `no` | Yes restores validated selections for a fresh procedure; No or Enter keeps current selections. Neither answer starts a test. |
| Pause after stages | Off | When enabled, Enter resumes the already approved plan after a completed stage; no additional Yes is needed. |
| Preserve data | off; current proposal only | `--preserve-data` or Review > Preserve data limits the plan to baseline/read/post. Ordinary unmet requirements remain missing. |
| Full-read engine policy | `preferred` | `--read-engine-policy strict` prevents backend/engine substitution after approval and refuses an unavailable named engine. Preferred may propose a qualified alternative in advance or take a narrowly proven zero-I/O same-range recovery under the recovery policy. |
| Optional operator activity file | None (RC9 onward) | Explicit level or exact destination enables recording; None disables the optional activity file and its settings-only recovery companion. RC7/RC8 defaulted to Verbose. |
| Mandatory internal Debug | Debug for meaningful managed invocations, independent of optional file; help/version remain file-free | Private structured event and native byte evidence retained; None does not disable it. |
| Display detail | `normal` | Phase starts/completions, material exceptions and progress; ordinary text adapts to the actual terminal width. Exact identifiers and arguments remain copyable. |
| Operator file detail when enabled by exact destination without level | Saved non-None level, otherwise `verbose` | Explicit level overrides; independent of display and mandatory private Debug. |
| Color / progress | `auto` | Semantic ANSI foreground emphasis and one live progress row on supported terminals; readable plain fallback. |
| Self-test | `short` with conditional long fallback | Include a supported extended fallback in the reviewed scope; run it only if no full host pass completes and continued testing is permitted. Successful host coverage makes it Not needed. |
| Ordinary HDD full coverage | One zero write plus persistence | No default second whole-device read. |
| SSD full coverage | One complete logical read plus applicable samples | No default whole-device overwrite. |
| HP/HPE full coverage | One complete logical read plus common applicable metadata/sample checks | Supplied workshop preference to save time; eligible selected/required HDD zeroing passes the ordinary independent gates after the RC5 regression correction. SSDs retain the common sample-and-read procedure. |
| Maximum sample / scratch | 1 GiB each | Clamped/aligned to the actual verified target/partition range. |
| Final discard / detach | Off | Must be explicitly selected and independently eligible. |
| Diagnostic recovery | `auto` | Known alternatives, settled exact checkpoint replay and finite targeted investigation; no reset, unlock, repair or blind ambiguous mutation. Distinct from saved-run `--recover PATH`. |
| Repeat limit | 2, allowed 0–5 | Justified repeats of an exact diagnostic command or an approved failed/interrupted payload extent. Distinct alternatives and bounded state waits do not use this count. Stop disables optional recovery. |
| SSD read engine | `auto` | Available validated `libaio`, otherwise synchronous `psync`; `io_uring` is explicit. |
| Read queue depth | 0 = derive conservatively | Bounded to 1–64; synchronous path uses 1. Not an arbitrary multi-worker splitter. |
| Heartbeat / live target observation | 15 s / 15 s | Status remains visible while the operation is monitored. Observation interval is bounded to 1–60 s. |
| Established transfer stall budget | 300 s | Measures absence of forward transfer progress, excluding actual paused time; not a promise that kernel I/O can be killed. |
| Idle cooling budget | 900 s total, inactive while safeguards are off | With safeguards enabled, wait only at idle boundaries and resume after fresh eligibility/temperature checks. Zero disables waiting, not the chosen threshold. |
| Temperature safeguards | **Off** | Record temperatures without temperature-triggered waiting or interruption. Explicit `auto` uses 55 °C HDD / 70 °C SSD or a lower exposed trip threshold; a positive number supplies your own limit. These are workshop settings, not universal model ratings. |
| Firmware self-test wait | Automatic | Reported estimate +50% +30 minutes, bounded from 4 hours to 7 days; no estimate uses 4 hours. An explicit timeout is never silently extended. |

A deadline, heartbeat and ETA serve different purposes. A flush or firmware wait without useful progress shows elapsed state and remaining wait budget instead of an invented percentage or completion time. The exact values above are code defaults; physical tuning remains subject to the qualified bench and model.

The conditional long fallback is part of the plan approved at Start, so a safely classified host-backend rejection can use it without inventing new approval. Explicit self-test `none` or `--set-step long=off` disables this fallback. Explicit long/both tests and policy-required long tests retain their ordinary behavior. The fallback still needs supported firmware capability, known activity and fresh completion evidence, and it never fills a missing required host read/write/compare result.

An explicit `--self-test short`, `long` or `both` creates a current result requirement, including on hardware that cannot provide it. Selecting the value in Options does the same, even if the displayed value was already `short`. The plan/settings show whether the value came from the procedure default, invocation, editor or newly restored selection. Turning an individual step off suppresses execution but leaves the requested result missing; an unsupported or prohibited test is not started and cannot earn PASS. Changing the global choice to `none` withdraws that global request, while independent procedure, site and explicitly enabled-step obligations remain. Preferences cannot carry a self-test request or its origin.

## Temperature configuration

**Restored settings.** Current invocation, editor and preference selections take precedence over historical settings, including explicit zeroes and equal-to-default choices. A current global choice also supersedes a historical per-step value. Review the resulting plan before Start. [Revision 2](0.9.0/rc10/README.md#bench-temperature) requires warning-only behaviour in off mode and [preservation of current choices](0.9.0/rc10/README.md#defaults-and-side-effects).

Use **Options → Run behaviour → Temperature safeguards** from Review. The field retains its current value until an edit is accepted. `off` leaves temperature control disabled and skips the cooling-budget question. `auto` or a positive Celsius number enables the guard and exposes the cumulative cooling budget. A settings change is included in the reviewed plan fingerprint.

The CLI equivalents are `--max-temperature off`, `--max-temperature auto`, and `--max-temperature 65`. The last number is an example operator limit, not a recommendation for every model. `--cooldown-seconds 0` suppresses idle waiting when an enabled guard trips; it does not disable the threshold. The guard does not change drive firmware thresholds, cooling, PI, encryption or security settings.

With safeguards off, the watchdog continues identity/consumer checks and deliberately does not depend on optional hwmon reads. Normal SMART/health reports retain temperatures and peak observations. No continuous thermal monitoring is claimed in this mode. Malformed or missing optional temperature data is printed as unavailable, not invented as zero and not allowed to invalidate otherwise complete media-health evidence. With safeguards enabled, loss of a required reading blocks further incompatible work.

Only the exact decoded NVMe temperature-only critical flag follows this setting; mixed critical bits, media errors, missing required health evidence and other faults remain consequential. With safeguards off an isolated firmware warning remains advisory even at final health. A reported trip value, or a provisional workshop display threshold of 55 °C for HDDs and 70 °C for SSDs when unavailable, triggers a warning. These display thresholds are pending bench review. They are independent of the selected guard. Warning history retains the first, highest and latest readings and clearance state. A real earlier guard interruption does not become completed coverage merely because a later reading cools down.

## Display and colors

| Meaning | SGR code | Use |
|---|---|---|
| Important normal text | `1` | Target identity, planned/required work, clear labels. |
| Cyan, bold | `1;36` | Section headings, questions, commands and current activity. |
| Green, bold | `1;32` | Verified success/completion and explicitly resolved findings. |
| Amber, bold | `1;33` | Unresolved restrictions, missing evidence and incomplete work. |
| Red, bold | `1;31` | Erasure notices, prohibited effects, hazards and failures. |
| Magenta, bold | `1;35` | Recovery and an explained change of path. |
| Dim | `2` | Secondary timestamps/context and disabled optional choices. |

These are native ANSI foreground roles, not hard-coded RGB backgrounds; the terminal chooses its palette. Every state also has text. Program emphasis does not rewrite the native SMART values. Native control bytes are escaped before display/logging, so a device string cannot inject terminal commands. Text captures retain the original terminal bytes, including emitted ANSI roles, and separately replay the monospaced cells.

The screen and the file select the same five permanent transcript levels. Their selection is independent; terminal wrapping, colors and transient redraw are presentation only. Redirected output is a logical-line transcript rather than an artificially fixed-width printout.

| Level | Permanent content |
|---|---|
| None | No routine transcript. The terminal retains essential interactive choices and the actionable result. File None creates no operator file; private Debug remains. |
| Concise | Identity, reviewed plan, phase starts/completions, progress milestones, compact observed health and coverage, material findings, one result and next action. |
| Normal | Concise plus selected disk-facing command/result pairs. State-changing actions, principal workload I/O and barriers are visible even on failure; relevant successful native reports retain actual text or decoded fields. Repeated polling and routine host queries are omitted unless materially significant. |
| Verbose | Adds technical details, native results, changes and recovery evidence. Repeated successful surface commands and unchanged healthy firmware observations are grouped. Short cycles are summarised about every ten minutes. |
| Debug | Ordered JSONL with provenance, native bytes, stream closure and control decisions. Native chunks use the indicated base64 or bounded zlib+base64 encoding. Local timer redraws do not create synthetic observations. |

At equal levels, redirected output and the activity file share a byte-identical permanent prefix. The verified result card and decision ID appear after mandatory closure. Later delivery messages and interactive choices also follow the closed prefix. Interactive input/echo, ANSI control, soft wrapping and transient live rows are terminal adaptations. A post-close delivery receipt uses stderr and is not a claim written to the file it describes; a required sink failure still stops later work. Progress milestones are committed once to both destinations. Complete Debug records can be projected through the same renderer, without re-running the native commands. Normal retains short native results in full and explicitly marks omissions in lengthy successful reports; failed principal/state-changing commands keep their complete human result within the bounded capture. Verbose retains the human trace within the native capture limits; malformed/binary responses and condensed progress snapshots are identified rather than presented as raw machine dumps. Debug retains exact observed chunks, including data beyond the human capture bound.

Device sessions, including simulations, default to no optional operator activity file. An explicit destination without a level enables Verbose, or the saved non-None level. RC7 and RC8 defaulted to Verbose. Explicit flags override saved preferences; saved None disables the optional operator file, not mandatory private Debug. Real-drive defaults use the verified home and a filename such as `QO123456_DELL_MODEL_SERIAL.log.txt`; use `--work-order` (also `--order-ref`) or the interactive reference prompt. Simulations retain isolated state-directory operator files for testing. Explicitly logged target-free helpers and requested operator exports default directly under verified home. The default interactive drive file is a draft until Start; editing or reselecting an unchanged target keeps the draft and current order. A separate exact JSONL Debug journal is always retained for meaningful managed invocations in the verified state directory. Help/version remain file-free. Set `--log-history append|display` or edit Activity-file history in Options; append retains permanent task and material activity records; display additionally coalesces other transient live progress. Both omit repetitive full-surface native refreshes and use a shared task-level projection. Both modes append without rewriting and Debug always retains every state. History is an invocation presentation preference, not recovered operation authority. `config show [--json]` reports persistent values, defaults and origins, and `config validate --preferences-file PATH [--json]` validates that file. `config template --no-log` emits a valid schema-4 preference document on stdout (not a report); edit it, save it to a regular file and validate it before reuse. It contains only deliberate choices. Inherited defaults stay unset, and launcher environment hints, identity, authority and runtime resources are excluded. Reports include type, unit, material scope, choices, origin and default strategy. These are target-free, non-authorizing routes; their default is no operator file; explicit activity-level choices still apply. Target-free log backing observations are not a proof of separation from a future target. Startup preferences `inventory_mode`, `inventory_argv` (literal JSON string array) and `inventory_timeout` are data-only; CLI `--inventory auto|adaptive|stock|kernel|custom|none` and `--inventory-timeout SECONDS` override them; `--inventory-command JSON-ARGV` supplies a custom command. Edit Options > Display and recording > Startup inventory for a subsequent drive selection. A target-free configuration report may describe these settings without running inventory; disabling advisory inventory never disables authoritative target checks.

The delivered result card includes the target, reason, known changes, coverage and next action. See the [outcomes and exit codes](QUALIFICATION_REPORT.md#canonical-dispositions-and-exit-mapping) for PASS, PASS · FAST, HOLD, FAIL, STOP and DISKTEST ERROR. A firmware result provides no host byte coverage. A saved settings companion grants no authority or prior proof.

## Interruption and saved-run settings

Ctrl+C opens or retains interruption controls. A newly paused operation asks **Resume this run**, default Yes. Enter resumes the same operation after the current safety checks. Select **No** to open **Quit this run?**, which defaults to No. Enter at the initial Quit confirmation returns to the pause controls, where you can choose whether to resume. Repeated Ctrl+C retains the controls. A confirmed quit must preserve worker containment and truthful incomplete coverage. Optional completed-stage pauses remain off by default; when enabled, Enter resumes the already approved procedure after current execution checks.

When the optional operator file is enabled, a private `.recovery.json` sidecar records selected settings and progress context at run start, before stages, after synchronized stage evidence and at finalization. The text log is preserved separately. An auxiliary recovery-file failure is reported without turning it into a drive failure; an existing primary-log or command-supervisor failure still blocks affected progression.

Automatic discovery runs only for an interactive invocation without `--yes`; it checks the selected job history directory independently of activity-file enablement and the current enabled activity-log locations for legacy sidecars. It offers the newest valid matching unfinished record updated within 24 hours. The display includes its age and recorded stage. **Reuse these settings for a fresh run** defaults to No, keeping the current selections. Yes restores validated test/display selections and permitted step settings. No prior approvals, exceptions, command-backend observations, stage completion or byte coverage enter the new run.

Use `--recover PATH` (job record or legacy sidecar), or the actual job ID in the configured history directory, to select a specific record, including an older record; an interactive terminal is required. Stable identity, complete geometry, protection/security observations and the current independently loaded policy digest must match. The old policy path is never loaded from the record, and current full-write/full-read/full-compare requirements are not weakened. Fresh discovery, ownership, health, work-order checks and procedure approval still apply. A physical-label check already performed against the fresh target in this invocation can be retained; the record cannot supply it.

With the operator file off, no legacy recovery sidecar is created. Independent job history remains required for an executed qualification and is available for settings-only review. Same-process pause/resume can continue an owned operation; saved-run recovery starts a new procedure from its first selected stage. It never resumes a write offset or treats partial writes as completed. See [the run recovery guide](RUN_RECOVERY.md) for examples and file-validation boundaries. The `--recovery auto|ask|stop` selection controls optional investigation and safe settled-range recovery, not saved-session discovery. Distinct useful actions are selected per unresolved question and target epoch. `--retries N` (0–5) limits justified repeats of the same command or interrupted extent; zero allows distinct alternatives, not repeats. Stop disables optional recovery. A deadline, lack of useful alternatives, restricted effects or unresolved actor ends the affected route.

## Individual steps

Use `--list-steps` for the registry and **Options → Advanced** (or the retained `edit` action) for applicability and typed parameters. IDs are stable:

| Step | Effect / purpose | Adjustable local parameters |
|---|---|---|
| `baseline`, `post` | Initial/final evidence and assessment | No arbitrary command parameters |
| `short`, `long` | Firmware self-test | `selftest_timeout`, `poll_seconds` |
| `prepare` | Temporary GPT and verified scratch partition | `scratch_bytes` |
| `front`, `tail` | Verified sample payload | `sample_bytes` |
| `filesystem`, `teardown` | Temporary ext4 check / mandatory cleanup | Fixed validated command contract |
| `zero`, `compare` | Full zero write / optional independent readback comparison | `timeout` |
| `read` | Exact full logical read | `timeout`, `read_engine`, `read_depth` |
| `discard` | Optional deallocation | `timeout` |
| `remove` | Explicit local SCSI detach | Global exact slot/hotplug approval still required |

`--set-step zero=off` leaves an existing full-write requirement unmet. A useful read can be selected automatically, but it cannot earn write coverage. HP/HPE's default full-read procedure does not create a full-write requirement merely from its brand; an explicit work-order or policy write requirement remains binding. A supported automatically selected long firmware test likewise cannot supply missing host read/write/compare coverage. Turning a prohibited step on does not make it legal. Selecting preparation also obligates cleanup. Operation dependency and applicability checks run again when the plan is built and at execution boundaries.

For a safe synthetic example of a per-step parameter:

```sh
python3 -I run.py --simulate sata-ssd --plan-only --step-param read.read_depth=4
```

## Preferences are convenience, never authority

`examples/disktest/preferences.example.json` uses schema 4; schemas 1–3 remain readable with their original allowed fields. An explicit `--preferences-file PATH` overrides the verified account's adopted private profile; `--no-preferences` bypasses the adopted profile. Explicit CLI values override preferences. The allowed keys cover display/log detail, color, progress, recovery, timing, temperature safeguards, retries and read engine/depth. Use `"max_temperature": "off"`, `"auto"`, or a positive Celsius number. JSON null/Booleans are invalid. They cannot store a target, erasure permission, job approval, exception, step skip or identity override.

The independent schema-4 directory preferences are:

| Preference | CLI flag | Default |
| --- | --- | --- |
| `operator_log_dir` | `--operator-log-dir DIR` | Verified operator home (isolated synthetic output location for teaching runs) |
| `internal_debug_dir` | `--internal-debug-dir DIR` | Verified account state logs; direct root `/var/log/disktest` |
| `recovery_state_dir` | `--recovery-state-dir DIR` | Verified account state jobs; direct root `/var/lib/disktest/jobs` |
| `qualification_report_dir` | `--qualification-report-dir DIR` | Verified account home |

An empty preference selects the built-in default. Explicit destinations must be absolute literal paths or begin with `~/` (verified operator home). These are directory proposals, not authority for target access or file writes. Actual output custody checks prove owner, path, mode and off-target persistent backing where mandatory. The four locations are independent; selecting an optional activity directory does not enable activity recording.

Use `disktest config show --json` to view effective values, and `disktest config validate --json` for target-free validation. `disktest config save --operator-log-dir ~/DiskTest/Logs` previews adoption; repeat with `--apply` to write the account's private `preferences.json` under `$XDG_CONFIG_HOME/disktest` or `~/.config/disktest`. Under sudo the verified operator's home is used, not an untrusted privileged XDG environment. `disktest config reset` previews a reset; `--apply` restores built-in selections without deleting historical output. Restart commands and profile updates never supply approval. Config validation is not a guarantee of backing or permissions during later actual qualification.

Unknown fields, invalid ranges, duplicate JSON keys, non-finite values and unsupported schemas are rejected before device work. This is intentional; a typo must not silently select a different policy. Preference files are bounded regular files and checked for changes during reading.

## Policy data is restrictive and attributable

`examples/disktest/policy.example.json` is a demonstration, not company approval. Its schema 1 stores policy ID, explanatory text, named sources, specialist platform routes and matching restrictions. A rule can match observed vendor/model/serial/firmware/protocol/transport/media, the audited OEM, intended platform or physical part number; supported prefix matching is explicit.

Rules can narrow the permitted scope, forbid discard/removal, add requirements or direct the operator to a reviewed specialist environment. They cannot inject argv, call shell code, replace built-in routes, weaken mandatory identity/security/format protections, supply fake measurements or authorize an arbitrary brand bypass. New platform IDs use the reserved `site-` prefix.

The accepted HP/HPE full-read default implements the operator's clarified workshop preference. It does not authorize a brand-only ban on payload writes or deallocation. Applicable metadata/sample stages remain in the common procedure; eligible SSD opt-in discard uses the normal effect and approval checks. The erroneous RC5 brand-only full-zero dd hold was corrected at d500212 with positive and negative regressions for the accepted selected/required HDD-write contract. Missing required write evidence still prevents PASS. See [policy reconciliation](0.9.0/rc5/POLICY-RECONCILIATION.md). SSDs retain their common sample-and-read procedure without a full zero stage. A loaded policy that actually caps the profile or forbids an effect remains binding. See also the [current adaptive procedure decisions](0.9.0/rc5/ADAPTIVE-PROCEDURE-DECISIONS.md).

Observed EMC/DGC, Sun and 3PAR identities and the closed built-in specialist routes receive a preservation cap: baseline observations, eligible full logical read and post-checks. They cannot start firmware tests, write, discard or detach. A generic/HP/Dell annotation cannot erase observed specialist evidence, and an explicit site handoff or independent hard hold still prevents workload. Local completion returns `stop-local` (exit 4) only when all local requirements are satisfied; intended-system acceptance stays outstanding. Requiring a prohibited write or explicitly enabling another blocked step produces a visible missing obligation, not permission or a successful result. Target-bound reviewed reclassification is not provided by a broad force switch. A trusted site policy can add exact `reviewed_generic_parts` documentation (see the adaptive procedure decisions). Matching evidence only enables a default-No Review classification action for this exact target and work order; it does not authorize a write. All site/technical restrictions and fresh plan approval remain binding.

To validate the supplied example without opening a target, run these commands from the verified checkout or extracted installer folder as an ordinary user. The private directory keeps the example separate from a shared checkout.

```sh
example_dir=$(mktemp -d) &&
install -m 600 examples/disktest/policy.example.json "$example_dir/policy.json" &&
python3 -I -S run.py --policy-file "$example_dir/policy.json" --check-policy --no-log
```

Look for the policy digest and confirmation that no device was accessed. If a parent directory is writable by other users, select a trusted private location. Keep the permission checks enabled. Privileged runs require a root-owned policy and trusted ancestors.

The result prints the exact policy digest. Schema/trust validation establishes what file was interpreted; it does not ratify its business authority. Supply an explicit controlled policy file for company deployment. Retain its source revision and independent review. Do not replace source-code command contracts with an executable configuration language.

An intended server platform and a required dedicated storage-array route are different. Permitted local technical work may proceed for a server part, while its intended-system acceptance stays open. EMC/Sun and actual dedicated-storage restrictions remain specialist routes. An unrecognized destination is not automatically treated as a compatible array or silently accepted.

## Implemented exceptions

Recovery, execution permission and qualification are separate decisions. Supported read-only alternatives are attempted before a missing observation is treated as an exception candidate. An independent read already permitted by the plan needs no exception. An exception changes only its listed execution permissions; it cannot supply a measurement or complete a missing requirement.

| Code | Eligible condition | Scope and retained limit |
| --- | --- | --- |
| **`H-INACTIVE-LAYOUT`** | Inactive, non-encrypted storage-member metadata, with current ownership and all hard restrictions established | Permits the specifically reviewed metadata/payload effects. It does not waive OEM/preservation rules or acceptance requirements. |
| **`H-DIAGNOSTIC-EVIDENCE`** | An unchanged missing-health observation after supported recovery, with independent target identity, usable geometry, ownership, required security observations and current activity established | Permits only the host workload listed by the exception and resulting plan. Required missing health remains a qualification gap and produces DISKTEST ERROR. Firmware self-test, discard and removal are not authorized by this exception. |

Interactive continuation is one decision after the work-order checks. The review shows the condition, why it restricts the normal procedure, the changes to selected operations and the remaining consequences. The target and any erasure effect remain visible. **Yes** grants the displayed scope and starts its reviewed plan; **No or Enter grants nothing and opens the quit question.** Declining to quit returns to the same continuation decision. A single eligible case does not need a numeric menu, a separate risk question, an authority/reference entry or a typed serial. The approved choice is recorded as an interactive Yes/No decision, not as a typed confirmation or an authenticated company approval.

The secondary `limited` action explicitly keeps the original permitted scope and returns to its ordinary Start question. For example, a safe full read can remain available without granting the proposed write exception. No or Enter at continuation does not select that different procedure. `plan`, `commands`, `settings`, `edit` and `investigate` remain review actions; reviewing or editing does not approve execution.

The diagnostic contract can permit `prepare`, `front`, `filesystem`, `teardown`, `zero`, `compare`, `tail` and `read` only where each operation also passes ordinary OEM/site, geometry and dependency restrictions. It never makes all eight operations applicable to every drive. `short`, `long`, `discard` and `remove` do not inherit its permission. Complete `smartctl` absence remains a dependency hold: this continuation requires a bounded diagnostic response with independently matching target facts and verified current activity. Transport alone does not establish the native command set, and operator confidence cannot replace a required identity, security or activity observation. Existing security checks and continuity requirements remain in force; this release does not add complete SCSI/TCG security-state discovery.

Actual media/path faults, contradictory or unreliable evidence, active use, uncertain identity/geometry, unresolved required security observations or current activity, unsupported payload backends, preservation restrictions and ambiguous outstanding mutations cannot be converted into permission through this flow. Known missing health and its underlying cause are bound to the record; a new or changed fault is not covered by an older acknowledgement.

Argument mode accepts a bounded structured `--exception` JSON object with exactly `code`, `reference`, `reason`, `acknowledge:true` and `confirmation`. It additionally requires an exact `--expect-serial` or `--expect-id`. `--yes`, preferences and a copied log are not exception authority. Use the interactive workflow unless unattended authorization has been explicitly reviewed for that target.

A record binds its affected operations, local actor, confirmation method, target, material settings, policy and backend observations; argument-mode records also retain their explicit authority reference and reason; a diagnostic-evidence exception also binds the observed cause and missing-evidence state. It expires for a new Start after four hours. Once an unchanged reviewed run begins, in-memory activation remains valid for that same PID/UID/target/plan until the run ends, so a multi-hour full write can finish its exact tail and persistence. It is not saved, transferable or a crash-resume permission. Target, material plan or bound evidence changes require review again.

There is no general policy/acceptance waiver engine and no `--force`. Version 0.8.4 introduced the missing-health contract; 0.8.5 simplifies its interactive approval and the inactive-layout approval to one scoped decision. The set of eligible conditions and the evidence needed for PASS remain separate from that presentation. A broader exception still needs its own reviewed execution and evidence contract.

## Dependency and version handling

`--doctor` reports the host/tool environment without target I/O. The ordinary families are smartmontools, util-linux/lsblk/blockdev/wipefs, GNU dd, fio, sg3_utils, nvme-cli, hdparm, parted/partprobe, e2fsprogs and udev utilities; only operations needing an available validated tool are enabled. Missing `partprobe` may use the validated `blockdev` refresh path; `mkfs.ext4` may use `mke2fs` with the same restricted semantics. Known read-only diagnostic option incompatibilities may use supported alternatives. No tool is downloaded or installed by the runtime.

Record actual command versions and results during qualification. Current candidate validation is described in [the candidate notes](RELEASE_0.9.0-rc.12.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md); historical receipts do not qualify later source or utility versions. Availability is not proof that every legacy/newer version has the same options. Runtime capability probes and closed argv contracts do not replace physical validation or a published supported-host matrix.


## RC10 incident budget

Auto supervises one observation at a time. By default a late controller response or discovery of a 33rd affected region does not expire unrelated pending reads. The individual native timeout and the current per-incident round and subrequest bounds still apply. Explicit `--fault-incident-seconds`, `--fault-total-seconds` and `--fault-regions` values impose investigation ceilings even when the selected numbers match the release defaults. These restrictions are bound to Start approval. Ask requires a current choice and Stop disables optional recovery.

When independent investigations overlap, DiskTest shares the spent budget and keeps the earliest deadline. It keeps the original series separate, with their own observations, ranges and trends. The Debug transition links the earlier incidents. A clean observation on one range cannot clear another range's relapse. The joined record cannot authorise a correction. Independent read-only work still needs its own current approval and valid custody.

When several jobs share a controller, the earliest live ticket gets the next diagnostic probe. A waiting job near the front checks again after 16–22 ms. An unchanged queue position gradually increases that interval to at most 250 ms. The controller queue neither extends a selected time allowance nor establishes a drive fault.

The review shows **Local correction attempts per incident** separately from the configured limits. Normal view shows the applicable read limits and hides inactive correction settings. Verbose view includes the stored settings for comparison. Zero excludes a local correction. One permits consideration of a single aligned block if the operator approved that scope and all current evidence permits it. The default limits are ten rounds (`--fault-rounds`), three configured write rounds (`--fault-write-rounds`), 900 seconds per incident, 32 regions and 7,200 seconds of cumulative investigation. The smaller configured round limit applies to writes. A zero applicable limit disables correction. Overlap, elapsed time and later observations cannot authorise another attempt. The worst-case byte ceiling counts attempted writes.

Before recording authority, DiskTest checks that the remaining limits can cover the correction and its verification. For a fresh incident the procedure spends two rounds on failed confirmations, one on exact reproduction, one on correction, three on exact verification and one for each disjoint side of the failed request. A block at the edge therefore needs at least eight rounds and eleven requests. An interior block needs nine rounds and twelve requests. The request count includes two persistence barriers and the zero comparison. A request with no independent remainder cannot support this route. Extra attempts can exhaust the allowance earlier.

The final launch check repeats the capacity, endpoint and command checks. A known deficit prevents the correction. A failure after launch remains visible even if the limits were sufficient at the start. Only verified content with current evidence earns coverage.

An ordinary read recovery requires three matching exact confirmations followed by disjoint verified work and a separate later challenge. An intervening relapse leaves the suspect interval unresolved. Independently verified siblings retain only their own exact coverage. A trend alone cannot prove acceptance. Timing and exposure choices remain subject to controller and workshop qualification.
