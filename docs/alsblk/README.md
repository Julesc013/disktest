# Adaptive LSBLK

**Adaptive List Block Devices** fits a Linux block-device tree to the terminal. The command is `alsblk`. Run it once for a complete inventory or use `alsblk --live` to watch the visible rows. Press **Ctrl+C** to leave a single, full-height inventory in the ordinary terminal.

[**Download 2.3.0**](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.3.0) · [Source](../../source/alsblk/alsblk.py) · [Example configuration](../../source/alsblk/alsblk.example.conf) · [Release notes](RELEASE.md) · [Release train](../../TODO.md#alsblk-23) · [Previous 2.2.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.2.0)

## Run without installing

From a checkout use the file under `source/alsblk` directly. It needs no adjacent files or setup to run. The shorter command names in this guide require the 2.3 build. Use the [2.2 instructions](https://github.com/Julesc013/disktest/blob/alsblk-v2.2.0/docs/alsblk/README.md) for that earlier release.

```sh
python3 alsblk.py --about
python3 alsblk.py
python3 alsblk.py --live
```

To keep a single local copy, mark the file executable and put it wherever you keep programs. Add a symlink named `alsblk` on your PATH. Keep the file in place while the link is in use.

```sh
chmod +x alsblk.py
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/alsblk.py" "$HOME/.local/bin/alsblk"
```

This is a manual installation. Remove your own link to undo it. The setup script deliberately leaves manually installed commands alone.

## Installation

Use Linux and Python 3.8 or newer. Prefer a maintained interpreter. The standalone file uses only the Python standard library. Adaptive inventory also needs util-linux `lsblk` with JSON support. Setup does not query devices or check the network. Compare each file with a trusted external digest before use. The ZIP manifest can detect a mismatch within the archive.

To install for the first time, choose one of these equivalent entry points.

```sh
python3 -IBS ./alsblk.py --setup install --user
python3 -IBS ./alsblk-setup-v2.3.0.zip install --user
```

The destination is `$HOME/.local/bin/alsblk`. On a terminal, review the preview and confirm with `y`. Enter and EOF cancel. If stdin, stdout or stderr is redirected, or with `--json`, changes require `--apply`. Use `--setup ACTION --help` for action-specific help. Use `--dry-run` for a read-only preview. The two flags are mutually exclusive. Check `type -a alsblk` and the two identity lines from `"$HOME/.local/bin/alsblk" --about`.

## In-place upgrade

Run the **new media** from outside the installation. An old command cannot know where your new download is. Keep the new media to recover or reverse a rollback. No initial uninstall is needed.

```sh
python3 -IBS ./alsblk.py --setup upgrade --user --dry-run
python3 -IBS ./alsblk.py --setup upgrade --user --apply
"$HOME/.local/bin/alsblk" --setup verify --user
```

The unextracted ZIP takes the action directly, for example `python3 -IBS ./alsblk-setup-v2.3.0.zip upgrade --user`. The optional `--sha256 HEX` for install and upgrade pins the **program** inside the media. The command still runs local code, so check the outer download separately.

| Starting point | Behaviour |
| --- | --- |
| 2.2 or later with a healthy receipt | `upgrade` verifies the link and retained files, stages the new release and preserves the previous one. `install` still accepts managed updates. Repeating the same bytes is a no-op. |
| Original 2.1.0 installer | Use `upgrade` with an explicit scope only after confirming ownership. The old release has no receipt. The link, owner, exact file size, published digest and permissions must match. Setup copies the old bytes into rollback storage and retires the original file after commit. A hand-made exact replica is indistinguishable, so ordinary `install` and `uninstall` refuse to adopt it. |
| No existing copy | `upgrade` refuses. Use `install` for a new installation. |
| Changed, unknown or manually installed copy | Stop and inspect. Manage manual links yourself. Setup never forces a replacement or accepts changed bytes as the same version. |
| DiskTest's 2.0 companion or a distribution package | Leave its command and installer alone. Check PATH order. The standalone command is `alsblk`. |

Use `--user` as the intended account. For `--system`, an administrator uses `/usr/bin/python3 -IBS` with verified root-owned media in a protected directory and selects `--system` explicitly. The command is `/usr/local/bin/alsblk`. The managed directories must belong to the selected owner and exclude group and other write access. Fresh media defaults to user scope for ordinary accounts if no system command or state is present. If setup detects a system copy, choose the intended scope explicitly. A managed invocation defaults to its own location, including for `status`. Use `--setup status` on loose media to list both scopes. An explicit scope limits the text display. JSON keeps the full `copies` map.

### Inspect, reverse or recover

```sh
alsblk --setup status
alsblk --setup verify --user --json
python3 -IBS ./alsblk.py --setup rollback --user
python3 -IBS ./alsblk.py --setup recover --user
python3 -IBS ./alsblk.py --setup uninstall --user
```

| Action | Effect |
| --- | --- |
| `status` | Inspect the invocation, resolved path, PATH result, versions, expected owners, pending changes and conflicts. Use `type -a alsblk` for shell aliases and functions. |
| `verify` | Read the receipt, link and both retained payloads. Check owner, file type, mode, size and SHA-256. A damaged program should be checked using external trusted media. |
| `rollback` | Swap the healthy active and previous selections. The first fresh installation has no predecessor. After selecting 2.1 or 2.2, repeat with the saved 2.3 media to switch back. Older copies lack the shorter commands. |
| `recover` | Settle a pending change. Restore the prior selection before commit or finish bookkeeping after commit. Check for a persistent conflict before continuing. Repeated recovery after settlement is harmless. |
| `repair` | Restore a missing link, missing recorded program or lost execute bits. Keep the selected and previous versions unchanged. The old `install` repair shortcut still works for an exact active copy with healthy rollback. |
| `uninstall` | Remove verified, unchanged software in the selected scope. Preserve settings, unrelated files and other products. Empty directories can remain. |

With `--json` setup produces a schema 1 result including the outcome, scope, selections, origin, local integrity, proposed changes, retained paths, blockers and next step. A successful change also reports `before`. Exit codes are 0 for success, unchanged, preview or decline, 1 for an execution failure, 2 for usage, 3 for an integrity or policy refusal, 4 for contention or ambiguity, 5 for outstanding recovery and 130 for interruption. Check `outcome` before assuming a change happened.

### Repair a managed installation

Use a trusted external 2.3 file or ZIP if the installed command is missing or damaged. Inspect first. Use `recover` for a pending version change. Use `repair` for missing files or lost execute bits when there is a valid receipt. A healthy installation stays unchanged.

```sh
python3 -IBS ./alsblk.py --setup status --user
python3 -IBS ./alsblk.py --setup repair --user --dry-run
python3 -IBS ./alsblk.py --setup repair --user --apply
python3 -IBS ./alsblk.py --setup verify --user
```

The running file or ZIP can supply its own matching program. For a different recorded release, supply its original `alsblk.py` as data with `--source FILE`. For example, after an upgrade from 2.2, restore a missing rollback file with `python3 -IBS ./alsblk.py --setup repair --user --source ./2.2/alsblk.py --dry-run`. Repeat `--source` for a second missing version if necessary. For system scope use protected, administrator-owned files. A source argument accepts a regular program file. Extract that file first if the older release is in a ZIP.

Setup checks all required bytes against the existing sizes and SHA-256 values before it writes. It preserves the receipt, restores the command link last and never executes a supplied repair file. If interrupted, repeat the same repair and verify. There is no takeover of manual links, edited files, missing receipts or unrecognised installations. Perform repair separately for each scope.

### Extracted shell entry

The setup ZIP includes the same standalone program, guide, example configuration, manifest, ZIP entry and `setup.sh`. Extract it to a fresh folder. The shell entry checks the bundled script with `sha256sum` and delegates to Python. Use `sh setup.sh ACTION [OPTIONS]` with the same actions and flags as `alsblk --setup`.

```sh
sh setup.sh status --user
sh setup.sh upgrade --user --dry-run
sh setup.sh verify --user --json
sh setup.sh repair --help
```

**These short forms apply immediately.** The four actions below retain that behaviour with a scope alone or with no options (default `--user`). Additional options use the ordinary preview and confirmation rules.

```sh
sh setup.sh install --user
sh setup.sh upgrade --user
sh setup.sh repair --user
sh setup.sh uninstall --user
```

Use `--system` as administrator for the system scope. For both installations start `sh setup.sh upgrade --both` as an ordinary user from a protected, root-owned location. Both copies must exist for upgrade. Use `install --both` to install a missing copy or `uninstall --both` to remove both. Each scope is checked before the first change. Only the system step requests sudo. If protected media or sudo is unavailable, use separate commands. A known system failure restores the previous user selection. The scopes commit separately. After interruption, inspect both and settle the system side before recovering the user side.

### Storage and recovery

Under `~/.local` or `/usr/local` the executable is one relative link to `share/alsblk/versions/<sha256>/alsblk.py`. For version changes, setup locks the product directory, records intent in `pending.json` and checks the staged and activated programs with `--auto-version`. An atomic link replacement changes the visible selection. Other processes can see this selection before the second check finishes. If the selection changes while `--about` is starting, the check can fail. Retry after setup finishes. Inspect a persistent error from trusted media. The committed receipt is `state.json`. No launcher, per-inventory hash check, download service or automatic repair runs. Receipts describe local integrity and provenance only. Unexpected changes stop ordinary setup writes. Preserve the files for inspection if recovery reports a conflict.

For an interrupted paired change, user recovery records its choice before removing any files. A second interruption resumes the same choice. A hard stop during a write can leave an unreferenced `.alsblk-*` temporary file under the installation store. Recovery keeps unknown files. A temporary program in `versions/` does not block retrying the upgrade.

No command edits PATH, aliases, settings or the native executable. For an optional interactive alias use `alias lsblk=alsblk` and undo with `unalias lsblk`. Check `type -a alsblk` if a different copy runs.

## Which arguments go where?

The first argument determines the command. Diagnostic and setup output escapes characters the output stream cannot represent. A device operand or an option value named `setup` cannot start installation. Use `--native` to pass everything after it directly to native `lsblk`, including an option that a later util-linux version might add. Setup takes a separate, exact first token. No prefix abbreviation selects it.

| 2.3 command | Earlier spelling still accepted | Behaviour |
| --- | --- | --- |
| `alsblk` | Same | Adaptive snapshot, including when redirected |
| `alsblk --live` | `--auto-live` | Adaptive live view |
| `alsblk --setup` | `--auto-setup` | Offline maintenance help and actions |
| `alsblk --usage` | `--auto-help` | Adaptive help |
| `alsblk --about` | `--auto-version` | Adaptive version and resolved program path |
| `alsblk --check` | `--auto-check` | Validate backend and configured columns without inventory |
| `alsblk --plan 80` | `--auto-plan 80` | Collect and explain selection at an optional width |
| `alsblk --probe 80` | `--auto-probe` | Include per-field measurements. The width is optional in 2.3. |
| `alsblk --self-test` | `--auto-test` | Run the source checkout tests |
| `alsblk --plain --width 100` | `--auto --plain --width 100` | Adaptive snapshot without styling |
| `alsblk --auto --tree ascii -- /dev/example` | Same | Explicit adaptive mode and device operand |
| `alsblk --native --json` | `--json` | Native flags, output, error handling and exit status |

Use `--plain`, `--color`, `--config`, `--timeout` or `--explain` first for a snapshot. For live output start with `--live`. The existing `--auto` remains useful for device operands and overlapping native names. Leading `--width`, `--tree`, `--ascii`, `--help`, `--version` and `--json` retain their native meanings. After `--setup`, `--json` requests the setup result. The syntax `--auto --width 80` selects adaptive columns at 80 cells. Use `--live --color auto --interval 1` for a live table with optional accents.

The option review covered [util-linux 2.38.1](https://manpages.debian.org/bookworm/util-linux/lsblk.8.en.html), [2.42.4](https://man.archlinux.org/man/lsblk.8.en) and the [development manual](https://man7.org/linux/man-pages/man8/lsblk.8.html). The qualification script compares current entries against native help. No runtime capability check changes argument routing. Native resolution checks standard absolute Linux paths before absolute PATH entries. `ALSBLK_REAL` selects a specific absolute executable. Recursive targets are rejected.

The adaptive path asks for JSON with an explicit output list. Live mode remembers a reduced column list only after a successful, valid response. An omission warning stays visible while columns are unavailable. Unrelated backend errors remain visible. It negotiates supported columns after a specific unknown-column error. Required columns must be present. Other failures stay visible. The 38 default fields, required NAME, configured order, priorities and narrower-first tie breaking carry forward from 2.0. The process measures unstyled text, selects columns that fit and adds terminal attributes last.

## Live behaviour

- Live output uses the terminal's temporary alternate screen. The normal screen and its scrollback stay in place. There is no scrolling list of frames. A tall inventory shows the header if enabled and as many leading rows as fit. A warning can use the last row. Hidden rows still participate in measurement and the final table.
- The terminal must support alternate-screen entry and exit, cursor positioning and erase-to-end-of-line. Use a correct `TERM`, a working terminfo database, Python curses and a terminal or multiplexer that honours these controls. Redirected stdout, unsupported terminals and missing capabilities fail before drawing. Use a snapshot in that case. An emulator configured to ignore alternate-screen switching cannot be detected reliably.
- Each paint compares rows and sends only changes together. An unchanged screen sends no new drawing bytes. A resize repaints at the new dimensions using the cached inventory, even during a slow query. During waits the program checks roughly every 50 ms. Scheduling, rendering and the terminal affect actual latency. A resize does not start a new device query.
- Live output reserves the last physical column to avoid wrapping. An explicit `--width` caps the available width. If required fields cannot fit, a short notice replaces the live table. A one-cell terminal can remain blank. An ordinary snapshot preserves required data and warns when those fields must wrap.
- By default column widths grow immediately and retain the preceding measurement for one sample before shrinking. Resizing starts from current measurements. Choose `--layout instant` for immediate shrinking. `--interval` defaults to 0.5 seconds. `--timeout` defaults to 30 seconds per native query. Supply positive finite values. Queries do not overlap.
- **Ctrl+C** cancels any active native query and requests a fresh ordinary inventory. The final query and any capability retries share 400 ms or a shorter configured timeout. Cleanup and printing are additional. The program restores terminal settings, leaves the alternate screen and prints the complete table once, including rows previously hidden. A failed final query labels the last successful inventory explicitly. With no successful query there is only a diagnostic. The exit status is 130. SIGTERM and SIGHUP clean up without a final table.

## Reading the table

| Cue | Meaning |
| --- | --- |
| Bold NAME | Device identity on terminals with emphasis |
| Reverse video across the displayed disk row | Newly observed whole disk, three half-second pulses over three seconds |
| Cyan MOUNTPOINTS | Nonempty mount location, with `--color auto` |
| Yellow RO value of 1 | Read-only flag, with `--color auto` |

The first successful inventory establishes a baseline. Partitions, row reordering and text changes alone do not start an alert. When available, a disk sequence number distinguishes replacements at the same major and minor number. Without it, a replacement between observations can look unchanged. With limited native metadata the program falls back to the device number or name. Disks outside the live viewport may finish their cues before you see them.

Choose `--arrival steady` for three seconds without pulsing or `--arrival off` for no cue. Accents default to off. A nonempty `NO_COLOR` suppresses accents. `--plain` removes all styling and arrival cues while retaining the live cursor controls. Redirected adaptive tables have no styling. Colour carries no health, safety or drive-grade judgement.

Unicode tree connectors are the default. `--tree ascii` changes the connectors and preserves device data. Control characters are escaped. Truncation keeps common combining marks, flags, modifiers and joined emoji together. Unicode width is an estimate. Font, locale, ambiguous-width characters and emoji presentation can change the cells a terminal uses.

## Configuration and diagnostics

Start with [alsblk.example.conf](../../source/alsblk/alsblk.example.conf) if you want to edit priorities, order, widths, truncation or separators. The embedded defaults work on their own. Precedence runs from `--config FILE` to `ALSBLK_CONFIG`, then `LSBLK_AUTO_CONFIG`, then `$XDG_CONFIG_HOME/alsblk/alsblk.conf`, the older `lsblk-auto/lsblk-auto.conf` under the same configuration root, and finally the defaults. The default configuration root is `~/.config`. An explicitly selected file must exist. `LSBLK_AUTO_REAL` remains a fallback for the backend. Existing 2.0 installations can stay in place.

```sh
alsblk --check
alsblk --plan 80
alsblk --probe
alsblk --explain
alsblk --live --explain 2>layout.log
```

`--check` checks the backend and column list without collecting inventory. It returns a nonzero status for missing configured columns, including optional ones. Plan and probe collect an inventory and report the actual query, widths and selected fields. Redirect live diagnostics to keep them separate from the screen. The first report uses the effective width after applying the terminal limit and the exact selection budget, including the reserved last column. A smaller width limit can use its own last cell with `MARGIN 0`. Treat these reports as potentially sensitive because device names and paths can appear in them.

## Reproduce the software checks

From a clean checkout as an ordinary user, place outputs outside the repository. `--self-test` runs the checkout's focused tests. The independent replay uses `pyte==0.8.2` in the test environment only. The separate installer simulation needs unprivileged Linux user namespaces and bubblewrap.

```sh
python3 -B tools/verify_companion.py
python3 -IB -m unittest discover -s tests/alsblk
python3 -IB -m unittest discover -s tests/delivery/alsblk
python3 -IB -m unittest discover -s tests/integration/alsblk
python3 -B tests/alsblk/independent_golden.py --output ../golden.json
python3 -B tests/alsblk/independent_unicode.py --output ../unicode.json
python3 -B tests/alsblk/independent_process.py --output ../process.json
python3 -B tests/alsblk/independent_live.py --output ../live.json
python3 -B tests/delivery/alsblk/isolated_setup.py
python3 -IBS tests/delivery/alsblk/native_options.py
python3 -IBS tools/alsblk/build.py ../downloads --tag alsblk-v2.3.0
python3 -IBS tools/alsblk/build.py ../downloads --tag alsblk-v2.3.0 --check
```

For the cross-release trial place the published 2.1.0 and 2.2.0 setup ZIPs in a separate folder called `../prior`. Run `python3 -IBS tests/delivery/alsblk/upgrade_trial.py ../prior`. It verifies each archive and program against the stored SHA-256 values before using disposable homes. For the complete trial rebuild [RC1](https://github.com/Julesc013/disktest/tree/2101d8892e2f17dd6fb77d736c164c3e443169d0) and [RC2](https://github.com/Julesc013/disktest/tree/f7dfd556686f82ea7065d43be8d141d0047f1f26) into `../rc1` and `../rc2` using their own builders. Append `--rc1 ../rc1 --rc2 ../rc2` to the trial. The hosted shell job exercises all four predecessors, checks repair of the previous version and upgrades mixed user and system versions in a disposable container.

The [2.0.0 archive and catalogue](../../releases/alsblk/2.0.0) preserve the earlier distribution and all 30 original members. The legacy DiskTest installer continues to target that version. For 2.3 use the standalone script or the setup ZIP.
