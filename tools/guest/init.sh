#!/bin/bash
# Guest PID 1 only. Initramfs remains the root throughout.
set -euo pipefail
test "$$" = 1
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 HOME=/root TERM=dumb
mkdir -p /proc /sys /dev /run
mount -t proc proc /proc
grep -qw 'disktest_guest=1' /proc/cmdline
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
shutdown() {
    python3 -IBS -c 'import ctypes; ctypes.CDLL(None).reboot(0x4321fedc)'
}
trap 'echo "Guest stopped at line $LINENO" >&2; shutdown' ERR
mkdir -p /dev/pts /dev/shm /sys/fs/cgroup
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
mount -t cgroup2 none /sys/fs/cgroup
ln -s /proc/self/fd /dev/fd
echo '127.0.0.1 localhost' > /etc/hosts
hostname localhost
uname -srmo
while read -r driver; do insmod "$driver"; done < /drivers
for n in {1..600}; do
    [[ -b /dev/sdb && -c /dev/sg1 ]] && break
    sleep 0.1
done
test -b /dev/sdb
test -c /dev/sg1
cd /bench
python3 -IBS tools/guest/check.py
installed=0
python3 -IBS tools/guest/installed.py || installed=$?
mkdir -m 700 -p /var/lib/disktest
for device in sda sdb; do
    if [[ $(cat /sys/class/block/"$device"/size) = 98304 ]]; then
        mount -t ext4 -o nodev,nosuid,noexec "/dev/$device" /var/lib/disktest
    fi
done
python3 -IBS tools/guest/survey.py
umount /var/lib/disktest
test "$installed" = 0
echo 'DISKTEST GUEST PASS'
shutdown
