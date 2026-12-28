# DiskTest guides

Start with [DiskTest 0.9 RC14](../README.md). The guided rehearsal uses a disposable file. **A managed order can erase data even when you choose Read.** Check the target, sample writes, correction allowance and final state before approval. Review the [software qualification](0.9.0/QUALIFICATION-STATUS.md) and [release history](https://github.com/Julesc013/disktest/releases) before planning a physical trial.

## Using DiskTest

| Task | Current guide |
| --- | --- |
| Start an order on a fictional drive | [Guided and scripted examples](../README.md#try-it-without-a-drive) |
| Check a device without starting a test | [Metadata discovery](../README.md#inspect-linux-metadata) |
| Choose a distribution or check a managed upgrade | [Four formats](../source/disktest/README.md#check-the-four-delivery-formats) and [installation checks](../source/disktest/README.md#check-a-managed-upgrade) |
| Check whether a station or drive is eligible | [Station requirements](../source/disktest/README.md#dedicated-workshop-entry) and [transport limits](0.9.0/rc14/PROCEDURE.md#current-direct-sas-development-route) |
| Choose order defaults and destinations | [Settings and private output](../source/disktest/README.md#settings-and-private-output) |
| Pause, finish early or investigate an interruption | [Controls](../source/disktest/README.md#guided-controls) and [interrupted orders](../source/disktest/README.md#recover-an-interrupted-direct-sas-write-or-self-test) |
| Check a saved result | [Report verification](../source/disktest/README.md#keep-and-verify-an-offline-record) and [diagnostics](../source/disktest/README.md#scrolling-console-and-automatic-diagnostics) |

Read the drive grade and the completed work together. A sample-based PASS can accompany an incomplete surface operation. Keep the original journal and the matching report. A progress indicator alone cannot establish which bytes were confirmed.

## Earlier versions

The older operating guides below describe earlier releases, including [RC13](0.9.0/rc13/receipts/archive-f57a36cc/README.md), which failed qualification. Use these references only to interpret those versions. Their commands, settings and grades can differ from RC14.

<details>
<summary>Earlier commands and operating guides</summary>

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

</details>

## Maintaining the project

| Question | Reference |
| --- | --- |
| How do I build and test a change? | [Contributing](../CONTRIBUTING.md) and [RC14 engine](0.9.0/rc14/ENGINE.md) |
| Which release work remains? | [Current checklist](../TODO.md) and [qualification status](0.9.0/QUALIFICATION-STATUS.md) |
| Which behavior is required? | [RC14 design](0.9.0/rc14/README.md) · [Intended procedure](0.9.0/rc14/PROCEDURE.md) · [Archived controls](SURFACE.md) |
| How do I preserve older cases? | [Test map](0.9.0/rc14/TRACEABILITY.csv) · [Evidence protocol](0.9.0/rc13/ACCEPTANCE.md) · [Field findings](0.9.0/rc13/FIELD-REVIEW.md) |
| What changed and how was it checked? | [Changelog](../CHANGELOG.md) and [engineering record](WORK_0.9.0.md) |
| What counts as a supported release? | [Roadmap](ROADMAP.md), [physical qualification](PHYSICAL_QUALIFICATION.md) and [stable acceptance](0.9.0/STABLE-ACCEPTANCE.md) |
| How can I reproduce the screen or timing checks? | [Terminal evidence](TERMINAL_GALLERY.md) and [measurements](0.9.0/rc14/BENCH.md) |
| Where are past releases recorded? | [History](HISTORY.md) and [release scope](ROADMAP.md) |

The numbered release notes and dated reviews preserve decisions about specific revisions. Follow the current checklist for outstanding work. Keep private workshop logs, serial numbers and work orders out of public reports.
