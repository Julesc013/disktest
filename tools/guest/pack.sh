#!/bin/bash
# Build only inside the dedicated image. Include just the guest's storage drivers.
set -euo pipefail
cd /
test -d /image
cmp /init /bench/tools/guest/init.sh
cp /boot/vmlinuz-* /image/kernel
# Give one disk a single primary partition. Never pass a device pathname to the writer.
python3 -IBS - <<'PYTHON'
import struct
with open("/image/table","xb") as target:
    sector = bytearray(512)
    struct.pack_into("<B3xII",sector,450,0x83,2048,16384)
    sector[510:] = bytes((85,170))
    target.write(sector)
PYTHON
truncate -s 48M /image/records
mkfs.ext4 -q -m 0 -L guest-state /image/records
chmod 0644 /image/kernel /image/table /image/records
kernel=$(basename /lib/modules/*)
for driver in virtio_pci virtio_scsi sd_mod sg mptsas ext4 nvme sunrpc nfsd; do
    modprobe -S "$kernel" --show-depends "$driver" | awk '/^insmod / { print $2 }'
done | xargs -r -n1 readlink -f | awk '!seen[$0]++' >/drivers
modprobe -S "$kernel" --show-depends loop | awk '/^insmod / { print $2 }' |
    xargs -r -n1 readlink -f | awk 'NR==FNR {seen[$0]=1; next} !seen[$0]++' /drivers - >/loop-drivers
{
    find . -xdev \( -path ./image -o -path ./boot -o -path ./usr/lib/modules \
        -o -path ./var/cache -o -path ./var/lib/apt -o -path ./etc/hosts \
        -o -path ./etc/resolv.conf -o -path ./etc/hostname -o -path ./run \
        -o -path ./sys -o -path ./dev -o -path ./proc \) -prune -o -print
    # The kernel unpacks newc in order and requires parents before the .ko files.
    find ./usr/lib/modules -type d -print
    sed 's/^/./' /drivers /loop-drivers
} | cpio --quiet -o -H newc | gzip -1 > /image/root.gz
chmod 0644 /image/root.gz
