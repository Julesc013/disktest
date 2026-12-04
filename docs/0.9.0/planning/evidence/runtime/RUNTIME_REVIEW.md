# Fresh runtime and containment review for DiskTest 0.9

Date: 2026-12-04 AEDT. Scope: read and test the supplied 0.8.5 baseline; no production runtime edit, repository mutation, release, service change or physical-device I/O.

## Outcome

The process-model defect remains reproducible in the exact supplied baseline. Native fio 3.39 creates a separate-session job by default; DiskTest's group-only observer and supervisor cannot treat that job consistently as owned, paused and stopped. The existing amendment already prioritizes this correctly. A new controlled closed-output-pipe case establishes an additional boundary that the amendment deliberately left unproved: the unchanged Runner can return a successful result, report `quiescent`, and accept another command while a detached workload child continues regular-file reads.

This new case is a deliberately constructed process topology. It does **not** establish that actual fio closes its output pipes in that way, that the historical workshop worker continued physical writes after termination, or that a target lock was released early. Those stronger real-tool/hardware claims remain unverified. It does prove that inherited pipes and process-group inspection are not, by themselves, sufficient evidence of complete workload termination.

All 15 reproduction/control cases met their bug-presence or positive-control assertions. The two previously skipped existing native fio PTY tests also passed after supplying the rebuilt tool. Passing bug-presence checks means defects were reproduced; it is not a green release gate.

## Inputs and fresh provenance

- Frozen runtime: `review/baseline/DiskTest-0.8.5-python/disktest.py`, SHA-256 `61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109`.
- Native tool: fio 3.39 rebuilt with `./configure` and `make -j4 fio` from the source archive supplied inside the amendment. The archive SHA-256 is `e2f4ff137061b44ceb83a55eb9ca8856fe188db6d9b00cb59f8629c9162afe0a`. The fresh binary SHA-256 is `7141eaea307b41285358660fa066accbc93d0dfde5129f385c9a6daaaf681306`.
- Runtime environment: Python 3.12.16, Linux 6.18.64, x86-64, glibc 2.41. Compiler/platform details can change the rebuilt binary hash without changing source.
- Workshop log: the complete 1,299 lines were read in ranges 1–330, 331–748, 749–1030 and 1031–1299. SHA-256 `f981b417e3970c34cc86a422feba3e17fcd4980124e4704e2bd584f541a84c2f`.
- Prior audit and all three supplied runtime reproduction scripts were inspected before execution. Scripts were copied to this separate fresh-evidence directory; historical receipts and runtime source were preserved.

Machine-readable environment and read coverage: `fresh-provenance.json`.

## Workshop record: observed facts versus interpretation

The transcript shows required core SMART evidence recovered through `smartctl -a` after an optional `-x` statistics-page failure, a completed fresh short self-test, completed GPT/scratch preparation, and interruption of the front write/verify sample about 15 seconds after fio started. The target observer's message named PID 122955. No process identity record in the input proves who that PID was.

The appended discussion in lines 753–1296 is a proposal, not additional execution evidence. Its claim that this was an established external process is too strong. A native owned fio job produces the same observer failure in the fresh reproduction. A desktop probe is also possible, but neither explanation identifies the historical PID conclusively.

The displayed `970 MiB / 2 GiB` is a combined write-and-verify progress total for a 1 GiB sample; it is not evidence that a 2 GiB write was requested. The final zero credited coverage is appropriate for the incomplete native operation and does not mean no data changed. The temporary partition had already been created and write work had begun. Final health and cleanup were not established.

The later displayed SMART command cannot independently prove a new post-stop query. The captured-diagnostic replay issue is covered by the other audit branch; this runtime review makes no new-command claim from that display line.

## Fresh experiment results

| Receipt | Cases | Fresh outcome | Evidence limit |
| --- | ---: | --- | --- |
| `native-fio-worker-results.json` | 3 | Default fio job rejected as foreign; 90 read calls continued while the leader group was stopped; thread-mode control recorded zero; forced leader death left an active job. | Native regular-file buffered reads, with only target FD stat identity mapped to the synthetic block fixture for observer testing. |
| `runner-fio-results.json` | 4 | Actual Runner emitted `paused` while the default job issued 103 additional read calls; thread control issued zero; watcher reproduced generic supervision failure; killed leader case returned after 2.268 seconds despite 0.7-second configured deadline and did not set timed_out. | The killed-leader native fio child retained output pipes and Runner waited for natural completion. No early return proved by that case. |
| `supervision-classification-results.json` | 6 | Success control plus foreign-opener, mount, instance-change, unreadable-observer and unexpected-callback cases. All five negative cases were labelled generic supervision failure and omitted terminal command record/time accounting. | Fault causes injected once after a real ordinary-file child positively started; no physical endpoint opened. |
| `detached-closed-pipes-results.json` | 2 | Same-group control waited 1.242 seconds for child exit. Detached child with closed stdout/stderr caused return in 0.034 seconds with status 0 and quiescent state; a second command was accepted while 11 more reads occurred. | Constructed Python fork/setsid topology, not real fio behavior. No lock release claim. |
| `native-existing-tests.txt` | 2 existing tests | Both native fio PTY tests passed in 9.297 seconds. | These old tests check displayed pause and eventual coverage, not cessation of actual worker I/O during pause. |

The unchanged old tests passing beside a reproducible false-pause observation is a specific coverage defect, not a contradiction. Corrected tests must measure the actor doing the I/O and distinguish queued kernel work from further userspace submissions.

## Exact code boundaries to change or preserve

References below are to the supplied immutable `disktest.py`; use function names if implementation changes line numbers.

| Baseline location | Finding or invariant |
| --- | --- |
| `owned_group_states`, lines 3289–3322 | Enumerates only actors whose PGID **and** SID equal the launched leader ID. A new-session worker is outside this model. |
| `Runner.active_pgid`, lines 3675–3677 | Defines owned process group as the active leader PID. |
| `Runner.run`, lines 4027–4034 | Signals only `killpg(proc.pid, ...)`. |
| `Runner.run.finish_after_failure`, lines 4070–4110 | Failure cleanup drains pipes and waits for the leader/group model; it does not independently contain a separate-session actor that closes inherited output. |
| `Runner.run`, lines 4148–4154 | Exit decision uses leader state, group state, output pipes and local UI flags. This is the early-return boundary demonstrated by the new probe. |
| `Runner.run`, lines 4177–4196 | A stopped visible group becomes `paused`; deadline enforcement is conditioned on `group_running`, which becomes false after the leader/group disappears even if another actor owns the pipes. |
| `Runner.run`, lines 4315–4330 | Converts expected guard exceptions and actual callback failures into one supervisor-failure category. |
| `Runner.run`, lines 4331–4380 | Always clears active and sets quiescent in `finally`; result creation, native time accumulation and `command_finished` occur afterwards and are skipped by exceptions. |
| `collect_target_state`, lines 9310–9471, especially 9422 | Exempts controller/helper and current process group; a separate-session fio job is treated as foreign. Keep real mount, holder, swap, topology and foreign-open checks. |
| `Execution.watch_target`, lines 9695–9729 | Actual guard callback path reproduces the false conflict. Its documented repeated checks are not an atomic reservation against other privileged programs. |
| `Ownership`, lines 4377–4424 | Uses advisory control-file locks and avoids explicit unlock of inherited open descriptions. Preserve cooperative custody; do not claim it excludes unrelated noncooperating or remote activity. |
| `restore_recovery_settings`, lines 1561–1579 | Restores settings for a fresh run, clears approval/attestation/tool state and preserves stronger current full-read/compare requirements. Preserve this safety contract. |

## Corrections to make explicit in the synthesized plan

### 1. Tie the minimal fio correction to a finite supported process contract

Keep explicit fio thread mode as the preferred measured candidate, subject to qualification of the exact shipped engine and workload combinations. The change must cover command construction, strict argv validation, preview, approval fingerprint, native capability handling, provenance and tests together. The experimental thread-mode seam strips only that flag before the old validator; production must not do this.

Do not turn the requirement into an unbounded general daemon/process-tree rewrite. Inventory the finite native commands and supported modes. A backend contract must identify whether it uses a single process, threads, same-session helpers, or a qualified containment mechanism. Unsupported actor topologies must be rejected before effectful work. Future backends needing arbitrary session escape need an enforceable containment design and separately qualified environment.

Adding `--thread=1` is not permission to claim universal descendant containment, and a periodic PPID scan cannot guarantee discovery of every fast fork/reparent/session escape. Name-based whitelists and blanket descendant exemptions remain unacceptable.

### 2. Add the closed-pipe overlap regression to the existing release blocker

The amendment already requires an output-pipe-closure test but lacked a positive receipt. Preserve the new probe as a source-bound counterexample. The corrected acceptance condition is: the supported backend either prevents the detached topology at admission/configuration or accounts for all workload actors; a live workload may not yield a quiescent/complete state or admit replacement work merely because the leader and output pipes ended.

Maintain the same-group positive control. Include leader exit, timeout, SIGINT, SIGTERM, SIGKILL escalation, PID reuse, descriptor disappearance, inaccessible proc evidence and unknown/blocked worker states. Failure to establish safe termination must preserve custody and show stop pending; a timer is not quiescence evidence.

### 3. Treat command completion as a structured event with original and cleanup causes

The initial guard cause must survive the local-I/O serialization boundary, Runner, execution assessment, terminal and optional report. A mounted target, changed identity, thermal stop, unknown consumer state, genuine foreign opener, output failure and internal callback exception cannot share one operator diagnosis.

For each launched command record one terminal event only after supported activity has ended, with real status or explicitly unavailable status, elapsed/native/pause time, cause set, cleanup outcome, partial-output completeness and provenance. While activity is unresolved record a pending state instead. An admission refusal before process launch is a different event and must not fabricate a native result.

Keep partial transfer observations separate from credited coverage. The final result may say data could have changed while completion remains unproved.

### 4. Keep retry and restart semantics constrained by actor custody

A conflict disappearing does not authorize replay of a partially completed write. Pre-mutation settle/recheck, paused same-worker resume, stopped-work investigation and fresh-process restart are distinct transitions. Every transition needs fresh target/use checks and its applicable consent, effect and budget rules. Never start a replacement workload while any prior actor's ability to issue I/O is unresolved.

For recovery files, preserve settings-only restore and fresh approval. If 0.9 adds or reinterprets settings, explicitly migrate supported old schema versions or reject them with actionable guidance. Do not silently reinterpret old retry counts or restore old completed-byte, write-offset, actor or approval state. The existing strict settings-shape parser will otherwise reject newly incompatible records, so compatibility should be intentional and tested.

### 5. Keep physical and operator qualification named and bounded

Before advertising the correction as qualified for the workshop configuration, exercise the exact front/tail write-and-verify, compare and read argv with pinned descriptors, intended direct-I/O mode and supported engine combinations. Disposable regular files can exercise much of this, but they do not qualify block geometry, a particular controller, metadata reload or power-loss persistence.

The historical XFCE/SAS bench replay needs a new explicitly authorized disposable target run with process/start-identity capture and actual tool/runtime hashes. It cannot recover PID 122955 retrospectively. User-facing diagnosis should say what was established, not infer the unknown historical actor.

## Recommended implementation dependencies

R2-01 should include the closed-pipe overlap counterexample and unchanged old-test controls. R2-03 should establish the fio process mode and true pause/termination/admission contract; R2-04 should establish typed causes and truthful terminal records. These need to be green alongside R2-02 mixed-cause/fallback correctness before broader autonomous remedies. R2-11 then strengthens phase-specific ownership/recovery without silently expanding supported process topologies.

Use the actual workload actor, native submission counters or a regular-file heartbeat as the assertion witness. A log containing the word paused, a stopped leader, empty output pipes or a passing old test is insufficient on its own.

## Reproducing the fresh evidence

Set `DISKTEST_REPO` to the unchanged baseline and `DISKTEST_FIO` to the rebuilt fio executable; use Python `-B` to avoid writing bytecode into the source package. Run the three copied reproduction scripts and `reproduce_detached_closed_pipes.py` in this directory. The two native existing tests are `test_runner_07.InterruptPTYTests.test_native_fio_read_pause_resume_exact_coverage` and `test_runner_07.InterruptPTYTests.test_native_fio_stream_live_progress_and_bounded_final_document`, with `DISKTEST_NATIVE_TOOL_ROOT` pointing to the disposable tool tree whose `usr/bin/fio` resolves to the rebuilt binary.

All constructed children were cleaned up using recorded owned PIDs/start identities and reaped by the harness. No similarly named system process was signalled. The compiler tree and binary are reproducible intermediates; retain scripts, JSON receipts, this report, build logs, source hash and the original archive in the final evidence package.
