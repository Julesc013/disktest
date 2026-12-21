# DiskTest 0.9 RC14 implementation handoff

Read [AGENTS.md](../../../AGENTS.md) and [the root queue](../../../TODO.md) on current `dev`. The queue owns the order and status of every job. This page explains how to resume, reproduce the evidence and check a completed change. The [findings](REVIEW.md), [decisions](DECISIONS.md), [engine contracts](ENGINE.md#integration-decisions-after-the-restart-review) and [acceptance cases](ACCEPTANCE.md) are in the same checkout.

**Scope at the 21 December 2026 checkpoint.** `rc14/` is isolated from the launcher. `source/disktest/` still runs the failed RC13 reference. Work as an ordinary user with synthetic targets, clocks and newly created regular files. Preserve `source/alsblk/` at 2.0. This handoff gives no permission to access physical drives, deploy, tag, merge to `main` or publish. A `release/disktest-*` push can publish automatically.

## Current checkpoint and next integration

Start with [b2ac8c98](https://github.com/Julesc013/disktest/commit/b2ac8c98b35acb081ba6d1f0ab4f886ee03f9e5e) or a newer verified `dev`. Read the [order boundary](ENGINE.md#profiled-sas-hdd-orders), [original operations](ENGINE.md#what-happened-to-the-fourteen-inherited-operations) and [review findings](../../WORK_0.9.0.md#21-december-2026-aedt--direct-order-qualification). Use an ordinary Linux account with a private temporary filesystem that supports reservations and aligned I/O. The trials substitute new regular files and synthetic host and protocol observations.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_discovery.py' -v
python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_direct*.py' -v
python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_class_limits.py' -v
python3 -IB -m unittest discover -s rc14/checks -t . -v
```

Keep the station registry empty until the site can prove independent exclusion, current use and complete profile data. Recheck late changes after intent and native evidence reads, between layout windows and before each request. The synthetic host must positively report `none` for `queue/zoned`. Missing observations cannot authorise the ordinary route. Retain partial and uncertain effects on interruption. Measure shared inventory contention independently of the regular-file session and terminal experiments. Verify the native ext4 disposition separately.

Reproduce the [retained evidence and four-format trial](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md#keep-and-verify-an-offline-record) in a clean checkout. Compare a fresh journal to its own report and to the report from a different session. The second check must fail. Test the capacity refusal before dispatch and the unchanged partial reading alongside each changed field. The [engineering record](../../WORK_0.9.0.md) separates these observations from actual installer behaviour. The Linux view observes a supplied descriptor. A live provider still needs independent proof of the exclusion scope beyond visible processes and an actual path-event source.

The repaired file runner at [62473661](https://github.com/Julesc013/disktest/commit/624736617dff74d9673ffa7417d72067562065bd) passed 398 tests on Python 3.12.16 and 3.13.5. Read `rc14/execution.py` alongside the session and the provider under test. Run `python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_independent_recheck.py' -v` to exercise the second review. See the [engineering record](../../WORK_0.9.0.md) for prior findings and limits.

The 17 changes after `5579dbbf` through [09b560ad](https://github.com/Julesc013/disktest/commit/09b560ad1727a3db0435f9ed8d8c79fd7365d913) on `work/rc14/sas-owner` are included in `work/rc14/qualification`. Compare current refs before resuming. Use the newer verified input or reconcile divergent commits. The [restart observations](REVIEW.md) refer to pre-repair snapshots.

```sh
git status --short --branch
git fetch origin 'refs/heads/dev:refs/remotes/origin/dev' 'refs/heads/work/rc14/*:refs/remotes/origin/work/rc14/*'
git log --left-right --oneline origin/dev...origin/work/rc14/qualification
git diff --stat origin/dev...origin/work/rc14/qualification
python3 -IB -m unittest discover -s rc14/checks -t . -p 'test_file_workloads.py' -v
```

Compare the [direct SAS profiles](https://github.com/Julesc013/disktest/blob/ce5baa5860b475f3c4854dc49797b09fdc695fb7/rc14/README.md#direct-sas-examples) with the two supervised file fixtures. Compare the [HPE example](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md#hpe-sas-ssd-example) against A02 and F12. The next integration boundary is the distinction between fixture assertions and live provider capabilities. The ordinary-file helpers now own each submitted transfer through descendant exit. Check `rc14/checks/test_writer_gate.py`, `test_intent_gate.py` and `test_receipt_custody.py` before changing the dispatch path. Preserve independent checks for uncertain effects and private-store loss. Use the measurements below to review launch cost before choosing a production work unit. Trace the order from `rc14/procedure.py` through `rc14/session.py`, `rc14/health_provider.py` and `rc14/binding.py`. Verify the remaining provider and custody requirements in the [root queue](../../../TODO.md#implementation-and-verification) before cutover. Do not substitute a rehearsal result for a qualified device path.

The [workshop questions](DECISIONS.md#what-the-open-workshop-settings-mean) separate ordinary work, extra writes, compatible paths and the private record. Continue independent software checks with the labelled fixtures. Do not apply their limits to production.

## Verify a slice

Run from the appropriate root. The first command covers the model. The four reference checks exercise examples and an independent file harness. Use a second supported interpreter where available. The worker and journal checks use temporary files and up to sixteen worker processes.

```sh
python3 -IB -m unittest discover -s rc14/checks -t . -v
python3 -IB docs/0.9.0/rc14/cases/check_ranges.py
python3 -IB docs/0.9.0/rc14/cases/check_journeys.py
python3 -IB docs/0.9.0/rc14/cases/check_controls.py
python3 -IB docs/0.9.0/rc14/cases/check_workers.py
python3 -IB docs/0.9.0/rc14/cases/compare_journals.py
python3 -IB rc14/checks/measure_sessions.py
python3 -IB rc14/checks/measure_sessions.py --supervised
python3 -IB rc14/checks/measure_orders.py
python3 -IB rc14/checks/measure_direct.py
python3 -IB rc14/checks/measure_diagnostic.py
python3 -IB rc14/checks/measure_terminals.py
python3 -IB rc14/checks/measure_install.py
python3 -IB rc14/checks/measure_delivery.py
python3 -IB rc14/checks/rehearse.py --scripted verify
python3 -IB rc14/checks/rehearse.py --scripted verify --report
python3 -IB rc14/checks/rehearse.py --fixture hpe-ssd --scripted read --report
python3 -IB rc14/checks/rehearse.py --fixture sas-direct-ssd-extended --scripted verify --short-test --tail-sample --report
python3 -IB tools/check_rc14_lineage.py
PYTHONPATH=source:tools:tests python3 -B -m unittest test_rc10_delivery test_rc11_delivery test_rc5_validation_lanes
```

Use the [historical driver](REVIEW.md#reproduce-without-a-drive) only for its frozen inputs. Never make a historical defect the success condition. Follow the actor, actual launches, effect ranges, synced prefix, next wake, current assessment and operator explanation to the end. A matching method label alone cannot demonstrate safe execution.

Follow the [remote checkpoint protocol](../rc10/CHECKPOINTS.md) with current work IDs. Commit the paired failing witness first, then a focused fix, then the verified result. Record the W14 unit, cases, evidence, exclusions and first remaining difference. Confirm remote SHAs after each push. Integrate passing slices into current `dev` after reconciling intervening commits. Update the [same queue](../../../TODO.md) at integration. Use actual Git history to identify the latest checkpoint.

## Cutover and delivery

W14-07 and W14-08 use the [release controls](../../../CONTRIBUTING.md#releases). These are technical references for those jobs.

- [Predecessor policy](../../../tools/validation_lanes.py) now binds the RC13 comparison to `f57a36cc15bc15c604267685e5ee5c15dfbd0603`. The [archived tree](../rc13/receipts/archive-f57a36cc/check_archive.txt) SHA-256 was independently reproduced as `f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462`. Preserve prior input rejection checks. Distinguish the installed predecessor and verify the new lifecycle and settings schema before cutover. The failed archive supplies no qualification credit.
- Review [discovery](../../../tools/source_metadata.py), [packaging](../../../tools/build_release.py), [receipt assembly](../../../tools/assemble_validation.py), [CI](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/ci.yml), version triggers, installer ownership, launcher and legacy layout assumptions. Remove displaced code and the temporary model root in one switch. Update help, examples, operator guides and the test entry points together. Require one installable engine, no old approvals and no duplicate decision paths.
- Independently rebuild installer ZIP, portable pyz, wheel and source tar.zst. Verify actual PATH winners, clean and managed installations, upgrade, rollback and removal under both user and administrator scope. Exercise Bash, dash, Zsh and fish, supported interpreters and Linux userspaces. Keep booted platforms and physical results separate. Verify companion isolation and unchanged historical bytes.
- [Readiness](../../../tools/release_readiness.py) uses the [existing register](../rc5/RELEASE-READINESS.json). Bind independent review records and hashes for G1–G9 to the frozen source. Recheck every adverse finding, seal only the register, then run exact-source verification and publication preflight. The [candidate workflow](https://github.com/Julesc013/disktest/blob/dev/.github/workflows/candidate.yml) is a publication path. No rehearsal on a release branch.
- G10 checks the new tag and source, prerelease flag, unchanged latest stable and all seven downloads including delivery manifest, validation and checksums. Preserve public receipts. A material correction requires a new candidate. [A32 and G11](../STABLE-ACCEPTANCE.md) are separate from software publication. Use [the companion contract](../../../CONTRIBUTING.md#adaptive-lsblk-release-contract) for any future coordinated stable release.
