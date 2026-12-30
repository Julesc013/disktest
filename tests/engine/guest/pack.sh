#!/bin/bash
set -euo pipefail
cd /
test -d /image
cp /boot/vmlinuz-* /image/kernel
kernel=$(basename /lib/modules/*)
for driver in virtio_pci virtio_scsi sg sd_mod ext4 loop mptsas ahci xhci_pci usb_storage nvme; do
    modprobe -S "$kernel" --show-depends "$driver"
done | awk '/^insmod / { print $2 }' | xargs -r -n1 readlink -f | awk '!seen[$0]++' >/drivers
{
    find . -xdev \( -path ./image -o -path ./boot -o -path ./usr/lib/modules \
        -o -path ./var/cache -o -path ./var/lib/apt -o -path ./etc/hosts \
        -o -path ./etc/resolv.conf -o -path ./etc/hostname -o -path ./run \
        -o -path ./sys -o -path ./dev -o -path ./proc \) -prune -o -print
    find ./usr/lib/modules -type d -print
    sed 's/^/./' /drivers
} | cpio --quiet -o -H newc | gzip -1 >/image/root.gz
chmod 644 /image/kernel /image/root.gz
