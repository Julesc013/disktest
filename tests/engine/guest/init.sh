#!/bin/bash
set -euo pipefail
test "$$" = 1
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mkdir -p /proc /sys /dev /run /tmp
mount -t proc proc /proc
grep -qw disktest_synthetic=1 /proc/cmdline
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
shutdown() {
    python3 -IBS -c 'import ctypes; ctypes.CDLL(None).reboot(0x4321fedc)'
}
trap 'echo "Virtual station failure at $LINENO"; shutdown' ERR
mkdir -p /dev/pts /dev/shm /run/lock /var/log
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
mount -t tmpfs -o noexec,nodev,nosuid,mode=1777 tmpfs /tmp
ln -s /proc/self/fd /dev/fd
echo '127.0.0.1 localhost' > /etc/hosts
hostname localhost
while read -r driver; do insmod "$driver"; done < /drivers
for n in {1..400}; do
    [[ -b /dev/sdx && -c /dev/sg23 && -b /dev/nvme0n1 ]] && break
    sleep 0.1
done
dmesg | grep -Ei "sas|mpt|scsi host|ioc[0-9]|Fusion" || true
lsblk -o NAME,MAJ:MIN,MODEL,SERIAL,SIZE,LOG-SEC
test -b /dev/sdx
test -c /dev/sg23
test -b /dev/nvme0n1
sha256sum /delivery/*
cd /program
python3 -IB tests/engine/guest/exercise.py
echo DISKTEST_SYNTHETIC_COMPLETE
shutdown
