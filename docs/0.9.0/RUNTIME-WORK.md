# DiskTest 0.9 runtime implementation checkpoint

Parent source: dc0117619f7166b33929b17ec4bb6906f1b13c5a, based on unchanged 0.8.5 runtime SHA-256 61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109. Work branch: work/0.9-runtime. Read AGENTS.md, CONTRIBUTING.md and docs/WORK_0.9.0.md for authority and overall gates.

## R3-01 runtime regressions — intentionally red

The new tests express corrected requirements for explicit one-thread fio workloads, rejection of unqualified executable process models before launch, typed target stops across local observation workers, exactly one terminal record/accounting after a callback failure, and actual cessation/resumption of native submissions through a production-built pinned-FD fio read command. Targets are synthetic proc/sys state or disposable regular files; no physical block I/O is authorised or performed.

The private fixture Runner override describes only the test's known same-session Python worker and is not used for production native backend tests. The native case requires an actual Flexible I/O Tester and rejects a missing thread flag before starting the current incompatible workload.

Next: run and record the red tests, then implement R3-03 process contracts and R3-04 typed stops/terminal evidence in separate coherent commits. This checkpoint is deliberately unreleasable; it does not close G1.

Validation: `DISKTEST_NATIVE_TOOL_ROOT=<private verified fio tree> python3 -B -m unittest discover -s tests -p test_runtime_090.py -v` on Python 3.12.16: six methods failed with 11 failing assertions/subtests, zero errors and zero skips. Each failure is the named missing baseline contract; the callback branch positively ran once. The native pause case refuses the absent thread flag before launching fio. This is an intentionally red checkpoint, not passed acceptance.

## R3-03 — finite native process contracts

All production fio workloads now require `--numjobs=1 --thread=1`. The builder emits the flag, the validator rejects absent/other values, and the pre-plan capability probe requires fio's complete native thread-option documentation. An unavailable or incomplete capability disables dependent work; it does not diagnose a drive. The compiled engine inventory remains distinct from whether an engine runs on the current kernel.

Runner admits only the code-owned native backend inventory and records the selected process model on returned results. The supported utilities stay in the launched session; fio uses a single threaded job. Arbitrary interpreters, job files, helper executables and external engines are not supported backend additions. This is a finite reviewed backend contract, not universal containment of an arbitrary daemon which forks and leaves its session. The controller, process group and inherited ownership descriptors remain the custody boundary; paused userspace does not establish drained I/O or persistence.

Existing subprocess fixtures explicitly opt into a test-only same-session contract. They continue to exercise real supervised worker launch, output, failure and cleanup. Native names delegate to the real production contract and validator. Direct native acceptance tests use the unchanged production Runner, actual fio 3.39, pinned `/proc/self/fd` targets and `direct=1`: read, zero-pattern compare and write/CRC verify all complete exact MiB-main plus 4096-byte-tail coverage; read submissions increase before pause, stop during observed suspension and increase after resume.

Validation on Python 3.12.16: 375 affected existing methods passed, zero skips, including both existing native fio PTY cases. Fifteen focused provenance/process/native methods passed, plus the capability negative/control method (four subcases). Native fio 3.39 SHA-256 `7141eaea307b41285358660fa066accbc93d0dfde5129f385c9a6daaaf681306` uses psync here. A separate libaio build is now available for the next native matrix expansion; no asynchronous engine claim is made by these results. Disposable regular files only. R3-04 typed observer and terminal-accounting regressions remain intentionally red and this is not a release candidate.

Next: move all native terminal evidence/accounting ahead of optional display and retain the typed stop plus cleanup causes through the supervised local-I/O boundary.

## R3-04 — typed stops and terminal evidence

Native commands now keep the actual reaped status, captured stdout/stderr, elapsed/pause time, process model, actor state, primary stop kind/details, cleanup causes and immutable provenance when an active callback, target guard, renderer or logger fails. Every launched and settled native command invokes terminal accounting once, before optional final presentation. Raised failures carry that same `command_result`; `Runner.last_result` and `Execution.last_result` retain it, so an earlier successful command cannot masquerade as the interrupted operation. Secondary cleanup/output errors append bounded details and never replace the initiating target stop. A failure while settling workers retains custody and retries observation; no terminal result or next command is authorized while exit remains unestablished.

Target observation now emits typed causes for consumers, mounts, holders, swap, identity, geometry, unavailable target, unreadable observation and thermal stops. The local-I/O IPC boundary reconstructs known guard/control classes and reports unexpected callback defects as `supervisor-error`. Foreign opener evidence records PID/start ticks/parent/group/session/UID/executable/endpoint/descriptor flags where readable; missing or changing identity is explicit and conveys no ownership exemption or permission to signal that process. The required observation still stops on unavailable evidence.

Thread custody is now checked across all `/proc/PID/task` tasks, including a zombie leader with live threads. `waitid(WNOWAIT)` holds the leader's waitable PID until its supported group and output settle, preventing premature PID reuse during group signalling. Actual signals and observed task state remain distinct from hardware drain or persistence. Emergency output independently starts a new line before a supervisor/guard notice.

Validation on Python 3.12.16: the expanded 15-method 0.9 runtime/native set passes, including actual zombie-leader/live-thread custody and native pinned fio. A 359-method affected run passed 358 methods and exposed one obsolete PTY fixture expectation: a resume guard now raises its typed stop with terminal evidence instead of returning an untyped cancellation. That fixture now consumes and asserts the attached `identity-changed` result. Final focused acceptance passes 20 methods, and all 21 local-I/O supervision methods pass, with zero skips. One intermediate command selected a nonexistent test class; it was corrected and is not passing evidence. The complete integrated suite remains an upcoming gate owned by the integration workstream. No physical block I/O was performed.

Next: qualify production libaio read engine/depth/pause/termination and inherited lock/pin custody with the separately built fio; then integrate UI input and evidence/recovery work against these additive terminal fields.

### R3-04 final capture boundary correction

Independent integration review found that `capture.materialize()` still preceded the exceptional terminal path. A parser/finalization exception now preserves the actual reaped status and bounded raw buffers, marks capture incomplete, records the internal stop and completes terminal accounting once. If a guard already initiated the stop, the finalization error is a secondary cause. Final evidence/display control exceptions also attach the same terminal result. The new positive-launch regression observes actual exit status 7 and retained output despite an injected finalization defect; it passes. This corrects the previously uncovered final capture boundary, without changing native custody or the evidence workstream's provenance schema.

## R3-09/11 native adapter and custody qualification

Five new production-native methods pass with a separately built fio 3.39/libaio: exact read main/tail coverage at default and explicit queue depths; actual submission pause/resume after a witnessed O_DIRECT target open; exact inherited pin/lock identities; complete task termination after leader SIGKILL; and an inherited cooperative lock retained by a still-submitting native worker after controller SIGKILL. Explicit io_uring reaches a known native initialization rejection (errno 1) on this host and reports zero coverage; this is an availability boundary, not a passing io_uring transfer. See NATIVE-RUNTIME-QUALIFICATION.md for exact scope, tool/source hashes and reproduction.

The frozen 0.2 workload oracle remains byte-identical. Its explicit reviewed transformation now inserts exactly `--thread=1` after the frozen `--numjobs=1` for fio workloads, leaving version queries unchanged. It compares the actual complete argv to that transformed expectation; it does not remove or ignore the actual flag. All eight scenarios pass the focused frozen-audit method.

Next concrete risk: active mandatory local observations currently settle their own worker before notifying the native workload of an observer timeout. Add a parent-side signal/escalation notification during that settlement so a blocked observation cannot leave a native workload submitting indefinitely. Controller custody remains held throughout; no physical uninterruptible-I/O experiment is authorised.

### G1 active-observer regressions — intentionally red

Three new native libaio tests first witness an O_DIRECT target open and actual reads, then run a mandatory observer which remains alive for a measured settlement interval. On timeout, termination, and interactive pause, the current native worker still has three sleeping/runnable tasks while that observer is settling. All three corrected-behaviour expectations fail, with native read counters retained in the witness; these are real owned-worker/control observations on a disposable file. They do not manufacture a physical D-state. This is a named G1 blocker: the invocation keeps ownership but delays the native control request until its observer returns.

Next: notify/escalate the active native group from the parent side of supervised local observation, while continuing to retain and settle the observation helper independently.

### G1 active-observer control correction

Supervised local observation now has a bounded parent-side control notification. Runner supplies the already-active command's own control state: a pause request reaches a qualified worker immediately, and loss of required observation or termination requests stop/escalation before the observation helper settles. Both actors remain in custody. One native stop clock and pause accounting span the helper interval and subsequent cleanup; returning from the observer cannot restart its termination grace. A callback defect is retained while helper settlement continues. No callback starts a new native command or invokes the renderer.

The active command's actual input capability controls SIGINT semantics. An unattended command stops even when inherited stdin happens to be a TTY. Interactive Ctrl+C requests userspace suspension and defers the menu to the existing boundary; it does not claim drained I/O or terminate the observer prematurely.

Validation: the three actual-native red cases now pass. An expanded 56-method native/terminal/local-observer integration run passed, zero skips. Final targeted validation passes 26 methods, including the new unattended-on-TTY SIGINT case, original local-I/O contracts and a real signal-ignoring worker proving the 0.5-second escalation clock is not restarted after its helper returns. The corrected active-observer file contains five passing methods. These results close the named software custody regression; physical uninterruptible-I/O behavior remains untested and actual exit is still required before custody release.

Next: independent launcher review identified lexical symlink ownership and numeric PID signalling races. Implement those in a new work branch based on integrated dev, with explicit unsupported-host refusal where a stable signal identity is unavailable.
