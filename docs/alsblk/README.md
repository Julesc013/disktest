# Adaptive LSBLK

**Adaptive List Block Devices** fits a Linux block-device tree to the terminal. The command is `alsblk`. Run it once for a complete inventory or use `alsblk --live` to watch the visible rows. Press **Ctrl+C** to leave a single, full-height inventory in the ordinary terminal.

[Download 2.2.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.2.0) · [Source](../../source/alsblk/alsblk.py) · [Example configuration](../../source/alsblk/alsblk.example.conf) · [Release notes](RELEASE.md) · [Work queue](../../TODO.md#alsblk-22)

## Run without installing

Download [alsblk.py](https://github.com/Julesc013/disktest/releases/download/alsblk-v2.2.0/alsblk.py). Compare its SHA-256 with the release notes. The program needs Linux, Python 3.8 or newer and util-linux `lsblk` with JSON support. The runtime uses only the standard library, with no package installation, configuration file or DiskTest component required.

```sh
python3 alsblk.py --auto-version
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

## Install or remove a managed copy

Use either download. Keep a verified copy somewhere outside the destination. Compare the **outer download** with the SHA-256 on the [release page](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.2.0) before running it. The ZIP checks its own manifest. That detects inconsistent files but cannot authenticate the download. Both forms work offline with no backend or configuration.

```sh
python3 -IBS ./alsblk.py --auto-setup install --user
python3 -IBS ./alsblk-setup-v2.2.0.zip install --user
```

Choose one command. On an interactive terminal, inspect the proposed paths and answer `y` to proceed. Enter or EOF declines. With redirected input or output, `--json` or `--dry-run`, setup previews changes. To apply an unattended change use an explicit scope and `--apply`. A new command appears at `$HOME/.local/bin/alsblk`. Verify both output lines with `"$HOME/.local/bin/alsblk" --auto-version`. Use `type -a alsblk` to see shell aliases, functions and PATH order.

For a managed system installation, an administrator should verify the download, put it in a root-owned directory with protected ancestors, and run `/usr/bin/python3 -IBS ./alsblk.py --auto-setup install --system` as root. This creates `/usr/local/bin/alsblk`. Run user commands as the account receiving the installation. Use ordinary local directories owned by the selected account without group or other write permissions. Setup leaves `/usr/bin` to the distribution.

### Moving from 2.1

A link to `../share/alsblk/<digest>.py` might be a manual copy. Setup reports it and stops. Keep the verified [2.1.0 ZIP](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.1.0) available. Check the old command and its destination. If you installed it with that version's setup, inspect the proposed destination with the new `install --user --dry-run`, then use the original extracted `sh setup.sh uninstall --user`. Install 2.2 from the new media and verify it. For a system copy, use trusted administrator media and select `--system` throughout. This transition briefly removes the command. If it fails, reinstall from the old ZIP. A first managed installation has no previous release. Leave manual links and package-managed copies to their owner.

### Maintain an installation

```sh
alsblk --auto-setup status
alsblk --auto-setup verify --user --json
alsblk --auto-setup rollback --user --dry-run
alsblk --auto-setup recover --user
alsblk --auto-setup uninstall --user
```

| Action | What it does |
| --- | --- |
| `install` | Use the **new local download** for an upgrade. The same verified bytes are a no-op or repair a missing link, missing active file or lost execute permission. A changed file, different build of a retained version or automatic downgrade is refused. The optional `--sha256 HEX` pins the inner program digest. |
| `status` | Show the invocation, resolved program, PATH result, versions, previous selection, expected owner and conflicts for the available scopes. An administrator never selects another user's home. |
| `verify` | Inspect the receipt, relative link, file types, owner, permissions, sizes and SHA-256 of both retained versions. Use verified external media if the installed file might have changed. |
| `rollback` | Swap the active and previous copies. Repeating the action switches back. Installing a third release retires the older unreferenced copy after commit. |
| `recover` | Inspect an interrupted operation. Restore the prior selection before commit or finish committed bookkeeping. Repeating recovery after settlement changes nothing. |
| `uninstall` | Remove verified owned software in this scope. Settings, shell files, unrelated programs and empty directories can remain. Changed files and unexplained links require manual inspection. |

Fresh media defaults to user scope for ordinary accounts. Select the scope explicitly when both copies exist. A managed command defaults to its own location. For system writes always select `--system` explicitly as root. If the command is damaged, use a verified external download. A bare `install` or `status` still goes to native `lsblk`.

With `--json` setup prints a single result with schema 1, action, outcome, scope, current and proposed selections, local integrity, origin, changes, retained items, blockers and next step. An applied operation also records the previous active selection as `before`. Exit codes are 0 for success, no change, preview or decline, 1 for execution failure, 2 for usage, 3 for an integrity or policy refusal, 4 for contention or ambiguity, 5 for outstanding recovery and 130 for interruption. Check `outcome` before assuming a change happened.

### Extracted shell compatibility

The [setup ZIP](https://github.com/Julesc013/disktest/releases/download/alsblk-v2.2.0/alsblk-setup-v2.2.0.zip) includes a short guide, configuration example, manifest, ZIP entry, the identical complete program and `setup.sh`. Extract into an empty directory. The following historic commands **apply immediately** and require `sh`, `sha256sum` and Python. Replace `install` with `uninstall` to remove.

| Command | Scope |
| --- | --- |
| `sh setup.sh install` or `sh setup.sh install --user` | Intended ordinary account |
| `sh setup.sh install --system` | Administrator, using trusted protected media |
| `sh setup.sh install --both` | Start as the ordinary user from protected administrator-owned media. The system step requests sudo. |

If protected media or sudo is unavailable, run separate user and administrator commands. A combined operation preflights both destinations. A known system failure restores the previous user selection. After an interruption, check both copies, settle the system scope first, then run `recover --user`. The two scopes cannot switch atomically together.

### Storage and recovery

Under `~/.local` or `/usr/local` the executable is one relative link to `share/alsblk/versions/<sha256>/alsblk.py`. Setup locks the product directory, records intent in `pending.json` and checks the staged and activated programs with `--auto-version`. An atomic link replacement changes the visible selection. Other processes can see this selection before the second check finishes. If the selection changes while `--auto-version` is starting, the check can fail. Retry after setup finishes. Inspect a persistent error from trusted media. The committed receipt is `state.json`. No launcher, per-inventory hash check, download service or automatic repair runs. Receipts describe local integrity and provenance only. Unexpected changes stop ordinary setup writes. Preserve the files for inspection if recovery reports a conflict.

No command edits PATH, aliases, settings or the native executable. For an optional interactive alias use `alias lsblk=alsblk` and undo with `unalias lsblk`. Check `type -a alsblk` if a different copy runs.

## Which arguments go where?

| Command | Result |
| --- | --- |
| `alsblk` | Adaptive snapshot, including when redirected |
| `alsblk --live` or `alsblk --auto-live` | Live adaptive table on a supported terminal |
| `alsblk --auto --width 100 --plain` | Plain adaptive output with an explicit width |
| `alsblk --auto --tree ascii -- /dev/sda` | Adaptive tree for an explicit device |
| `alsblk --live --color auto --interval 1` | Poll once per second with optional accents |
| `alsblk --live --arrival steady --layout instant` | Steady arrival cue and immediate width changes |
| `alsblk -f`, `alsblk --json`, `alsblk --help`, `alsblk --version` | Native util-linux behaviour |
| `alsblk --auto-help`, `alsblk --auto-version` | Wrapper help or offline version and resolved file path |

A leading `--auto`, `--live` or `--auto-…` selects the wrapper. Other arguments go directly to the native executable with their order and boundaries preserved. Put adaptive flags after the mode. A shell alias passes its arguments normally. Native resolution checks standard absolute Linux paths before absolute PATH entries. `ALSBLK_REAL` can select a specific absolute executable. Recursive targets are rejected.

The adaptive path asks for JSON with an explicit output list. It negotiates supported columns after a specific unknown-column error. Required columns must be present. Other failures stay visible. The 38 default fields, required NAME, configured order, priorities and narrower-first tie breaking carry forward from 2.0. The process measures unstyled text, selects columns that fit and adds terminal attributes last.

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
alsblk --auto-check
alsblk --auto-plan 80
alsblk --auto-probe
alsblk --auto --explain
alsblk --live --explain 2>layout.log
```

`--auto-check` checks the backend and column list without collecting inventory. It returns a nonzero status for missing configured columns, including optional ones. Plan and probe collect an inventory and report the actual query, widths and selected fields. Redirect live diagnostics to keep them separate from the screen. Treat these reports as potentially sensitive because device names and paths can appear in them.

## Reproduce the software checks

From a clean checkout as an ordinary user, place outputs outside the repository. `--auto-test` runs the checkout's focused tests. The independent replay uses `pyte==0.8.2` in the test environment only. The separate installer simulation needs unprivileged Linux user namespaces and bubblewrap.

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
python3 -IBS tools/alsblk/build.py ../downloads --tag alsblk-v2.2.0
python3 -IBS tools/alsblk/build.py ../downloads --tag alsblk-v2.2.0 --check
```

The [2.0.0 archive and catalogue](../../releases/alsblk/2.0.0) preserve the earlier distribution and all 30 original members. The legacy DiskTest installer continues to target that version. For 2.2 use the standalone script or the setup ZIP.
