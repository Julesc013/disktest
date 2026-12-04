# lsblk-auto 2.0

Your existing width-adaptive lsblk table, with optional live updates. Default columns, priorities, order, tree characters, alignment and truncation are preserved. One Python file does the work; configuration is optional.

## Two-step setup

1. Extract the ZIP into any permanent folder.
2. Define this alias, replacing the path: `alias lsblk='python3 -S /absolute/path/lsblk-auto.py'`

Put the alias in `~/.zshrc` for future Zsh sessions, replacing any existing lsblk alias/function. Keep Bash unaliased for stock lsblk in your Linux console; the same syntax works there when wanted. Quote paths containing spaces: `alias lsblk='python3 -S "/path with spaces/lsblk-auto.py"'`.

`-S` skips optional Python site-package startup; omitting it also works. No installer, root access or PATH override is required. The Python file can run alone. An [optional shell function](docs/NOTES.md#optional-shell-function-for-native-call-speed) avoids Python startup for ordinary native arguments.

## Everyday commands

| Command after aliasing | Result |
| --- | --- |
| `lsblk` | Your adaptive table, including when redirected |
| `lsblk -f` or other ordinary native arguments | Native lsblk with unchanged arguments |
| `lsblk --live` | Live table, default refresh every 0.5 seconds |
| `lsblk --live --interval 2` | Change interval; positive fractions such as `0.1` also work |
| `lsblk --auto /dev/sda` | Adaptive view for an explicit device |
| `lsblk --auto --width 120 --explain` | Fixed-width view; query/layout explanation on stderr |
| `lsblk --auto --config ./lsblk-auto.example.conf` | Use the example or a custom preset |
| `lsblk --auto-check` | Check config, native version and column support |
| `lsblk --auto-probe` | Inspect widths, priorities and selection |
| `lsblk --auto-plan 80` | Explain the layout at width 80 |
| `lsblk --auto-help` | Wrapper help; ordinary `--help` remains native |
| `lsblk --auto-test` | Run focused tests from the complete ZIP |

`--auto-live` also means `--live`. Live and explicit `--auto` accept `--config`, `--width`, `--explain`, `--timeout SECONDS` (default 30 per query), and devices. Use `--` before operands where needed. Native format/filter flags belong to ordinary native mode.

## Live behavior

Press **Ctrl+C** to stop; the last table remains. Live shares the normal renderer and terminal colours. There is no alternate screen, screen/scrollback clearing or cursor hiding. Unchanged frames write nothing; changed rows update in place. Queries never overlap or accumulate catch-up work.

Config is read once; restart live to reload it. Unchanged data/layout is reused. Each refresh still queries native lsblk, so shorter intervals cost more.

After resize, live appends a fresh region because terminal reflow may have moved the old text. A wrapping or over-height table is printed completely once, then repaint pauses until it fits. One blank cursor-anchor line is needed below the table. Other programs must not write into its region.

Live needs terminal stdout, Python's optional `curses` module and suitable terminfo capabilities. Unsupported terminals fail clearly; snapshots still work. Cancellation, hangup and timeouts perform bounded child-process cleanup. See [limits and tests](docs/NOTES.md).

## Configuration

Edit the readable `DEFAULT_CONFIG_TEXT` near the top of the Python file, or select an external file. The included **example is not loaded automatically**.

Precedence: `--config FILE` → `LSBLK_AUTO_CONFIG` → `$XDG_CONFIG_HOME/lsblk-auto/lsblk-auto.conf` (normally `~/.config/lsblk-auto/lsblk-auto.conf`) → defaults. `--explain` reports the source. Explicit missing/invalid files fail.

Controls include column order, priority, minimum/maximum widths, truncation, alignment, required fields, margin, padding and tree style. The example explains the seven-field format. Required fields remain visible, even if they overflow; their values may be unknown.

Optional presentation controls reuse the existing renderer:

- `HEADER 1` — show the header; `0` hides it while retaining the existing width-selection rule.
- `ELLIPSIS "…"` — truncation marker, as a JSON-quoted string.
- `MOUNT_SEPARATOR " | "` — separator for multiple values such as mountpoints.
- `ESCAPE_FORMAT_CONTROLS 0` — retain original Unicode formatting characters; `1` visibly escapes directional controls and Unicode line separators.

`TREE ascii` changes branch styling only when selected. The ASCII speed optimization does **not** change Unicode output. Characters unavailable in the output encoding are escaped.

## Compatibility and evidence

Requires Linux and util-linux lsblk. Adaptive mode targets JSON-capable **2.27+**; 2.37 is the first upstream major with all 38 fields. Unsupported optional fields are warned about and omitted; required ones fail. Older versions remain usable through native arguments, including `lsblk --`. See [compatibility](compatibility/COMPATIBILITY.md).

Python 3.8 features are targeted; 3.12.14 was tested. Real util-linux 2.27 and 2.41.5 metadata were checked; this environment lacks block-device sysfs, so actual hardware inventory/latency is unmeasured.

See [changes, measurements and test commands](docs/NOTES.md). Frozen original-output fixtures, process/terminal tests and evidence are included.
