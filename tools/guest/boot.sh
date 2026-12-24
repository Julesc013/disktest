#!/bin/bash
# No passthrough, KVM, host devices, network, monitor, shared directories or input paths.
set -euo pipefail
test "$(id -u)" -ne 0
cd "$(mktemp -d)"
cp /image/table sample
truncate -s 32M sample
truncate -s 48M neighbour
timeout 300 qemu-system-x86_64 -no-user-config -nodefaults -no-reboot \
    -accel tcg -machine pc -smp 2 -m 1536 -display none -monitor none -serial stdio -nic none \
    -kernel /image/kernel -initrd /image/root.gz \
    -append 'console=ttyS0 quiet panic=1 disktest_guest=1' \
    -device virtio-scsi-pci,id=scsi \
    -drive file=sample,if=none,id=a,format=raw -device scsi-hd,drive=a,bus=scsi.0,serial=DTGUEST01 \
    -drive file=neighbour,if=none,id=b,format=raw -device scsi-hd,drive=b,bus=scsi.0,serial=DTGUEST02 \
    </dev/null | tr -d '\r' | tee console
test "$(grep -cx 'DISKTEST GUEST PASS' console)" = 1
