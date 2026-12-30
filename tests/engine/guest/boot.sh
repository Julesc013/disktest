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
# A persistent read fault at 8 MiB on one additional private 32 MiB image.
# Keep the 16 MiB sample, the end of the image and every other device usable.
truncate -s 32M fault.img
cat >read-fault.conf <<'RULE'
[inject-error]
event = "read_aio"
iotype = "read"
errno = "5"
sector = "16384"
RULE
drives+=(-drive "id=fault,file=blkdebug:read-fault.conf:fault.img,format=raw,if=none,rerror=report"
         -device "scsi-hd,bus=scsi0.0,scsi-id=14,drive=fault,serial=LABFAULT")
# Four independent controllers. File size identifies the expected path, never the letter.
for item in sas:132 sata:136 usb:140 nvme:144; do
    name=${item%:*}
    truncate -s "${item#*:}M" "$name.img"
    drives+=(-drive "id=drive-$name,file=$name.img,format=raw,if=none")
done
drives+=(-device mptsas1068,id=hba
         -device scsi-hd,drive=drive-sas,bus=hba.0,scsi-id=0,lun=0,serial=LABSAS,wwn=0x5000abcd00000132
         -device ide-hd,drive=drive-sata,bus=ide.0,serial=LABSATA
         -device qemu-xhci,id=xhci
         -device usb-storage,drive=drive-usb,bus=xhci.0,serial=LABUSB
         -device nvme,drive=drive-nvme,serial=LABNVME)
# Occupy the other seven ports of the same guest HBA with separate private images.
for i in {1..7}; do
    truncate -s 128M "sas$i.img"
    drives+=(-drive "id=port$i,file=sas$i.img,format=raw,if=none"
             -device "scsi-hd,drive=port$i,bus=hba.0,scsi-id=$i,lun=0,serial=LABPORT$i,wwn=0x5000abcd0000014$i")
done
timeout 690 qemu-system-x86_64 -machine q35,accel=tcg -cpu max -m 1536 -smp 2 \
    -display none -serial stdio -monitor none -nic none -nodefaults -no-reboot \
    -kernel /image/kernel -initrd /image/root.gz -append 'console=ttyS0 rdinit=/init quiet disktest_synthetic=1 panic=1' \
    -device virtio-scsi-pci,id=scsi0 "${drives[@]}" | tee console
grep -q '^DISKTEST_SYNTHETIC_COMPLETE' console
for driver in mptsas ahci usb-storage nvme; do
    grep -q "^Verified controller $driver " console
done
grep -q '^Eight SAS orders overlapped on one controller' console
grep -q '^Verified resumed read against kernel offsets ' console
grep -q '^Verified persistent read error and retry ' console
grep -q '^Indexed guest sessions .* including 29 assessments' console
grep -q '^Confirmed typed source order with default HDD mode ' console
grep -q '^Confirmed eight typed PYZ orders with default HDD mode' console
