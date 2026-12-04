# DiskTest 0.9.0 development and crash-recovery checkpoint

Updated 4 December 2026 (AEDT). This file is the live recovery entry point. Read the actual Git state before trusting a remembered chat.

## Current checkpoint

- Stage: strict completion and migration integrated; the first combined run exposed exceptional-finalization and remaining fixture integration failures. Those repairs are in progress before final qualification. Earlier failing receipts remain historical failures, not current-source passes.
- Branch: dev. Source before this checkpoint: 9630485 (current guides and complete requirement map). Remote durability through c3b20ad496e3d61f212776ba020c5af95752c63f is already verified; subsequent local commits are being published in order. Main remains bb5dda89f516231fb27edff3dd56f7c3e63a52c2.
- Candidate runtime: 0.9.0-rc.1; semantic prerelease identifies development/qualification source and does not imply an existing publication.
- Baseline runtime: 0.8.5, SHA-256 61a7d7aa81a37c7b22acb08caec9528f7530038594e5dc3457b4ea46d7151109.
- Authority: the repository owner requested the initial plan commit on dev, full 0.9 implementation with frequent detailed commits, testing, polish, merge and release when the applicable specification gates pass. Routine implementation and release steps within that scope do not need repeated confirmation. No physical target has been identified for this session.
- Plan: [R3 master specification](0.9.0/planning/DiskTest-0.9.0-Master-Specification.md), [work packages](0.9.0/planning/R3-WORK-PACKAGES.md), [129 requirements](0.9.0/planning/requirements.csv).
- Verification baseline: [fresh review](0.9.0/planning/FRESH-VERIFICATION.md) records the original defects. Those core counterexamples have subsequent named passing checks below. The last published development CI remains red at its own source; a final complete candidate run is still required.
- Release route: a runtime change reaching main currently triggers automatic publication. Keep incomplete development on dev.
- Next action: integrate the exceptional terminal-annotation fix and remaining capture-faithful fixtures; rerun the complete suite with DISKTEST_NATIVE_TOOL_ROOT, regenerate the final gallery, freeze and run exact candidate qualification/publication.

## Recovery procedure

1. Read AGENTS.md, CONTRIBUTING.md, this checkpoint and the applicable R3 work packages.
2. Inspect git status, branch, HEAD, recent commits, remotes and current remote refs. Preserve uncommitted or intervening work. Never reset to this historical baseline merely because it is recorded here.
3. Compare the requirement status and named acceptance receipts with actual source hashes. Historical passes do not validate changed code.
4. Inspect outstanding worktrees and commits before duplicating work. Integrate reviewed commits in dependency order.
5. Continue the next unfinished increment. Record its source, tests, failures/skips, exact gate state and next action in a new coherent commit.
6. Before merge/publication, validate the exact committed candidate and resulting source, package contents and product routing. Missing physical/operator evidence remains explicit.

A checkpoint cannot truthfully contain its own eventual commit SHA. Record its parent/current source identity and use Git history or an external receipt to bind the containing commit.

## Work-package status

| Increment | Status | Evidence / next boundary |
| --- | --- | --- |
| R3-01 | completed regression corpus | Historical red receipts remain preserved; the named corrected corpus passed at G1. Rerun on the final integrated source. |
| R3-02 | implemented; named G1 checks passed | Mixed-cause/closure corpus passed; final-source regression pending. |
| R3-03 | implemented; named G1 checks passed | Explicit fio thread jobs, finite process admission, measured submission pause and native custody passed; final-source regression pending. |
| R3-04 | implemented; named G1 checks passed | Typed guard IPC, exactly-one terminal accounting, worker-task custody and retained leader identity; final-source regression pending. |
| R3-05 | implemented; integrated checks passed | Captured command/target/time identity, truthful cache replay and recovery links; pending full candidate rerun. |
| R3-06 | implemented; integrated validation in progress | All optional routes use shared Auto/Ask/Stop admission and bounded allowance; 355 preparation methods pass, including the retained SCSI historical-counter negative control. |
| R3-07 | implemented; combined regressions under repair | Strict completion/closure and supported migration passed 558 preparation methods on each actual 3.8/3.12 interpreter. Combined run found exceptional terminal-annotation ordering and remaining fixture boundaries. |
| R3-08 | implementation present; requirement audit in progress | Common-procedure/policy/acceptance controls and effective settings need explicit final-source evidence mapping. |
| R3-09 | implementation present; requirement audit in progress | Exact command/adapter/tool contracts preserved; conditional new adapters need explicit supported or disabled disposition. |
| R3-10 | implemented; final-source checks pending | Shared bounded remedies/recovery routes integrated; retain execution witnesses and disqualifying controls. |
| R3-11 | implemented; final-source checks pending | Identity/custody/session controls plus exact-current/0.8.5 settings migration and unsupported-version rejection integrated. |
| R3-12 | implemented; final-source checks pending | Optional canonical report export passed 16 real Python 3.8 preparation methods; exact candidate rerun pending. |
| R3-13 | implemented; integration/qualification in progress | Six prepared UI increments integrated; 40 UI plus five active-observer methods pass after the merge. Final real captures and matrix remain pending. |
| R3-14 | in progress | Exact commands, settings dependencies, target-session lifecycle and canonical result-first output integrated; readable-density correction and final captures remain pending. |
| R3-15 | implemented; final-source checks pending | Trust/pidfd fixes and interactive adoption integrated; nine Bash/Zsh interaction methods passed after recovery. |
| R3-16 | implemented; final-source checks pending | Independent transactions and permission/path edit conflicts integrated; all 30 installer methods passed after recovery. |
| R3-17 | implemented; publication pending | Frozen ZIP and 30 original members, independent manifests and product publication routes implemented. |
| R3-18 | qualification in progress | Native fio and real Python 3.8 recovered; final full interpreter/CLI/native/PTY/installer/profile/package matrix pending. |
| R3-19 | in progress | Current guides and all 129 requirement dispositions integrated. Final gallery and exact-source software matrix pending; G5 remains external and unperformed. |
| R3-20 | pending | Publish and verify exact candidate after G1–G4; no stable/latest promotion without required external qualification. |

## Gates

G0 intake is complete for the recorded baseline: clean dev checkout, main/dev equality, instructions inspected, full planning handoff verified in the preceding review, automatic release route inspected. G1 is complete at the recorded core checkpoint; G2–G6 remain open. Documentation setup does not close a runtime or qualification gate.

## Commit discipline

Explain the concrete problem, behavior changed, relevant boundary, exact checks and known limitations. Keep ordinary prose in natural paragraphs. Preserve deliberate red regression checkpoints as explicitly unreleasable. Do not change test expectations to hide an uncorrected defect, remove a required gate or present mocks as physical evidence.

## Integrated checkpoints

The first source-bound mixed-fault regression commit was prepared from docs commit dc0117619f7166b33929b17ec4bb6906f1b13c5a. Its focused receipt is retained with the tests. It intentionally fails corrected-behavior expectations and must not be released. Production runtime hash remains the baseline hash. Local preparation commit fd54e4d3742421cc0d7f5423d1953824f5c86758 is integrated here with this root checkpoint.

Isolated work streams: evidence/recovery, runtime/process control and UI. UI changes may develop independently, but broader UI/autonomy integration waits for G1. Root owns launcher/installer/publication and shared requirement progress. Preserve outstanding worktree commits before resuming or recreating work.

The native/process/terminal-accounting R3-01 corpus is integrated from local preparation commit 5f437ad2ecaee3f9fc851ef94bac9d31b6c7af06: six methods failed with 11 assertions/subtests, zero errors/skips. Callback invocation is witnessed; production source remains unchanged. See RUNTIME-WORK.md for exact commands and limits. Previous remote checkpoint: 8edffc357c71aa3561c283407c90072c78691d88.

Independent companion foundation: copied the original archive and all 30 members without modification; outer metadata explicitly distinguishes distribution 2.0.0 and runtime 2.0. Four integrity tests cover changed ZIP/member/version, missing/extra members and symlinks. Command: python3 -B -m unittest discover -s companions/tests -v (CPython 3.12.16). Current runtime gates remain red; no companion release was published.

R3-02 integrated from 4b7f246000134c3d3710006f0834e531ba33828a. It preserves all material original causes, uses a shared compatibility guard, binds failed command/finding identity and closes only the supported cause after exact evidence. Source-bound focused validation: 102 passed, zero errors/skips; root separately ran tests/test_remedies_09.py after integration. Runtime SHA-256: 01b92609469b4f750cfe9b38e75f0bbedde54d8a6e4ba316fec3b550163c5888. Ask/budget/provenance and native worker/typed-stop changes remain unfinished. Previous remote checkpoint: be3d2a69e981232524bb470c879710b00592c098.

R3-03 integrated from c39f104e24cfdad0638385b22bf302a72d8df0b9. All code-owned fio workloads now use an explicit validated thread job and require native capability evidence. Unsupported production process contracts are rejected before launch; synthetic subprocess test contracts are declared only in tests. Native pinned-descriptor O_DIRECT read/compare/sample verification and measured pause/resume were exercised. Runtime preparation reports 375 affected methods and 15 focused methods plus four capability subcases passed. New libaio-enabled native qualification is being completed separately. Combined runtime SHA-256: 44f765716d9ad48b463b4c862c734748a0378da6cb9ba54f3163d4f7111f305e. R3-04 remains red and G1 is still open. Previous remote checkpoint: 1ae06436b25030d3c694b65a8629aa1c4bb89ad6.

Launcher foundation: twelve focused methods pass under Python 3.12.16, including actual detached closed-pipe child timeout/natural-completion, literal argv/stdin/status and elevated-provider refusal. A failed initial experiment revealed the optional proc children interface was absent; the implementation now uses kernel waitpid state for completion with bounded PPID observations for signals. This is a local process guarantee, not service/remote activity containment. Shell hooks, adoption and real cancellation input remain the next integration boundary.

Canonical assessment interface integrated from 1a9019b9092fd74f1190b1d58806ad00ec7f3c11: immutable disposition and exit_code, one saved final assessment, explicit legacy fixture adapter. Friendly heading changes cannot alter an executed result. The source-bound preparation ran 33 assessment/runtime tests without failures/skips. This is an integration interface extraction; remaining R3-07 evidence validation is still open.

R3-04 integrated from fedaf19844d8d1cb8a62e16121b7ba37081f9cf0. Typed target/observer causes survive local-I/O workers; exceptional output/cleanup paths retain terminal status, timing and causes after supported tasks settle. Thread-aware process observation and retained waitable leader identity prevent premature completion and PID reuse. Preparation: final 20 focused and 21 local-I/O methods passed; an obsolete older PTY expectation was corrected to assert the typed failure and attached result. The combined G1 run is next and no whole-suite green claim is made.

Recovery controller foundation integrated from 4e12c9cedfef33fc5629500c044a52a11dddbd15. Auto/Ask/Stop and zero/exhausted allowance apply to both demonstrated fallback routes; reservations distinguish prelaunch refusal from attempted native work. Recovery decisions/debits are explicit outcome events. Thirty-one focused methods passed in preparation. Remaining discovery and other recovery routes are still being integrated, with no scope reclassification to evade the optional budget.

Capture-finalization correction integrated from 1827b683118036e861d54ede8e60d6971284c5eb: actual native exit 7, bounded raw bytes and exactly one terminal record survive a final decoding exception. Observation identity integrated from 4dd857d5a5fe409e311233e053cd9bcbe62fd0ad. Native qualification/frozen reviewed delta integrated from 41e9e654c4ad5dbd37337815db470277bdfb624a. Root reran all 33 *_090.py methods with the selected real libaio fio build: passed, no errors/skips, 12.578 seconds. These exercise disposable files, not physical devices.

First complete combined run at remote 0a8ab9d6a70782a44150c9038ddf9b0e849f4777: 1,581 methods, 1,578 passed / 3 failed, 9 failure entries, zero errors/skips, unchanged source/test/fixture inputs. The retained summary identifies every failed method and exact source hashes. Two failures expected a display status before the now-required provenance event; the third contained seven subcases omitting the reviewed fio --thread=1 delta. Specific corrections are now integrated; historical frozen fixture bytes remain unchanged. This old failing receipt is not relabelled green. G1 is held open for the subsequently found active-observer stop-propagation defect.

G1 checkpoint at remote 46c221091dc1e89c891c93ffa68a98cf641ab37f: all named mixed-cause, closure, process custody, observer-control, typed-stop and terminal-accounting methods passed with actual libaio native controls. The complete source-bound run executed 1,619 methods: 1,618 passed / one failed, zero errors/skips, unchanged inputs, 129.041 seconds recorded end-to-end. The only failure is readable transcript density (301 lines versus the inherited less-than-300 limit); this remains a G3 issue, not a whole-suite green claim. Source SHA-256 98f06d4a17e7e2e068c8956b81b62863fb0d476c08a7f5c7e3868a7d00f9aded. See receipts/core-g1-summary.json. New core changes still require regression checks.

Installer transaction/product commits are published. Twenty-two installer and seven optional companion tests pass, including exact frozen installed members/archive, independent uninstall/rollback and real Bash/Zsh literal noninteractive forwarding. Launcher review found lexical-symlink elevated trust and numeric PID signal races; fixes and actual interactive adoption/cancellation are assigned to the runtime stream. No hardware or operator qualification was performed.

UI integration from 386b4d9/f82fea7/0b9a905/eeb15c9/70fd1e9/a58d8dd and all-route recovery from 6f321acc4a61bfb3ff408862f2f9384b8297091a is complete. The one overlapping Runner insertion was resolved by retaining both observation_control and choose_pause_action; neither control path was discarded. Root validation: all five actual native active-observer methods pass (5.769 seconds), all 40 UI methods pass (9.377 seconds), no errors/skips. Optional report export and strict completion provenance remain active separate increments. The complete final suite/CI/capture/package gates have not yet been rerun on this source.

Candidate identity is now 0.9.0-rc.1, with release notes and explicit qualification status. Hardware/operator G5 has not been performed, so the intended deliverable after G1–G4 pass is a software prerelease retaining the stable latest release. The next integrated run (1,689 methods) retained 16 failing assertions/subtests and one error across ten methods, no skips, unchanged inputs; its interrupted SCSI cache regression is under correction and UI/fixture repairs are separately tested. Optional report export is integrated and all 16 report methods pass on an actual CPython 3.8.20 build (5.875 seconds); final source/matrix qualification remains pending.

Integrated report export, explicit candidate/product publication, exact 0.8.5 profiling, compact readable output and launcher lexical-link/pidfd fixes. Actual Python 3.8.20 path in this workspace is review/runtime-python38/install/bin/python3.8; recorded interpreter hash ba84d383e752bbdd0bf6021e7f654a60d82730d84fd6b7d1209b6d7cf675d173. Runtime preparation reports 27 launcher +22 installer +9 actual PTY methods (each shell method uses Bash and Zsh) passed on both 3.8.20 and 3.12.16. Hook/adoption commit b86e32c01e62d13fd04cb17a949de1c4757ea726 is integrated. Permission-only rollback conflict handling is the next installer correction; strict completion/provenance and known-settings migration remain active core work.

UI integration repair260258c is integrated: 198 focused methods passed in preparation, retaining exact default-No consent/signal boundaries and truthful read versus comparison facts. The earlier failed 1,689-method source-bound integration summary is preserved with all ten nonpassing methods; it is not a current candidate pass. Final source-bound captures, full matrix, CLI/native/profile/package receipts and publication remain pending.

## Interrupted-session recovery, 4 December 2026

The new integration checkout is `/workspace/scratch/5a88f8bffca5/disktest`. The previous worktrees remain intact under `/workspace/scratch/1bb0f35b12b0/`. Fresh remote inspection found dev at 36a5e2dbfc8b2ce83bfd8880b9635af77c365214. Its complete Git tree equals the previous local candidate-identity commit 0f4df38; the three subsequent unpublished commits were replayed onto that actual remote ancestry, preserving their changes. The outstanding installer correction 1567015 was integrated as 7f9641a. Root reran all 30 installer methods and nine interactive shell methods (each exercises Bash and Zsh) successfully under Python 3.12.16, with no skips.

The evidence worktree's uncommitted strict-completion patch and red receipt were recovered rather than recreated. Its 508-method receipt reports 491 passed, nine failed and eight error methods with no skips. It is being repaired in that isolated worktree, including explicit supported-version migration. The four surviving capture-generator edits are being completed separately. Documentation audit is producing a live requirement-to-implementation/evidence map while preserving the original planning inventory.

Git reads work directly; direct push lacks a configured Git credential in this environment. The authorized GitHub connector remains available for exact-tree commits with expected-head updates. Never treat a local commit as remotely durable until the remote ref and tree are verified. Existing helper receipts remain outside the repository, and the old worktrees are not reset or deleted.


The completed strict-core repair from 5b933d4 was integrated at 034c1ca. Both actual Python 3.8.20 and 3.12.16 ran 558 focused methods successfully at the preparation source. The first combined root run then executed 1,753 methods at runtime SHA-256 7f7218c163b38cc2e4ea0304969c7e34a566a2b1e47d025387917662458ceaf3: 1,718 passed, five failed, 17 error methods and 13 skips, unchanged inputs. See INTEGRATION-WORK.md and its exact-manifest failed receipt. The principal runtime regression is exceptional terminal annotation before capture; its isolated repair is undergoing actual native checks. Remaining fixture updates preserve their original behavioral assertions. Historical text assessments now explicitly use a pure, nonexecuting fixture and cannot supply live completion authority.

The final native test environment must set `DISKTEST_NATIVE_TOOL_ROOT=/workspace/scratch/1bb0f35b12b0/review/fresh/runtime/native_aio_tools`; ordinary PATH is deliberately ignored by native test discovery's trusted tool lookup. Missing native tools in the first run explain its skips and do not qualify those cases. The real Python 3.8 executable is `/workspace/scratch/1bb0f35b12b0/review/runtime-python38/install/bin/python3.8`. CI separately installs its native prerequisites and runs 3.8/3.12/3.15.

Capture tooling now covers real keyboard and line modes, narrow root/nested questions, 60/80/100-column 24-row review frames, light/no-colour modes and immutable baseline controls. The Ctrl+C witness uses actual PTY line-discipline delivery and atomic signal waiting under default/ignored/blocked inherited states. The final 65-session gallery must be regenerated from the final integrated runtime; preparation images are not copied into final qualification.
