# Launcher ownership and process review

Review branch starts from integrated dev `204fa4646792f74b0670d9cb7b3b3c39476e9c29`. Launcher, installer and shell hooks are separate from the single-file engine. The engine retains device-selection and destructive-approval authority.

## Elevated lexical path trust

The original trust check followed each path with `stat()`. An unprivileged owner of a symlink in a root-owned sticky writable directory could replace that link even when its current target was administrator-owned. Trust in the target did not make the lexical link immutable to that user.

The check now uses `lstat()` for every lexical entry and every resolved target/ancestor. Link ownership must be administrative; symlink mode bits are not treated as replacement permission. Resolved target type, ownership, writable-directory checks and executable checks remain required. This does not defend against a trusted administrator concurrently changing administrative files.

Regression: real temporary leaf and ancestor symlinks with explicitly synthetic owner metadata fail the old check for the intended reason and are refused by the correction. Administrator-owned links remain a positive control. All 13 launcher methods pass on Python 3.12.16, including actual detached-child timeout/completion and literal argv/stdin/exit propagation. No external provider or engine was executed by the new path-trust test.

## Stable inventory process identities

The original inventory stop loop rechecked numeric PID/start time and then called `kill()`. Grandchildren reaped by their own parent could be replaced between that observation and the signal. Cancellation now opens a pidfd, confirms direct or subreaper-adopted child ownership with `waitid(P_PIDFD, WNOWAIT)`, checks the recorded identity, and signals through that handle. Indirect descendants are eligible only after kernel adoption. Termination is queued before a stopped child is continued. Kernel wait/reap state, rather than an empty proc snapshot, remains completion authority.

A startup capability check requires pidfd open, signal and child-wait support before an external provider is launched or a shell handshake is released. Unsupported kernels or blocked system calls prevent a supervised provider launch; there is no numeric-signal fallback. When the kernel proves that no child exists, this prelaunch capability failure may use in-process kernel inventory and then the engine. An adopted handshake or any existing/unknown activity cannot use that no-actor fallback. Python wrappers are preferred. Python 3.8 may use available libc wrappers or the verified x86-64/AArch64 Linux syscall ABI. Other raw syscall ABIs are refused. The route leader's first reaped exit status is retained even if that numeric PID is later reused; a new fully settled route starts a fresh status ledger.

The relevant kernel interfaces are documented in [pidfd_open(2)](https://man7.org/linux/man-pages/man2/pidfd_open.2.html), [pidfd_send_signal(2)](https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html), and [waitid(2)](https://man7.org/linux/man-pages/man2/waitid.2.html). The syscall numbers and `P_PIDFD` enum were checked against the installed Linux/glibc development headers. Handles prevent numeric PID reuse from changing a signal target; they do not themselves prove ownership, which is why the kernel child check is separate.

Validation: all 23 launcher methods pass under Python 3.12.16. New controls include a real TERM-ignoring child terminated with numeric `os.kill` disabled, stale-handle `ESRCH`, refusal to signal the unrelated current process, changed snapshot refusal, actual libc and raw syscall adapter execution, unsupported host/ABI refusal, and termination-before-continue ordering. Existing detached-session child timeout and natural-completion tests also pass. The missing-Python-API adapter tests run under 3.12 and are explicitly not a real Python 3.8 execution result; the subsequent real Python 3.8 qualification is recorded below.

No claim is made that arbitrary external services are contained. A child blocked in the kernel may prevent adoption or termination; unresolved owned activity refuses engine launch. Shell alias/function adoption and installer transaction boundaries remain under independent qualification.


## Generated shell adoption and minimum interpreter qualification

Real Bash and Zsh PTY sessions found two defects that static syntax/argv tests did not expose: Bash lost current alias expansion in the background shell child, and a child opening a FIFO could wait indefinitely when the launcher failed before adoption. The generated hook now explicitly enables alias expansion only inside its isolated Bash child. A read/write FIFO descriptor permits a bounded five-second read, and an explicit child exit trap removes its handshake files. The parent closes its copy before exec. Shell cleanup uses its recorded waitable child job and never a race-prone numeric kill.

A read-only launcher preflight checks custody before the hook creates a provider. Missing host support can reach the no-child in-process fallback. Interrupting the preflight stops that call. The subsequent launcher still checks custody itself before releasing the child; preflight success is not inherited execution authority.

The committed PTY corpus runs both Bash and Zsh for each method: current functions and aliases changed after sourcing, argument passthrough without listing, detached-child natural completion, Ctrl+C with queued consent discarded and fresh Yes required, SIGTERM without engine launch, pre-adoption launcher failure with the gated child reaped by the qualification harness, missing host support before a provider is forked, and cancellation during preflight. These are real shell/launcher executions with synthetic inventory scripts and a fake engine, not physical storage qualification.

Official CPython 3.8.20 source was downloaded from python.org and built locally with GCC 14.2.0. Its SHA-256 is `6fb89a7124201c61125c0ab4cf7f6894df339a40c02833bfd28ab4d7691fafb4`; the published MD5 was also matched as a transport cross-check, not signature authentication. The first build lacked ffi headers, so the required ctypes module was rebuilt using a separate static libffi 3.4.5 from its upstream release (`96fff4e589e3b239d888d9aa44b3ff30693c2ba1617f953925a70ddebcc102b2`). No host package or interpreter was changed. The final installed interpreter hash is `ba84d383e752bbdd0bf6021e7f654a60d82730d84fd6b7d1209b6d7cf675d173`; isolated-mode imports of ctypes, ssl, zlib and hashlib pass. Native Python pidfd APIs and P_PIDFD are absent in this actual interpreter, exercising the production libc/constant adapters.

Focused launcher (27 methods), installer (22 methods), and generated shell PTY corpus (9 methods, each exercising both shells) pass under both CPython 3.12.16 and 3.8.20. Detailed build, source, executable and test receipt hashes are retained in the preparation receipt. This is minimum-version execution for these boundaries; the complete final candidate suite remains a separate release gate.


## Independent installer recovery review

Content hashes alone missed permission changes. Five temporary-file counterexamples demonstrated that chmod after preview, during apply, before rollback, or before committed recovery could be overwritten or ignored, and an intended permission-only action was discarded as unchanged. Actions now capture prior mode as part of their reviewed state; both bytes and mode are checked before staging and immediately before mutation. Permission-only actions are applied and recoverable. A later permission edit is retained as a conflict, including on files that rollback would otherwise delete. An unchanged plan is still checked before reporting it unchanged.

A separate source-bound counterexample replaced a later removal target's ancestor with a symlink during apply. The original loop could delete an unrelated, identical-content file through that ancestor. Every mutation now rechecks its lexical path. An unsafe destination or missing backup remains a recorded conflict while independently restorable entries are rolled back; it cannot become a successful rollback. Prefix locking and individually atomic replacements do not claim a universal filesystem transaction or prevent a privileged external actor changing trusted paths between system calls.

Validation: eight new regressions fail the previous installer for the intended boundaries (five original assertion failures, then two assertion failures and one missing-backup error). All 30 installer methods and seven independent companion methods pass under both CPython 3.12.16 and 3.8.20 after correction. Temporary prefixes only were modified. The original companion ZIP and all original members remain byte-exact; a DiskTest-only rollback still leaves the independently installed companion intact.
