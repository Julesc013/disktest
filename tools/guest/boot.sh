#!/bin/bash
# No passthrough, KVM, host devices, network, monitor, shared directories or input paths.
set -euo pipefail
test "$(id -u)" -ne 0
cd "$(mktemp -d)"
failures=0
for controller in virtio-scsi-pci mptsas1068,sas_address=0x5000000000000011; do
    echo "Emulating $controller"
    cp /image/table sample
    truncate -s 32M sample
    cp --sparse=always /image/records neighbour
    sha256sum sample > before
    timeout 300 qemu-system-x86_64 -no-user-config -nodefaults -no-reboot \
        -accel tcg -cpu max -machine pc -smp 2 -m 1536 -display none -monitor none -serial stdio -nic none \
        -kernel /image/kernel -initrd /image/root.gz -append 'console=ttyS0 quiet panic=1 disktest_guest=1' \
        -device "$controller,id=scsi" \
        -drive file=sample,if=none,id=a,format=raw \
        -device scsi-hd,drive=a,bus=scsi.0,scsi-id=0,lun=0,serial=DTGUEST01,rotation_rate=7200,wwn=0x5000000000000031,port_wwn=0x5000000000000041 \
        -drive file=neighbour,if=none,id=b,format=raw \
        -device scsi-hd,drive=b,bus=scsi.0,scsi-id=1,lun=0,serial=DTGUEST02,rotation_rate=7200,wwn=0x5000000000000032,port_wwn=0x5000000000000042 \
        </dev/null | tr -d '\r' | tee console
    sha256sum -c before
    if [[ $(grep -cx 'DISKTEST GUEST PASS' console) != 1 ]]; then
        failures=$((failures+1))
    fi
done
test "$failures" = 0
