"""W14-03/04 · A04/A11/A17/A20. Disposable QEMU order with synthetic SAS logs.

Only the third VM has this test identity. It receives new private files and no
external devices. Never include this fixture in the application or installer.
"""
import ctypes
import hashlib
from io import BytesIO, StringIO
import os
from pathlib import Path
import sys
from unittest.mock import patch

UNIT = "naa.5000000000000031"
PORT = "naa.5000000000000041"
SIZE = 32 << 20
SECTOR = 512


def require_guest():
    if (not __debug__ or os.getppid()!=1 or len(sys.argv)!=1
            or "disktest_guest=verify" not in Path("/proc/cmdline").read_text().split()
            or Path("/sys/class/dmi/id/product_uuid").read_text().strip()!="00000000-0000-4000-8000-000000000014"
            or Path("/init").read_bytes()!=Path("/bench/tools/guest/init.sh").read_bytes()
            or {n.name for n in Path("/sys/class/block").glob("sd?")}!={"sda","sdb"}):
        raise SystemExit("Requires the isolated Verify guest")


def firmware(link):
    from disktest import sas_wire
    from disktest.simulation.direct_fixture import fixture, page
    remote, local, number = link.peer
    assert remote == UNIT and local != PORT
    phy = bytearray(52)
    phy[3:8] = bytes((48,16,10,8,0))
    phy[8:24] = bytes.fromhex(PORT[4:]+local[4:])
    phy[24] = number
    phy[50] = 12
    ports = bytes.fromhex("1800003c0001033806000901")+phy
    data = {name:reply.payload for name,reply in fixture().items()
            if name.endswith("errors") or name=="non-medium"}
    data.update(supported=bytes.fromhex("0000000700020305061018"),diagnostics=page(),ports=ports)
    data["request-sense"] = bytes.fromhex("700000000000000a")+bytes(10)
    packets = {sas_wire.COMMANDS[name][0]:raw for name,raw in data.items()}
    submit = sas_wire._submit

    def simulated(fd, header):
        command = ctypes.string_at(header.cmdp,header.cmd_len)
        if command not in packets:
            # Real SG_IO for every inquiry, VPD, capacity and any unexpected command.
            return submit(fd, header)
        raw = packets[command]
        assert header.dxfer_direction == -3 and len(raw)<=header.dxfer_len
        ctypes.memmove(header.dxferp,raw,len(raw))
        header.resid = header.dxfer_len-len(raw)
        return 0
    return simulated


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
    print("Synthetic firmware and target port. Kernel data path",d.path,flush=True)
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
        import time
        def record(code, offset, exc):
            if ("/disktest/" in code.co_filename
                    and isinstance(exc,(ValueError,OSError,RuntimeError))
                    and not isinstance(exc, FileNotFoundError)):
                print("Observation",code.co_name,code.co_firstlineno,str(exc)[:200],flush=True)

        def stop(s):
            print("Settlement",int(time.monotonic()),s.sequence,s.principal_blocks,
                  "lost",s.lost,"possible",s.possible,"concerns",s.concerns,flush=True)
            return s.lost or s.possible or s.concerns
        m = sys.monitoring
        m.use_tool_id(m.DEBUGGER_ID,"guest")
        m.register_callback(m.DEBUGGER_ID,m.events.RAISE,record)
        m.set_events(m.DEBUGGER_ID,m.events.RAISE)
        run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                    show=None,prompt=None,repaint=None,interactive=False,
                    suspend=stop)
        m.set_events(m.DEBUGGER_ID,0)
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


def main():
    require_guest()
    sys.path.insert(0,"/bench/source")
    from disktest import linux_station, sas_wire
    from disktest.workshop import HOST_RECORDS, LEASES, Workshop
    HOST_RECORDS.mkdir(mode=0o700)
    LEASES.mkdir(mode=0o700)
    host = Workshop(HOST_RECORDS)
    original = host.refresh()
    assert not original.rows and any("target port conflicts" in message for _,message in original.excluded)
    link, = [link for _,link in host.routes.values() if link.peer[0]==UNIT]
    address = linux_station._address

    def virtual_port(node):
        # Only the test HBA's remote address is synthetic. Page 83h, both
        # sides of the ownership checks and the data device are unchanged.
        value = address(node)
        return PORT if node.parent.name=="sas_device" and value==UNIT else value

    with patch.object(linux_station,"_address",virtual_port), patch.object(sas_wire,"_submit",firmware(link)):
        run(host,LEASES)


if __name__=="__main__":
    main()
