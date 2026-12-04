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
