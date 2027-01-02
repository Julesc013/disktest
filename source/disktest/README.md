# DiskTest runtime

Use [run.py](../../run.py) from a source copy or build the [single-file archive](../../tools/direct_archive.py). The [source entry](__main__.py) and [installed launcher](../disktest_entry.py) use the same maintenance verbs. Device requests enter `cli.main`. [Software maintenance](setup/cli.py) starts without loading the drive code. See [tests](../../tests/engine/README.md) and [current work](../../TODO.md).

## Where a change belongs

| Need | Source |
| --- | --- |
| Parse a reference, correct a choice or confirm a plan | [cli.py](cli.py) |
| Name a fact or a reviewed order | [model.py](model.py) |
| Identify live backing, active swap and ownership | [device.py](device.py) |
| Execute and settle a command | [command.py](command.py) |
| Interpret a native health reply | [health.py](health.py) |
| Apply a workshop rule or an allowed exception | [policy.py](policy.py) |
| Sample, transfer or persist a range | [media.py](media.py) |
| Own the GPT layout and exercise the verified ext4 child | [filesystem.py](filesystem.py) |
| Sequence work, Skip, End and health checks | [procedure.py](procedure.py) |
| Explain the conclusion and outstanding work | [assessment.py](assessment.py) |
| Present one human transcript or retain private evidence | [output.py](output.py) |
