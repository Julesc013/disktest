# DiskTest workshop interface

[Start](README.md) · [Execution design](ENGINE.md) · [Measured RC13 baseline](BASELINE.md) · [Acceptance](ACCEPTANCE.md)

## Restart interface

**30 December 2026 · W14-02/05/06 · A24–A28.** This is the proposed interaction for the [new procedure](PROCEDURE.md#restart-procedure). The [queue](../../../TODO.md#next-action) records implementation status. The earlier design below applies to its named generation. The following examples use fictional identifiers and demonstrate intent only.

### First usable release

**RC28 entry.** A bare name, absolute device path or `--device` bypasses the list. No name opens the [inline table](#later-table) where supported. Small or redirected terminals and discovery failure use one name prompt. Ctrl+C before Start cancels. H never authorises effects.

```text
Device > sdb

/dev/sdb     Example HDD     2 TB     serial DEMO-42     SAS
Health       Initial evidence available
In use       /media/bench/DATA

Quality Order > QO123456
Order brand [Example] >
  Test log   /var/log/disktest/session-example/order.log
Save test log [Y/n] >

This will erase DEMO-42 on /dev/sdb
  Unmount /media/bench/DATA
  Write and check the listed sample ranges
  Create GPT and one partition, format ext4 and mount privately
  Write a known file, flush, unmount, mount again and compare
  Unmount and remove ext4 signatures, partition and GPT
  Write zeros to all 2,000,000,000,000 bytes and flush
  Check the final layout and health

Unmount the listed volume and erase DEMO-42 on /dev/sdb? Start [y/N] >
```

The fictional preview above abbreviates the sample and layout steps. Request one explicit default-No Start. An information-only observation has no unmount prompt. A real preview must display actual sample addresses, all planned layout changes and specific return state. Include job details, device identity, cost in bytes, risks, omissions and any unmounts on the one review. Allow correction before Start. Keep a clearly labelled read-only choice separate from a Read order containing destructive samples. An inspection of a protected device can end with `This disk backs /home. Inspection only.` A failed request should fit in one meaningful line such as `Cannot unmount /media/bench/DATA — busy. Close the files there and retry preparation.` No invented remedy for an unknown cause.

If relevant health methods are exhausted, show a compact summary and `Continue without usable health [y/N]`. At that point show any applicable workshop restrictions together. Offer correction, an explicitly permitted recorded override, another device or Stop. Another device starts fresh. A mandatory protection never offers Continue. See the [decision table](PROCEDURE.md#the-decision-before-testing).

### During the order

Keep reading the terminal in the parent. Ctrl+C shows the target, current operation, confirmed/expected bytes, pending retry or reason for waiting, provisional assessment and effects still open. Resume, Skip and End are plain words with a short key each. Use `Skip long read — return after health` for the first long Skip. On the resumed step use `Skip remaining long read for this order`. Adjust the operation name for Write or Verify. Suppress Skip where unavailable and say why if requested. End is labelled `End testing and assess`. Foreground controls do not imply the kernel has already stopped I/O. Show `Stopping — waiting for current write` until settlement is known. Display final evidence and leave it visible. Quitting is a separate explicit action.

Example of an early assessment when no telemetry is available. Use one grade, a plain warning and the evidence actually obtained.

```text
Order        INCOMPLETE
Outstanding  [0, 2,000,000,000,000) long read bytes
Drive        PASS · limited coverage
Sample       Verified write and readback
Health       Warning · no usable health or controller counters
             Initial and final collection attempted
             Operator chose to continue. Firmware condition unknown.
```

If only some critical values are absent, list them in the warning. If only optional details are missing, use a note. See the [paired examples](ACCEPTANCE.md#independent-grading-examples).

### Improve the existing screen first

**RC27 · B04–06 and B12.** Keep one input line and one transcript. Show the selected device, unit, capacity, medium, actual attachment when known, protocol, current use and named blockers together. Read-only inspection stays available. Resolve required privileges and tools before asking for an order. Show E or Edit explicitly alongside default No and Yes. Unknown input repeats the prompt without silently declining or approving. Show changed facts before a fresh Start.

Keep a blank line between inspection, review, execution and result. Within a group, align the labels and put long values on an indented continuation line. Never truncate the identity or release list to fit a column. On narrow or plain output use stacked lines. Reuse the existing palette for headings, action, success, warning and error. Every status has a text label. Keep terminal history, never redraw the entire transcript, and keep real output available after Ctrl+C.

Show the active step and last confirmed byte during a stall. Distinguish an in-flight wait from repeated failure at the same offset. The result independently names drive evidence, long coverage, cleanup, order completion and evidence delivery. Display the real diagnostic directory at entry and close. Explain when it is missing. A failed test log export must remain visible even after a favourable assessment.

**RC27 accessibility proposal.** Start with output fields that technicians have asked to vary. Consider timestamps, command detail and progress styling separately. Keep one default rendering and a plain fallback. Validate settings and expose their source. No option can suppress the destructive warning, identity, mounts, missing evidence, coverage, adverse finding or delivery error. Test narrow widths, no colour, redirection, wide characters, control characters and interruption. Keep separate renderers or named verbosity modes out until a real need appears.

### One test transcript

Every operation sends one ordered record to `output.py`. Share the durable facts. Reformat the final picker window from the same snapshot, without rescanning. Wrap test log lines at 80 display cells and preserve full identity outside the table. A saved file can be printed or read to reconstruct the decisions, commands, results, assessment and limitations without access to the private diagnostic log. There is no second wording, hidden file-only command list or verbosity branch. The terminal can add colour, the selection surface and a transient progress row. Keep the final menu in scrollback. The test log includes the final picker window once, including any revealed entries in that window and full explanations for restricted or mounted rows. Omit intermediate navigation and progress frames. Compare observations and decisions independently of line wrapping and colour.

| Item | Initial behaviour | Later change belongs in |
| --- | --- | --- |
| Sections | Blank line before each new phase, short bold headings and consistent indentation. Align labels within that group. Use text for every status. | One renderer and a small palette in `output.py`. |
| Actions | Announce each operation. For every launched command display the actual quoted argument vector before launch and its outcome after settlement. Make the source and target of redirected streams explicit. Show meaningful stdin such as the planned partition layout. Wrap for display without truncating arguments. | One format function. Never execute the printed string. |
| Native calls | Identify file creation, bytes written, flush, close, comparison and other meaningful in-process effects by name. | Render events from the real operation. Never invent shell commands to make an internal action look like a subprocess. |
| Results | Keep useful values, units, counts, exit or signal, significant output, actual error and next action. Summarise bulky structured output identically on the screen and in the test log. | Common field choices. A detailed private record preserves the original response. |
| Progress | Forward `dd status=progress` to a transient terminal row. Final, interrupted and failed counts become ordinary transcript lines. | Keep a single reader of stderr. Progress must never establish completion. |
| Test log export | One detail level. No timestamps by default. When enabled after inspection, replay the early durable lines once and continue in sequence. Include answers and revisions with the same redactions as the screen. | Future independent field settings may change each destination. No settings engine now. |
| Debug | Private from startup with configurable off-target location. Record ordered timestamps, phase, identity, exact arguments, native status, diagnostic bodies, errors and reasons. Keep raw media, secrets and unrelated private content out. | Debug completeness is independent of the display. A test log failure cannot erase the screen result. |

**First palette.** Bold headings, restrained cyan for the current action, green for verified success, amber for warnings or deliberate omissions and red for errors. Disable decoration on redirection, dumb terminals or a nonempty `NO_COLOR`. Keep words and numbers meaningful in monochrome. Escape control bytes in external text and never clear history. No terminal control sequences in either saved file. A narrow terminal may wrap visually. It must retain all logical lines and restore the cursor and input state after interruption.

### What an operator should see

Proposed transcript for a successful disposable run. This example has not run. The names are symbolic. The command names are candidates pending isolation checks. A real session must substitute the exact tools, flags, target and counts it used. Treat it as a display example only.

```text
Temporary layout
  Create GPT and one partition
    $ sfdisk --no-tell-kernel … <approved disk>
    Input    GPT, one aligned partition, approved range
    OK       On-disk layout verified
    $ blockdev --rereadpt <approved disk>
    OK       Kernel partition matches expected parent and range

Ext4 file test
  Create ext4
    $ mkfs.ext4 -E nodiscard <verified partition>
    OK       Filesystem identity recorded

  Mount for writing
    $ mount -t ext4 -o nodiscard … <verified partition> <private directory>
    OK       Mount source verified

  Write known file
    write    1,048,576 of 1,048,576 bytes
    fsync    File complete
    fsync    Directory complete
    close    File closed

  Unmount and mount again
    $ umount <private directory>
    OK       First mount released
    $ mount -t ext4 -o nodiscard … <verified partition> <private directory>
    OK       Same filesystem, new mount

  Compare known file
    read     1,048,576 bytes
    compare  All bytes match
    $ umount <private directory>
    OK       Mount released

Remove temporary layout
  Check ownership and current use
    OK       Same child, unmounted, no outstanding writer

  Remove filesystem signature
    $ wipefs --no-act … <verified partition>
    Found    Expected ext4 signature
    clear    Approved signature bytes on this child
    check    Persisted and verified

  Remove partition and table
    $ sfdisk --no-tell-kernel --delete … <approved disk> <owned slot>
    OK       Entry gone from both copies
    clear    Both GPT headers, both entry arrays and protective MBR
    check    Persisted and read back all approved ranges
    $ blockdev --rereadpt <approved disk>
    OK       Child absent from kernel view
    $ wipefs --no-act … <approved disk>
    OK       No remaining table signature
```

Each cleanup command also gets an actual argument line and a result. Keep a failed substep on screen before describing its consequence. No global “exercising filesystem” placeholder. Test redirected output, resizing, a log enabled late, a command failure mid-line, disk-full export, broken terminal pipe and loss of a required private record. A failed required evidence destination blocks new changes that would be unrecorded. Settle existing effects first.

### Later table

**RC28 · B15.** Start with the table on a capable interactive terminal if no device was supplied. Do this for `--inspect` too, preserving that intent. A positional name or `--device` bypasses inventory entirely. Keep the direct line prompt for redirected input, inadequate terminal capability or geometry, discovery failure and explicit text entry. Distinguish a plain terminal from a colourless one. Capable monochrome terminals retain navigation.

One read-only snapshot serves a view. Display resolution, eligibility and authority are independent. Group aliases and children by verified unit. A device hidden for convenience stays directly addressable. Kernel names and reported command sets alone cannot establish physical attachment.

| Rank | Connection | Visibility |
| --- | --- | --- |
| 1 | SAS HBA, including SAS, SCSI, ATA, SATA, PATA or converted media on that adapter | Normal |
| 2 | Separate conventional SCSI HBA | Normal |
| 3 | Fibre Channel | Inspect only while ownership is unresolved |
| 4 | Motherboard or other direct ATA, SATA, PATA and IDE | Normal |
| 5 | Direct NVMe namespaces | Normal |
| 6 | iSCSI | Inspect only while ownership is unresolved |
| 7 | MMC and other directly attached flash | Normal |
| 8 | USB including bridges carrying SCSI, SATA or NVMe | Last normal group |
| 9 | Other, virtual and unknown | Hidden until H |

Classify by actual host attachment. A USB bridge stays USB. A SCSI command set on FC, iSCSI or USB cannot promote it to a SCSI HBA. A SAS expander does not demote a SATA disk attached via SAS. Where evidence is genuinely ambiguous, show it in the last group with the observed information.

**H shows everything observed.** The default view omits current root, home, boot, EFI, bootloader, active swap and ambiguous protected storage, including their members. H appends additional candidates, then unnumbered inspection-only entries with their reasons. Include all known paths, partitions, aliases, mappings and members as context under their units. Keep unresolved objects visible under H even if grouping fails. No extra test number for a second path. No automatic swap changes, self-test, policy bypass or Start for protected units. An old OS, inactive swap signature or former EFI partition alone confers no active role. Hide all mounted disks by default. H appends ordinary data mounts with a choice. Name the mounts before one default-No Start. See [protection](PROCEDURE.md#system-backing-and-mounted-data).

**Numbers and navigation.** Assign consecutive choices 1 through N to the initial selectable rows. There is no gap for an empty bay. H appends selectable hidden rows with further numbers and shows inspection-only rows without a test number. Existing numbers survive H, and a hidden number cannot silently select a different disk. Keep a separate port or bay column. Refresh produces a fresh snapshot and clears partial input. Invalidate removed or replaced choices and recheck identity before approval. Down from Refresh selects the first numbered drive, or the first inspection row if there are no numbers. Up reaches earlier inspection rows. Support multi-digit numbers, exact names, arrows, Back and Enter. With an empty token, Left returns to Refresh and Right moves to the last visible row. Neither commits. H alone toggles extras. During text editing arrows belong to the text field. Accepting a choice is never Start.

### First implementation slice

1. **Keep a way in.** No opt-in switch. If both streams support interaction and neither device argument exists, open the table. Always allow direct entry. When scanning fails give the reason and the plain `Device >` route. Stop on EOF. Setup, help and version never enter selection. `C Change drive` (A remains an alias) at pre-Start review abandons the draft, closes its session, then takes this same route without the old device. Preserve launch options, including inspection intent. No batch, queue or concurrent order management.
2. **Observe once.** Use one local, read-only snapshot of whole devices, topology and relevant current use. Build the mount, boot and swap view once per explicit refresh. Use specific columns if querying [lsblk](https://man7.org/linux/man-pages/man8/lsblk.8.html). Keep [sysfs](https://docs.kernel.org/admin-guide/sysfs-rules.html) reads scoped to necessary facts. Never request every drive's SMART data or run a process scan per row. A failure on one peer must not remove established independent rows. If system exclusion cannot be established, place affected observations under H as inspection only and explain the missing fact.
3. **Show facts.** Display number, kernel name, attachment, known location, model, size and mount or restriction. Show enough serial information to distinguish identical units, with full identity at review. Use a second line when narrow. Avoid invented states like “Ready” before a target has been checked. A visible disk may still have an active writer or another blocker at intake. An empty list distinguishes no observations, protected or hidden members and a failed observation. Keep protected path details out of the default view.
4. **Choose.** Initially focus Refresh. Enter refreshes. Down selects the first numbered row. Up and Down move, digits accumulate until Enter, Backspace corrects, H toggles the extra group, R refreshes and Q leaves. Do not accept 1 before the operator can type 10 or 16. Allow inspection by focusing an unnumbered row and pressing Enter. Accept an exact name through the same resolver. Reserve single-key shortcuts for an empty token. Provide explicit text entry for names beginning with a shortcut. Reject an invalid, stale or concealed number. Toggling off the focused hidden group clears that focus. Refresh clears pending input. Empty input never selects a disk by accident.
5. **Bind to one observation.** Retain the reference, device number, disk sequence, size and available stable ID. On selection compare to a fresh resolve. Refuse substitution on removal, new generation, changed identity, size or unresolved ambiguity. Discard that choice and explain how to refresh. Always perform fresh target-specific use, health, rules, owner and Start checks. The snapshot never carries consent.
6. **Add arrows after number parity.** Use a terminal-only context that saves the original attributes and restores them on every normal or exceptional exit. Consume arrows split across reads. Bound incomplete sequences. Ignore unsupported keys and reject pasted multi-action input. Do not carry queued keystrokes through to review. Avoid mixing byte reads and buffered line input on the same prompt. Restore before ordinary prompts and running-order controls. Use line selection on a plain terminal and keep redirected named-device commands unchanged. Preserve scrollback without alternate-screen switching.

Illustrative rows for one controller with empty bays, using fictional names. This is a design example, not output from RC26.

```text
Select a drive
  #  Device    Connection    Bay   Model           Size   Use
  1  sdb       SAS HBA 1       1   EXAMPLE-A       2 TB   Unmounted
  2  sdc       SAS HBA 1       4   EXAMPLE-B       2 TB   /media/qa
  3  sdd       SAS HBA 1      16   EXAMPLE-C       4 TB   Unmounted
  4  nvme1n1   NVMe            -   EXAMPLE-D       1 TB   Unmounted
  5  sde       USB             -   EXAMPLE-E      32 GB   Unmounted

Number or name   ↑ ↓ move   H hidden   R refresh   Q quit
Select [Refresh] >
```

### One inline surface

Keep just the last rendered lines. Compare with the next frame and send one buffered patch to the normal screen. Move relative to the last owned row. Overwrite changed rows and erase only their unused suffixes. Append newlines for growth. When collapsing, blank only vacated menu rows and move back to the prompt. Never switch screen, erase scrollback, home the cursor or clear the terminal. On acceptance, cancellation or EOF restore the terminal and advance beyond the last displayed menu. Do not erase it.

Use only the header, current rows, controls and input. No reserved empty menu canvas. On overflow use a bounded view with the visible range, or fall back to numbered lines. Leave wheel and terminal scrollback keys alone. Normal new output at the bottom can advance scrollback once as it grows. Shrinking and re-expanding to a previous height must not keep advancing it. Never claim that an arbitrarily tall list fits without scrolling. Keep the last cell unused to avoid auto-wrap. H reveals extras immediately. If the extra rows cannot fit, show their window and keep existing numbers. If that would hide the current focus, reset to Refresh or the first extra with an explicit focus marker. Never accept a hidden selection. Use display cells, escaped controls and safe clipping for transient fields. At review show complete values. If resize or unrelated output invalidates the cursor anchor, finish the old surface and fall back to line input without cursor travel over unknown text.

**Selection and status.** Bold reverse video plus a marker indicates focus. Use amber for mounted data and incomplete work, subdued readable text with an explicit Inspect reason for protected rows, green for confirmed success and red for failures. The same words and markers work without colour. Show one final selected device line, full identity, inspection result and review. Print order completion and outstanding bytes ahead of the drive grade. A drive PASS on incomplete coverage must say limited coverage on that line. Keep explicit health gaps and delivery errors.

**Progress.** Reuse the single progress reader and line owner. Distinguish a live estimate from settled bytes. Test a 250 ms minimum interval between live progress paints. Read the pipes continuously and keep the latest estimate for status. Suppress duplicate frames. Never rate-limit keys, errors, commands, return status or settled results. If a fragment splits a line, wait for a complete value. On interruption display settling until the helper exits, the offset is checked and any required scoped flush returns. Finish the line with the actual disposition and count, or state unconfirmed. Keep this line in scrollback and persist it once per concluded attempt. Show exact ranges and remaining work in the receipt. A failed attempt remains visible across retries. Give durable diagnostics their own lines. Retain complete native detail in debug. On narrow, redirected or uncertain output emit ordinary durable lines only.

The [synthetic study](../../../tools/measure/picker.py) checks a subset with ASCII labels and fixed geometry. See [measurements and limits](../../WORK_0.9.0.md#1-january-2027--inline-picker-and-command-review). It has no access to the target and grants no authority. Test input, real projection, resize and delivery separately before moving any rendering into the product.

### Inline procedure review

**RC27.** Share a terminal input context, key reader and owned-line patcher with the picker. Keep one draft, one resolver and one approved plan. The caller interprets each key. Do not turn the control loop, signal handler or renderer into a procedure engine.

| Focus | Available action | Evidence kept |
| --- | --- | --- |
| Order reference, brand | Enter edits the value in place. Escape cancels that edit. | Final values and accepted revisions with applicable restrictions |
| Test log | Left or Right toggles export | Export disposition and delivery |
| Long operation | Left or Right selects Read or Zero explicitly | Complete new plan, range and destructive consequences |
| Sample, GPT, ext4, removal, retry, health | Show scope and applicability, no pretend options | Ordered obligations, skipped work and consequences |
| Start | Type Y then Enter on the default-No row for this revision | Target identity, mounts, erasure, exact scope and one explicit response |

Up and Down move across editable choices. Keep fixed operations visible in execution order. Show C Change drive and a clear route to Start. No choice, arrow, auto-repeat, paste, previous answer or stale line can approve. Invalidate old confirmation, exception and missing-health decisions after a relevant change. Recheck rules, identity, use and authority. Print the accepted plan once before effects. A decline or cancellation also leaves a durable decision. In the plain route keep the existing one-question Start. Edit only when requested. An unchanged order earns no extra wizard.

**Size and style.** Lead with exact grouped bytes and add a rounded magnitude. Use decimal storage (2,000,000,000,000 B · 2 TB), binary memory and fixed test buffers (1,048,576 B · 1 MiB). In a narrow column put the magnitude first and show both on the focus line. Keep exact half-open bounds, independent of rounding. Show the same settled values in the log. Colour is decoration. Label errors, incomplete coverage and missing health in words. Compare a compact view, aligned workshop view, spacious step view and unstyled output using one order. Select one default after review. No four runtime renderers.

**Log contract.** RC27 buffers early debug events until the destination is checked. It writes plain session-local `debug.jsonl` and optional `order.log`. Keep the active journal readable and the live terminal intact. Exclude navigation noise, paints and ticks from both durable narratives. Keep attempts, commands, changed selections, signals, elapsed times, retained diagnostics, verified scope, grade and delivery distinct. Show where the files landed or which evidence is missing. Consider a separate optional export of closed sessions only. Verify a compressed copy by reading it back, preserve originals on error and avoid per-event compression.

### SAS connector order

**Goal.** A fully populated, mapped four-connector, four-lane-per-connector HBA should yield choices 1 through 16 in the technician's physical order. A four-connector controller does not by itself establish the cabling, lane order or operator viewpoint.

1. Resolve each block object's sysfs ancestry and collect the stable controller identity if known, host attachment, local PHY associations, enclosure identity and reported bay or slot. Keep the source of each value. Ignore transient host numbering, the drive's remote PHY number and the disk serial for connector ordering.
2. Prefer an exact bench mapping if one exists. It maps controller plus physical topology to an operator-facing connector and lane or enclosure bay. It never maps a menu number to a device name or grants permission. Where a device is directly attached on one unambiguous local PHY, numeric PHY order is an inexpensive approximation. Where devices share an expander or wide port, use a verified enclosure and slot if present. Do not multiply a port index by four to invent bay numbers.
3. Use one comparable coordinate system per controller or enclosure group. Keep ambiguous rows after resolved positions. Reject duplicate or contradictory locations. If unavailable, fall back to controller path, numeric topology or natural kernel name with device ID as a final tie-break. Label observed `PHY`, `Slot` and confirmed `Bay` distinctly. No calibration question at selection. Missing metadata never blocks direct testing.
4. Group multiple HBAs by configured bench order when available, otherwise stable host path. Keep each controller's physical order independent. For example, occupied bays 1, 4 and 16 receive choices 1, 2 and 3. A verified map is optional and must be reviewed again after recabling or changing controllers. Keep adapters or map tooling out of the first procedure.

**Research.** The [Linux SAS transport](https://docs.kernel.org/driver-api/scsi.html) allows multiple PHYs on a port and automatically assigned port numbers. The [transport attributes](https://github.com/torvalds/linux/blob/master/drivers/scsi/scsi_transport_sas.c) expose optional remote bay information. [One mpt3sas implementation](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/6c8077ba0f5c1909be55d91ced7f534a3987b831/drivers/scsi/mpt3sas/mpt3sas_transport.c) derives the bay from a reported slot. [SES slot evidence](https://manpages.debian.org/trixie/sg3-utils/sg_ses.8.en.html) depends on supported enclosure data. The [9305-16i guide](https://docs.broadcom.com/doc/pub-005089) illustrates x4 connectors. None of these establishes the wiring of a particular bench.

## Earlier operator design through RC23

**Proposed design.** Keep one ordinary process per selected device. One invocation can close and reopen attempts on that drive for as long as it lives. There is no mandatory service, global UI, global SQLite write lock or global wait for unrelated activity.

## Dedicated station behaviour

The [operator guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#dedicated-workshop-entry) lists the available long steps and destructive samples. The managed command has one foreground device owner and an ordinary file process started before acquisition. The operator receives the selected report and diagnostics. The job ID identifies the separate administrative evidence. A saved directory setting cannot redirect that evidence.

Each exchange with the file process has one five-second deadline covering delivery and acknowledgement. An acknowledged file error affects that destination. A stalled or broken exchange retires the channel so a late acknowledgement cannot confirm another event. An unresponsive file child cannot hold the owner indefinitely at exit. A flow-stopped or disconnected display signals output loss. Settle owned work before closing. Never infer consent from a lost display.

## From startup to morning review

| Moment | What the operator sees or chooses | What is retained |
| --- | --- | --- |
| Start | Drive picker first, without dumping the output of lsblk. Refresh and settings are available. | Private diagnostics start before discovery on trusted host storage, using a session ID. No selected target or approval yet. |
| Select | A one-line row per device, positive number, actual node, transport and controller, HDD or SSD, capacity, sector format, model and serial. Details opens the full identifiers, layout, mount points and use reasons. | Immutable snapshot of the selection and stable identity. A refresh that changes numbering invalidates a pending number. |
| Inspect | Show readable identity, initial health, wear or hours, geometry, PI, layout and concerns. A clearly excluded choice explains the transfer. | Normalised intake facts, timestamps and diagnostic references. |
| Identify order | Enter accepts the optional order reference and suggested brand when unambiguous. Keep the order and observed maker distinct. | Preserve entered text, origin, normalised value, conflicts and any missing information. Never infer that the physical label was checked. |
| Recording | Show the configured level and directory in the preview. Use Change to override this run. | Retain private startup facts from the beginning. Start the optional test log with one header for the approved session, even when recording was enabled late. |
| Review | Print the actual procedure, required outcomes, alternatives, conditional writes, optional discard, expected end state, log destinations and changes from defaults. Start, change run settings, edit saved defaults, details or exit. | Record the preview before approval, changes and final approval boundary. Order entry alone never launches effects. |
| Run | One transient progress area per terminal. Coverage, rate, ETA, current extent, attempts and next useful action. | Checkpoints record confirmed progress. Repaints are disposable. |
| Ctrl+C | Current worker, status, settled and uncertain effects, per-objective table, cause and next wake time, recent evidence, retry counts and available actions. | One live panel. Repeated interrupts refresh it. Keep the same selected action. Explain workers or firmware still running. |
| End or complete | One summary with Result, Why and Next. Show actual tests, substituted proofs and unresolved work. Only applicable retry and exit actions. | Append the decision and evidence reference. A retry stays in the same session. A new process starts fresh with zero inherited authority or credit. |

### Picker rules

Resolve device, protocol and physical controller separately. Put all eligible disks on recognised SAS HBAs first, including SATA carried by the adapter. Then show other direct ATA, SCSI and IDE/PATA, NVMe, other local controllers and finally USB and slower bridges. A USB bridge takes precedence over the inner device protocol. Within a group use stable controller, identity, namespace and path information. Number from 1 without an eight-row limit. Keep aliases on one row and expire all choices on Refresh. Controller preference grants no additional access. In RC21 a unique number can nominate a drive immediately. For 1 beside 10–19, wait for another digit or Enter. The initial eligible row has focus when present. Down from Refresh returns to the first eligible drive. A nomination cannot approve an order.

Never put the OS disk, its backing members, partitions or aliases in the picker, including the hidden view. Suppress swap, active RAID, mapped mounts, evidence and log backing, raw consumers and uncertain-use devices from choices. On an incomplete view show a count of passive names, stage, reason and Refresh or Exit. Keep names private. On a complete view let Hidden explain the excluded categories. Show an individual non-system device and its mount point in read-only Details only if its separation from the system graph can be established. A USB automount between selection and Start invalidates eligibility. An inactive partition table alone is not a mount. Never silently unmount anything.

Separate physical identity from namespace, LUN and path identity. Multiple routes require proof of all participants and a supported custody method. Refuse a logical RAID export as evidence of testing a physical member. The separate metadata inventory may describe unsupported devices. Use consistent bytes, logical blocks, formats and unknowns at every width.

### Scrolling presentation after station recovery

- Keep one cursor order, Refresh, eligible rows in numbered order, Exit. With no eligible candidate the default is Refresh. With an eligible list the first row is initially focused. Down from Refresh points at row 1 when present. Up from row 1 returns to Refresh. Enter nominates or refreshes. A number, short name or full path must resolve against the same current snapshot. A hidden collision cannot make a prefix select an unintended drive. No cursor position can start a test.
- Keep one row per eligible drive whenever it fits. Align number, path, transport, capacity, model and serial in visible cells. Keep connection, controller, media, sector format, PI, layout and full identifiers readable in details and mandatory review. Use continuation lines for safety facts. A narrow terminal must never hide the distinction between otherwise identical disks. Align the colon-free field column, values, units and right-aligned magnitudes. Preserve whitespace in literal input and leading zeroes. No control sequences from model, serial, path or error strings.
- Reuse the existing roles after cell layout. Keep white editable input, contrasting selected row with a text pointer, bright headings, cyan fields, green confirmed progress or PASS, yellow warnings and red adverse results. Retain text for every meaning. Respect NO_COLOR, dumb and non-TTY output, restricted encodings and the operator's palette. Do not infer the user's colour settings from a photograph.
- Repaint only the owned draft or current progress row. Commit the last useful progress line before an interrupt, transition or settlement. Keep the last picker, refusal reason, cancellation and final summary in normal terminal history. Never clear the saved buffer, use an alternate screen or erase old output when leaving. Restore terminal input, cursor and paste handling on every exit. After resize remeasure before painting and avoid moving above the last owned area.
- Keep the shared typed observations and controls upstream of presentation. A renderer consumes an immutable event and current view settings. No renderer may rescan, fetch health, choose a target, start an effect, cancel work or recompute the outcome. Terminal and file filters run independently. Live panels are terminal only. Test logs receive ordered text, never cursor motions, progress animation or raw debug records.

| Level | Retained terminal output | Optional activity file |
| --- | --- | --- |
| None | Where supported, no rendering. Guided work still requires an explicit control channel. | No test log. Private diagnostics remain automatic. |
| Concise | Final approved plan, current progress, meaningful interruptions, warnings and recovery, final result, reason and next action. No discarded revisions. | Approved scope, material milestones, relevant problems and recovery, decision with actual coverage. |
| Normal | Concise plus identification, initial health, useful steps and results, current reason for waiting, recovery and final checks. | Normal observations and outcomes once each. Omit transient prompts and repaints. |
| Verbose | Normal plus choices, changed revisions, attempts, supported technical detail and explanations. | Same relevant supported detail, ordered by observation. Keep private machine evidence separate. |

### Interaction and files

- Start from a literal saved prefill. Use the same editable buffer for typing, single-line paste and cursor movement. Keep the default reference as text. Offer six-digit QO validation separately. Interpret a blank or unchanged field as omitted, required or a complete default according to the [saved entry rules](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#order-and-brand-defaults). Empty input cannot approve a target.
- Offer the observed maker only when unambiguous. Store the input origin independently of its spelling. Let a user start with an empty brand field and require a manual value, fall back to inventory, or accept an omitted order brand. Keep the observed maker for policy checks in every case.
- Use the reference, brand, model and serial followed by the full session ID for the shared stem of `.log.txt` and `.report.txt`. `ORDER` is the filename placeholder for an absent reference. Preserve leading zeroes and the distinction between a suggestion and a supplied brand. Sanitise components and create exclusively under the pinned directory. Pair by session even when eight unnamed orders close in reverse order.
- Give the private diagnostic its own session-qualified provisional name. Preserve the session ID when compressing a sealed diagnostic at close. The optional operator file and both views identify the same session. All destinations must remain off the whole target and its aliases.
- Screen and optional operator file each select **None, Concise, Normal or Verbose**. Default to Normal screen and None for the optional file. Follow [the location resolver](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/locations.py). Ordinary account logs and requested reports default to the home directory, with automatic diagnostics under `$XDG_STATE_HOME/disktest/logs` or `~/.local/state/disktest/logs`. Portable installs keep their own directories. The administrator path currently uses `/var/log/disktest` for diagnostics. Keep trusted system state and leases independent of user settings.
- Concise shows procedure, effects, findings, milestones and decision. Normal adds command and useful result summaries. Verbose includes supported native detail. Debug is automatic and machine-readable only. One shared formatter uses the selected level per sink. User-facing files stay text. Never dump the terminal buffer, duplicate credentials, or put terminal controls into the permanent log. Initial operator output is reconstructed from intake facts once. The private record contains the earlier timeline.
- With display None there is no terminal dependency in the engine. A guided session needs an explicit control channel. Headless execution requires fully specified order, target, scope, approval and a retrievable result or machine stream. Reject missing interactive requirements before starting. A closed optional terminal pipe cannot by itself turn a healthy drive into a failure.
- On a capable TTY use detected width, Unicode with measured cell widths, transient status and optional colour. Fall back to plain ASCII and sparse milestones for pipes, dumb terminals or poor encodings. Shorten the bar before removing rate or ETA. At 56 columns retain cycle, percentage, rate and ETA in both alphabets. Show unknown values honestly. Keep verified coverage distinct from a native worker's apparent progress. Recompute on resize.
- Separate persistent defaults, session overrides, objective settings and display controls. Changes to display can be live. Changes to method, scope, required proof or destination must show the difference and re-establish approval before new effects. Protect settings writes with a version and atomic replacement, detect concurrent edits and never store approval, active PIDs, target choices or completed work as preferences.

### Keyboard and approval contract

**Rehearsal, 24 December 2026.** The [guided run](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/workflow.py) and [settings command](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/settings.py) use the same [choice and draft controls](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/menu.py). The operator selects a fictional drive, edits the reference, accepts or changes the suggested brand and reviews one order. Choice rows wrap at option boundaries. An arrow or a recognised typed command changes the highlighted selection. Enter commits it. Changing the plan requires fresh approval. Discarded drafts and movement stay out of the test log. The [operator guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#settings-and-private-output) covers saved defaults. The table also specifies the intended installed behaviour.

| State | Fast path | Alternatives and boundaries |
| --- | --- | --- |
| Picker and inspection | Select a visible candidate once. Show identity, geometry, protection, detected use, available operations and restrictions. | Up or Down moves. Enter inspects only. Refresh invalidates stale numbering. Unsupported media retain safe details. No write to a guessed path. |
| Order | By default, Enter with a blank field or unchanged prefix records a missing reference when site policy permits. Display `ORDER` in the filename only. | Preserve leading zeroes. Preserve printable reference text. Under optional QO validation, invalid partial text stays editable. Use exclusive creation and a session suffix to distinguish collisions. A missing reference is never a fake valid Quality Order. |
| Brand | Show the observed maker or SMART suggestion with its origin. Enter accepts an unambiguous suggestion as a suggestion. | An explicit order brand remains independent evidence. Show conflicts. Ask only for facts that affect eligibility. No guess can remove an OEM, ownership or capability restriction. |
| Preview | One summary names target and identity, plan, destructive scope including samples and recovery, requirements, exclusions, logging and destinations. | Keep quick settings and details reachable. A material change produces one revised preview and fresh neutral focus. Print no unchanged plan on navigation. |
| Start | `Yes │ [No] │ Change │ Exit`. Enter, N or No stays here silently. Left then Enter deliberately accepts the displayed revision. Right then Enter opens Change. | Bright bold focus with brackets in plain text. One separator between named choices. Up or Left moves towards the previous item, Down or Right towards the next. Clamp at both ends. Y/Yes, N/No, C/Change and E/Exit are exact case-insensitive tokens committed by Enter. No automatic start, numeric approval, partial match or wrap from Exit to Yes. |
| Change | One list. Up or Down selects a row. Left or Right changes its value. Enter opens a field or activates Apply or Cancel. Escape cancels the draft. | Offer eligible workload, tests, sample scope, end state, display, recording and report settings. Explain unavailable rows in place. Show changed effects and grade implications. Edit persistent defaults separately. Cancel and unchanged Apply return to No with no new revision. |
| Running | Repaint one progress line. Ctrl+C requests control and freezes one useful snapshot. | Keep the true worker state visible. A request is not proof of pause. Repeated interrupts refresh the same panel. Do not repeat a control list as a prompt. |
| Control | Show If ended now, grade basis, completion, errors, warnings, deferred objectives, last confirmed range and next useful action. Resume is the non-destructive default where eligible. | Offer Details, Finish current unit, eligible Defer or Restore, and End according to the owner state. Show active, draining, paused and uncertain states accurately. End requests safe closeout, never immediate exit. |
| Review | Present one result, reasons, remaining work and actual paths. Wait for explicit Exit. | Offer report, reopen or retry only when legal. A revised destructive scope needs a fresh preview. Completed work in another process grants no authority. |

The common path after inspection takes two routine Enters and one deliberate Left, Enter on an eligible unambiguous order. Never preselect Yes. Only the active control reads input. Reset focus and discard stale input at changes of preview, custody, scope, prompt or process. Reject ambiguous escape sequences, pasted approval and interrupted partial input. A terminal can identify bracketed paste, not every injected byte. Disable ambiguous approval paths. Require a fresh explicit command on an attached plain line terminal. A pipe or EOF cannot approve physical work. Test automation stays explicitly fictional.

**Account and delivery.** Prefer a system installation with ordinary per-operator invocation. The trusted offline launcher under sudo restores the invoking account before application settings or output. The wheel rejects elevated startup. The [account tests](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/tests/engine/test_operator_account.py) substitute all identity transitions. A privileged device worker and a real system upgrade remain open. Administrative work must never take authority from a user-owned path, file or setting.

### What to keep and replace

Keep one terminal reader and one source of permanent operator rows. The temporary editor holds focus, a draft and the active preview identity. It cannot issue an effect. The procedure owns eligibility and grade. A renderer may read a snapshot any number of times without advancing either. Delete the replaced path as each slice passes its negative controls.

| Slice in delivery order | Keep | Replace or remove |
| --- | --- | --- |
| 1 · Facts | [Picker](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/picker.py), [intake](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/intake.py) and [policy](../../../source/disktest/policy.py) separate missing reference, observed maker, explicit brand and output stem. | Carry these observations into native selection and reinspection. |
| 2 · Keyboard | [Menu](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/menu.py) handles fresh input, focus, draft editing and invalidation after terminal changes. | Reuse these rules for controls where blocking would never stall a live worker. |
| 3 · Apply | One draft goes through Intake.edit and existing eligibility checks. The visible options depend on the profile. | Connect the installed provider and describe unavailable rows and grade implications before approval. |
| 4 · Control | [Execution](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/execution.py), [typed controls](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/controls.py) and worker acknowledgement | Replace the string command menu and parsing of already formatted status and exposure lines with typed label, value, role and detail fields. Use the same control availability for rendering and dispatch. Avoid a second test controller in the UI. |
| 5 · Output | [Echo](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/echo.py), [sink selection](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/operator_io.py), [progress](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/progress.py) and independent [diagnostics](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/diagnostics.py) | Feed the same semantic rows to the screen and in the test log. Remove transient keystrokes and actions predicted as if performed. Preserve detail changes, warnings and command evidence. Keep automatic diagnostics independent of either human level. |
| 6 · Installation | [Settings](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/settings.py), private settings write, verified archive and per-installation locations | Connect the operator account and privileged provider through one run identity. Confirm upgrade, rollback, eight concurrent jobs, low space and export before promising a single place to collect files. |

### Progress and forecasts

One replaceable row belongs to the current action. Normal fields, input buffers, focused choices and the bar share the same value column. The label starts in column 3 and the first value starts in column 25. At 60, 80, 100, 120 and 160 columns, the standard confirmed rows use 10, 20, 30, 50 and 60 cells respectively. Both character sets use the same calculation. At 60 columns move elapsed time to Details. Ctrl+C or a real boundary preserves one snapshot. Opening Details again must leave a completed bar alone.

**Current estimate.** Each principal action owns its own clock and confirmed coverage. A settled full Write can show 100% while Compare has yet to begin. Starting Compare gives it a fresh denominator, elapsed time and ETA. Estimate the remaining bytes of this action at its measured average. Pauses and waits since that action began can affect the estimate. Keep unconfirmed worker bytes separate. Before the first settlement show Pending where space permits. Later use an I/O marker without changing the percentage, displacing the rate or widening the bar. Consecutive equivalent observations without a new command batch are counted until a change or flush. Preserve changed evidence and private diagnostics without a file-size cutoff.

**Forecast experiment.** Keep unknown until a representative measurement exists. Separate sustained read, write and compare observations for this attachment, method and load. Never extrapolate tiny samples, cache hits, device labels or another drive's results into a promised completion time. Compare a per-phase estimate based on unique bytes per active second against the current average on withheld traces, including changes in contention. Sum remaining bytes divided by measured speed per phase only where all rates are supported. Otherwise show a phase estimate or unknown. Mark stalls, pauses and changed routes, reset incompatible observations and report coverage of estimates alongside absolute errors. Add the estimator only if it improves prediction without adding a poll, changing a decision or requiring a second progress owner.

### Shared text, optional live view

**W14-06 · A24–A27.** Keep normal scrolling output as the default. Choose None, Concise, Normal or Verbose independently for screen and file. Make the mode of presentation independent of detail. The following full-screen interface is a design exercise only. It adds no RC14 prerequisite, CLI switch or runtime dependency until selected. The ordinary terminal must remain useful on its own, including eight independent copies in small windows.

| Layer | Input | Responsibility |
| --- | --- | --- |
| Session and controls | Verified effects, observations and explicit requests | Own the plan, work, result, timing, permissible commands and revision. Never call a device to refresh a display. |
| Presentation | Immutable event plus a read-only status snapshot | Project durable rows once. Filter by the minimum detail level at each destination. Derive phase, warnings, reasons and available actions from existing session values. Do not recompute the grade or the next step in a renderer. |
| Scrolling terminal | Same lines plus latest status | Add prompts, cell-aware wrapping, optional colour and one replaceable progress row. Restore ordinary scrollback and print the final summary. |
| Operator file | Selected level of permanent lines | Retain ordered UTF-8 text, unwrapped, with no colour, cursor codes, prompt echo or redraw frames. Keep the approved order, revisions and reasons. Use `.log.txt` for each enabled level. Reserve machine-readable Debug for the automatic archive. |
| Optional live terminal | Same lines, snapshot and valid commands | Maintain a bounded recent history and paint changed rows. Subscribe once per order. The view may disappear or resize without changing approval or work. |

**Proposed invocation.** Retain existing `--display` and `--record` semantics. An optional future `--view live` would change only the terminal renderer. Default to `scroll`. CLI overrides saved presentation settings, then use normal display and no activity recording when unset. Use the same configuration path for both modes. Offer colour and character-set overrides with automatic detection. Preserve the normal text fallback for pipes, terminal capability loss and accessibility. Display None cannot silently approve a guided order. A diagnostic trace is separate from both levels.

**Level contract.** All visible levels retain identity, scope, destructive exposure, warnings, interruptions, grade, incomplete work and the next meaningful choice. Group contiguous surface success at every level. Normal explains the current action, settled outcome and useful next step. Verbose adds timings, retries, proof, range and source detail. The private archive retains typed events and raw provider observations. Use stable units, explicit unknowns and short human descriptions in every mode. Remove repeated headers and raw object representations from normal output. Every omitted routine event remains available in the appropriate diagnostic record.

| State | Fixed information | Action or behaviour |
| --- | --- | --- |
| Selection and inspection | Target, bus, protocol, geometry, ownership and unknown fields | Select, refresh, open read-only details or inspect exclusions. Refresh invalidates stale numbers. |
| Order and preview | Order brand alongside device maker, workload, effects, rule explanations and available proof | Edit choices, inspect the difference, deliberately start or cancel. No key carried over from another screen can approve. |
| Active work | Device and order, phase, confirmed bytes, open ranges, rate and ETA, elapsed time | Show worker progress apart from verified coverage. Never invent a firmware percentage or a deadline. |
| Retry and recovery | Previous failure, attempt count, next wake or independent action, pending effects | Show actual activity even if the byte count is static. Never present a sleeping order as failed. |
| Control requested | Worker ownership, in-flight unit and outstanding effects | Ctrl+C requests control. Acknowledge immediately and show draining or active firmware until a pause is real. Repeated Ctrl+C refreshes the same panel. |
| Paused | Assessment if ended now, reasons, errors, warnings, skipped and unfinished work | Only show valid actions. Resume, detail, finish the unit, skip an eligible objective or end. Distinguish End from Exit. |
| Lost attachment or evidence | Last confirmed target, current uncertainty, permitted observations | Continue independent safe work. Suppress conflicting controls. Never convert a recovered path into approval. |
| Review | Grade and completion separately, exact coverage, unresolved incidents and saved paths | Offer eligible retry, revision review, report and explicit exit. A PASS with a skipped sweep must say which sweep was missed. |

**Layout experiment.** At 120 × 50 cells keep a procedure column beside evidence and show full identity. At 80 × 50 stack sections. At 80 × 25 prioritise identity, current action, confirmed progress, assessment and controls. Below that, switch to a single-column summary and pageable details. Never clip a question, irreversible choice or warning. Keep the attempt and next wake ahead of decorative bars. Preserve an exact identifier on demand. Reflow on resize without moving the selected action or issuing a request. Disable a crowded full-screen layout and use readable scrolling output when essential content cannot fit.

**Interaction experiment.** Prefer a stable inline pause panel in small terminals so the reason and live worker remain visible. Reuse the same control requests for keys, typed commands and optional mouse hit regions. Mouse support is opt-in and must preserve text selection. No single click can authorise a destructive plan. Do not rely on a Break key being delivered. Ignore stale events after resize or plan changes. Redraw only changed rows and coalesce progress, initially at most four frames per second per process. Wake immediately for controls and state changes. Sleep when idle. Restore cursor, input mode, mouse mode and primary screen on every normal or exceptional return. Keep a final plain summary in scrollback. Compare CPU, bytes written to terminals, control latency and event parity at 1, 8, 12 and 16 orders before adopting the design.

### Automatic diagnostics and compression

**W14-05/06 · A26–A29.** The desired automatic file begins before discovery on private, verified off-target storage. Give it a session ID even on early cancellation. Keep the existing evidence journal authoritative for approval, effects, recovery and verification. All three human levels select from the same sequence of fields. Discard redraws. Store raw SAS responses, accepted transitions including intents and settlements, controller inputs and interpreted facts in the automatic private file. Never copy target data buffers, arbitrary keyboard input or credentials into either output.

Use a provisional private file with a versioned JSON Lines schema. Give the final archive a session-qualified `.debug.jsonl.zst` or `.debug.jsonl.gz` name matching its actual codec. Keep reports, ordinary logs and required decision evidence independently usable. Use the existing configurable debug directory. Preserve user choices through upgrade, allow directory overrides and never persist approval.

**Implemented on the offline path, 22 December.** [Echo](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/echo.py) produces semantic lines. Only the [terminal adapter](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/terminal.py) and [console](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/console.py) add colour, wrapping and interactive state. The report uses its own frozen replay contract. See the [operator guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#scrolling-console-and-automatic-diagnostics).

[Diagnostics](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/diagnostics.py) use a new random session ID, a private directory (0700), an exclusive append file (0600) and a nonblocking owner lock. Schema 1 JSON Lines records include a sequence, CRC32, wall and monotonic timing and an event body. The closing record witnesses the preceding bytes with SHA-256. The active file uses one append per event. Data syncs occur on open, on the next event after 30 seconds or 1 MiB since the last sync, and on close. There is no idle timer, global sync or archive work in the transfer loop. This bounds the usual unsynced tail by event thresholds, without promising a maximum delay when idle. The automatic archive has no configured size ceiling. Count real write failures and warn. Memory for a single decoded event scales with that event. It does not replace required decision evidence.

[Closeout](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/archive.py) uses 512 KiB checksummed frames via the system libzstd API at level 3. If unavailable, use gzip level 6. Finalise only one codec. Compare the encoded input with the writer's byte count and SHA-256 and the independently decoded output with that same input. Sync the temporary file, link it without overwrite, sync the containing directory, recheck identities and then remove the original and sync the directory again. A long stream does not expire during compression. A stalled filesystem can delay close. Allow simultaneous space for both files. The direct image path now checks all selected directories against the simulated mount and physical identity graph. Real transport and mount coverage still require qualification.

The next order or inventory in the same directory attempts up to two successful recoveries at close. Only a complete, recognised header can identify a recoverable source. Live writers are skipped. Recheck complete records, preserve a torn suffix losslessly in an interrupted event, and never manufacture normal completion. Invalid full records, a torn header, failed output or a conflicting destination require inspection. The following production requirements remain, including storage budgets and long-run retention under pressure.

1. Bound optional detail as it arrives. Preserve first and latest occurrences and counters for coalesced events. Never coalesce required decision evidence. Budget input, temporary output and a reserve for closeout. Long sessions may seal independent chunks at safe boundaries so temporary space and close time stay bounded.
2. Finalise after writers settle. Create a private temporary file exclusively in the approved directory. Stream compression with bounded memory outside the control loop. Verify decompressed length and digest, synchronise this output, publish without overwrite and confirm the containing directory. Only remove the sealed source after validated publication and retention checks. No host-wide flush or wait on another target. Exit must not depend on an unbounded compressor.
3. Keep recognisable partial inputs on interruption, full storage, a missing codec, failed verification or name collision. Show the actual retained path and loss counters. Recovery on a later start must be idempotent and must never attach an old approval to a new order. Failure of optional compression or an operator file is a diagnostic warning. Failure of mandatory evidence still blocks new effects that cannot be recorded.

### Reading the offline diagnostic record

The [file rehearsal](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md) supports two separate consistency checks. Match a saved report with its original private directory. The verifier reads evidence only. It cannot authorise an operation.

| Observation | Operator meaning | Verification |
| --- | --- | --- |
| Closed review, including an intentional early end | Read the grade or the remaining requirements. The session exited normally. | `--verify-report` |
| Initial observation finds prior activity or cannot establish exclusive use | The trial did not start its own test. Its effect is recorded as absent. Another actor may still exist. | `--verify-incomplete` |
| Drive disappears after possible firmware submission | The original operation remains unresolved. A return to the same path cannot close it. | `--verify-incomplete` |
| Incomparable counter history or lost attachment | Read the last consistent evidence. The trial cannot issue a grade. | `--verify-incomplete` |
| Missing or damaged required evidence | Preserve the available files. A report without the original witness cannot establish completion. | Refuse verification |

A quiet poll is insufficient when the corresponding log page is malformed, empty or still in progress. Preserve the observation, continue polling the same operation and issue one terminal record only after the diagnostic owner has accepted the outcome.

### One way out and back

Ctrl+C first requests control. Pause an interruptible worker only with confirmed process ownership and observed state, or finish the current indivisible unit while showing that it is still running. Offer Resume, Details, Finish current unit, Skip this method, End run now and explicit Exit as applicable. Normal completion, deliberate end, skip to review and exhausted useful work share the same reconciliation and review functions. Ending limits new elective work. It cannot declare an outstanding device command settled.

Show each row's status, attempt count, first and latest reason, completed unique bytes and remaining ranges. A method repeatedly deferred without a launch has zero attempts. Keep policy exclusion, operator skip and automatic deferral distinct. Show a PASS explanation even for an unsuccessful alternative. Suppress retry when nothing remains. For a supported PASS with skipped work, keep the omission visible and offer only the eligible restoration after deliberate approval. For other outcomes offer **Retry failed**, **Retry skipped**, or **Retry both** only for nonempty actionable sets. These controls are a second opinion after automatic work. Reopening uses the same order, target and history, captures any changed authority and invalidates only stale claims. Exiting preserves history for inspection. Starting another drive means starting another process.

## Contention and identity

[The eight RC12 orders](../rc13/FIELD-REVIEW.md) document three teardown refresh timeouts and an overlap in approved jobs. A whole-device read flooding udev is an unconfirmed hypothesis. RC13 already includes [target checks](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/execution_flow.py#L1662) and [controller turn-taking](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/source/disktest/ownership_locks.py). Simply adding another lock or a longer timeout would leave the cause unmeasured.

1. **Separate ownership from contention.** Hold an exclusive cross-process lease for the exact target and all aliases. Keep compatibility with the legacy contention namespace, or require operational isolation from older versions. Dropping internal API compatibility does not make two writers safe. Acquire multiple keys in a fixed order, back out if unavailable and never delete and recreate a live lock file.
2. **Keep slow I/O local.** A data worker holds its target resources. It cannot hold a shared controller permit across a full read, a sleep, prompts or a firmware test. Use short fair turns for measured conflicts such as layout notifications and expensive controller probes. Release before observing convergence. Scope by actual controller or enclosure, not a global brand or drive number. With no known grouping, default to isolated target operations and record the limitation.
3. **Measure the actual wait.** Record lock request and acquisition time, command launch, worker state, exit, barrier, kernel view and target event timestamps. Compare target and sibling latency, controller resets, device-specific in-flight work, host pressure and available udev event sequence. Require evidence before assigning cause. Expose time queued, time executing, time settling and next check independently. Use monotonic durations. A five-minute watcher cannot convert queue time into FAIL.
4. **Prefer direct observations.** Avoid global `udevadm settle`, scanning every disk per checkpoint and repeated global rescans. After a known mutation verify what changed on media and in sysfs. Observe generation and expected child extents, then notify the specific target only where needed. For cooperating udev versions, study the short whole-disk advisory lock for a layout transaction and the final writable close. Never wait for an event while holding a lock that prevents its producer. Do not assume all tools respect advisory locks.
5. **Never invent cancellation.** Track the owned worker, process group, start identity, pinned descriptors and outstanding native or firmware activity. Request stop, drain and reap. A timed-out helper in uninterruptible I/O may still have an effect. Protect its target and prevent a second writer. Release shared scheduling turns when safe, independent of proof of the drive's condition. Continue other sessions, including on other controllers.
6. **Rebind deliberately.** A reset or disconnect removes all launch authority for the stale binding. Keep a read-only rediscovery watch. Check stable identifiers including WWN or NGUID where available, namespace or LUN, model, serial, size, format, PI, approved topology, use and ownership. Node name, major/minor, serial alone and disk sequence number are insufficient. Compare against an opened descriptor, use kernel instance evidence where supported, and recheck just before any effect. An ambiguous or different physical device never inherits work.
7. **Distinguish identity from unchanged contents.** A matching returning device can be re-observed automatically. Reprove layout, custody, outstanding effects and relevant contents before resuming. A new attachment does not prove continuity. After positive custody loss resume safe observations, settle outstanding effects and require fresh approval for destructive continuation. A delayed report with proved continuity is a different case. No auto-replay of an uncertain write. Do not credit unchanged ranges by assumption after possible external edits.

**Causal trial.** With approved disposable targets, compare one job, eight independent jobs on different controllers and eight on the same controller. Stagger arrivals so seven reach setup or cleanup during one long transfer. Repeat with read versus write, layout refresh avoided versus required, and controlled device-event noise. Capture per-target wait distributions, lock hold times, CPU, HBA symptoms, probes, wakeups and confirmed bytes. Keep hardware, target assignments, kernel and tools fixed or rotate systematically. Reproduce a delayed `partprobe` with and without a real layout discrepancy. A healthy sibling must advance while another job waits. A controller-wide outage may prevent work, but must not create eight failed drives.

## Storage budget and durability

One fresh session ID follows the automatic trace, test log, report and retained job. [Collect one session](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/source/disktest/README.md#collect-one-session) describes the local ZIP and previous-folder recovery. It never includes the job directory by default. Export does not establish a grade. Match the preserved report separately against the witnessed order.

Direct orders reserve the planned journal and native observations before approval. Validate free space in allocation units for both files. Extend before spending the space required for a pending settlement. The [interruption contract](ENGINE.md#evidence-through-an-interrupted-order) covers loss before and after a terminal response. Fixed segment tests remain useful for exercising rotation, replay and failed storage.

**Proposed prototype after [concurrent replay](BASELINE.md#concurrent-transaction-replay).** Start with one append file per session on trusted local storage, one writer, bounded compressed diagnostic blocks and a rebuildable index. Compare SQLite under equivalent recovery and lookup requirements before committing to the format. Keep private storage naming independent of the backend, with a versioned header and plain-text export. Verify locking, free space and sync behaviour. No network database or shared hot log. Ship one backend.

| Retain | Shape | Discipline |
| --- | --- | --- |
| Decision history | Session and revision, permissions, method, range, monotonic and wall time, start intent, observed effect, barrier, coverage, incident, resolution and outcome with evidence IDs | Append material transitions. Durably commit intent before effects and settled facts before granting credit. Group related updates into one transaction. |
| Current working set | Frontier, gap intervals, current evidence references, deferred method and next due time, restoration obligations | Update incrementally and index by session-local ID or range. Rebuild from material records as a cross-check. No scan of full history at each repaint. |
| Reports and diagnostics | Canonical initial and final reports, changed facts, first and latest examples, native status and count of exact repeats | Store repeated content once per session by digest and length with collision check. Preserve distinct timestamps and adverse records. Compress larger bounded records only when useful. No block payload. |
| Optional raw capture | Bounded compressed blocks for tool stdout and stderr with stream, length, sequence and digest | Opt-in complete capture has a separate capacity estimate. Never claim completeness after loss or trimming. Retain required evidence even when extra trace data rotates. |
| Transient display | Latest progress, rolling throughput, next wake, last few action summaries | Coalesce in memory. A repaint is not an audit event. Emit permanent summaries at stage transitions, incidents and periodic checkpoints. |

Reserve durable capacity for a compact final record. If a human output fails, report degraded output separately. If the mandatory store cannot retain intent, settle current workers, stop launching new effects, attempt approved host-storage recovery, continue permitted safe investigation and expose the exact fault. Never direct overflow onto the tested disk, delete another session's files or claim lost proof. Process crashes leave a visible open intent for manual inspection. A new invocation cannot silently resume mutations.

### Test budgets, not performance claims

- Begin with at most four interactive redraws per second, a bounded recent-event deque and at most one unchanged heartbeat per minute. No timer per block. Batch native stream processing. Keep fatal findings immediate. A daily heartbeat count at that rate is 1,440, independent of disk capacity.
- Initial targets per session are a 64 MiB parent working set after startup, 8 MiB combined hot range maps, 256 KiB recent display state. Include subprocess peaks and eight-job aggregate proportional memory in the measurements. These are review triggers, not workload abort conditions.
- Compare startup, wait-state CPU, system calls, child launches, host writes, durable syncs and trace bytes per confirmed TiB and per hour. An initial compression experiment must cut the frozen eight-simulation private Debug bytes by at least 75% with lossless replay of the same stream. Measure metadata and database overhead separately. Test clean, noisy, interrupted, nearly full and long-duration cases. No hard ceiling can guarantee unlimited lossless history.
- Reject a faster approach if it changes device selection, approval, range accuracy, operator responsiveness or recoverability. Publish measurements alongside attempted optimisation. Avoid line-count quotas and benchmark-only shortcuts.

## Compatibility strategy

Target one Python standard-library implementation with explicit documented host dependencies. Keep 3.8-compatible syntax initially as a portability experiment. Prefer maintained interpreters on supported operating systems. Treat upstream end-of-life interpreters as isolated compatibility checks, never as a recommendation for deployment. Use real interpreter jobs, including the oldest claimed floor, maintained series and a separately labelled preview. Audit stdlib SQLite, compression, subprocess and terminal behaviour individually. No dependency on new typing syntax or shell-specific functions in core logic.

Test Debian 11, 12 and 13 where accessible, maintained Debian and Ubuntu, Arch, Fedora, Rocky, UBI, Alpine and SystemRescue. Qualify actual RHEL hosts separately. Record the distribution, kernel, utility version, transport, permissions, libc and demonstrated capability. Containers test userspace only. A native kernel, SELinux enforcing host, rescue boot, hotplug, physical HBA and target geometry each require distinct proof. Drop or narrow a support claim explicitly when the method cannot be maintained. Re-evaluate supported releases and prerequisites at least annually.

Invoke Python directly from Bash, Zsh, dash and fish. Pass an argument vector, never a shell string. Test spaces, Unicode, leading hyphens, pipes, missing TTY, redirected descriptors, sudo identity, Ctrl+C, quoting and window changes. Keep optional shell integrations outside the runtime. Resolve trusted tool identities, probe available fields and output formats, request explicit columns and record versions. Do not branch only on a distribution name. Treat unrecognised native formats as structured observations. A future Unix port implements a separate verified host interface before enabling any destructive effect.

## Twelve independent terminals · 20 December 2026 decision

W14-03, W14-05 and W14-06 · A05, A21–A30. Eight jobs are the regression floor. Design for twelve concurrent sessions and exercise sixteen as a headroom test. One selected drive per process remains the interface. No mandatory supervisor or host-wide test lock. Run the [same delayed-sibling comparisons](BENCH.md) against the eventual executor before making a capacity claim.

**Operator order.** After inspection and Quality Order intake keep the editable Long step on the procedure preview, with Auto, Write, Read, Verify and an Extended SMART choice where confirmed and permitted. A separate extended test can supplement a host workload. Show the resolved workload, pattern or zero content, comparison scope, estimated logical transfer, actual full and local write allowances, proposed final state and optional discard. Read alone never promises preservation. Distinguish changing this run from editing defaults. Show policy source and the exact reason a selection conflicts. Keep the guarded Start distinct from editing.

**What to show overnight.** Use one transient line with confirmed progress, measured rate, qualified ETA or unknown, current activity and next check. Separate reported bytes from persistent or compared bytes. A permanent event is warranted for a state transition, new evidence or changed cause. Keep the first and latest occurrence, number of real launches and aggregate wait separately. Repeated unchanged observations need no stream of lines. In a stalled session show last confirmed block, actual actor, what still works, earliest wake and what has to change. A confirmed FAIL remains visible during any useful continued tests. Do not depend on a morning retry.

**Recovery load.** Start with event-driven wakeups, one in-flight probe per scope and monotonic exponential backoff for unchanged transient failures. Use the [assigned and unassigned schedules](ENGINE.md#fairness-across-objectives-and-sessions) for quiet checks. Initial probes may coincide. Keep urgent control and safety events independent. A 60-second fallback per session averages 0.2 probes per second across twelve quiet sessions if each probe is one operation. Twelve 4 Hz progress lines could still mean 48 repaints per second. Neither calculation is a throughput guarantee. Repaint only when changed. Measure actual tool launches, not just scheduled wakeups. An expensive discovery scan is never a heartbeat.

1. Observe cached state, the current worker, its completion channel and target-local lightweight facts first. Select the cheapest new measurement that distinguishes the remaining explanations. At most one due route may launch per selected turn. Coalesce duplicate notifications. No full discovery fan-out on routine progress.
2. Use the same deterministic agenda in every process. Separate whole-target custody from short controller turns and observer coordination. Acquire multiple resource keys in stable order. Never keep a controller turn for a long transfer, unresolved worker, sleep, operator wait or log drain. If fair turn-taking is needed, record waiter sequence, live owner and expiry for queue metadata. Expired scheduling metadata never clears an actual writer lease.
3. Measure controller groups separately. Compare measured service time and useful progress with isolated baselines. Slow repetitive nonessential probes first under contention, retain control and completion handling, and recover admission gradually when progress returns. Avoid a single global adaptive throttle. Do not use elevated queue pressure or a single slow command to grade a drive.
4. Suppress new effects on genuinely lost custody, mandatory evidence failure or a possible conflicting writer. Keep permitted diagnostics and rediscovery alive. Recover automatically on a verified continuous binding with a settled actor and matching plan. A returning path is an observation, never a blanket authorisation.
5. If nothing changes for a long interval, show the actual limiting dependency. Check an alternate route, revisit useful pending diagnostics and then sleep on narrow wake conditions. A hard capability limit never justifies an endless stream of writes. An operator may always end an unresolved session. Record an administrative end distinctly from a drive verdict.

**Storage and operator acceptance.** Test the same event stream against append and SQLite with an independent receipt oracle. Keep application, filesystem and physical byte counts distinct. Measure record size per session, per hour and per confirmed TiB including indexes, syncs and cold recovery. Record any unbounded component. Choose the simplest backend meeting recovery, replay and measured resource constraints. The append prototype remains the first implementation target. Do not let a storage decision change the user's recording choices.

The workshop evidence export must cover order, actual device, target scope, rule revision, warnings, issued commands, partial effects, reasons, first and last witnesses, recovery and final state. Keep raw contents private. No original payload or real identifier belongs in Git. If an operator ends a job in the morning, the record must explain exactly what is proved, what is still possible and which action would change the result.
