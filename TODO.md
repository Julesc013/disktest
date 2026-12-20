# DiskTest · RC14 work queue

**RC14 now has an [offline decision model](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md). The installed program is still RC13.** The [failed RC13 prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.13) is for simulation and comparison only. A Read plan can erase data. No stable promotion or unattended hardware use is approved.

[Start here](docs/0.9.0/rc14/README.md) · [Qualification contract](docs/0.9.0/rc14/PROCEDURE.md) · [Engine](docs/0.9.0/rc14/ENGINE.md) · [Workshop](docs/0.9.0/rc14/WORKSHOP.md) · [Policy questions](docs/0.9.0/rc14/DECISIONS.md) · [Acceptance](docs/0.9.0/rc14/ACCEPTANCE.md) · [Checkpoint](docs/WORK_0.9.0.md)

## Next action

Read the [restart review](docs/0.9.0/rc14/REVIEW.md) and [ordered implementation handoff](docs/0.9.0/rc14/HANDOFF.md). Preserve the 12 commits on `work/rc14/continue-evidence` through `442936fe`. Finish its existing red observation scheduling test in an integration worktree. Then write the delayed Verify and direct control pair for R1. Fix stale final observations and durable resolution before expanding providers. Follow the [engine contracts](docs/0.9.0/rc14/ENGINE.md#integration-decisions-after-the-restart-review) through the same-session disposable-file trial. There is no product or release approval.

## Completed preparation

- [x] Preserve the [exact RC13 snapshot](https://github.com/Julesc013/disktest/tree/f57a36cc15bc15c604267685e5ee5c15dfbd0603), [independent review](docs/0.9.0/rc13/receipts/archive-f57a36cc/README.md) and [six rechecked public downloads](docs/0.9.0/rc13/receipts/archive-f57a36cc/publication.json). The failed gates remain open.
- [x] Record the [design input](https://github.com/Julesc013/disktest/commit/d5ccaa65a865e2521782f9f62f1026c1edd9068d), [measured logging baseline](docs/0.9.0/rc14/BASELINE.md), independent range examples and 32 planned acceptance cases. These are planning outputs only.
- [x] Specify [12 timed journeys](docs/0.9.0/rc14/cases/check_journeys.py) for A01–A04 and [eight paired decisions](docs/0.9.0/rc14/DECISIONS.md#how-to-proceed-without-guessing). These checks exercise the examples. Product conformance requires independently observed dispatch and effects.
- [x] Measure [eight simultaneous log writers](docs/0.9.0/rc14/BASELINE.md#concurrent-transaction-replay) and define the [contention investigation](docs/0.9.0/rc14/BENCH.md). Prototype append storage first. Require crash, index, fragmentation and overnight checks before selection.
- [x] Execute [the first four scenarios](https://github.com/Julesc013/disktest/blob/dev/rc14/checks/test_journeys.py), all 137 independent timed rows, 20 range examples and eight interleaved virtual sessions. The [offline results and limits](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md) describe the coverage. The integrated host and hardware experiments remain open.
- [x] Record D10–D14, the four principal choices, Quality Order routing, quiet observation, [40 fault classes](docs/0.9.0/rc14/FAULTS.md) and the separate [process reference](docs/0.9.0/rc14/BENCH.md) up to sixteen workers.
- [x] Run [77 offline methods](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md) including multiple persistent or narrowed faults, comparison, ambiguous health, dispatch changes and partial progress. This is the earlier baseline.
- [x] Reproduce [178 integrated tests, 194 on the work parent and the 196-test red tip](docs/0.9.0/rc14/REVIEW.md) on two local interpreters. Record the 64 driven control rows on the work tip, three response differences, four undriven rows and seven findings. These are review results only.

## Implementation and verification

One active queue. Each item needs a commit, reproducible result and named outstanding cases before checking it off. Commit failing cases on a work branch. Keep dev recoverable. Avoid temporary old-to-new runtime bridges.

- [ ] W14-01 · Four synthetic traces, refusal cases and first divergences are recorded. Q1 and current order routing are settled. D15 and D16 select the recovery trial and wear defaults. Calibrate Q2, protect the mandatory transfer rules and check plan feasibility, remaining exposure and the required claim table before production grading. A01–A04, A09 and A17.
- [ ] W14-02 · Extend the [offline core](https://github.com/Julesc013/disktest/blob/dev/rc14/session.py) with multi-fault fairness, recovery after contradictory observations, operator controls, fresh approvals and proof-linked review. Close R1–R6 with a single evaluator. Test plan expiry, method substitution, unresolved effects and late workers. A01–A04, A09, A12–A22 and A24.
- [ ] W14-03 · Establish target discovery, policy routing, worker custody and host boundaries on fakes and disposable files. Verify disappearing targets, competing aliases, partial effects and no write after substitution. A04–A14 and A23.
- [ ] W14-04 · Add protocol decoders and independent workload methods one at a time. Verify whole-device range accounting, retry order, local challenges, wear budgets, health changes, desired state and restoration. A02–A04 and A08–A22.
- [ ] W14-05 · Require identical live and replayed decisions for every synced prefix. Resolve R2, R3 and R7. Prove eight- and twelve-terminal fairness and compact storage. Exercise sixteen as a headroom case. Compare cold start, CPU, PSS, host writes, private logs and actual target waits. Measure delayed refresh and clock advances independently before blaming udev. A21–A23, A28 and A29.
- [ ] W14-06 · Implement drive-first intake, Quality Order, independent recording, live controls, common review and a self-contained diagnosis for handover. Test all mode pairs, narrow displays, concurrent settings and closed pipes. A05–A07, A24–A28 and A30.
- [ ] W14-07 · Replace the old product in one cutover. Delete superseded execution, grading and compatibility paths. Align launcher, installer, help, source, package metadata, version, CI and offline documentation. Preserve independent companion and release evidence. Verify A01–A31 including the actual interpreter and Linux matrix.
- [ ] W14-08 · Freeze the new source, obtain independent challenge and package receipts, then authorise any field trials separately. Complete A32, actual 12-hour and 63-hour runs, controlled failures, operator and company review before [stable acceptance](docs/0.9.0/STABLE-ACCEPTANCE.md).

## History

[Previous queue at RC13](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/TODO.md) · [RC13 case map](docs/0.9.0/rc13/TRACEABILITY.csv) · [Earlier register](docs/0.9.0/rc12/TRACEABILITY.csv) · [Roadmap and later work](docs/ROADMAP.md)

<details>
<summary>Frozen RC13 work-unit inventory for the historical continuity check</summary>

The open units below describe the failed candidate. Do not resume them as implementation tasks. Keep the checked-in identifiers while the legacy audit reads this file.

- [ ] W13-01 · One approved revision, operation definitions, typed questions, settings and policy precedence, one selector and bounded recovery. Verify T13-23, T13-24 and T13-27. Remove competing decisions after independent trace comparison.
- [ ] W13-02 · Target-scoped setup, teardown, conditional refresh and matching live and historical proof. Verify T13-01 through T13-04 and T13-25, including the missing-wipe and reordered evidence controls.
- [ ] W13-03 · Independent health, activity, capability and path findings across supported protocols. Verify T13-05 through T13-07 and T13-26. Retain the SSD counter change even if idle becomes known.
- [ ] W13-04 · One applicable action model, initial Resume, deliberate Skip step, both finish choices, Details and confirmed Quit. Verify T13-08 through T13-11 with actual terminal and worker state.
- [ ] W13-05 · One stage-owned live row, one pause panel, accurate readback and aligned recording, export and result. Verify T13-12 through T13-15 across all modes and both input paths.
- [ ] W13-06 · Discover managed copies, stage trusted updates, choose scope and verify lifecycle and rollback. Verify T13-16 through T13-18 in isolated user and system installations.
- [ ] W13-07 · Reconcile all fourteen operations, exact proof, contention, crash, evidence loss, decision, performance, migration and delivery. Verify T13-19 through T13-22 and T13-28 through T13-31. Complete the [independent engineering gates](docs/0.9.0/rc5/RELEASE-READINESS.json) on frozen inputs. No field credit here.

</details>

## RC12 execution and acceptance

[Field findings](docs/0.9.0/rc13/FIELD-REVIEW.md) and the [superseded queue](https://github.com/Julesc013/disktest/blob/44bb5f2d2ba1742fd23b930875481821287b31f1/TODO.md#rc12-execution-and-acceptance) explain the suspended acceptance.
