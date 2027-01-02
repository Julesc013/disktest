# Workshop procedure

**Use `--inspect` for information alone.** Review [eligibility](SUPPORT_MATRIX.md) and the [station checklist](INSTALLATION.md#workshop-station-checklist). A Read order also destroys data.

1. DiskTest resolves the named whole device and observes identity, active use and available SMART or controller data. A protected target stops after inspection. Before order entry an eligible privileged launch checks the GNU dd options using zero bytes between the system zero and null devices. No target bytes are used.
2. Supply the Quality Order and brand. Review the test log destination. Enter saves it. N leaves only the debug log. Correct exclusions or stop. With no usable telemetry, Continue defaults to No. This decision never authorises a disk effect.
3. Review the single Start, including the exact device, all mounts to release, intended erasure, offset ranges, temporary layout and long mode. A change of use or identity invalidates the review. No application resumes a previous approval.
4. DiskTest claims the target, confirms the unit serial again when SMART supplied it, releases only approved data mounts, obtains raw access, writes a 64 KiB midpoint sample, flushes this device and reads back for comparison.
5. At 128 MiB or above, it clears a 64 MiB area beginning at 1 MiB and writes temporary primary and backup GPT records. It checks the child device, creates ext4, mounts privately, writes a known 1 MiB file, flushes the file and directory, unmounts, remounts read-only, compares and unmounts again. Cleanup checks ownership, clears temporary data and partition metadata and verifies the kernel partition view. A foreign or ambiguous object can prevent further work.
6. The default long step writes zeros on rotational media and reads on nonrotational media. Select `--mode read` or `--mode zero` before review to override the medium heuristic. Coverage comes from the held descriptor after dd exits and, for writes, a scoped flush. Zero does not perform a full readback. Read leaves data, including the verified sample where it is outside the temporary area.
7. Final health and assessment follow settlement. Check [both outcomes](RUN_RECOVERY.md). Neither procedure certifies sanitisation. DiskTest does not restore an earlier partition table or remount the old data volumes.

## Health evidence

DiskTest starts with `smartctl -a -j` on the named target. Additional queries depend on what the device reported. For SCSI this can include defects, background scan results and SSD endurance. ATA uses the pending defects log and standard device statistics. The [smartctl reference](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html) describes the available pages and status bits. A rejected optional query leaves other valid observations available. Support varies by drive and bridge.

The assessment compares uncorrected read, write and verify counts. An existing nonzero count is disclosed. When both NVMe sources report the temperature warning alone, it remains a warning. A contradictory or uncertain report needs review. New device-attributable uncorrected errors or exhausted endurance can produce FAIL. A pending sector or conflicting values prevent a clean PASS. Some NVMe data applies to a controller and cannot by itself attribute a change to a namespace. Absence of health has its own confirmation and warning. A successful order with no drive telemetry is a functional result with unknown firmware condition.

[Detailed procedure and future cases](0.9.0/rc14/PROCEDURE.md#restart-procedure)

[Current operator guide](../README.md) · [Earlier guide through RC23](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.23/docs/WORKSHOP_PROCEDURE.md)
