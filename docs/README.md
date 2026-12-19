# DiskTest guides

**RC14 has an [offline model](https://github.com/Julesc013/disktest/blob/dev/rc14/README.md).** Start with the [implementation handoff](0.9.0/rc14/HANDOFF.md) and [active queue](../TODO.md). The guides below describe the existing runtime. [RC13 failed qualification](0.9.0/rc13/receipts/archive-f57a36cc/README.md) and is retained for simulation and comparison only.

Start with [Try DiskTest](QUICKSTART.md) for a demonstration on a fictional drive. A real test can erase data. Use the instructions shipped with the version you run.

## Using DiskTest

| What you want to do | Where to start |
| --- | --- |
| Choose a download or practise without a drive | [Quick start](QUICKSTART.md) |
| Install, update, relocate or remove the command | [Installation](INSTALLATION.md) |
| Check a Linux host, storage protocol or native tool | [Support matrix](SUPPORT_MATRIX.md) |
| Review work orders and run several jobs | [Workshop procedure](WORKSHOP_PROCEDURE.md) |
| Change a default, select a log level or read the switches | [Settings and policy](SETTINGS_AND_POLICY.md) |
| Understand diagnostic limits and evidence | [Diagnostics](DIAGNOSTICS_AND_LIMITS.md) |
| Handle a pause, a lost connection or a partial read | [Run recovery](RUN_RECOVERY.md) |
| Check a result, inspect an earlier job or reconcile a batch | [Reports and job history](QUALIFICATION_REPORT.md) |

**Reading a result.** Confirm the target and the final decision together. A simulated target is fictional. Progress, a diagnostic health summary and a completed read are individual pieces of evidence. For a real job, retain the decision, the complete history and its matching journals. See [how to keep a long job together](QUALIFICATION_REPORT.md#keeping-a-long-job-together).

## Maintaining the project

| Question | Reference |
| --- | --- |
| How do I build and test a change? | [Contributing](../CONTRIBUTING.md) and [source map](ARCHITECTURE.md) |
| Which release work remains? | [Current checklist](../TODO.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md) |
| Which behavior is required? | [RC14 design](0.9.0/rc14/README.md) · [Intended procedure](0.9.0/rc14/PROCEDURE.md) · [Archived controls](SURFACE.md) |
| How do I preserve older cases? | [Test map](0.9.0/rc13/TRACEABILITY.csv) · [Evidence protocol](0.9.0/rc13/ACCEPTANCE.md) · [Field findings](0.9.0/rc13/FIELD-REVIEW.md) |
| Where did the last verified change land? | [Development checkpoint](WORK_0.9.0.md) |
| What counts as a supported release? | [Roadmap](ROADMAP.md), [physical qualification](PHYSICAL_QUALIFICATION.md) and [stable acceptance](0.9.0/STABLE-ACCEPTANCE.md) |
| How can I reproduce the screen or timing checks? | [Terminal evidence](TERMINAL_GALLERY.md) and [performance](PERFORMANCE.md) |
| Where are past releases recorded? | [History](HISTORY.md) and [changelog](../CHANGELOG.md) |

The numbered release notes and dated reviews preserve decisions about specific revisions. Follow the current checklist for outstanding work. Keep private workshop logs, serial numbers and work orders out of public reports.
