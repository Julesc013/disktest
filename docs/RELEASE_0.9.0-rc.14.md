**Unpublished draft. No RC14 package is available for physical testing.** The current public launcher still selects the failed RC13 implementation. Do not use that installation to qualify a drive.

The new engine takes a drive selection through an editable order, a preview, per-operation approval checks, independent readback and a final health assessment. A request to read can still include destructive preparation or samples. Check the complete preview before approving any order. A stop or missing evidence can leave an order without a grade.

## What has been exercised

- Fictional HDD and SSD orders run through a temporary installation, with separate screen output, optional operator recording and private evidence. An exported report can be checked against the journal for its own session.
- The SAS HDD trial uses synthetic inventory and device replies with aligned reads, writes and flushes on disposable regular files. It checks for a changed attachment, new use or lost authority between approval and execution.
- Parallel terminal trials include competing orders, pause, resume and early end. Interrupted writes need a settled effect before another operation can proceed.

## Qualification boundary

All live station profiles are disabled. The profile, storage, exclusion and provider requirements in the [work plan](../TODO.md#implementation-and-verification) remain open. The [engineering record](WORK_0.9.0.md) identifies the exact inputs and limits of each measurement. Final release notes must identify the reviewed runtime, supported combinations, exclusions, installation steps and verified assets before publication.
