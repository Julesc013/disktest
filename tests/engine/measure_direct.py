"""A21–A23/A28. Concurrent profiled orders on one synthetic Linux host.

Every name, reply and regular file is created here. No user paths or devices.
All owners overlap at their first claimed write. In the reverse run a new
mount on the first target must halt only that order, before its first byte.
"""
from contextlib import contextmanager
import ctypes
import hashlib
from io import BytesIO, StringIO
import json
import multiprocessing as mp
import os
from pathlib import Path
from shutil import copytree
import sys
from time import monotonic, process_time
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"source"))

from disktest import linux_view, sas_order, sas_wire
from tests.engine.bench import RULES
from tests.engine.measure_sessions import counters
from tests.engine.test_direct_order import External, prepare
from tests.engine.test_discovery import rig
from tests.engine.test_linux_view import ROOT
from tests.engine.test_sas_capture import fixture, reply
from tests.engine.test_sas_wire import descriptor, page
from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control, run_session
from disktest.operator_io import export_prefix, verify_saved_report

UNIT, BLOCKS = 4096, 128


def _add(root, disk, i):
    # sdb backs the separate evidence volume.
    name = "sd" + chr(ord("b")+i)
    number = "8:%d" % (16*(i+1)) if i < 15 else "65:0"
    address = "0:0:%d:3" % i
    target = copytree(disk, disk.parent/name, symlinks=True)
    (target/"device").unlink()
    dev = copytree(disk/"device", disk.parent/address)
    (target/"device").symlink_to(dev)
    path = root/"class"/"scsi_device"/address
    path.mkdir()
    (path/"device").symlink_to(dev)
    sg = dev/"scsi_generic"/("sg%d" % i)
    (dev/"scsi_generic"/"sg0").rename(sg)
    (sg/"dev").write_text("21:%d\n" % i)
    bsg = dev/"bsg"/address
    (dev/"bsg"/"0:0:0:3").rename(bsg)
    (bsg/"dev").write_text("244:%d\n" % (i+3))
    (target/"dev").write_text(number+"\n")
    (root/"dev"/"block"/number).symlink_to(target)
    (target/"diskseq").write_text("%d\n" % (100+i))
    naa = "5000aabbcc22%04x" % (i*2)
    port = "5000aabbcc22%04x" % (i*2+1)
    for node in (target, dev):
        (node/"wwid").write_text("naa."+naa+"\n")
    (dev/"vpd_pg80").write_bytes(page(128, ("FICTION-%04d" % (i+1)).encode()))
    (dev/"vpd_pg83").write_bytes(page(131, descriptor(naa)+descriptor(port,port=True)))
    return target


def _expected(session):
    seed = b"DiskTest/verify/v2\0"+bytes.fromhex(session.session_id)
    seed += hashlib.sha256(session.plan.target.identity.encode()).digest()
    seed += (1).to_bytes(8,"big")+UNIT.to_bytes(4,"big")
    data = b"".join(hashlib.shake_256(seed+i.to_bytes(8,"big")).digest(UNIT) for i in range(BLOCKS))
    stamp = b"DiskTest-v2\0" + bytes.fromhex(session.session_id) + (1).to_bytes(8,"big")
    return data[:510]+bytes(2)+data[512:UNIT]+stamp+data[UNIT+len(stamp):]


def _worker(root, index, row, station, gate, fault, output):
    start, cpu = monotonic(), process_time()
    before = counters("io")
    records = root/"records"/str(index)
    image = root/("image%d" % index)
    drive = row.drive
    node = root/"devices"/Path(drive.path).name
    pages = fixture()
    for name, code in (("serial",80), ("identity",83)):
        pages[name] = reply(name,(node/"device"/("vpd_pg%d" % code)).read_bytes())
    pages["capacity"] = reply("capacity",(BLOCKS-1).to_bytes(8,"big")+UNIT.to_bytes(4,"big")+bytes(20))
    payloads = {p.command:p.payload for p in pages.values()}
    descriptor_checks = commands = written = 0
    write = os.pwritev

    def counted(fd, buffers, offset):
        nonlocal written
        if not os.path.samestat(os.fstat(fd),image.stat()):
            raise AssertionError("write to a different image")
        count = write(fd,buffers,offset)
        written += count
        return count

    def opened(fd, path):
        nonlocal descriptor_checks
        if path != drive.path or not os.path.samestat(os.fstat(fd),image.stat()):
            raise AssertionError("foreign file")
        descriptor_checks += 1
        return linux_view.Opened(drive.device,drive.target.instance,UNIT*BLOCKS,UNIT,False)

    def open_file(selected):
        if selected != drive:
            raise AssertionError("foreign selection")
        return os.open(image,os.O_RDWR | os.O_DIRECT | os.O_NOFOLLOW)

    def submit(fd, header):
        nonlocal commands
        if not os.path.samestat(os.fstat(fd),image.stat()):
            raise AssertionError("foreign transport")
        data = payloads[ctypes.string_at(header.cmdp,header.cmd_len)]
        if len(data) > header.dxfer_len:
            raise AssertionError("reply exceeds request")
        ctypes.memmove(header.dxferp,data,len(data))
        header.resid = header.dxfer_len-len(data)
        commands += 1
        return 0

    def acquire():
        return sas_order.acquire(row,root/"leases",records,sysfs=root,proc=root/"proc")

    with patch.object(os,"pwritev",counted), patch.object(sas_order,"_open_direct",open_file), patch.object(sas_wire,"_submit",submit), \
            patch.object(linux_view,"opened_disk",opened), patch.object(sas_order,"STATIONS",(station,)), \
            acquire() as order:
        ui = prepare(order,"verify",tail=True)
        claimed = None

        @contextmanager
        def together(ticket, cancelled):
            nonlocal claimed
            with order.transfer(ticket,cancelled) as job:
                if claimed is None:
                    if ticket.action.method != "write" or job.settled:
                        raise AssertionError("missed the front sample")
                    claimed = monotonic()
                    gate.wait()
                    if fault and index == 0:
                        (root/"proc/101/task/101/mountinfo").write_text(
                            ROOT+"67 31 8:0 / /changed rw - ext4 /dev/sda rw\n")
                    gate.wait()
                yield job

        run_session(lambda: order.start(ui,ui.preview), submit=order.submit, transfer=together,
                    show=None, prompt=None, repaint=None, interactive=False,
                    suspend=lambda s: s.lost or s.possible or s.concerns or s.sequence > 32)
        s = ui.session
        denied = fault and index == 0
        if claimed is None or bool(s.lost) != denied or s.decision().grade != (None if denied else "PASS"):
            raise AssertionError((index,s.decision(),s.lost))
        if written != (0 if denied else (BLOCKS+2)*UNIT):
            raise AssertionError("unexpected submitted bytes")
        if image.read_bytes() != (bytes(UNIT*BLOCKS) if denied else _expected(s)):
            raise AssertionError("wrong final bytes")
        if not denied and not control(s,Command.EXIT):
            raise AssertionError("order did not close")
        history = replay(records,s.journal_witness).history
        if (history.sample_bytes,history.principal_bytes) != ((0,0) if denied else (2*UNIT,BLOCKS*UNIT)):
            raise AssertionError("wrong byte evidence")
        buf = StringIO()
        export_prefix(records,s.journal_witness,buf,native=order.recorder)
        document = buf.getvalue().encode()
        verify_saved_report(records,BytesIO(document),incomplete=denied)
        (root/("report%d" % index)).write_bytes(document)
        output.send(dict(index=index,session=s.session_id,denied=denied,commands=commands,descriptor_checks=descriptor_checks,
                         written=written,
                         setup_s=claimed-start,elapsed_s=monotonic()-start,cpu_s=process_time()-cpu,
                         pss_kib=counters("smaps_rollup").get("Pss"),
                         write_bytes=counters("io")["write_bytes"]-before["write_bytes"],
                         journal_bytes=s.journal_witness.end,report_bytes=len(document)))


def batch(width, fault):
    start = monotonic()
    ctx = mp.get_context("fork")
    gate = ctx.Barrier(width+1,timeout=90)
    with rig(logical=UNIT,blocks=BLOCKS) as (scan,picker,profile,root,disk,*_):
        nodes = [disk]+[_add(root,disk,i) for i in range(1,width)]
        snapshot = scan()
        if len(snapshot.rows) != width:
            raise AssertionError(snapshot.excluded)
        rules = json.loads(RULES)
        rules["revision"] = profile.policy
        rules["profiles"]["hdd"]["write_limit_blocks"] = 2
        station = sas_order.Station(profile,json.dumps(rules),64*UNIT,2,External())
        workers, results = [], []
        try:
            for index in (reversed(range(width)) if fault else range(width)):
                (root/"records"/str(index)).mkdir(mode=0o700)
                (root/("image%d" % index)).write_bytes(bytes(UNIT*BLOCKS))
                row = picker.select(snapshot,"/dev/"+nodes[index].name)
                reader, writer = ctx.Pipe(duplex=False)
                child = ctx.Process(target=_worker,args=(root,index,row,station,gate,fault,writer))
                child.start()
                writer.close()
                workers.append((child,reader))
            gate.wait()
            # The parent inherited no worker leases. Independently attempt
            # the same selection while every first ticket is outstanding.
            for i,node in enumerate(nodes):
                selected = picker.select(snapshot,"/dev/"+node.name)
                def duplicate(drive):
                    if drive != selected.drive:
                        raise AssertionError("different selection")
                    return os.open(root/("image%d" % i),os.O_RDWR | os.O_DIRECT | os.O_NOFOLLOW)
                with patch.object(sas_order,"STATIONS",(station,)), patch.object(sas_order,"_open_direct",duplicate):
                    try:
                        with sas_order.acquire(selected,root/"leases",root/"records"/str(i),sysfs=root,proc=root/"proc"):
                            raise AssertionError("duplicate from another process")
                    except BlockingIOError:
                        pass
            gate.wait()
            for child, reader in workers:
                child.join(180)
                if child.exitcode != 0 or not reader.poll():
                    raise RuntimeError("order failed or timed out")
                results.append(reader.recv())
        finally:
            for child, reader in workers:
                if child.is_alive():
                    child.terminate()
                child.join(5)
                reader.close()
        if len({r["session"] for r in results}) != width:
            raise AssertionError("repeated session identity")
        if width > 1:
            for i in range(width):
                with (root/("report%d" % i)).open("rb") as f:
                    try:
                        verify_saved_report(root/"records"/str((i+1)%width), f, incomplete=fault and i==0)
                    except (ValueError,OSError):
                        continue
                    raise AssertionError("cross-session evidence accepted")
        return dict(width=width,late_mount=fault,elapsed_s=monotonic()-start,orders=results)


if __name__ == "__main__":
    print(json.dumps([batch(n,f) for n in (1,8,12,16) for f in (False,True)],indent=2))
