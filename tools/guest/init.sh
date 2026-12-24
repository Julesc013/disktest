#!/bin/bash
# Guest PID 1 only. Initramfs remains the root throughout.
set -euo pipefail
test "$$" = 1
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 HOME=/root TERM=dumb
mkdir -p /proc /sys /dev /run
mount -t proc proc /proc
grep -Eq ' disktest_guest=(1|verify|terminal)( |$)' /proc/cmdline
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
if grep -qw 'disktest_guest=1' /proc/cmdline; then
    python3 -IBS tools/guest/check.py
    python3 -IBS tools/guest/installed.py
fi
mkdir -m 700 -p /var/lib/disktest
for device in sda sdb; do
    if [[ $(cat /sys/class/block/"$device"/size) = 98304 ]]; then
        mount -t ext4 -o nodev,nosuid,noexec "/dev/$device" /var/lib/disktest
    fi
done
if grep -qw 'disktest_guest=verify' /proc/cmdline; then
    python3 -IBS tools/guest/verify.py
elif grep -qw 'disktest_guest=terminal' /proc/cmdline; then
    home=/var/lib/disktest/technician
    install -d -m 700 -o technician -g technician "$home"
    mount --bind "$home" /home/technician
    python3 -IBS tools/guest/terminal.py
    umount /home/technician
else
    python3 -IBS tools/guest/survey.py
fi
umount /var/lib/disktest
echo 'DISKTEST GUEST PASS'
shutdown
