#!/bin/bash
# Guest PID 1 only. Initramfs remains the root throughout.
set -euo pipefail
test "$$" = 1
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 HOME=/root TERM=dumb
# Compare with the earlier bare initramfs. Give the OS a single mounted
# root before mounting proc, sysfs, tmpfs and other descendants.
if [[ ${1-} != mounted ]]; then
    mkdir -p /station-root
    exec python3 -IBS -c 'import os,ctypes
lib=ctypes.CDLL(None,use_errno=True)
if lib.mount(b"/",b"/station-root",None,4096,None):
    raise OSError(ctypes.get_errno(),"bind OS root")
os.chroot("/station-root")
os.chdir("/")
os.execv("/init",["/init","mounted"])'
fi
mkdir -p /proc /sys /dev /run
mount -t proc proc /proc
mode=$(sed -n 's/.* disktest_guest=\([a-z0-9]*\)\( .*\)\?$/\1/p' /proc/cmdline)
case $mode in
    1|ordersat|ordersatbad|orderssd|scratch|scratchfs|namespaces|verify|restored|returned|metered|traffic|orderpause|orderbusy|orderread|orderwrite|orderpeer|ordersmart|orderfault|terminal|transient|persistent|interrupted|limits|alias|alternate|generation|history|drain|missed|issuer|writer|media|protection|delayed|peer|late) ;;
    *) exit 1 ;;
esac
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
if [[ $mode == scratch || $mode == scratchfs ]]; then
    while read -r driver; do
        case "$driver" in
            */loop.ko*) insmod "$driver" max_part=7 max_loop=1 ;;
            *) insmod "$driver" ;;
        esac
    done < /loop-drivers
    TMPDIR=/dev/shm python3 -IBS tools/guest/partition.py
    echo 'DISKTEST GUEST PASS'
    shutdown
    exit 0
fi
if [[ $mode == namespaces ]]; then
    for n in {1..300}; do
        exports=(/sys/class/block/nvme*n*/nsid)
        if (( ${#exports[@]} == 2 )); then break; fi
        sleep 0.1
    done
    test "${#exports[@]}" = 2
    runuser -u technician -- python3 -IBS tools/guest/namespaces.py
    echo 'DISKTEST GUEST PASS'
    shutdown
    exit 0
fi
if [[ $mode == 1 ]]; then
    python3 -IBS tools/guest/check.py
    python3 -IBS tools/guest/installed.py
fi
mkdir -m 700 -p /var/lib/disktest
for device in sda sdb; do
    if [[ $(cat /sys/class/block/"$device"/size) = 98304 ]]; then
        mount -t ext4 -o nodev,nosuid,noexec "/dev/$device" /var/lib/disktest
    fi
done
if [[ $mode == 1 ]]; then
    python3 -IBS tools/guest/survey.py
elif [[ $mode == terminal || $mode == order* ]]; then
    # Include the actual service filesystems and a live chroot in the
    # installed command path, including both refusals and full disk work.
    mkdir -p /run/rpc_pipefs /proc/fs/nfsd /empty
    mount -i -t rpc_pipefs sunrpc /run/rpc_pipefs
    mount -i -t nfsd nfsd /proc/fs/nfsd
    grep -E ' 0:[0-9]+ / /run/rpc_pipefs .* - rpc_pipefs ' /proc/self/mountinfo
    grep -E ' 0:[0-9]+ / /proc/fs/nfsd .* - nfsd ' /proc/self/mountinfo
    jail=/empty
    if [[ $mode == orderread || $mode == orderbusy || $mode == ordersat ]]; then
        jail=/dev/shm/restricted
        mkdir -p "$jail"
    fi
    isolate=()
    if [[ $mode == ordersat || $mode == orderbusy ]]; then
        isolate=(unshare --mount --propagation private)
    fi
    "${isolate[@]}" python3 -IBS -c 'import os, time, sys
os.chroot(sys.argv[1])
os.chdir("/")
open("/ready", "x").close()
time.sleep(600)' "$jail" &
    confined=$!
    for n in {1..300}; do
        [[ ! -e "$jail/ready" ]] || break
        sleep .05
    done
    test -e "$jail/ready"
    test "$(wc -c < "/proc/$confined/task/$confined/mountinfo")" = 0
    echo 'Restricted service root has an empty mount table'
    python3 -IBS - "$confined" <<'PYOBS'
import os,sys,struct
sys.path.insert(0,"/bench/source")
from disktest import linux_view as v
task = v.Path("/proc")/sys.argv[1]
with (task/"ns/mnt").open("rb",buffering=0) as held:
    assert not os.path.samestat((task/"ns/mnt").stat(),os.stat("/proc/self/ns/mnt"))
    count,ns = v._namespace_info(held.fileno())
    data=bytearray((count+2)*8)
    n=v._mount_call(458,ns,2**64-1,0,data,count+2)
    print("Foreign mount count",count,"listed",n,"host rows",len(open("/proc/self/mountinfo").readlines()),flush=True)
    print("Foreign backing",v._foreign_mounts(held.fileno()),flush=True)
PYOBS
    home=/var/lib/disktest/technician
    install -d -m 700 -o technician -g technician "$home"
    mount --bind "$home" /home/technician
    if [[ $mode == terminal ]]; then
        python3 -IBS tools/guest/terminal.py
    else
        python3 -IBS tools/guest/terminal.py "$mode"
    fi
    kill "$confined"
    wait "$confined" || test "$?" = 143
    umount /home/technician
else
    python3 -IBS tools/guest/verify.py "$mode"
fi
umount /var/lib/disktest
echo 'DISKTEST GUEST PASS'
shutdown
