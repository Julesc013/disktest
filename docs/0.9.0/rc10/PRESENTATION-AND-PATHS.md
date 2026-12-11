# RC10 terminal readability, configurable paths and evidence custody

**Planned contract, 11 December 2026 AEDT; not RC9 runtime behavior.** Implements the operator requests in [R10-09 and R10-20–22](POSTMORTEM-AND-PLAN.md), complements [the recovery and verdict contract](RECOVERY-AND-VERDICTS.md), and preserves the canonical transcript, independent Adaptive LSBLK bytes, privacy, review and execution safety. Proposed settings/CLI below are implementation targets, not flags supported by RC9.

## 1. The operator's view

Priority is what the operator should notice, what just happened and what happens next. Concise is the short procedure timeline and material findings; Normal adds relevant native commands/results once; Verbose is a human technical trace; Debug is exact machine events and bytes. None disables only the selected sink (mandatory private internal Debug remains). The independently selected screen and file levels show the same permanent logical facts; terminal styling/redraw is presentation only.

- Use one phase header, one stable progress/status region per actor, one incident heading and settled outcome per incident, and one final Result / Why / Next card. For a successful ordinary stage show the short result and evidence, e.g. "Sample verified · 1 GiB compared", not a second summary of everything just seen.
- A single failed native request may generate multiple kernel and SMART explanations. Show one incident, affected logical range and confidence ("suspect range" versus "identified request"), type, result/recovery attempt, short delta or gap. Group the four kernel messages from one current medium-error request; separate mixed material causes. Move full argv, complete sense/native table, raw counters, provenance and prior context to appropriate Details/Verbose/Debug. Normal retains pertinent commands and results once. Original native streams remain exact in private Debug.
- Standard short terms: Read failed; Checking region; Write + verify; Verified; Recovered — continuing; Confirmed media failure; Unresolved range; HOLD — incomplete; STOP — unsafe. Avoid generic FAIL for unsupported optional capabilities, or interim PASS for mere successful commands (use OK/Verified). Do not imply a verified region qualifies the whole drive.
- Preserve the full selected identity, exact scope including destructive local recovery, required coverage, consent, open safety conditions and action. Long identifiers and actual shell argv remain copyable without token breaking or ellipsis in dedicated rows. Shorten explanations rather than facts. Use labeled rows for distinct values and exact units rather than packing everything into one prose sentence.
- Deduplicate by semantic IDs/roles, not matching prose or suppressing new faults. Changed values, repeated failures, new causes and revised assumptions remain visible. Keep plain terminals/noninteractive redirection useful.

Illustrative layout, **not an executed capture**:

```text
Full read    208 GiB / 12.73 TiB confirmed
  RECOVERY   Region 1 · read failed
  Location   Suspect request window; checking
  Check      2/10 rounds · reading region
  Evidence   Current medium error; path stable
  Next       Local write + compare (approved)

  VERIFIED   Region 1 · 3 stable checks
  Health     Pending cleared; remap history retained
  Next       Continue remaining read; final recheck

Result:      HOLD — acceptance review
Why:         All tested ranges readable; remap history
Next:        Review site acceptance criteria
```

This hypothetical case represents unresolved policy acceptance, not a known strict-policy disqualifying delta. Where policy rejects confirmed growth the result is FAIL; where reviewed policy accepts stabilized remediation and all requirements are complete it is PASS — remediated. No template text determines a verdict.

## 2. Focus, emphasis and terminal layout

Use semantic spans on one event/render model, not regex styling of native/user-controlled text or divergent strings for colored/plain output. The canonical logical record is text with code-owned role spans; display-only styling occurs after cell measurement/wrapping. Share one prompt layout across wizard, settings, startup selector, control/recovery prompts and supervisor status. Focus follows the current keyboard selection; default/selected/focused/disabled are distinct. Mark the focused option in bold high-contrast default foreground with optional restrained bright cyan emphasis, plus a visible marker. Plain mode retains the marker. Keep label/mnemonic and current saved value where material. Consequential decisions still default to No and retain deliberate selection; color does not authorize Start or erase.

| Role | Visual treatment | Plain fallback |
| --- | --- | --- |
| Focused option / action | Bold foreground, optional bright cyan, visible focused marker | Explicit label and marker |
| Main phase/question/key value | Bold section role; emphasize key value within line | Short labeled rows |
| Verified result | Restrained bold green status/value | Verified / OK / final PASS |
| Unresolved / limitation | Bold amber short status/action | HOLD / Unresolved / Warning |
| Danger / prohibition / confirmed failure | Bold red status and consequence | STOP / FAIL / Destructive |
| Activity / recovery | Cyan/magenta short status/attempt | Reading / Write + verify / Recovering |
| Secondary context | Default/dim only when readable, timestamps, Help | Ordinary text, secondary ordering |

Use terminal-default foreground for high contrast on light/dark themes, not forced white or color alone. Honor NO_COLOR, color never, dumb terminals, line and redirected output, Debug/JSON contracts. ANSI/cursor codes are terminal-only, not added to human files or Debug payloads; exact native bytes (including any native control bytes) remain private and their display is sanitized. Measure wide/combining characters before SGR, maintain wrap/hanging indent on resize. Prose adapts to actual measured width, not a new fixed 100-column cap. Preserve full copyable command/identifier rows as exceptions where an unbreakable token exceeds width, and exact independent Adaptive LSBLK bytes.

### Screen acceptance

- The current focused option alone is bold/marked in keyboard mode. Arrows/Tab, mnemonics, repeat navigation, Back/Help, Esc, fast input and paste continue working. Default, deliberate Enter, quit-decline, input generation and buffer isolation are unchanged. Assert actual SGR spans and reconstructed visible screen, not only brackets in a string.
- Check all five display × file levels, append/display history, widths 40/60/80/100/120/160/200, narrow height, resize during prompt/progress, UTF-8/wide/combining, ASCII/dumb fallback, dark/light themes, redirected and no-color. Same-level permanent logical facts agree, program ANSI absent from human files, exact Debug streams reconstruct. Retain mandatory semantic bindings and actual inspected terminal captures.
- Measure fixed healthy, transient, multi-region, confirmed FAIL, path HOLD, specialist and setup fixtures. Compare message words/characters, incident/result counts, action visibility and prose-cell overflow; exclude exact command/identifier rows and sampled live progress. Target at least 25% fewer redundant human words in Normal fault/long-health-result fixtures versus the pinned baseline (engineering objective, not a reason to remove required evidence). Each incident/result is shown once per material state change. A concise fixture need not lose information.
- Show actual actor/phase status (working, diagnosing, waiting, paused, pending kernel custody, verifying, stopped); confirmed unique coverage versus in-flight/attempted, holes, retry time/count and remaining checks. Show ETA only from meaningful progress; no 100% completed or green result while holes, barriers or final health remain.

## 3. Independent configurable paths

The maintainer wants to set a default operator activity destination once on a workstation, e.g. a private home subdirectory or separately provisioned directory on proven root-filesystem backing, independently of Debug. Do not hardcode a particular site path. Use one code-owned resolver with typed path selections, origin, verified account, fallback reason and scope; data-only preferences are not approval. Every user-facing evidence/output directory gets an independent documented selection, including future job state.

| Proposed schema-4 preference / CLI override | Built-in default or migration | Applies to |
| --- | --- | --- |
| operator_log_dir / --operator-log-dir DIR | RC9 verified operator home for real and target-free logs; isolated simulator state. | All optional operator activity levels; generated names/collision suffix. Operator-selected Debug is a second optional JSONL in this directory, distinct from internal Debug. |
| internal_debug_dir / --internal-debug-dir DIR | Ordinary account XDG_STATE_HOME if valid or ~/.local/state/disktest/logs; verified sudo account default; direct root /var/log/disktest. | Mandatory private lossless Debug for meaningful managed invocations. Cannot disable or reduce level by setting another destination. |
| recovery_state_dir / --recovery-state-dir DIR | Proposed verified private host state disktest/jobs; direct root /var/lib/disktest/jobs; read legacy RC9 settings sidecars without trusting old coverage. | Independent durable current run state, settings, interval/incident checkpoint, even with optional operator file Off. |
| qualification_report_dir / --qualification-report-dir DIR | Verified operator home; simulations isolated; exact explicit report paths retained. | Optional report/export default suggested filenames; never automatic publication/export. |
| Existing exact paths | --log PATH, explicit qualification-report path, --recover PATH, --preferences-file PATH, --policy-file PATH. | Per-invocation explicit destination/input; no inherited effect/coverage. |

Custom installation/prefix and trusted staging/ownership manifest are separate W6 installer lifecycle settings: retain supported scope/prefix options and qualify any added directory through trust-chain, ownership and rollback proof. Security-sensitive shared lock namespace (/run/drivecheck), trusted tools/executables, privilege boundary and /dev, /proc, /sys cannot be redirected independently by operator preferences. If deployment needs lock relocation, separately review a single administrator-wide namespace with fail-closed fencing.

### Path precedence and persistent selection

Explicit invocation directory override, deliberate current wizard/editor draft, active chosen preference profile, then built-in verified-account default. Exact explicit file overrides its suggested directory/name only. Existing explicit None/no-log/conflicting-option behavior remains; directory configuration alone does not enable recording, change level/history/display, or open a file. Exact --log PATH still enables according to the current rules. When enabled, generate a unique identifier-based filename. A change never moves already-open files or rewrites old bytes: choose a new validated segment at a settled boundary.

Provide a per-operator per-machine config workflow so the user need not repeat path entry. Retain explicit --preferences-file PATH (highest saved-profile precedence), add deliberate target-free config save/adopt to a verified operator preference file (normally ~/.config/disktest/preferences.json or verified ordinary XDG_CONFIG_HOME equivalent). Once deliberately adopted, source, pyz, wheel and managed launcher resolve it predictably; choose one shared verified-account resolver. Explicit built-in/no-preferences mode supports troubleshooting. No silent loading previously arbitrary files, arbitrary shell startup changes, root's HOME, untrusted sudo environment or another account's settings. Pure help/version remain file-free. Preferences cannot contain target, executable, job order approval, destructive permission, site policy, exception or old coverage.

Example **proposed** schema 4, not an RC9 supported file:

```json
{
  "schema_version": 4,
  "preferences": {
    "log_level": "normal",
    "operator_log_dir": "~/DiskTest/Logs",
    "internal_debug_dir": "~/.local/state/disktest/logs",
    "recovery_state_dir": "~/.local/state/disktest/jobs",
    "qualification_report_dir": "~/DiskTest/Reports"
  }
}
```

A separately provisioned absolute root-filesystem directory (e.g. an account-owned private operator directory within /var/lib/disktest) is another valid choice only after backing/ownership proof. This is not permission to write directly to /, create a root-owned fallback for a sudo user, store evidence on the tested drive or change existing directory permissions. Do not guess the workshop user/path.

### Path validation and privileged boundaries

- A directory selection is a bounded printable literal absolute path after resolving only ~/ against the verified account. No shell expansion, tilde-other, variables, globs, control characters, traversal or file-as-directory. Preserve existing separately documented exact-file syntax. Target-free config validation proves syntax, intended ownership and available host backing, not separation from a future target. Validate preference owner and read chain before elevated adoption; data-only inputs are not privileged authority.
- Resolve effective path selections before opening mandatory private Debug, including helpers, normal/privilege-refusal startup and fallback error-report paths. Retain bounded prelude until safely established. Invalid configuration produces a target-free HOLD and, if independently safe, a default private error-only journal labeled fallback. Never silently run workload with an unsafe or failed mandatory destination.
- Use existing held-directory and backing verification for every sink, accounting for bind/DM/MD/multipath, related NVMe namespace/controller and external filesystem journal. Guard owner, private traversal/no-follow, actual mount/backing, inode, concurrent target aliases, target selection/reselection and before every effect/checkpoint. If selected target backs a directory, or it is unproven, inaccessible, substituted, readonly/full or improperly owned, hold and settle; interactive explicitly selects another valid location; unattended stops truthfully. Do not chmod/chown an existing directory to make it fit.
- Create missing directories only under a positively checked owned held parent, mode 0700, intended verified account; files exclusive 0600 and unique names. No append/overwrite of existing explicit file. Replace only session-owned checkpoint inode with atomic ordered temp-write/sync/rename/sync-parent and validation; collision/race detection. Separate sink roles/filenames even if a common directory is proven safe. No sink writes another's bytes.
- Durable job state requires positively proven persistent off-target storage, including with optional human logging Off; volatile Debug is labeled, never presumed restart durable. Insufficient space/result path/evidence budget requires bounded settlement, preserve verifiable observations and report local HOLD. An already requested sink failure retains existing audit-loss stop rule; no silently dropped evidence.
- Search previous jobs only in configured state directory, explicit selected operator directory and documented legacy verified-home/simulation location as applicable; no recursive root/disk scan, other-account files, symlink following or guessed serial match. Dedupe same record from multiple origins. Explicit --recover PATH still requires deliberate fresh review and identity checks. Legacy settings-only import cannot carry old authority or coverage; changing directories affects new sessions, not retroactive file moves. Missing state does not prove no previous effect.

### Configuration lifecycle and documentation

Extend one setting schema, Config metadata, canonical request/CLI parser, preference version/allowlist/migration (v1/v2/v3 retain documented meanings; v4 proposed), config show/validate/template, explicit save/adopt/reset and editor. Report effective setting, origin (CLI/editor/profile/built-in), role, whether proposed or backing validated, ownership and required/optional status. Reset only selected owned defaults after preview; no deletion of unrelated files, evidence, independent Adaptive LSBLK or arbitrary installer prefixes. Preserve explicit historical log selections; absent new keys fall back without changing old meanings. Update examples and actual wizard/launcher/installation guides when behavior ships. During planning correct contradictory current RC9 documentation without publishing proposed flags as implemented.

At review display a compact Recording group: Activity: Normal → directory/file (or Off); Private Debug: directory; Recovery state: directory (required for managed job); Report: optional → directory. Exact paths remain available in Details and final summary. On completion show actual files/current roles/availability instead of guessed paths or duplicate terms.

## 4. Implementation and qualification owners

- models.Config, settings.SETTING_SPECS and validation/origin/template/save, cli_schema and requests own typed input. Launcher/install use same resolver, not untrusted environment or shell eval. Audit all helper, startup/error and finalization paths in engine._main/_run_main.
- journal_setup and log_backing own verified account/destination/held backing; journal owns independent projection/exclusive file reservation; saved_settings owns migration and separate durable run state; reporting owns optional export; ownership_locks and admission remain shared security boundaries.
- terminal_ui.ControlInput.render, UI.choice_text/question/_render_human, text_formatting, events, transcript, status_board, reporting and operator_review own canonical content, semantic spans, palette/focus and summaries. execution_flow emits typed state rather than competing prose; terminal width follows measured cells. Preserve exact raw output outside projection.
- Test real target-free config save/show/validate/reset, launch v1/v2/v3/v4 including explicit overrides; same-level sink parity, directory independent of level None, ordinary user/verified sudo/direct root, attacker-controlled alias/symlink/owner/path change, actual target backing, permission/full/volatile/race, collisions between ≥8 simultaneous disposable sessions, role/stream integrity, recovery/legacy discovery and report destinations. Check all affected prompt/incident states using actual PTY frames and no-color/redirected, exact same event projection, JSONL and machine report. See [acceptance matrix](SOURCE-AUDIT-AND-VALIDATION.md).
