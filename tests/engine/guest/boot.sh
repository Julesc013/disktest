#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
cd "$(mktemp -d)"
# No host paths or devices. Both kernels and all test media are guest-local.
drives=()
for i in {0..13}; do
    length=160M
    block=512
    rate=""
    # Keep a real long read in flight long enough for a human-sized control input.
    if [[ "$i" == 1 ]]; then block=4096; rate=",bps_rd=16777216"; fi
    if (( i >= 3 )); then length=2097664; fi
    if (( i == 13 )); then length=4194816; rate=",bps_wr=131072"; fi
    truncate -s "$length" "unit$i"
    drives+=(-drive "id=d$i,file=unit$i,format=raw,if=none$rate"
             -device "scsi-hd,bus=scsi0.0,scsi-id=$i,drive=d$i,serial=DEMO0$i,logical_block_size=$block,physical_block_size=$block")
done
timeout 360 qemu-system-x86_64 -machine q35,accel=tcg -cpu max -m 1536 -smp 2 \
    -display none -serial stdio -monitor none -nic none -nodefaults -no-reboot \
    -kernel /image/kernel -initrd /image/root.gz -append 'console=ttyS0 rdinit=/init quiet disktest_synthetic=1 panic=1' \
    -device virtio-scsi-pci,id=scsi0 "${drives[@]}" | tee console
grep -q '^DISKTEST_SYNTHETIC_COMPLETE' console
