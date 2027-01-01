#!/bin/bash
# GitHub disposable runner only. Never forward hardware or attach a host device.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$GITHUB_REPOSITORY" = Julesc013/disktest
dir=$(mktemp -d)
cp "$1" "$dir/disktwin.py"
cp tools/disktwin/qualification/inspect.py "$dir/"
cd "$dir"
cat >init <<'BOOT'
#!/bin/sh
test "$$" = 1 || exit 64
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
mount -t proc proc /proc
grep -qw disktwin_guest=1 /proc/cmdline || exit 64
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mount -t tmpfs tmpfs /run
mount -t tmpfs tmpfs /out
exec </dev/console >/dev/console 2>&1
set -e
trap 'busybox poweroff -f' EXIT
uname -a
mkdir -p /run/udev /dev/pts /dev/shm
/usr/lib/systemd/systemd-udevd --daemon --resolve-names=never
for module in sd_mod sg ahci virtio_scsi nvme xhci_pci usb_storage virtio_console; do
    modprobe "$module"
done
modprobe scsi_debug dev_size_mb=8 sector_size=4096
sleep 3
udevadm trigger --action=add
udevadm settle --timeout=30
sleep 2
lsblk -anrpo PATH,TYPE,SIZE,TRAN,MODEL,SERIAL --properties-by udev,none
python3 -IBS /disktwin.py --version
sha256sum /disktwin.py
python3 -IBS /disktwin.py setup --system --offline --apply --json
/usr/local/bin/disktwin doctor --smoke --json
/usr/local/bin/disktwin verify --expected-sha256 "$(sha256sum /disktwin.py | cut -d ' ' -f1)" --json
/usr/local/bin/disktwin uninstall --apply --json
test ! -e /usr/local/bin/disktwin
smartctl --version | head -1
nvme version
sg_logs --version
cd /out
set -- /dev/sd? /dev/nvme?n1
test "$#" -eq 20
stats() {
    for path in "$@"; do
        echo "$path $(cat /sys/class/block/$(basename "$path")/stat)"
    done
}
stats "$@" >before
echo "START $(cat /proc/uptime)"
rc=0
python3 -IBS - "$@" <<'PYTHON' || rc=$?
import json, os, resource, subprocess, sys
with open("paths", "wb") as paths, open("messages", "wb") as log:
    proc = subprocess.Popen([sys.executable, "-IBS", "/disktwin.py", *sys.argv[1:]],
                            stdout=paths, stderr=log, stdin=subprocess.DEVNULL)
    peak = 0
    while proc.poll() is None:
        info = os.statvfs(".")
        peak = max(peak, (info.f_blocks - info.f_bfree) * info.f_frsize)
        try:
            proc.wait(timeout=.1)
        except subprocess.TimeoutExpired:
            pass
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    with open("resources.json", "w") as f:
        json.dump(dict(cpu_seconds=usage.ru_utime + usage.ru_stime, max_rss_kib=usage.ru_maxrss,
                       sampled_output_tmpfs_bytes=peak), f)
    sys.exit(proc.returncode)
PYTHON
echo "END $(cat /proc/uptime) RESULT $rc"
stats "$@" >after
tail -25 messages
test -c /dev/vport0p1
tar cf - . >/dev/vport0p1
sleep 1
echo END_GUEST
BOOT
chmod +x init
docker run --rm -i -v "$dir:/build" debian:trixie-slim bash -es <<'CONTAINER'
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends linux-image-amd64 kmod udev python3 busybox cpio zstd \
    smartmontools nvme-cli hdparm sdparm sg3-utils util-linux lsscsi
cp /boot/vmlinuz-* /build/vmlinuz
cp /build/init /build/disktwin.py /
mkdir -p /out
cd /
{ printf '%s\0' dev sys proc run tmp out init disktwin.py; find bin lib lib64 sbin usr etc \
    -path usr/share/doc -prune -o -path usr/share/locale -prune -o -print0; } |
    cpio --null -o --format=newc --owner=0:0 --quiet | zstd -1 -q -c >/build/guest.cpio.zst
CONTAINER
r=result
mkdir "$r"
trap 'tail -55 result/console.log || true' EXIT
args=()
disk() {
 local name=$1
 truncate -s "$2" "$r/$name.raw"
 args+=(-drive "file=$r/$name.raw,format=raw,if=none,id=$name,snapshot=on")
}
for i in 0 1 2 3; do
 disk A$i 256M
 args+=(-device "ide-hd,bus=ide.$i,drive=A$i,serial=LAB-ATA-$i,model=BenchATA,physical_block_size=4096")
done
for h in 0 1; do
 args+=(-device "virtio-scsi-pci,id=h$h")
 for i in 0 1 2 3; do
   sz=256M
   if [ "$i" = 0 ]; then sz=4T; fi
   ss=512
   if [ "$i" = 1 ]; then ss=4096; fi
   disk S$h$i "$sz"
   args+=(-device "scsi-hd,bus=h$h.0,drive=S$h$i,scsi-id=$i,serial=LAB-SCSI-$h$i,vendor=DTLAB,product=BenchSCSI,logical_block_size=$ss,physical_block_size=4096")
 done
done
for i in 1 9 17; do
 disk N$i 256M
 args+=(-device "nvme,id=nv$i,serial=LAB-NVME-$i" -device "nvme-ns,drive=N$i,bus=nv$i,nsid=$i,logical_block_size=4096,physical_block_size=4096")
done
args+=(-device qemu-xhci,id=xhci,p2=6,p3=6)
for i in 1 2 3 4; do
 disk U$i 256M
 args+=(-device "usb-storage,bus=xhci.0,drive=U$i,serial=LAB-USB-$i")
done
timeout 750 qemu-system-x86_64 -machine q35,accel=tcg -cpu max -smp 2 -m 3072 -nodefaults \
    -no-reboot -display none -nic none -kernel vmlinuz -initrd guest.cpio.zst \
    -append 'console=ttyS0,115200 quiet panic=1 disktwin_guest=1' -serial file:"$r/console.log" \
    -chardev file,id=files,path="$r/out.tar" -device virtio-serial-pci \
    -device virtserialport,chardev=files,name=test,nr=1 "${args[@]}"
grep -E '^(START |END |RESULT |END_GUEST|smartctl |nvme version)' "$r/console.log" || true
mkdir "$r/out"
tar xf "$r/out.tar" -C "$r/out"
if ! python3 -IBS inspect.py "$r"; then
    tail -60 "$r/console.log"
    grep -E 'REVIEW|error|timeout|Traceback' "$r/out/messages" | tail -40 || true
    exit 1
fi
python3 -IBS disktwin.py --verify "$r"/out/DiskTwin-*.json --json > "$r/summary.json"
cp "$r/audit.json" "$GITHUB_WORKSPACE/guest.json"
