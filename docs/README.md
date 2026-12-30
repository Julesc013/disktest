# DiskTest operator guides

**Read and Extended SMART can include a destructive write sample.** Use [metadata inventory](../README.md#inspect-linux-metadata) if the disk must remain unchanged. [Select a physical drive](QUICKSTART.md#choose-a-real-drive) or explicitly [practise with a fictional drive](QUICKSTART.md#try-a-fictional-drive).

**Planning the replacement?** [Start at the queue](../TODO.md#next-action) · [Function and file map](ARCHITECTURE.md) · [New operator example](0.9.0/rc14/WORKSHOP.md#restart-interface). The guides below apply to delivered versions.

| Task | Guide |
| --- | --- |
| Download or manage the program | [Installation and rollback](INSTALLATION.md) |
| Prepare the station | [Station checklist](INSTALLATION.md#workshop-station-checklist) and [supported paths](SUPPORT_MATRIX.md) |
| Open the right interface | [Launcher](LAUNCHER.md) |
| Set order defaults, log level and output folders | [Preferences and policy](SETTINGS_AND_POLICY.md) |
| Choose Read, Write, Verify or Extended SMART | [Long operations](SURFACE.md) |
| Select a disk and review the plan | [Workshop procedure](WORKSHOP_PROCEDURE.md) |
| Handle a delay, pause, Skip or End | [During an order](RUN_RECOVERY.md) |
| Review the result and save evidence | [Reports](QUALIFICATION_REPORT.md) and [diagnostics](DIAGNOSTICS_AND_LIMITS.md) |
| Recover after an interruption | [Recovery](RECOVERY.md) |
| Understand what was tested | [Software evidence](PERFORMANCE.md) and [physical qualification](PHYSICAL_QUALIFICATION.md) |

## Engineering

[Application design](ARCHITECTURE.md) · [Implementation reference](../source/disktest/README.md) · [Release scope](ROADMAP.md) · [Work queue](../TODO.md) · [Change history](../CHANGELOG.md) · [Engineering record](WORK_0.9.0.md)

[Adaptive LSBLK](https://github.com/Julesc013/disktest/tree/dev/docs/alsblk) has its own distribution and support contract.
