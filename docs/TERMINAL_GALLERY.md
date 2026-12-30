# Terminal text evidence

## RC24 partial order

[Actual synthetic guest, 311b582f](https://github.com/Julesc013/disktest/actions/runs/52770662441/job/163334293477). The technician deferred and then omitted the remaining long read. These durable assessment lines omit console timestamps, ANSI style and carriage-return spacing. They illustrate a partial order on a 160 MiB file-backed SCSI device with no usable telemetry.

```text
Assessment
  Long read   54,525,952 / 167,772,160 bytes
  Sample       (83886080, 83951616)   verified
  Drive        PASS
  Limited coverage — 113,246,208 long bytes outstanding
  Warning — initial health and controller data unavailable
  Warning — return health and controller data unavailable
  Warning — final health and controller data unavailable
  Order        Incomplete
```

Compare the separate coverage, health and order statements. See [the assessment rules](RUN_RECOVERY.md#assessment) and [the current test](../tests/engine/guest/exercise.py).

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/TERMINAL_GALLERY.md)
