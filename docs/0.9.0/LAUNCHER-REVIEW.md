# Launcher ownership and process review

Review branch starts from integrated dev `204fa4646792f74b0670d9cb7b3b3c39476e9c29`. Launcher, installer and shell hooks are separate from the single-file engine. The engine retains device-selection and destructive-approval authority.

## Elevated lexical path trust

The original trust check followed each path with `stat()`. An unprivileged owner of a symlink in a root-owned sticky writable directory could replace that link even when its current target was administrator-owned. Trust in the target did not make the lexical link immutable to that user.

The check now uses `lstat()` for every lexical entry and every resolved target/ancestor. Link ownership must be administrative; symlink mode bits are not treated as replacement permission. Resolved target type, ownership, writable-directory checks and executable checks remain required. This does not defend against a trusted administrator concurrently changing administrative files.

Regression: real temporary leaf and ancestor symlinks with explicitly synthetic owner metadata fail the old check for the intended reason and are refused by the correction. Administrator-owned links remain a positive control. All 13 launcher methods pass on Python 3.12.16, including actual detached-child timeout/completion and literal argv/stdin/exit propagation. No external provider or engine was executed by the new path-trust test.

## Remaining review

The original inventory stop loop rechecked numeric PID/start time and then called `kill()`. Grandchildren reaped by their own parent can be replaced between that observation and the signal. The next change will use a kernel-stable process handle and kernel child-ownership confirmation, with explicit refusal if the host cannot provide that contract. No claim is made that arbitrary external services are contained.
