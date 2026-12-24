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
    assert not selected and "target port conflicts" in excluded[sample],excluded
    # Still exercise the read-only observer independently. This inventory
    # has no station, no native order and no means of requesting a write.
    from disktest import discovery, linux_station
    from disktest.picker import Picker
    node = Path("/sys/class/block")/Path(sample).name
    profile = discovery.Profile.observed(Path("/sys"),node,policy="inspection",
                                         io_pi=0,workloads=("read",))
    row, = discovery.scan(Picker(),HOST_RECORDS,(profile,)).rows
    assert row.drive.path==sample
    link = linux_station.attachment(Path("/sys"),row.drive.device)
    inspect(row,link.peer[0],HOST_RECORDS)


def inspect(row,peer,records):
    from disktest import linux_owner, linux_view, sas_wire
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

    print("Remote SAS peer",peer,"target port designators",identity.ports,flush=True)
    assert peer not in identity.ports
    print("Native picker excluded the contradictory target port before approval",flush=True)
    assert not list(records.iterdir())


if __name__=="__main__":
    main()
