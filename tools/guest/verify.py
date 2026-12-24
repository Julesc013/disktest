"""W14-03/04 · A04/A11/A17/A20. Require the virtual controller to answer through SG_IO.

Only isolated order guests have this test identity. It receives new private files and no
external devices. Never include this fixture in the application or installer.
"""
import hashlib
from io import BytesIO, StringIO
import os
from pathlib import Path
import sys

UNIT = "naa.5000000000000031"
PORT = "naa.5000000000000041"
SIZE = 32 << 20
SECTOR = 512


def require_guest(mode):
    if (not __debug__ or os.geteuid()!=0 or mode not in ("verify","terminal")
            or "disktest_guest="+mode not in Path("/proc/cmdline").read_text().split()
            or Path("/sys/class/dmi/id/product_uuid").read_text().strip()!="00000000-0000-4000-8000-000000000014"
            or Path("/init").read_bytes()!=Path("/bench/tools/guest/init.sh").read_bytes()
            or {n.name for n in Path("/sys/class/block").glob("sd?")}!={"sda","sdb"}):
        raise SystemExit("Requires the isolated Verify guest")


def inspect(host, leases):
    """No substitution inside the guest. Check framing before taking write custody."""
    from disktest import linux_owner, sas_wire
    view = host.refresh()
    print("SAS endpoints",[link.peer for _,link in host.routes.values()],flush=True)
    assert len(view.rows)==1, view.excluded
    row, = view.rows
    link = host.routes[row.drive.device][1]
    assert row.drive.target.identity==UNIT and link.peer==(PORT,"naa.5000000000000011",0), link.peer
    with linux_owner.inspect_sas(row,leases,host.records) as owner:
        for name,page,size in (("supported",0,11), ("non-medium",6,9), ("write-errors",2,12),
                               ("read-errors",3,12), ("verify-errors",5,12), ("diagnostics",16,404),
                               ("ports",24,64), ("request-sense",None,18)):
            reply = sas_wire.observe(owner,name,timeout_ms=15000)
            print("Controller",name,len(reply.payload),reply.resid,reply.status,flush=True)
            assert reply.clean and len(reply.payload)==size
            assert reply.resid==(252 if page is None else 4096)-size
            if page is not None:
                assert reply.payload[:4]==bytes((page,0))+(size-4).to_bytes(2,"big")
        # A page outside the profile cannot return a fabricated zero counter.
        unknown = sas_wire.observe(owner,"endurance",timeout_ms=15000)
        assert unknown.status==2 and not unknown.clean and not unknown.payload
        assert unknown.sense[2]&15==5 and unknown.sense[12:14]==bytes((36,0))
        owner.check()
    print("Controller returned eight framed observations and rejected an unsupported page",flush=True)


def expected(session):
    """Generate the approved whole medium independently of the transfer buffers."""
    first = (1).to_bytes(8,"big")
    key = b"DiskTest/verify/v2\0"+bytes.fromhex(session)+hashlib.sha256(UNIT.encode()).digest()
    key += first+SECTOR.to_bytes(4,"big")
    digest = hashlib.sha256()
    for index in range(SIZE//SECTOR):
        block = hashlib.shake_256(key+index.to_bytes(8,"big")).digest(SECTOR)
        if index == 0:
            block = block[:510]+bytes(2)
        if index == 1:
            stamp = b"DiskTest-v2\0"+bytes.fromhex(session)+first
            block = stamp+block[len(stamp):]
        digest.update(block)
    return digest.hexdigest()


def run(host, leases):
    from disktest import sas_order
    from disktest.controls import Command
    from disktest.execution import control, run_session
    from disktest.report import export_prefix, verify_saved_report
    view = host.refresh()
    assert len(view.rows)==1,view.excluded
    row, station = host.select(view,1)
    d = row.drive
    assert (d.serial,d.target.identity,d.target.blocks,d.target.logical)==("DTGUEST01",UNIT,SIZE//SECTOR,SECTOR)
    assert d.model=="QEMU HARDDISK" and d.path in ("/dev/sda","/dev/sdb")
    print("Virtual SAS controller. Kernel data path",d.path,flush=True)
    with sas_order.acquire_native(row,leases,host.records,station=station) as order:
        assert order.layout.kind=="mbr" and order.layout.partitions==((2048,18432),)
        assert "read" not in order.workloads
        ui = order.intake(long_step="verify",tail_sample=True)
        ui.answer("VM14")
        ui.answer("QEMU")
        if not ui.preview.transfer:
            ui.answer("none")
        assert ui.preview.received_fingerprint
        print("Virtual MBR confirmed before Verify approval",flush=True)
        run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                    show=None,prompt=None,repaint=None,interactive=False,
                    suspend=lambda s:s.lost or s.possible or s.concerns)
        s = ui.session
        print("Virtual order decision",s.decision(),flush=True)
        assert s.decision().grade=="PASS" and s.decision().complete
        assert s.surface.coverage.count("compared")==SIZE//SECTOR
        assert not s.binding.scope[0].dependants and not Path(d.path+"1").exists()
        try:
            fd = os.open(d.path,os.O_RDONLY)
        except PermissionError:
            pass
        else:
            os.close(fd)
            raise AssertionError("unguarded disk during review")
        assert control(s,Command.EXIT)
        text = StringIO()
        export_prefix(host.records,s.journal_witness,text,native=order.recorder)
        verify_saved_report(host.records,BytesIO(text.getvalue().encode()))
        print("Kernel removed original child. Verified report and denied competing review open",flush=True)
    print("EXPECTED",expected(s.session_id),flush=True)


def exercise(mode):
    require_guest(mode)
    from disktest.workshop import HOST_RECORDS, LEASES, Workshop
    HOST_RECORDS.mkdir(mode=0o700)
    LEASES.mkdir(mode=0o700)
    host = Workshop(HOST_RECORDS)
    inspect(host,LEASES)
    if mode=="terminal":
        from disktest.workshop import supervised
        return supervised()
    run(host,LEASES)


if __name__=="__main__":
    if os.getppid()!=1 or len(sys.argv)!=1:
        raise SystemExit("Requires the isolated Verify guest")
    sys.path.insert(0,"/bench/source")
    exercise("verify")
