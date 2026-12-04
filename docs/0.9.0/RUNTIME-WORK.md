# DiskTest 0.9 runtime implementation checkpoint

Parent source: dc0117619f7166b33929b17ec4bb6906f1b13c5a, based on unchanged 0.8.5 runtime SHA-256 61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109. Work branch: work/0.9-runtime. Read AGENTS.md, CONTRIBUTING.md and docs/WORK_0.9.0.md for authority and overall gates.

## R3-01 runtime regressions — intentionally red

The new tests express corrected requirements for explicit one-thread fio workloads, rejection of unqualified executable process models before launch, typed target stops across local observation workers, exactly one terminal record/accounting after a callback failure, and actual cessation/resumption of native submissions through a production-built pinned-FD fio read command. Targets are synthetic proc/sys state or disposable regular files; no physical block I/O is authorised or performed.

The private fixture Runner override describes only the test's known same-session Python worker and is not used for production native backend tests. The native case requires an actual Flexible I/O Tester and rejects a missing thread flag before starting the current incompatible workload.

Next: run and record the red tests, then implement R3-03 process contracts and R3-04 typed stops/terminal evidence in separate coherent commits. This checkpoint is deliberately unreleasable; it does not close G1.

Validation: `DISKTEST_NATIVE_TOOL_ROOT=<private verified fio tree> python3 -B -m unittest discover -s tests -p test_runtime_090.py -v` on Python 3.12.16: six methods failed with 11 failing assertions/subtests, zero errors and zero skips. Each failure is the named missing baseline contract; the callback branch positively ran once. The native pause case refuses the absent thread flag before launching fio. This is an intentionally red checkpoint, not passed acceptance.
