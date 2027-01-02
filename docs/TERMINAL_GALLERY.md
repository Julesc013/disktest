# Terminal text evidence

## RC28 picker and retained result

The real [picker formatter](../source/disktest/picker.py) rendered these fictional devices. H reveals the system disk with a dash. The formatter reserves the last terminal cell. The saved test log uses 80 columns independently of this display.

### 60 terminal columns

```text
Select drive   3 shown   0 hidden
 #  Device    Capacity  Media  Use        Host  Link
>1  sd1       2.1 MB    HDD    Unmounted  SAS   SCSI
 2  sd2       2.1 MB    HDD    Unmounted  SAS   SCSI
 -  sda       2.1 MB    HDD    System     SAS   SCSI
sd1  2,097,664 bytes (2.1 MB)  DEMO-42
↑↓ Move   H Hidden   R Refresh   Q Quit   # or name
Device >
```

### 80 terminal columns

```text
Select drive   3 shown   0 hidden
 #  Device    Capacity  Media  Use        Model   Host  Controller Place  Link
>1  sd1       2.1 MB    HDD    Unmounted  Example SAS   —          —      SCSI
 2  sd2       2.1 MB    HDD    Unmounted  Example SAS   —          —      SCSI
 -  sda       2.1 MB    HDD    System     Example SAS   —          —      SCSI
sd1  2,097,664 bytes (2.1 MB)  DEMO-42
↑↓ Move   H Hidden   R Refresh   Q Quit   # or name
Device >
```

### 100 terminal columns

```text
Select drive   3 shown   0 hidden
 #  Device    Capacity  Media     Use         Model   Host  Controller   Place   Link  Rate
>1  sd1       2.1 MB    HDD       Unmounted   Example SAS   —            —       SCSI  —
 2  sd2       2.1 MB    HDD       Unmounted   Example SAS   —            —       SCSI  —
 -  sda       2.1 MB    HDD       System      Example SAS   —            —       SCSI  —
sd1  2,097,664 bytes (2.1 MB)  DEMO-42
↑↓ Move   H Hidden   R Refresh   Q Quit   # or name
Device >
```

### 120 terminal columns

```text
Select drive   3 shown   0 hidden
 #  Device    Capacity  Media     Use         Model        Serial      Host  Controller   Place   Link  Rate
>1  sd1       2.1 MB    HDD       Unmounted   Example      DEMO-42     SAS   —            —       SCSI  —
 2  sd2       2.1 MB    HDD       Unmounted   Example      DEMO-42     SAS   —            —       SCSI  —
 -  sda       2.1 MB    HDD       System      Example      DEMO-42     SAS   —            —       SCSI  —
sd1  2,097,664 bytes (2.1 MB)  DEMO-42
↑↓ Move   H Hidden   R Refresh   Q Quit   # or name
Device >
```

### 160 terminal columns

```text
Select drive   3 shown   0 hidden
 #  Device       Capacity  Media     Sector Use                Model        Serial      ID                   Host    Controller   Place      Link  Rate
>1  sd1          2.1 MB    HDD       512    Unmounted          Example      DEMO-42     test                 SAS     —            —          SCSI  —
 2  sd2          2.1 MB    HDD       512    Unmounted          Example      DEMO-42     test                 SAS     —            —          SCSI  —
 -  sda          2.1 MB    HDD       512    System             Example      DEMO-42     test                 SAS     —            —          SCSI  —
sd1  2,097,664 bytes (2.1 MB)  DEMO-42
↑↓ Move   H Hidden   R Refresh   Q Quit   # or name
Device >
```

### 200 terminal columns

```text
Select drive   3 shown   0 hidden
 #  Device       Capacity  Media     Sector Use                Model                        Serial                 ID                                Host    Controller   Place      Link  Rate
>1  sd1          2.1 MB    HDD       512    Unmounted          Example                      DEMO-42                test                              SAS     —            —          SCSI  —
 2  sd2          2.1 MB    HDD       512    Unmounted          Example                      DEMO-42                test                              SAS     —            —          SCSI  —
 -  sda          2.1 MB    HDD       512    System             Example                      DEMO-42                test                              SAS     —            —          SCSI  —
sd1  2,097,664 bytes (2.1 MB)  DEMO-42
↑↓ Move   H Hidden   R Refresh   Q Quit   # or name
Device >
```

### Retained transcript

A [disposable file order](../tests/engine/bench.py) reaches this result with actual sample I/O and a long zero write. The small file excludes layout work. The Linux guest checks full GPT and ext4 operations on larger emulated devices.

```text
Assessment
  Sample       (1048576, 1114112)   verified
  Layout       Not applicable — below 128 MiB for GPT and ext4
  Long zero   2,097,664 / 2,097,664 bytes
  Order        Complete
  Drive        PASS
```

## RC26 file-backed assessment

From `Bench().run(["fictional"])` in [the controlled bench](../tests/engine/bench.py) on [2ab0c42f](https://github.com/Julesc013/disktest/commit/2ab0c42f7bf1c2678777e18d12eb69377fbfe5f0). This small regular file is below the temporary GPT threshold. Device observations and health are fictional. The sample, GNU dd and targeted flush run against the temporary file. The following consecutive lines precede the private session path.

```text
  Persisted   2,097,664 of 2,097,664 bytes

Final health

Assessment
  Sample       (1048576, 1114112)   verified
  Long zero   2,097,664 / 2,097,664 bytes
  Drive        PASS
  Order        Complete
```

A complete Zero records the returned write and flush. It makes no claim of a second full read or physical sanitisation. Compare with the intentionally incomplete order below.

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
