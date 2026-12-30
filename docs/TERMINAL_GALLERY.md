# Terminal text evidence

## RC25 partial order

[Debian guest at 8dee2f82](https://github.com/Julesc013/disktest/actions/runs/52812619432/job/163477981119). The first long Skip deferred the remainder. The second omitted it. This is the durable assessment from the 160 MiB virtual device with terminal effects removed. The unconfirmed interval is still outstanding even though the sample and temporary filesystem checks succeeded. This run preceded the supplementary SCSI query.

```text
Assessment
  Sample       (83886080, 83951616)   verified
  Layout       GPT verified   ext4 verified   removal verified
  Long read   50,331,648 / 167,772,160 bytes
  Outstanding  [50,331,648, 167,772,160) bytes
  Drive        PASS
  Limited coverage — 117,440,512 long bytes outstanding
  Warning — initial health and controller data unavailable
  Warning — return health and controller data unavailable
  Warning — final health and controller data unavailable
  Order        Incomplete
```

The grade only describes the available functional evidence. The test did not complete a full read. No SMART conclusion follows from this output.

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
