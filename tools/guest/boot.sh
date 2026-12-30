#!/bin/bash
# No passthrough, KVM, host devices, network, monitor, shared directories or input paths.
set -euo pipefail

# Each batch starts in its own scratch directory. A normal local invocation
# still runs the same complete sequence. No caller-supplied device or path.
orders=(ordersatbad ordersat orderssd orderbusy orderpause ordersmart orderfault orderread orderwrite orderpeer)
recovery=(traffic metered media writer issuer restored returned verify scratchfs scratch namespaces)
transport=(peer delayed late drain missed protection transient persistent interrupted alternate generation history limits alias terminal virtio sas)
list=false
if [[ ${1-} == --list ]]; then list=true; shift; fi
if (( $# > 1 )); then exit 2; fi
case ${1-all} in
    all) modes=("${orders[@]}" "${recovery[@]}" "${transport[@]}") ;;
    orders) modes=("${orders[@]}") ;;
    recovery) modes=("${recovery[@]}") ;;
    system) modes=(sas) ;;
    orderread|orderbusy|ordersat|orderfault) modes=("$1") ;;
    transport) modes=("${transport[@]}") ;;
    *) exit 2 ;;
esac
if [[ $list == true ]]; then
    printf '%s\n' "${modes[@]}"
    exit 0
fi
test "$(id -u)" -ne 0
cd "$(mktemp -d)"
# The second process opens the exact backing file writable without sending
# data. Its exclusion comes from the virtual controller's image lock. The
# guest cannot ask the parent for access or pass a pathname to this probe.
check_owner() {
    local line
    while IFS= read -r line; do
        printf '%s\n' "$line"
        if [[ $line == 'Managed order denied competing writer at Approved' ||
              $line == 'Managed order denied competing writer at Review action' ]]; then
            if qemu-io -f raw -c length sample > probe 2>&1; then
                echo 'Second controller unexpectedly acquired the image' >&2
                exit 1
            fi
            grep -Fq 'write" lock' probe || { cat probe >&2; exit 1; }
            echo 'Second controller denied by image lock'
        fi
    done
}
failures=0
for mode in "${modes[@]}"; do
    controller=mptsas1068,sas_address=0x5000000000000011
    marker=1
    media=rotation_rate=7200
    if [[ $mode == orderssd ]]; then media=rotation_rate=1,ver=E007; fi
    if [[ $mode == ordersat || $mode == ordersatbad ]]; then
        media='rotation_rate=7200,vendor=ATA,product=Example HDD ABCD,ver=E007'
    fi
    emulator=(qemu-system-x86_64)
    extra=()
    if [[ $mode == virtio ]]; then controller=virtio-scsi-pci; fi
    if [[ $mode == scratch || $mode == scratchfs ]]; then
        marker=$mode
        extra=(-uuid 00000000-0000-4000-8000-000000000014)
    elif [[ $mode == namespaces ]]; then
        marker=namespaces
        # Two nonconsecutive namespace identifiers share the stock controller.
        # A disk suffix is not evidence of an NSID.
        truncate -s 8M ns7
        truncate -s 12M ns19
        extra=(-device nvme,serial=DTNS001,id=nvm
               -drive file=ns7,if=none,id=n7,format=raw
               -device nvme-ns,drive=n7,nsid=7,logical_block_size=512,physical_block_size=512
               -drive file=ns19,if=none,id=n19,format=raw
               -device nvme-ns,drive=n19,nsid=19,logical_block_size=4096,physical_block_size=4096)
    elif [[ $mode != virtio && $mode != sas ]]; then
        marker=$mode
        emulator=(/controller -L /usr/share/qemu -bios /usr/share/seabios/bios-256k.bin)
        extra=(-uuid 00000000-0000-4000-8000-000000000014)
    fi
    echo "Emulating $controller ($mode)"
    if [[ $mode == ordersat* || $mode == orderssd || $mode == orderpause || $mode == orderread || $mode == ordersmart || $mode == orderfault || $mode == delayed || $mode == peer || $mode == drain || $mode == missed || $mode == issuer || $mode == media ]]; then
        : > sample
    else
        cp /image/table sample
    fi
    if [[ $mode == orderwrite ]]; then
        # Keep the valid received MBR but ensure no sector behind it can
        # pass the full-image comparison by simply leaving it alone.
        test "$(stat -c %s sample)" = 512
        head -c $((32*1024*1024-512)) /dev/zero | tr '\000' '\132' >> sample
    fi
    truncate -s 32M sample
    cp --sparse=always /image/records neighbour
    sha256sum sample > before
    if [[ $mode == scratch || $mode == scratchfs ]]; then
        sha256sum neighbour >> before
    elif [[ $mode == namespaces ]]; then
        sha256sum neighbour ns7 ns19 >> before
    fi
    if [[ $mode == order* ]]; then qemu-io -f raw -c length sample; fi
    printf 'DISKTEST BEGIN %s\n' "$mode"
    DISKTEST_GUEST_PROFILE="$mode" timeout 300 "${emulator[@]}" -no-user-config -nodefaults -no-reboot \
        -accel tcg -cpu max -machine pc -smp 2 -m 1536 -display none -monitor none -serial stdio -nic none \
        -kernel /image/kernel -initrd /image/root.gz -append "console=ttyS0 quiet panic=1 disktest_guest=$marker disktest_lifecycle=$mode" "${extra[@]}" \
        -device "$controller,id=scsi" \
        -blockdev driver=raw,file.driver=file,file.filename=sample,file.locking=on,node-name=a \
        -device scsi-hd,drive=a,bus=scsi.0,scsi-id=0,lun=0,serial=DTGUEST01,"$media",wwn=0x5000000000000031,port_wwn=0x5000000000000041 \
        -drive file=neighbour,if=none,id=b,format=raw \
        -device scsi-hd,drive=b,bus=scsi.0,scsi-id=1,lun=0,serial=DTGUEST02,rotation_rate=7200,wwn=0x5000000000000032,port_wwn=0x5000000000000042 \
        </dev/null 2>controller.log | stdbuf -oL tr -d '\r' | check_owner | tee console || {
            cat controller.log >&2
            exit 1
        }
    printf 'DISKTEST END %s\n' "$mode"
    cat controller.log >&2
    if [[ $mode == orderbusy ]]; then
        test "$(grep -cx 'Earlier writer excluded at drive selection' console)" = 1
        sha256sum -c before
    elif [[ $mode == ordersatbad ]]; then
        test "$(grep -cx 'Inconsistent ATA return registers excluded before order entry' console)" = 1
        sha256sum -c before
    elif [[ $mode == order* && $mode != orderpeer ]]; then
        test "$(grep -cx 'Second controller denied by image lock' console)" = 2
        qemu-io -f raw -c length sample
        grade=PASS
        method=${mode#order}
        if [[ $mode == ordersat ]]; then
            test "$(grep -cx 'Managed SAT report retained the full ATA identity and final health' console)" = 1
            method=read
        fi
        if [[ $mode == orderssd ]]; then
            test "$(grep -cx 'Managed SAS SSD measured 50 percent used and 91 percent spare' console)" = 1
            method=read
        fi
        if [[ $mode == orderpause ]]; then
            test "$(grep -cx 'Managed interrupt discarded draft and required a new approval' console)" = 1
            test "$(grep -cx 'Managed pause kept competing writer out through Resume' console)" = 1
            method=read
        fi
        if [[ $mode == orderfault ]]; then grade=FAIL; method=smart; fi
        # This counter belongs to the emulator, outside the guest journal.
        count=$(grep -cx "Controller observed reads of 65536 distinct target sectors" controller.log || true)
        if [[ $method == read ]]; then
            test "$count" = 1
        else
            test "$count" = 0
        fi
        test "$(grep -cx "Verified managed order $method" console)" = 1
        test "$(grep -cx 'Managed order denied competing writer at Approved' console)" = 1
        test "$(grep -cx 'Managed order denied competing writer at Review action' console)" = 1
        test "$(grep -cx "Installed verifier rejected the opposite grade and accepted the original $grade" console)" = 1
        : > wanted
        if [[ $mode != orderwrite ]]; then
            head -c 512 /dev/zero | tr '\000' '\245' > wanted
        fi
        truncate -s 32M wanted
        cmp sample wanted
        echo "Whole managed image matched after power down"
    elif [[ $mode == orderpeer ]]; then
        test "$(grep -cx 'Independent quiet port excluded before order entry' console)" = 1
        sha256sum -c before
    elif [[ $mode == delayed || $mode == peer || $mode == traffic ]]; then
        # Only the first sample was submitted. Check the entire image
        # independently of the command counter and the in-guest report.
        head -c 512 /dev/zero | tr '\000' '\245' > wanted
        truncate -s 32M wanted
        test "$(sha256sum wanted | cut -d' ' -f1)" = "$(sha256sum sample | cut -d' ' -f1)"
        echo "Interrupted image matched exactly one initial sample after power down"
    elif [[ $mode == late || $mode == terminal || $mode == verify || $mode == transient || $mode == media || $mode == writer || $mode == returned || $mode == metered ]]; then
        digest=$(sed -n 's/^EXPECTED \([0-9a-f]\{64\}\)$/\1/p' console)
        test "$digest" = "$(sha256sum sample | cut -d' ' -f1)"
        echo "Whole Verify image independently matched after power down"
    else
        sha256sum -c before
    fi
    if [[ $(grep -cx 'DISKTEST GUEST PASS' console) != 1 ]]; then
        failures=$((failures+1))
    fi
    if [[ $mode == traffic ]]; then
        test "$(grep -cx 'Excess received block prevented the second sample' console)" = 1
        test "$(grep -cx 'Installed verifier accepted only the original incomplete custody report' console)" = 1
    elif [[ $mode == metered ]]; then
        test "$(grep -cx 'All 65538 written blocks accounted for at review' console)" = 1
    fi
    if [[ $mode == media || $mode == verify || $mode == terminal || $mode == metered ]]; then
        grade=PASS
        if [[ $mode == media ]]; then grade=FAIL; fi
        test "$(grep -cx "Installed verifier rejected the opposite grade and accepted the original $grade" console)" = 1
    fi
    if [[ $mode == issuer || $mode == drain || $mode == missed || $mode == media ]]; then
        test "$(grep -cx 'Short diagnostic confirmed on the held guest attachment' console)" = 1
    fi
    if [[ $mode == issuer ]]; then
        test "$(grep -cx 'Installed recovery verified one active self-test after issuer loss, no grade' console)" = 1
        echo "Independent image comparison confirmed no diagnostic writes"
    fi
    if [[ $mode == media ]]; then
        test "$(grep -cx 'Installed FAIL verified after complete comparison and one final health check' console)" = 1
    fi
    if [[ $mode == writer ]]; then
        test "$(grep -cx 'Installed recovery verified written bytes without persistence or removal credit' console)" = 1
    fi
    if [[ $mode == restored ]]; then
        test "$(grep -cx 'Restored evidence directory after intent, confirmed absent write' console)" = 1
        test "$(grep -cx 'Installed verifier accepted only the original incomplete custody report' console)" = 1
        test "$(grep -cx 'Refused stale intent checkpoint after confirmed absence' console)" = 1
        echo "Independent image comparison confirmed unchanged partition and data"
    elif [[ $mode == returned ]]; then
        test "$(grep -cx 'Installed verifier accepted only the original incomplete custody report' console)" = 1
        test "$(grep -cx 'Confirmed full principal return without persistence or removal credit' console)" = 1
    fi
    if [[ $mode == verify ]]; then
        for name in disk partition sg bsg; do
            test "$(grep -cx "Refused competing reader before intake $name" console)" = 1
            test "$(grep -cx "Refused competing reader before intake alias-$name" console)" = 1
        done
        test "$(grep -cx 'Denied twelve competing opens before approval' console)" = 1
        test "$(grep -cx 'Denied twelve alias opens before approval' console)" = 1
        test "$(grep -cx 'Denied nine competing opens at final review' console)" = 1
        test "$(grep -cx 'Denied twelve alias opens after original partition removal' console)" = 1
        test "$(grep -cx 'Original endpoints reopened read-only after release' console)" = 1
        test "$(grep -cx 'Installed PASS verified after independent readers released the disk' console)" = 1
    fi
    if [[ $mode == alias || $mode == terminal || $mode == verify ]]; then
        for route in scan held; do
            test "$(grep -Ecx "Observation-us $route peak( [0-9]{1,20}){12}" console)" = 1
        done
    fi
    if [[ $mode == scratch || $mode == scratchfs ]]; then
        child=0
        if [[ $mode == scratchfs ]]; then child=25165824; fi
        test "$(grep -c '^Partition verified ' console)" = 6
        for row in '512 68608' '4096 90112'; do
            read -r unit cost <<< "$row"
            grep -qx "Partition verified $unit complete $cost $unit $child" console
            for stop in label clear; do
                grep -qx "Partition verified $unit $stop $cost 0 $child" console
            done
        done
    fi
    if [[ $mode == sas ]]; then
        test "$(grep -cx 'Interrupted removal recovered the exact system launcher' console)" = 1
        test "$(grep -cx 'DISKTEST VERIFIED SYSTEM RC20 upgrade rollback reupgrade Bash dash Zsh fish' console)" = 1
    fi
    printf 'DISKTEST VERIFIED %s %s\n' "$mode" "$(sha256sum console | cut -d' ' -f1)"
done
test "$failures" = 0
