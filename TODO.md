# DiskTest release checklist

**RC13 is in development. RC12 acceptance remains suspended.** This is the only active queue. The [implementation specification](docs/0.9.0/rc13/WORKSHOP-PLAN.md) sets behaviour, the [test map](docs/0.9.0/rc13/TRACEABILITY.csv) assigns evidence, and the [checkpoint](docs/WORK_0.9.0.md) records where to restart. A checked item requires the integrated commit and linked evidence. Keep failed and skipped cases visible. Historical checkmarks do not transfer.

## RC13 controller replacement

Start with the failing HPE second-refresh order and [cleanup proof challenge](docs/0.9.0/rc13/ACCEPTANCE.md#cleanup-proof-challenge) on a work branch. Capture the SSD and interface regressions before changing those paths. Compare the first selector traces without dispatch. Cut over one proven decision at a time. W13-02 and W13-03 require the corresponding W13-01 contracts. Interface and installer fixtures can proceed independently. W13-07 depends on all six.

- [ ] W13-01 · One approved revision, operation definitions, typed questions, settings and policy precedence, one selector and bounded recovery. Verify T13-23, T13-24 and T13-27. Remove competing decisions after independent trace comparison.
- [ ] W13-02 · Target-scoped setup, teardown, conditional refresh and matching live and historical proof. Verify T13-01 through T13-04 and T13-25, including the missing-wipe and reordered evidence controls.
- [ ] W13-03 · Independent health, activity, capability and path findings across supported protocols. Verify T13-05 through T13-07 and T13-26. Retain the SSD counter change even if idle becomes known.
- [ ] W13-04 · One applicable action model, initial Resume, deliberate Skip step, both finish choices, Details and confirmed Quit. Verify T13-08 through T13-11 with actual terminal and worker state.
- [ ] W13-05 · One stage-owned live row, one pause panel, accurate readback and aligned recording, export and result. Verify T13-12 through T13-15 across all modes and both input paths.
- [ ] W13-06 · Discover managed copies, stage trusted updates, choose scope and verify lifecycle and rollback. Verify T13-16 through T13-18 in isolated user and system installations.
- [ ] W13-07 · Reconcile all fourteen operations, exact proof, contention, crash, evidence loss, decision, performance, migration and delivery. Verify T13-19 through T13-22 and T13-28 through T13-31. Complete the [independent engineering gates](docs/0.9.0/rc5/RELEASE-READINESS.json) on frozen inputs. No field credit here.

## Review and publication

- [ ] Complete [verification and challenge](docs/0.9.0/rc13/ACCEPTANCE.md) for each integration. Record each requirement, retained control, original failure, new witness, affected command count, deletion, unsupported cell and first divergence. Run `python3 -B tools/check_rc13_plan.py` before moving a test. The index cannot certify behaviour.
- [ ] After independent G1–G9 decisions and a separate publication decision, seal and verify the actual release source. Use the guarded candidate workflow. Verify G10, the prerelease flag, fresh downloads, manifests, extracted versions, stable channel and companion bytes.

## After the prerelease

- [ ] T13-32 · Supervised evaluation under separate per-target authority. Include ordinary HPE and affected SSD paths, paired FULL and shortened runs, SMART Long, controlled Retry, Skip, Quit, genuine faults and all unresolved orders. Use the [physical matrix](docs/PHYSICAL_QUALIFICATION_TEMPLATE.json) and record actual overlap.
- [ ] Run separate real 12-hour and 63-hour sessions, resource checks and operator trials before unattended use. Resolve the first divergence on the same cases. Preserve the published input.
- [ ] Obtain operator and company acceptance, qualify stable separately and complete [G11](docs/0.9.0/STABLE-ACCEPTANCE.md). Keep cross-process effect resumption out of scope until its custody and amendment proof is independently accepted.

## RC12 execution and acceptance

This section is a historical pointer for earlier release references. The [original decisions](https://github.com/Julesc013/disktest/blob/44bb5f2d2ba1742fd23b930875481821287b31f1/TODO.md#rc12-execution-and-acceptance) belong to RC12. See [the field review](docs/0.9.0/rc13/FIELD-REVIEW.md) for why its acceptance was suspended.

## History and later work

The [previous checklist](https://github.com/Julesc013/disktest/blob/44bb5f2d2ba1742fd23b930875481821287b31f1/TODO.md) preserves completed work and the original review scope. Carry RC10 identity, attribution, persistence, S64 screen, log memory, installation and source checks into W13-01 through W13-07. Carry RC11 paired trials into T13-32. Carry RC12 execution, coverage, reporting and recovery gaps into the matching units above. The [inherited register](docs/0.9.0/rc12/TRACEABILITY.csv) retains source IDs and dispositions. The [roadmap](docs/ROADMAP.md) tracks later support, licensing and missing sources. The historical register can be checked with `python3 -B tools/check_rc5_completion.py` in a full checkout.
