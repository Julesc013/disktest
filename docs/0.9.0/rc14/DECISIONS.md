# Decision register and technical evidence

[Start](README.md) · [Policy](PROCEDURE.md) · [Engineering queue](../../../TODO.md)

**19 December 2026.** Four states keep uncertainty visible. Adopted means the project owner specified the behaviour for RC14. Proposed means test the engineering choice. Open means a materially different outcome still depends on evidence or a decision. Deferred means explicitly outside the initial implementation. None of these labels is a qualification receipt or permission to touch hardware.

## Decisions already made

| ID | Adopted direction | Supersedes |
| --- | --- | --- |
| D01 | Start the core from the workshop cases. No 0.8 or 0.9 internal, CLI or data migration requirement. | RC13 incremental replacement and blanket continuity of implementation |
| D02 | One PASS with named evidence, one attributable FAIL, intake STOP only. Automatic recovery, no HOLD, no fast or simple grade. | Treating a stopped workload or a nicer error message as an accepted outcome |
| D03 | Work around unavailable methods, revisit outstanding tasks, preserve confirmed extents, keep testing after failure and keep the session open. One principal pass by default. | End-of-run manual retry as the main recovery mechanism |
| D04 | Ordinary HDD includes HP/HPE and defaults to full persisted zero. Ordinary SSD defaults to full read, verified samples, wear evaluation and conditional end discard offered by default. | Earlier HP read-only preference and generic default-off discard proposal |
| D05 | EMC, Sun and 3PAR remain policy transfers even at standard geometry. Respect known or suspected protected ownership, incompatible formats and unsupported PI routes. | Inferring permission from Linux visibility or the detected maker alone |
| D06 | No low-level conversion, PI removal, firmware or security changes. Preserve relevant configuration. Blank partition layout by default. Verified destination profiles may prescribe another end state. | Restoring the received partition table on every drive or claiming factory restoration |
| D07 | Firmware self-tests are optional unless explicitly ordered. Separate health observations, self-test results and surface proof. | Requiring a particular SMART command as a condition of all work |
| D08 | Quality Order first after drive inspection, then order brand, recording level, preview and deliberate start. Per-session and saved settings separated. | Log-first workflow or inferred brand as the sole policy input |
| D09 | A second technician can review a failed drive. Preserve the original attempt and its evidence even if a later attempt succeeds. A new process starts with no approval or coverage. | Silent resume or replacing the original diagnosis with the last attempt |

## Decisions worth asking next

Ask with concrete cases, not abstract preference lists. The first three can change whether a drive receives PASS. They do not block simulated design work. Do not bake the provisional choices into production defaults as if the workshop had approved them.

| ID | Decision and owner | Proposed interim behaviour and way to close |
| --- | --- | --- |
| Q1 | Workshop lead. An HDD completed a persisted full zero and independently compared samples. Must it also complete a full readback? Which orders require actual verified erasure? | Keep claims distinct. Permit the stated default exercise only in a profile explicitly accepting it. A read or long self-test never satisfies an ordered write, comparison or erasure. Compare time and faults detected by paired readback trials. |
| Q2 | Workshop lead. One reported read failure clears after rewrite. What if a new grown defect, reallocation or uncorrectable count remains? What stability window and recheck count are sufficient? | Distinguish a transient command or path error from confirmed target damage. Simulate zero growth and one new defect as opposite cases. No automatic forgiveness of new media growth without an approved rule. Do not let success on attempt 100 erase 99 failed attempts. |
| Q3 | Workshop lead. What remaining-life threshold, spare threshold, unrecovered error rule and total local write allowance apply to each SSD family? What if endurance is unavailable? | Record vendor, units, scope and uncertainty. A missing value must never become 100% remaining. Use named test-only thresholds for simulations. Require a supported policy for real qualification where wear is mandatory. |
| Q4 | Storage specialist. What is the exact name, array model, part family and evidence behind “BPD” or “BPB”? Which aliases including Dell EMC, Compellent, NetApp and OEM rebadges require routing? | Keep the three named transfer families. Preserve credible proprietary cases. Treat unresolved aliases as a classification question before approval. Obtain vendor references and sanitised known-positive and known-negative examples. Do not create a detector from an acronym. |
| Q5 | Workshop lead. When is array compatibility by a verified profile sufficient, and which parts require an actual ordinary initialisation on the target array? | Require a destination rule and state explicitly which proof was obtained. Transfer up front when system-level proof is required. Establish the rules from successful and rejected parts on named controllers. |
| Q6 | Workshop lead and engineer. After a real unplug/replug, what evidence of exclusive custody permits unattended destructive resumption? | Resume monitoring automatically. Require new destructive approval after loss of custody unless a stronger, reviewed continuity mechanism exists. Test same name, same serial, changed media, multiple aliases and a live old worker. |
| Q7 | Site owner. Which logs require complete native bodies, how long must they be retained, and what private storage budget is available across eight jobs? | Keep mandatory material evidence. Make repetitive raw detail bounded and mark gaps. Do not delete required records. Measure 12-hour and 63-hour quiet and faulty runs before fixing size or retention defaults. |
| Q8 | Operator lead. Which functional or layout tests must be repeated for a second opinion on a failed disk? Should optional discard be suppressed where it would erase evidence? | Attempt safe cleanup, protect remaining diagnostic evidence and disclose the actual end state. Confirm the failed-drive handoff and preserve the first record independently. |

The identity of a controller bottleneck, the correct decoding of a SCSI field and the cheapest data structure are engineering investigations. Do not ask an operator to guess them. Use the measurements and discriminating controls below.

## How to proceed without guessing

Run the following paired cases through the same assessor before changing a threshold. A missing required observation keeps its claim open. A company restriction takes precedence over technical capability. Each question can change independently. Record the chosen outcome with the rule version and a counterexample. None of these examples authorises a real device.

| Change only this input | Proposed comparison | Decision affected |
| --- | --- | --- |
| Order explicitly requires full comparison | Identical persisted zero and matching samples satisfy only the exercise profile. The comparison order still needs a complete independent comparison. | Q1 |
| A retry clears the read symptom but a new confirmed grown defect appears | Preserve both observations. Continue safe work. Require a named media rule to resolve or reject the drive. A clean path-only control must be able to recover. | Q2 |
| An SSD reports a raw vendor value without units instead of a calibrated remaining-life metric | Keep the raw value. Seek another supported source. Never infer remaining life or allow unlimited repairs. | Q3 |
| A normal HPE part and the same part on a 3PAR order | Only the latter transfers by the order rule. A contrary device-side restriction still wins on either order. | Q4 |
| Approved part profile versus demand for witnessed array initialisation | Report precisely the compatibility evidence obtained. Arrange the latter test on the target system. | Q5 |
| Same serial reappears after a physical disconnect | Observe automatically. A fresh binding alone confers no permission to continue an earlier write. | Q6 |
| Optional debug storage fills versus required evidence storage fills | Count omitted optional detail. If required intent cannot be secured, withhold new effects, preserve custody and remain responsive. | Q7 |
| A failed drive awaits a second technician | Preserve the first evidence and omit any optional operation that would destroy a diagnostic opportunity. | Q8 |

## How a rule changes

Each site rule needs an ID, revision, scope, authority, source or rationale, unresolved caveats, effective date, review trigger, examples, contrary cases and a replacement ID when retired. Mark examples as synthetic. Keep private business records outside Git. A public reference can identify a document or test without exposing the part owner's data. Distinguish a negative observation, missing observation, contradicted observation and unsupported method.

1. Write a one-drive example and its nearest counterexample. List the affected permission, required proof or preference. Record what would falsify the change.
2. Compare old and proposed policy offline on the same recorded cases. Show additions and removals of effects, transfer decisions, required evidence and grades. Widening authority, accepting weaker evidence or clearing a material finding needs explicit approval. Unknown keys, missing providers and contradictory rules must be detected before live execution.
3. Keep the classified input, matched rule IDs and resolved plan digest in the session. A new default does not rewrite existing approvals, attempts or historical decisions. Replan deliberately before applying a change to an open session.
4. Update the case table, decision and operator explanation together. Revert to the previous versioned data if the evidence fails. Keep new hardware effects disabled until independently exercised. An unknown optional measurement may narrow a claim, never silently broaden permission.

## Technical sources and limits

Sources checked on 19 December 2026. These establish platform semantics. The workshop defines its acceptance thresholds.

| Evidence | Consequence for this design |
| --- | --- |
| [NetApp E-Series reserved capacity](https://kb.netapp.com/on-prem/E-Series/Management-Apps-KBs/What_is_the_usable_capacity_of_drives_in_E_Series_storage_systems) and [ONTAP disk ownership](https://docs.netapp.com/us-en/ontap/disks-aggregates/disk-partition-ownership-overview-concept.html) | E-Series documents different DACstore extents including 500 MiB and 5.5 GiB under different configurations. ONTAP explains its own disk and partition ownership. Neither establishes a universal end offset, a neutral byte pattern or the ability of arbitrary Linux tools to clear ownership. |
| [Dell VNX2 vault drives](https://www.dell.com/support/kbdoc/en-ca/000029126/vnx-how-to-replace-or-proactively-replace-a-failed-or-failing-vault-drive-on-a-vnx2-array-dell-emc-correctable) | Dell identifies four vault positions and private system space that can coexist with customer LUNs. This is a concrete reason to preserve array context. It does not identify BPD, imply all VNX disks have that layout or authorise offset-based testing. |
| [Microsoft FAT BPB](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-fscc/2dbdd557-ec02-4cfc-87f0-721d3cfb7628) | FAT has a BIOS Parameter Block. Its presence alone is no evidence of proprietary array membership. No authoritative match between the workshop acronym and a specific array structure was established. |
| [Linux 6.12 SCSI disk driver, sd_read_capacity](https://github.com/torvalds/linux/blob/v6.12/drivers/scsi/sd.c#L2704-L2732), [Linux block integrity](https://www.kernel.org/doc/html/v5.10/block/data-integrity.html) and [sg3-utils protection fields](https://manpages.debian.org/trixie/sg3-utils/sg_format.8.en.html) | This driver version accepts a specific set of lengths. A multiple of 512 is insufficient. Distinguish data length, integrity metadata, advertised capability, active protection and access path. READ CAPACITY(16) with PROT_EN 1 and P_TYPE 0 denotes Type 1. Preserve raw fields and decoded type. A 520-byte logical block cannot simply be assumed to be 512 bytes plus standard PI. |
| [Seagate SCSI Commands Reference, sense table and section 5.2.14](https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068k.pdf), [T10 additional sense codes](https://www.t10.org/lists/asc-num.htm) and [smartctl exit status](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html) | An unrecovered read can be a real medium error. Interpret the sense key with ASC/ASCQ and attribution. The documented non-medium page aggregates other events without identifying their individual causes. A generic host EIO proves neither a cable nor a disk failure. Process valid fields and individual status bits even on non-zero utility exits. |
| [NVMe health log](https://learn.microsoft.com/en-us/windows/win32/api/nvme/ns-nvme-nvme_health_info_log) | Percentage Used is an estimate, can exceed 100 and is not alone a universal failure indicator. Separate available spare, critical warnings, errors, data written, temperature and scope. Do not compare uncalibrated ATA vendor attributes as a common percentage. HDD hours are context, not equivalent SSD endurance. |
| [systemd device locking](https://systemd.io/BLOCK_DEVICE_LOCKING/), [settle semantics](https://www.freedesktop.org/software/systemd/man/252/systemd-udev-settle.service.html) and [lsblk](https://man7.org/linux/man-pages/man8/lsblk.8.html) | The cooperative lock concerns the whole device. A writable close can cause new observations. A global settle waits on unrelated events. Neither demonstrates a saturated queue on this bench. Specify columns, negotiate features and keep an independent kernel view. |
| [wipefs](https://man7.org/linux/man-pages/man8/wipefs.8.html), [Linux write semantics](https://man7.org/linux/man-pages/man2/write.2.html) and [GNU ddrescue mapfile options](https://manpages.debian.org/trixie/gddrescue/ddrescue.1.en.html) | Signature removal can request a partition-table reread. Direct I/O errors can leave partial effects. Map-based recovery is a useful precedent for revisiting holes. It does not give DiskTest durable write or grade semantics. |
| [blkdiscard](https://man7.org/linux/man-pages/man8/blkdiscard.8.html), [queue attributes](https://docs.kernel.org/5.3/block/queue-sysfs.html) and [NIST SP 800-88 Rev. 2](https://csrc.nist.gov/pubs/sp/800/88/r2/final) | Discard invalidates data. Ordinary discard, writing logical zeroes, proving readable content and validated sanitisation are separate services. Do not promise a performance gain or a sanitisation certificate. |
| [CPython lifecycle](https://devguide.python.org/versions/), [Python SQLite](https://docs.python.org/3/library/sqlite3.html) and [SQLite atomic commit](https://sqlite.org/atomiccommit.html) | Old grammar compatibility does not confer upstream support. Verify the installed optional module, local filesystem and durability assumptions before depending on them. |

## What remains outside this reset

Low-level conversion, changing protection, clearing proprietary ownership, RAID or controller resets, firmware changes, security resets, inferred OEM restoration, cross-process replay of destructive work and unverified non-Linux effects remain deferred. A later approval can add a tested provider and policies without changing the session model.
