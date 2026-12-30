# DiskTest direct order

**Planning scaffold. No drive inspection, filesystem operation, test, installation, packaging or release is enabled here.** The source entry exits deliberately before input. Do not elevate it. The repository-root launcher still belongs to RC23.

[Next development action](../TODO.md#next-action) · [Function map](../docs/ARCHITECTURE.md#function-map) · [Decisions](../docs/0.9.0/rc14/DECISIONS.md#restart-decisions) · [Proposed transcript](../docs/0.9.0/rc14/WORKSHOP.md#what-an-operator-should-see) · [Test contract](tests/README.md)

This directory is a clean source root for the replacement on `work/0.9/direct-order`. Its Python package and tests import no prior implementation. It has no setup step. At cutover move the tested files to the top level together and retire superseded paths. No runtime selector or fallback to a previous version.

## What can run now

From the repository root, as an ordinary user, use a fresh interpreter for this suite.

```sh
cd direct
python3 -IB -m unittest discover -s tests -t . -v
```

A skipped case is unfinished. The passing checks exercise the disabled boundary and the test inputs only. Future application acceptance starts by replacing the B01 skip with a failing observation and its B02/B03 controls. During development use the same working directory and the same source entry. Do not mix this suite and the historical suite in one interpreter.

## Where a change belongs

| Need | Source |
| --- | --- |
| Parse a reference, correct a choice or confirm a plan | [cli.py](source/disktest/cli.py) |
| Name a fact or a reviewed order | [model.py](source/disktest/model.py) |
| Identify live backing, active swap and ownership | [device.py](source/disktest/device.py) |
| Execute and settle a command | [command.py](source/disktest/command.py) |
| Interpret a native health reply | [health.py](source/disktest/health.py) |
| Apply a workshop rule or an allowed exception | [policy.py](source/disktest/policy.py) |
| Sample, transfer or reconcile layout | [media.py](source/disktest/media.py) |
| Exercise the verified ext4 child | [filesystem.py](source/disktest/filesystem.py) |
| Sequence work, Skip, End and health checks | [procedure.py](source/disktest/procedure.py) |
| Explain the conclusion and outstanding work | [assessment.py](source/disktest/assessment.py) |
| Present one human transcript or retain private evidence | [output.py](source/disktest/output.py) |

The signatures are proposals. Change a boundary when a real case needs it. Delete unused fields before production. Keep method bodies visibly unavailable until their specific evidence exists.
