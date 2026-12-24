"""Discover and inspect emulated drives. Never approve an order."""
import os
from pathlib import Path
import sys


def main():
    if os.getppid()!=1 or "disktest_guest=1" not in Path("/proc/cmdline").read_text().split():
        raise SystemExit("Requires the disposable DiskTest guest")
    sys.path.insert(0,"/bench/source")
    from disktest.workshop import HOST_RECORDS, Workshop
    from disktest import linux_owner, linux_view
    linux_owner.require_host(Path("/proc"))
    HOST_RECORDS.mkdir(mode=0o700)
    backing = HOST_RECORDS.stat().st_dev
    other, = [p for p in Path("/sys/class/block").glob("sd?") if int((p/"size").read_text())==98304]
    assert backing==Path("/dev",other.name).stat().st_rdev
    print("Evidence on separate ext4 disk",other.name,flush=True)
    nodes = linux_view._devices(Path("/sys"))
    for device,number in sorted(nodes.items()):
        if device.name.startswith("sd") and len(device.name)==3:
            print(device.name,number,linux_view._wwid(device),(device/"device").resolve(),flush=True)
    workshop = Workshop(HOST_RECORDS)
    survey = workshop.refresh()
    selected = {r.drive.path for r in survey.rows}
    excluded = dict(survey.excluded)
    print("Nominees",sorted(selected),"excluded",excluded,flush=True)
    assert "mount, records" in excluded["/dev/"+other.name]
    assert selected.isdisjoint(excluded) and selected.union(excluded)=={"/dev/sda","/dev/sdb"}
    sample, = {"/dev/sda","/dev/sdb"}-{"/dev/"+other.name}
    if "virtio" in str(other.resolve()):
        assert not selected and "direct HBA" in excluded[sample]
        return
    assert selected=={sample},excluded
    row, station = workshop.select(survey,1)
    inspect(row,station,HOST_RECORDS)


def inspect(row,station,records):
    from disktest import linux_owner, linux_view, sas_wire, sas_order
    from disktest.workshop import LEASES
    assert row.drive.serial=="DTGUEST01" and row.drive.target.blocks==65536
    assert linux_view.partition_map(row.scope,512)==((1,(2048,18432)),)
    LEASES.mkdir(mode=0o700)
    with linux_owner.inspect_sas(row,LEASES,records) as owner:
        names = ("inquiry","serial","identity","characteristics","capacity","supported")
        payloads = []
        for name in names:
            reply = sas_wire.observe(owner,name,timeout_ms=sas_wire.COMMAND_TIMEOUT_MS)
            print("SG_IO",name,"received",len(reply.payload),"residual",reply.resid,
                  "status",reply.status,"sense",reply.sense.hex(),flush=True)
            if name in ("inquiry","serial","identity","characteristics","capacity"):
                assert reply.clean
                payloads.append(reply.payload)
        assert (not reply.clean and reply.status==2 and reply.sense[2]&15==5
                and reply.sense[12:14]==bytes((32,0)))
        identity = sas_wire.identify(row.drive,tuple(payloads))
        print("Live and cached identity agree",identity,flush=True)
        assert identity.rotation==7200 and identity.blocks==65536
        owner.check()

    # The emulator has real inquiry data, but cannot supply the required
    # health log pages. It must never reach an approval prompt.
    peer = station.exclusion.expected.peer[0]
    print("Remote SAS peer",peer,"target port designators",identity.ports,flush=True)
    try:
        with sas_order.acquire_native(row,LEASES,records,station=station):
            raise AssertionError("emulated health cannot qualify this drive")
    except PermissionError as exc:
        assert peer not in identity.ports and str(exc)=="cannot bind SAS lease to the selected port",exc
        print("Native intake rejected the contradictory target port before approval",flush=True)
    assert not list(records.iterdir())


if __name__=="__main__":
    main()
