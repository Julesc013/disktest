The drive picker now groups disks by controller and keeps mounted storage behind H. Orders offer to save an 80-column test log by default. **Read and Zero both erase data. Use only supervised, disposable media. Use `--inspect` for information alone.**

## Try one trusted local download

- Portable file. Run `sudo python3 -IBS DiskTest-0.9.0-rc.28.pyz --inspect` to inspect a drive. Supply its whole-device name to bypass the picker.
- Runnable source. Extract the source ZIP and use `python3 -IBS run.py --inspect` from the extracted directory.
- Offline setup. Run `python3 -IBS DiskTest-0.9.0-rc.28-setup.zip --user` and review the destination. Setup 2.0 supports the RC27 layout. Use a fresh destination for older installations.

## Find and review a drive

Down from Refresh reaches the first numbered drive when available. Select by number or name. H reveals mounted and protected rows without changing existing numbers. A dash in place of a number means inspection only. Host identifies the controller family and Link shows available drive protocol evidence. Reported bays, PHYs and PCI addresses are location hints. A matching second path still blocks testing if it loses its device number. An unreadable Fibre Channel host marker stops that target. Check the unit serial and physical connection independently before approving an order.

Use `--display-width 100` to cap the automatic display. Check the proposed test log path and press Enter to save. Answer N to decline that file. Keep the separate debug log private. Start still defaults to No. Review mounts, erasure and the exact device first.

## Evidence and limits

Eligible orders include a verified sample, temporary GPT and ext4 exercise, cleanup, a long operation and final health. Below 128 MiB the review and assessment explain the layout exclusion. Read the order completion, drive grade, coverage and warnings together. A PASS with limited coverage leaves part of the disk untested. A Zero order does not certify sanitisation.

This candidate is for supervised evaluation. Kernel tests use emulated storage. Physical media, controller firmware and workshop acceptance remain separate. See the [operator guide](https://github.com/Julesc013/disktest/tree/v0.9.0-rc.28) and [installation instructions](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.28/docs/INSTALLATION.md).
