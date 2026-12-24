#!/bin/bash
# Build only inside the dedicated image. Include just the guest's storage drivers.
set -euo pipefail
cd /
test -f /bench/tools/guest/Dockerfile
mkdir /image
cp /boot/vmlinuz-* /image/kernel
chmod 0644 /image/kernel
install -m 0755 /bench/tools/guest/init.sh /init
useradd --create-home --shell /bin/bash technician
kernel=$(basename /lib/modules/*)
for driver in virtio_pci virtio_scsi sd_mod sg; do
    modprobe -S "$kernel" --show-depends "$driver" | awk '/^insmod / { print $2 }'
done | xargs -r -n1 readlink -f | awk '!seen[$0]++' >/drivers
{
    find . -xdev \( -path ./image -o -path ./boot -o -path ./usr/lib/modules \
        -o -path ./var/cache -o -path ./var/lib/apt -o -path ./etc/hosts \
        -o -path ./etc/resolv.conf -o -path ./etc/hostname -o -path ./run \
        -o -path ./sys -o -path ./dev -o -path ./proc \) -prune -o -print
    # The kernel unpacks newc in order and requires parents before the .ko files.
    find ./usr/lib/modules -type d -print
    sed 's/^/./' /drivers
} | cpio --quiet -o -H newc | gzip -1 > /image/root.gz
chmod 0644 /image/root.gz
