# Independent verification of lsblk-auto 2.0

Date: 2026-11-25. Scope: adaptive display, native argument routing and optional live-view behavior. This reviewer did not edit the runtime. The original supplied v1.1 renderer is the presentation reference; the earlier uninstalled v2 prototype is not treated as the established output contract.

## Evidence and reproduction

- `tests/independent_golden.py` checks the frozen original-renderer oracle in `tests/independent_golden.json`. It needs only Python and the candidate. The original source/config SHA-256 values are retained; regeneration requires an explicit original source/config and never happens during normal testing.
- `tests/independent_unicode.py` checks a separate frozen original-renderer oracle for bidi controls and U+2028/U+2029. The existing 16-case oracle is unchanged; this supplement contains two configurations checked at all 10,000 supported widths.
- `tests/independent_process.py` checks actual subprocess and PTY routing against temporary mock native executables. It needs Python on Linux and normal shell/PTY facilities. It runs a byte-identical executable candidate copy in a system temporary directory, so extracted source permissions and a writable installation directory are unnecessary. Use `--output` to select a writable evidence destination.
- `tests/independent_live.py` checks real PTY bytes through the independent pyte 0.8.2 terminal emulator, using temporary mock native executables. **pyte is a test-only extra, not a runtime dependency.** Install it for this optional test or point `--test-deps` at a directory containing it.
- `independent_golden_results.json`, `independent_unicode_results.json`, `independent_process_results.json` and `independent_live_results.json` record results and the exact runtime SHA-256 tested. Use the results' digests when comparing candidate versions.

No test queries or changes real block devices. The original input, user aliases and shell profiles remain untouched.

## Presentation equivalence

The golden suite compares complete UTF-8 table output against the original at **every integer width from 1 through 10,000**, for **16 inventory/configuration fixtures**: 160,000 width/input combinations. Equivalent selected-column layouts are rendered once and reused in the test harness; every width still has its selected columns and complete-output signature checked. This avoids manufacturing needless repeated rendering work in the tests.

The frozen oracle has 1,634 distinct width intervals and human-readable previews at widths 40, 80, 120, 160 and 240. It covers empty inventory, normal partitions, device mapper and loop devices, repeated multipath relationships, a 16-level tree, CJK and combining Unicode plus an emoji sequence, multiple/scalar mountpoints, long WWNs/serials/models, unavoidably overflowing required names, old string/new typed scalars, escaped ASCII controls, meaningful spaces, ASCII branches, existing padding/margin options, width caps, all truncation positions, alignment, equal-priority selection and a second required column.

An additional definition check compares the candidate's embedded and example defaults with the original column rows and existing presentation settings. It also requires the new controls' defaults to retain the original header, ellipsis and mountpoint separator.

This establishes fixture-based byte equivalence for the same snapshot, config and width. It does not prove every possible inventory, locale, Unicode database, terminal font or physical terminal implementation. In particular, terminal display-cell width remains an approximation; identical bytes are not a guarantee that every emulator draws them identically.

Default table output preserves the original handling of directional controls and Unicode line separators. The supplementary oracle checks these characters in names, metadata, nested rows and multiple/scalar mountpoints, with original defaults and existing truncation options: 20,000 additional width/input comparisons. More explicit escaping is available only when `ESCAPE_FORMAT_CONTROLS 1` is selected. Process tests check that option separately and verify that the default preserves the original characters. Diagnostics always escape potentially misleading format controls. Ordinary ASCII control escaping remains equal to the original.

## Native and one-shot behavior

The process suite has 23 scenario groups. It verifies argument boundaries, native status, stdin, locale and signal termination, including SIGPIPE restoration. A missing adaptive config does not block ordinary native arguments.

Bare invocation remains adaptive even when redirected, restoring the original installed behavior. The stdout PTY width takes precedence over stale COLUMNS; the original controlling-terminal fallback is retained for redirected one-shot output. Explicit width remains available for deterministic captures.

Further cases verify single-query normal collection, unsupported optional/required fields, a required but null value, no speculative retry on ordinary native failure, C-locale older-help discovery, concise malformed JSON errors, control/bidi escaping, required overflow warnings, truthful query diagnostics, invalid backend override, self/symlink/hardlink recursion, invalid width and independent simultaneous widths/configurations.

The process gate also passed all 23 groups with an input source copy set to mode 0444, without any executable bits. This extracted-package permission check is recorded in `independent_process_portability_results.json`. Source digests are retained in both process reports, and the executable test copy is explicitly identified. Self, symlink and hardlink recursion cases require the specific wrapper-identity error; an unrelated permissions error cannot satisfy them.

## Live display and process lifecycle

The live suite has 15 scenario groups. It checks that:

- Unchanged refreshes produce no terminal output. A same-width value change updates its row without rewriting the unchanged header and other row.
- Growth and shrink leave the current table correct in the independent terminal screen model and preserve unrelated content/history.
- Resize appends a complete fresh region instead of moving back through text whose wrapping may have changed.
- An oversized or wrapped frame is printed completely once; repaint then pauses until a safe frame fits. Recovery appends a fresh region.
- No erase-display, erase-scrollback, terminal-reset or alternate-screen sequence is emitted in these runs.
- Slow native queries do not overlap or accumulate catch-up processes.
- The observed default cadence is approximately half a second; a ten-second idle interval remains promptly cancellable.
- Configuration is parsed once in live mode: changing its file to invalid text does not disturb the active session.
- Ctrl-C, SIGTERM, SIGHUP and closing the controlling PTY stop an active deliberately slow backend. The test backend ignores SIGTERM, requiring escalation and reaping.
- A query timeout produces a concise failure and reaps the tested backend.
- ANSI, xterm and xterm-256color terminfo entries support the live view here. Dumb terminals and padded VT100 capabilities are rejected cleanly, without guessed cursor controls.
- Invalid zero, negative, nonfinite and nonnumeric intervals fail. Redirected live output fails without cursor controls.
- An unchanged warning is not printed on every tick. A warning that clears and later recurs can be reported again; retaining only the previous warning state keeps that cache bounded.

The pyte resize method has two limitations relevant to this test: it can leave the cursor beyond the newly resized screen, and it clips rows without adding them to its history. The test explicitly models cursor clamping and retains clipped rows when applying the simulated viewport resize. It does not claim to emulate every terminal's reflow algorithm. The program's append-only reset is intentionally independent of that reflow choice.

The lifecycle checks cover ordinary and deliberately stubborn userspace child processes. They cannot prove that an operating-system kernel will immediately release a process blocked in uninterruptible I/O. The program bounds its cleanup attempts and reports that condition; it cannot promise an impossible universal kill guarantee.

## Remaining boundaries

The support claim remains Linux with a suitable util-linux backend. Historical source/capability testing is recorded separately under `compatibility/`; these mock tests are not a substitute for executing every old binary build. The analysis environment lacks usable block-device sysfs, so live inventory, actual controller delays and end-to-end hardware latency remain unmeasured.

There is no universal guarantee of byte identity when optional presentation changes are selected, unsupported old-backend fields are omitted, or the native inventory snapshot differs. There is also no claim that two separate applications writing to the same terminal can coordinate their output automatically.

The user-visible defaults are preserved by the frozen oracle. Future presentation changes should be opt-in, or should require an explicit review of the golden differences before the reference is regenerated.
