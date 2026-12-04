# Launcher ownership and process review

Review branch starts from integrated dev `204fa4646792f74b0670d9cb7b3b3c39476e9c29`. Launcher, installer and shell hooks are separate from the single-file engine. The engine retains device-selection and destructive-approval authority.

## Elevated lexical path trust

The original trust check followed each path with `stat()`. An unprivileged owner of a symlink in a root-owned sticky writable directory could replace that link even when its current target was administrator-owned. Trust in the target did not make the lexical link immutable to that user.

The check now uses `lstat()` for every lexical entry and every resolved target/ancestor. Link ownership must be administrative; symlink mode bits are not treated as replacement permission. Resolved target type, ownership, writable-directory checks and executable checks remain required. This does not defend against a trusted administrator concurrently changing administrative files.

Regression: real temporary leaf and ancestor symlinks with explicitly synthetic owner metadata fail the old check for the intended reason and are refused by the correction. Administrator-owned links remain a positive control. All 13 launcher methods pass on Python 3.12.16, including actual detached-child timeout/completion and literal argv/stdin/exit propagation. No external provider or engine was executed by the new path-trust test.

## Stable inventory process identities

The original inventory stop loop rechecked numeric PID/start time and then called `kill()`. Grandchildren reaped by their own parent could be replaced between that observation and the signal. Cancellation now opens a pidfd, confirms direct or subreaper-adopted child ownership with `waitid(P_PIDFD, WNOWAIT)`, checks the recorded identity, and signals through that handle. Indirect descendants are eligible only after kernel adoption. Termination is queued before a stopped child is continued. Kernel wait/reap state, rather than an empty proc snapshot, remains completion authority.

A startup capability check requires pidfd open, signal and child-wait support before an external provider is launched or a shell handshake is released. Unsupported kernels or blocked system calls cause an explicit refusal; there is no numeric-signal fallback. Python wrappers are preferred. Python 3.8 may use available libc wrappers or the verified x86-64/AArch64 Linux syscall ABI. Other raw syscall ABIs are refused. The route leader's first reaped exit status is retained even if that numeric PID is later reused; a new fully settled route starts a fresh status ledger.

The relevant kernel interfaces are documented in [pidfd_open(2)](https://man7.org/linux/man-pages/man2/pidfd_open.2.html), [pidfd_send_signal(2)](https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html), and [waitid(2)](https://man7.org/linux/man-pages/man2/waitid.2.html). The syscall numbers and `P_PIDFD` enum were checked against the installed Linux/glibc development headers. Handles prevent numeric PID reuse from changing a signal target; they do not themselves prove ownership, which is why the kernel child check is separate.

Validation: all 23 launcher methods pass under Python 3.12.16. New controls include a real TERM-ignoring child terminated with numeric `os.kill` disabled, stale-handle `ESRCH`, refusal to signal the unrelated current process, changed snapshot refusal, actual libc and raw syscall adapter execution, unsupported host/ABI refusal, and termination-before-continue ordering. Existing detached-session child timeout and natural-completion tests also pass. The missing-Python-API adapter tests run under 3.12 and are explicitly not a real Python 3.8 execution result; that interpreter qualification follows separately.

No claim is made that arbitrary external services are contained. A child blocked in the kernel may prevent adoption or termination; unresolved owned activity refuses engine launch. Shell alias/function adoption and installer transaction boundaries remain under independent qualification.
