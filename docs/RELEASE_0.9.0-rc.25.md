Start with the single-file PYZ or the runnable source ZIP. Both work offline on Linux without installing DiskTest or downloading a separate checksum. This prerelease is for supervised trials on dedicated stations.

**Read and Zero both destroy data.** Use `--inspect` for information only. These commands check the version and ask for one whole device without offering Start.

```sh
python3 -IBS DiskTest-0.9.0-rc.25.pyz --version
sudo python3 -IBS DiskTest-0.9.0-rc.25.pyz --inspect
```

From an extracted source ZIP use `run.py` instead of the PYZ filename. Enter the bare name or the full device path. Compare the reported identity with the label and controller mapping before any order.

## Changes since RC24

- Inspection reports required tools on potential targets and, with administrator access, checks for local writers. Review names the reported unit. A changed or lost SMART unit serial stops preparation before unmount. DiskTest checks each mount release and rechecks for competing writers after Resume.
- Assessment accounts for pending defects, SCSI verify errors and standard ATA endurance. NVMe spare and threshold values can arrive in separate replies. Contradictory counters, including disputed eMMC readings and repeated JSON values, stay unresolved. SMART warnings and errors remain visible. An unknown health value stays unknown.
- Each GPT change checks both metadata regions and the cleared filesystem signature. The file test checks the exact mount ID before use and release. Requested logs include cancellation at Start and the human transcript retains warnings during progress.
- Ctrl+C accepts R or Enter to resume, S when available to skip and E to end and assess. The final record separates verified work, remaining long bytes, temporary layout, drive grade and order completion. A limited PASS is possible with an incomplete order. Missing health is disclosed separately.

## Trial limits

Use Python 3.11–3.14, GNU coreutils, util-linux, e2fsprogs, smartmontools and a Linux kernel with disk sequence support. Administrator privileges are required for a physical order. Keep active system and swap storage inspection-only. Use a dedicated, independently identified expendable target with no competing access. The automated evidence covers disposable files and emulated devices. Physical HBA, firmware and workshop acceptance remain open.

[Operator guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.25/README.md) · [First physical evaluation](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.25/docs/PHYSICAL_QUALIFICATION.md) · [Software checks](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.25/docs/0.9.0/QUALIFICATION-STATUS.md#rc25-software-review)
