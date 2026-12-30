# Adaptive LSBLK

**Adaptive List Block Devices** fits a Linux block-device tree to the terminal. The command is `alsblk`. Run it once for a complete inventory or use `alsblk --live` to watch the visible rows. Press **Ctrl+C** to leave a single, full-height inventory in the ordinary terminal.

[Download 2.1.0](https://github.com/Julesc013/disktest/releases/tag/alsblk-v2.1.0) · [Source](../../source/alsblk/alsblk.py) · [Example configuration](../../source/alsblk/alsblk.example.conf) · [Release notes](RELEASE.md) · [Work queue](../../TODO.md#alsblk-21)

## Run without installing

Download [alsblk.py](https://github.com/Julesc013/disktest/releases/download/alsblk-v2.1.0/alsblk.py). Compare its SHA-256 with the release notes. The program needs Linux, Python 3.8 or newer and util-linux `lsblk` with JSON support. The runtime uses only the standard library, with no package installation, configuration file or DiskTest component required.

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

Download [alsblk-setup-v2.1.0.zip](https://github.com/Julesc013/disktest/releases/download/alsblk-v2.1.0/alsblk-setup-v2.1.0.zip). Check the digest and extract into a fresh directory. The ZIP contains only the same `alsblk.py` and `setup.sh`. The script checks the bundled program against its embedded digest.

```sh
unzip alsblk-setup-v2.1.0.zip -d alsblk-2.1.0
cd alsblk-2.1.0
sh setup.sh install --user
"$HOME/.local/bin/alsblk" --auto-version
```

| Scope | Install or upgrade | Remove | Command |
| --- | --- | --- | --- |
| Current user, default | `sh setup.sh install --user` | `sh setup.sh uninstall --user` | `$HOME/.local/bin/alsblk` |
| System | `sudo sh setup.sh install --system` | `sudo sh setup.sh uninstall --system` | `/usr/local/bin/alsblk` |
| Both | `sh setup.sh install --both` | `sh setup.sh uninstall --both` | Both paths above |

Use a normal account for `--user` or `--both`. The latter uses `sudo` only for the system step. A root shell may run `sh setup.sh install --system` directly. The setup script uses `/bin/sh`, Python 3, GNU coreutils, `find` and `flock`. It needs no network access. Use a trusted extraction directory for system installation. Neither installation scope changes shell profiles, aliases, configuration, PATH or the native `lsblk`.

Each command links to a checked copy in `share/alsblk` under the chosen prefix. Setup verifies the staged program and the activated command. A failed activation restores the previous link. A failed system step in a combined operation rolls back the user step. Treat the two locations as separate installations after interruption or a power loss. Resolve a changed payload, conflicting command or unmanaged link manually. Empty directories and your configuration may remain after removal.

If the shell finds another copy, check `type -a alsblk` and `alsblk --auto-version`. Add the intended bin directory to PATH yourself. The first entry on PATH wins when both copies exist. To use the shorter spelling in an interactive shell, optionally run `alias lsblk=alsblk`. Remove it with `unalias lsblk`. An old function, alias or cached command can still affect shell resolution. Use explicit paths to diagnose it.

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
python3 -IBS tools/alsblk/build.py ../downloads --tag alsblk-v2.1.0
python3 -IBS tools/alsblk/build.py ../downloads --tag alsblk-v2.1.0 --check
```

The [2.0.0 archive and catalogue](../../releases/alsblk/2.0.0) preserve the earlier distribution and all 30 original members. The legacy DiskTest installer continues to target that version. For 2.1 use the standalone script or the setup ZIP.
