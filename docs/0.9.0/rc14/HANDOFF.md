# DiskTest 0.9 RC14 implementation handoff

Read [AGENTS.md](../../../AGENTS.md) and [the root queue](../../../TODO.md) on current `dev`. The queue owns the order and status of every job. This page explains how to resume, reproduce the evidence and check a completed change. The [findings](REVIEW.md), [decisions](DECISIONS.md), [engine contracts](ENGINE.md#integration-decisions-after-the-restart-review) and [acceptance cases](ACCEPTANCE.md) are in the same checkout.

**Scope at the 20 December 2026 checkpoint.** `rc14/` is isolated from the launcher. `source/disktest/` still runs the failed RC13 reference. Work as an ordinary user with synthetic targets, clocks and newly created regular files. Preserve `source/alsblk/` at 2.0. This handoff gives no permission to access physical drives, deploy, tag, merge to `main` or publish. A `release/disktest-*` push can publish automatically.

## Current checkpoint and next integration

These are fixed inputs, not instructions to move a branch back to a previous commit. Fetch and inspect newer work first.

| Reference | What the next developer should find |
| --- | --- |
| [Common ancestor f82e9306](https://github.com/Julesc013/disktest/commit/f82e9306f871af2003f7770c8e6c7ff2aaf1a8f1) | 178 offline methods passed. Later planning commits on `dev` retain this model. Confirm the actual diff. |
| [Review input 8c4329cf](https://github.com/Julesc013/disktest/commit/8c4329cfc15190a751320149c06390ae702e0d80) | Historical reproduction driver, R1–R7 and corrected clock arithmetic. [Additional observations](REVIEW.md#additional-paired-checks) were recorded afterward. |
| [Work parent b94778a8](https://github.com/Julesc013/disktest/commit/b94778a8d56f33120848b46a57093f68f0c19d46) | Eleven commits on top of the common ancestor. 194 locally passing methods. Includes journal recovery, control traces, narrow SCSI READ decoding and expiring previews. |
| [Unfinished 442936fe](https://github.com/Julesc013/disktest/commit/442936fedc975f32ce10de9ce20d491cf387cff7) | Twelfth commit adds only `test_observation_schedule.py`. Its two methods produce six errors in a 196-method suite. Keep the failing test. |

From a trusted clone, first inspect the current graph. If interrupted again, compare any newer integration branch with both tips and resume the latest verified work. A clean checkout alone does not show what another branch contains.

```sh
git status --short --branch
git fetch origin 'refs/heads/dev:refs/remotes/origin/dev' 'refs/heads/work/rc14/*:refs/remotes/origin/work/rc14/*'
git branch --all --verbose
base=$(git rev-parse --verify origin/dev)
work=$(git rev-parse --verify origin/work/rc14/continue-evidence)
git merge-base "$base" "$work"
git log --left-right --oneline "$base...$work"
git diff --stat "$base...$work"
git diff --stat "$work...$base"
```

If the work is already integrated, skip the merge and resume [the first open job](../../../TODO.md#repair-order). Otherwise check that the work still contains `442936fe` and review every newer commit. For the reviewed split, create a fresh normal worktree. If this branch name already exists inspect it first. Do not reset or overwrite it.

```sh
scratch=$(mktemp -d) &&
git worktree add -b work/rc14/repair-session "$scratch/integration" "$base" &&
cd "$scratch/integration" &&
git merge --no-ff --no-commit "$work" &&
git diff --cached --stat &&
git diff --cached --check
```

Review the staged merge and its parents. From the merged root use discovery with an explicit top level so isolated Python imports the local package. A zero-test run or an import failure is the wrong baseline.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_observation_schedule.py' -v
```

At this split the expected first failure is `Session.__init__() got an unexpected keyword argument 'observation_slot'`. Preserve the merge and red history on the work branch. Before integration replace the inherited temporary directory prefix in `docs/0.9.0/rc14/cases/compare_journals.py` with `rc14-storage-` and check the merged tree for obsolete project names. Keep the [split ramp](ENGINE.md#fairness-across-objectives-and-sessions) separate from grading changes. The assigned 14-hour fixture requires 10,140 checks, recurring peak one from second 180, no gap or recovery lag above 60 seconds and no extra principal or sample effect. The unstaggered control still peaks at twelve.

## Verify a slice

Run from the appropriate root. The first command covers the model. The four reference checks exercise examples and an independent file harness. The benchmark on the final line exists only after bringing in the work branch. Use a second supported interpreter where available. The worker and journal checks use temporary files and up to sixteen worker processes.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
python3 -IB docs/0.9.0/rc14/cases/check_journeys.py
python3 -IB docs/0.9.0/rc14/cases/check_controls.py
python3 -IB docs/0.9.0/rc14/cases/check_workers.py
python3 -IB docs/0.9.0/rc14/cases/compare_journals.py
```

Use the [historical driver](REVIEW.md#reproduce-without-a-drive) only for its frozen inputs. Never make a historical defect the success condition. Follow the actor, actual launches, effect ranges, synced prefix, next wake, current assessment and operator explanation to the end. A matching method label alone cannot demonstrate safe execution.

Follow the [remote checkpoint protocol](../rc10/CHECKPOINTS.md) with current work IDs. Commit the paired failing witness first, then a focused fix, then the verified result. Record the W14 unit, cases, evidence, exclusions and first remaining difference. Confirm remote SHAs after each push. Integrate passing slices into current `dev` after reconciling intervening commits. Update the [same queue](../../../TODO.md) at integration. Use actual Git history to identify the latest checkpoint.

## Cutover and delivery

W14-07 and W14-08 use the [release controls](../../../CONTRIBUTING.md#releases). These are technical references for those jobs.

- [Predecessor policy](../../../tools/validation_lanes.py) currently rejects `0.9.0-rc.14`. The archived `0.9.0-rc.13` source is `f57a36cc15bc15c604267685e5ee5c15dfbd0603`. The [archive check](../rc13/receipts/archive-f57a36cc/check_archive.txt) records runtime tree SHA-256 `f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462`. Recompute before registering the pair. Reject wrong or missing bindings and distinguish the real deployed predecessor. The failed archive cannot supply qualification credit.
- Review [discovery](../../../tools/source_metadata.py), [packaging](../../../tools/build_release.py), [receipt assembly](../../../tools/assemble_validation.py), [CI](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/ci.yml), version triggers, installer ownership, launcher and legacy layout assumptions. Remove displaced code and the temporary model root in one switch. Update help, examples, operator guides and the test entry points together. Require one installable engine, no old approvals and no duplicate decision paths.
- Independently rebuild installer ZIP, portable pyz, wheel and source tar.zst. Verify actual PATH winners, clean and managed installations, upgrade, rollback and removal under both user and administrator scope. Exercise Bash, dash, Zsh and fish, supported interpreters and Linux userspaces. Keep booted platforms and physical results separate. Verify companion isolation and unchanged historical bytes.
- [Readiness](../../../tools/release_readiness.py) uses the [existing register](../rc5/RELEASE-READINESS.json). Bind independent review records and hashes for G1–G9 to the frozen source. Recheck every adverse finding, seal only the register, then run exact-source verification and publication preflight. The [candidate workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml) is a publication path. No rehearsal on a release branch.
- G10 checks the new tag and source, prerelease flag, unchanged latest stable and all seven downloads including delivery manifest, validation and checksums. Preserve public receipts. A material correction requires a new candidate. [A32 and G11](../STABLE-ACCEPTANCE.md) are separate from software publication. Use [the companion contract](../../../CONTRIBUTING.md#adaptive-lsblk-release-contract) for any future coordinated stable release.
