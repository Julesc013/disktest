# Version 2.0: changes, reasoning and evidence

Reviewed and measured on 2026-11-25. The presentation reference is the supplied `1.1.0-zsh-only` Python renderer and configuration. The earlier uninstalled prototype is not the reference for changing established defaults.

## What changed

| Area | Version 2.0 decision |
| --- | --- |
| Default presentation | Keep the original 38 field definitions, selection priorities, configured order, Unicode tree, padding, alignment and truncation. |
| Invocation | Bare invocation stays adaptive, including redirected output. Ordinary native arguments bypass adaptive config and execute native lsblk. |
| Installation | One standalone Python file; no installer or shell-specific implementation. The example config is explicitly selected, not silently loaded beside the script. |
| Configuration | Readable embedded defaults plus optional external config. Add header visibility, truncation marker, multi-value separator and opt-in Unicode format-control escaping; preserve original defaults. |
| Live display | Use the same normalization, measurement, selection and line-rendering functions; retain only current session state. |
| Collection | Normal successful collection is one JSON query with explicit fields. Capability discovery happens on a recognized compatibility failure or explicit check. |
| Compatibility | Avoid redundant `--tree`; negotiate unsupported optional fields; preserve the meaning of required fields and explicit native arguments. |
| Performance | Fast measurement for printable ASCII; skip unnecessary escaping; import/construct the option parser only when explicit wrapper options need it. |
| Process lifecycle | Bounded query timeout, cancellation-aware waits, child process-group cleanup and native signal restoration before exec. |
| Auditability | Diagnostics show actual queries and selection. Tests and measurement machinery live outside the runtime. |

The source grows from **27,198 bytes / 652 lines** to **45,814 bytes / 1,067 lines**, including embedded configuration, comments and help. It is not smaller than the original. Live terminal ownership, cancellation and compatibility handling account for substantial new work. There is still one runtime file, no third-party runtime package, no worker pool, no daemon and no persistent cache.

Native commands are passed as argument lists without invoking a shell. Configuration is data, not executable Python or shell text. Independent invocations have separate in-memory state and do not share temporary inventory files or cache locks.

## What the ASCII optimization means

For a string containing only printable ASCII characters, its display width is its length. `display_width()` checks that simple case first. Text needing Unicode handling follows the existing character-width logic. This saves repeated Unicode property lookups for ordinary sizes, identifiers and numeric fields.

It does **not** convert output to ASCII or replace the default `├─` and `└─` branches. `TREE ascii` is a separate, optional presentation setting. Unicode terminal widths remain approximations: combining characters, emoji sequences, ambiguous-width characters, fonts and terminal policies can differ. Matching the original output bytes does not prove identical visual cell widths in every terminal.

## Why exact column widths are measured after collection

The sequence is:

1. Parse the configured candidate columns and presentation settings.
2. Construct native lsblk arguments with the explicit field list and requested device operands.
3. Obtain JSON data, retaining native parent/child relationships.
4. Normalize actual values, tree prefixes and truncation; measure the resulting cells.
5. Select columns using the original priorities, measured widths and terminal budget.
6. Render selected columns in their configured left-to-right order.

Thus the **candidate field list is decided before lsblk runs**, while the **displayed subset depends on returned content**. The original implementation also works this way. Terminal width alone cannot predict a long model, mountpoint, identifier, header or deep tree prefix.

Fixed widths or guessed widths could select columns earlier, but would change the existing packing policy. Header/minimum widths provide useful lower bounds; pruning fields that provably cannot fit is possible in principle. It was deferred because required fields may overflow, the backend query would become width-dependent, and the benefit is unmeasured. Reusing known data and widths during live operation provides a simpler improvement.

Native `lsblk` documents that NAME enables JSON children, which is why the redundant later `--tree` option can be omitted while keeping hierarchy. Its documentation also distinguishes singular MOUNTPOINT from plural MOUNTPOINTS. See the [native manual](https://manpages.debian.org/trixie/util-linux/lsblk.8.en.html).

## What SIGPIPE means

Consider `lsblk -f | head -n 5`. After receiving enough lines, `head` may close its end of the pipe. A subsequent producer write encounters a pipe with no reader. SIGPIPE is the Unix signal associated with that condition.

Python normally ignores SIGPIPE and exposes the failed write as `BrokenPipeError`. Before replacing itself with native lsblk, this wrapper restores the normal native defaults for signals Python changes at startup. Python-rendered output instead handles `BrokenPipeError` quietly. The change preserves ordinary pipeline behavior and does not affect table formatting.

This is not a recommendation to set SIGPIPE globally to its default throughout a Python application. See Python's [signal documentation and SIGPIPE note](https://docs.python.org/3/library/signal.html#note-on-sigpipe).

## Live mode design and limits

`--live` and `--auto-live` select the same implementation. The interval defaults to **0.5 seconds**; any positive finite number is accepted. The query timeout defaults to **30 seconds per native query**. Fast queries are scheduled approximately start-to-start at the interval. If an iteration overruns, it waits a full interval before the next query; there is no overlap or backlog.

The live session reads configuration once and discovers terminal capabilities once. Negotiated native columns are retained. Identical raw JSON reuses already validated data; unchanged parsed data reuses normalized rows and measured widths. Terminal dimensions are checked each refresh. A changed width reruns column selection and line construction. If the rendered lines do not change, no terminal bytes are written.

Native collection still happens every refresh. A 0.1-second interval can request roughly ten inventories per second when collection is fast enough. Filesystem/udev/native work is not eliminated by caching the presentation. Use a longer interval when that work is expensive.

Only changed owned rows are rewritten. Removed trailing rows are erased, without trying to reverse previous scrolling. There is no alternate-screen entry, display clear, scrollback clear, cursor hiding, terminal reset or colour scheme. Existing terminal colours are used, so colour depth does not need a separate renderer. The implementation uses the `curses` module only to read terminfo; it does not initialize a full curses screen. Python documents these [terminfo functions](https://docs.python.org/3/library/curses.html#curses.setupterm).

One blank cursor-anchor line is needed below the table. After resize, terminal reflow makes the old row positions uncertain, so a fresh region is appended below existing text. This deliberately leaves the older table in history. If the complete table cannot fit without wrapping, it is printed once and live repaint pauses until a safe frame fits. Rows are not truncated to make a live viewport.

ANSI, xterm and xterm-256color terminfo entries passed the executed tests. Dumb terminals, redirected live output and the tested padded VT100 entry fail clearly. Other suitable terminfo entries may work but were not all executed. A different program writing into the same region can interfere; there is no cross-program terminal ownership protocol.

Ctrl+C, SIGTERM and terminal hangup stop normal userspace sessions. Query cancellation terminates the owned process group, then escalates if needed. Cleanup waits are bounded. No program can guarantee immediate termination of a task stuck in uninterruptible kernel I/O; that condition is reported rather than waiting indefinitely. The ordinary session has no detached background worker to leave behind.

## Configuration choices

Embedded defaults and external files use the same parser. External config is read once per invocation, not on each row or live refresh. An implicit absent XDG config falls back to embedded defaults; an explicitly named missing file fails. Configuration precedence and installation commands are in the [README](../README.md).

Existing per-column controls include order, priority, minimum/maximum width, start/middle/end/no truncation, alignment and required status. Equal-priority columns prefer smaller measured widths, then earlier configured position. A nonfitting optional column does not prevent later narrower columns from filling the remaining budget.

The added presentation settings are `HEADER`, `ELLIPSIS`, `MOUNT_SEPARATOR` and `ESCAPE_FORMAT_CONTROLS`. Their defaults keep the original output. Hiding the header deliberately keeps the existing header-based width-selection rule. Text settings use JSON-quoted strings, not a new scripting language. For multiple presets, select separate files with `--config` or `LSBLK_AUTO_CONFIG`; no preset framework is required.

`ESCAPE_FORMAT_CONTROLS 0` preserves the original treatment of invisible Unicode directional controls and Unicode line/paragraph separators in table data. Set it to `1` to show those characters as visible escapes when inspecting unusual labels. This additional escaping is a proposed presentation improvement, left off to honor the existing output contract. Diagnostics always escape these controls; configuration text controls also reject them. The original ASCII control escaping remains active in both table modes.

## Intentional differences and boundaries

- Characters unrepresentable in the output encoding are escaped so output can still be produced where the original would encounter an encoding error. Available Unicode characters retain their original presentation by default.
- Invalid/duplicate config rows, an explicitly missing config, invalid backend overrides and malformed native JSON produce explicit errors instead of silently discarding information.
- `SUDO 0` remains accepted for migration. `SUDO 1` fails; there is no automatic privilege escalation.
- Unsupported optional fields are omitted with a warning. Unsupported required fields fail. A supported field whose value is unknown remains blank; it is not fabricated.
- Unsupported explicit native options retain native errors. An unsupported explicitly requested MERGE setting fails. MOUNTPOINTS is never silently substituted with singular MOUNTPOINT.
- Adaptive/live options are a separate, deliberately small interface. Ordinary native arguments pass through unchanged; arbitrary native formatting/filter flags are not accepted inside the custom adaptive/live parser.
- Adaptive collection has a configurable timeout. Native passthrough retains native execution behavior.
- Required fields can exceed narrow terminal budgets, as in the original. The wrapper reports overflow rather than hiding them. Explicit widths are bounded to 1–10,000; out-of-range detected terminal widths use the fallback policy.

Linux with util-linux remains the platform boundary. Shell independence does not provide a macOS, BSD or Windows storage backend. Python 3.8 syntax/APIs are targeted and the source parses with that grammar; execution here used **Python 3.12.14**. Older Python runtimes were not all executed. See [native compatibility](../compatibility/COMPATIBILITY.md) for the complete field/argument policy and historical evidence.

## Measurements

All values below are measured medians from **11 samples after two warmups**, using Python 3.12.14 on this Linux environment, width 120 and the original 38 candidate fields. Order alternates between compared implementations. These are synthetic local measurements, not latency promises.

| Work measured | Original | Version 2.0 |
| --- | ---: | ---: |
| Render pipeline, 16 rows | 1.657 ms | 1.227 ms |
| Render pipeline, 128 rows | 11.327 ms | 7.497 ms |
| Render pipeline, 1,024 rows | 90.064 ms | 60.904 ms |
| Complete mocked invocation, normal Python startup | 57.049 ms | 56.363 ms |
| Complete mocked invocation, both using `python3 -S` | 55.611 ms | 53.830 ms |

The rendering pipeline includes config parsing, JSON processing, normalization, measurement, selection and StringIO output. The original includes its config-file read. Complete mocked invocations also include Python startup and a shell/`cat` fixture backend. They exclude actual sysfs, udev, filesystem/device discovery and terminal painting. All compared rendered outputs are equal.

Rendering takes approximately **26–34% less time** in these cases. Complete mocked startup is roughly comparable, with overlapping observed ranges: ordinary original **49.9–107.0 ms**, version 2.0 **51.8–72.4 ms**. The small median difference does not establish a substantial whole-command speed improvement. Importing the option parser only for explicit options avoids unnecessary startup work; no further complexity was added to chase tiny timing differences.

Parsing embedded config measured **0.118 ms**; reading and parsing the same warm local file measured **0.129 ms**, about **0.011 ms / 11 microseconds** more. This is a warm-cache observation, not a guarantee for cold or network filesystems. Full process measurements cannot reliably resolve such a small difference. A config file does not add work to each live tick.

Raw samples, ranges, method and exact runtime digest are in [performance.json](../validation/performance.json). The environment has no usable `/sys/dev/block`, so **real hardware inventory latency is unmeasured**. A roughly one-millisecond renderer measurement must not be interpreted as a one-millisecond complete command.

## Optional shell function for native-call speed

The simple alias starts Python even for native arguments such as `-f`. The supplied original Zsh configuration had a shell function that bypassed Python for those calls. Its native-call startup advantage can be retained with this small optional function in Bash or Zsh. Replace the existing alias/function definition, and replace both absolute paths with the intended Python file and native binary:

```sh
lsblk() {
    case "${1-}" in
        ""|--auto|--auto-*|--live)
            python3 -S "/absolute/path/lsblk-auto.py" "$@" ;;
        *)
            /usr/bin/lsblk "$@" ;;
    esac
}
```

The display and live implementation remain in Python. This function only chooses which program to start. Its native branch uses the explicitly written binary path directly; the wrapper's backend resolver and `LSBLK_AUTO_REAL` do not apply to that branch. Use the simple alias when one backend-selection path and the shortest setup are preferable. Keep either definition out of Bash startup if your Linux console should stay stock.

## Verification and future changes

| Gate | Executed result |
| --- | --- |
| Focused runtime tests through `--auto-test` | 43/43 passed |
| Frozen original-output fixtures | 16/16 established configurations plus 2/2 supplementary Unicode configurations passed |
| Width coverage | Every integer width 1–10,000: 180,000 complete-output comparisons across 18 configurations |
| Native/one-shot process scenarios | 23/23 passed |
| Real-PTY live/lifecycle scenarios | 15/15 passed |
| Actual native metadata | Built upstream 2.27: 28/38 fields; installed 2.41.5: 38/38 fields |

Fixtures include empty inventories, partitions, device mapper, loops, repeated multipath relationships, a 16-level tree, CJK/combining Unicode, multiple mountpoints, long identifiers, scalar type differences, truncation, alignment, priority ties and unavoidable overflow. Process tests cover argument boundaries, stdin, locale, statuses, signal behavior, malformed data, compatibility failures, recursion, redirected output and concurrent independent configurations. Live tests cover unchanged output, changed rows, growth/shrink, resize, warnings, timeout, hangup and a stubborn child ignoring SIGTERM.

This is strong regression evidence, not proof of every possible edge case, terminal font, old distribution build or physical storage configuration. The independent review describes the terminal emulator's resize-model limitations. Real util-linux 2.27 was built and executed, but this environment's missing block-device sysfs prevents successful hardware inventory. The optional `pyte` package is used only by independent terminal tests; it is not required by the runtime and is not bundled.

From the extracted folder, run:

- `python3 lsblk-auto.py --auto-test`
- `python3 tests/independent_golden.py`
- `python3 tests/independent_unicode.py`
- `python3 tests/independent_process.py`
- `python3 tests/independent_live.py` — requires optional test-only `pyte` 0.8.2.
- `python3 tests/benchmark.py` — add `--baseline FILE --baseline-config FILE` to compare with an available original copy.

The frozen oracle contains original source/config digests, full-output signatures and readable previews. Do not regenerate it merely to make a failing change pass. Future changes should pass these fixtures; intentional presentation changes should be opt-in or explicitly reviewed before updating the reference.

Detailed independent results are under [validation](../validation/INDEPENDENT_REVIEW.md). Exact runtime metadata and file hashes are packaged with the evidence. No user shell profile, original input file or physical block device was modified during this work.
