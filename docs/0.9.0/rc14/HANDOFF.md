# DiskTest 0.9 RC14 implementation handoff

Read [AGENTS.md](../../../AGENTS.md) and [the root queue](../../../TODO.md) on current `dev`. The queue owns the order and status of every job. This page explains how to resume, reproduce the evidence and check a completed change. The [findings](REVIEW.md), [decisions](DECISIONS.md), [engine contracts](ENGINE.md#integration-decisions-after-the-restart-review) and [acceptance cases](ACCEPTANCE.md) are in the same checkout.

**Scope at the 20 December 2026 checkpoint.** `rc14/` is isolated from the launcher. `source/disktest/` still runs the failed RC13 reference. Work as an ordinary user with synthetic targets, clocks and newly created regular files. Preserve `source/alsblk/` at 2.0. This handoff gives no permission to access physical drives, deploy, tag, merge to `main` or publish. A `release/disktest-*` push can publish automatically.

## Current checkpoint and next integration

The [merge](https://github.com/Julesc013/disktest/commit/b15482aeab2f220afa09f764f50d7aeba9996da2) retained the full unfinished branch and removed its old temporary prefix. [daffff12](https://github.com/Julesc013/disktest/commit/daffff12d926615343a3d4425573a2e3ac97e63b) passes 204 model methods on both local interpreters. The six subsequent repairs through [f9f92943](https://github.com/Julesc013/disktest/commit/f9f92943253827002cd2011a0f2573fda1fd7f94) pass 217 methods on both interpreters. The guarded evidence and cost changes through [531c276f](https://github.com/Julesc013/disktest/commit/531c276fd5e22836d81026225cfa2c4882f3444f) pass 239 methods. The guarded file provider, review and attribution changes through [b869a76a](https://github.com/Julesc013/disktest/commit/b869a76ae3e2c979866ebf1e01bf9c66d5b352aa) pass 249 methods. Begin from the newest remote `dev` and inspect `work/rc14/verified-effects` for unfinished changes. Reuse a clean worktree or branch from the newer verified input. Never replay the old merge. The [review observations](REVIEW.md) refer to the pre-repair snapshots.

```sh
git status --short --branch
git fetch origin 'refs/heads/dev:refs/remotes/origin/dev' 'refs/heads/work/rc14/*:refs/remotes/origin/work/rc14/*'
git log --left-right --oneline origin/dev...origin/work/rc14/verified-effects
git diff --stat origin/dev...origin/work/rc14/verified-effects
python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_file_workloads.py' -v
```

## Verify a slice

Run from the appropriate root. The first command covers the model. The four reference checks exercise examples and an independent file harness. Use a second supported interpreter where available. The worker and journal checks use temporary files and up to sixteen worker processes.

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
