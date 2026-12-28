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
BEFORE_LAYOUT = {
    "persistent":"closing SAS log did not confirm the disabled phy",
    "interrupted":"incomplete SAS phy control and discover page",
    "limits":"inconsistent SAS physical link limits",
    "alias":"SAS port conflicts with logical unit identity",
}
AFTER_APPROVAL = {
    "alternate":"Multiple active SAS ports",
    "generation":"SAS port map or generation changed",
}
FIRMWARE = ("drain","missed","issuer","media")
MOVED = ("restored","returned")
METERED = ("metered","traffic")
INSTALLED = ("verify","media","issuer","writer",*MOVED,*METERED)
ORDERS = ("delayed","peer","late","verify","writer",*MOVED,*METERED,"transient","history","protection",*FIRMWARE,*BEFORE_LAYOUT,*AFTER_APPROVAL)


def require_guest(mode):
    if (not __debug__ or os.geteuid()!=0 or mode not in (*ORDERS,"terminal","orderssd","orderpause","orderbusy","orderread","orderwrite","orderpeer","ordersmart","orderfault")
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


def negative(order, ui, mode):
    """Check an adverse command on either side of actual approval."""
    if mode=="history":
        try:
            order.start(ui,ui.preview)
        except PermissionError as exc:
            assert str(exc)=="active, missing or changed diagnostic history",str(exc)
        else:
            raise AssertionError("accepted a failed diagnostic during approval")
        # The target reports the original page on any subsequent history
        # request. DiskTest must still refuse to consume the preview.
        try:
            order.start(ui,ui.preview)
        except PermissionError:
            assert order.session is None and not order.owner._active
        else:
            raise AssertionError("restored history revived the claim")
    else:
        s = order.start(ui,ui.preview)
        assert s is ui.session and not s.lost
        try:
            order.owner.inspect_idle(s.evidence_scope)
        except PermissionError as exc:
            assert str(exc)==AFTER_APPROVAL[mode],str(exc)
        else:
            raise AssertionError("lost route survived approval")
        assert not order.owner._active and not s.review_binding(s.clock)
        assert s.lost and s.decision().grade!="PASS" and not s.decision().complete
    assert not order.owner.submitted_bytes
    print("Withdrew before first write",mode,flush=True)


def firmware_station(host,row,station):
    """Only this fixture advertises the explicit short-test capability."""
    from dataclasses import replace
    from disktest import discovery, sas_order
    from disktest.procedure import SHORT_SELF_TEST
    profile = replace(station.profile,diagnostics=(SHORT_SELF_TEST,))
    view = discovery.scan(host.picker,host.records,(profile,),proc=sas_order.PROC,sysfs=sas_order.SYSFS)
    assert len(view.rows)==1,view.excluded
    fresh = host.picker.select(view,1)
    expected = replace(row.drive.target,short_self_test_supported=True)
    assert fresh.drive==replace(row.drive,target=expected)
    return fresh,replace(station,profile=profile,diagnostic_polls=8)


def guarded(path, access=os.O_RDONLY):
    import errno
    try:
        fd = os.open(path,access|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
    except PermissionError as exc:
        if exc.errno!=errno.EPERM:
            raise
        return
    os.close(fd)
    raise AssertionError("competing open allowed while the claim was held")


def report(order,s):
    from disktest.report import export_prefix, verify_saved_report
    text = StringIO()
    folder = order.recorder.directory
    export_prefix(folder,s.journal_witness,text,native=order.recorder)
    data = text.getvalue().encode()
    verify_saved_report(folder,BytesIO(data),incomplete=s.lost)
    if s.lost:
        try:
            verify_saved_report(folder,BytesIO(data))
        except ValueError:
            return data
        raise AssertionError("incomplete report also verified as complete")
    return data


def launch(s,method):
    action = s.choose(s.clock)
    assert action.method==method,action
    return s.launch(action,s.plan.target,s.clock)


def settle(order,ui,mode):
    """Prove acceptance, continuing custody, no restart and the actual saved disposition."""
    import json
    from disktest.controls import Actor, Command
    from disktest.execution import control
    from disktest.model import SelfTestOutcome
    from disktest.procedure import SHORT_SELF_TEST
    s = order.start(ui,ui.preview)
    order.submit(launch(s,"baseline"),s.clock)
    ticket = launch(s,SHORT_SELF_TEST)
    poll = order.submit(ticket,s.clock)
    assert poll and s._diagnostic.accepted and s.active is ticket
    poll(s.clock+1)
    if mode=="issuer":
        import signal
        assert s.active is ticket and s._diagnostic.started
        assert not order.owner.submitted_bytes and s.decision().grade is None
        guarded(order.drive.path)
        os.kill(os.getpid(),signal.SIGKILL)
        raise AssertionError("issuer survived")
    if mode=="media":
        from disktest.execution import run_session
        for turn in range(2):
            assert s.active is ticket and s._diagnostic.started
            assert not order.owner.submitted_bytes and s.decision().grade is None
            guarded(order.drive.path)
            poll(s.clock+1)
        assert not s.active and not s.lost and not s.possible
        assert s.diagnostics[SHORT_SELF_TEST].outcome is SelfTestOutcome.MEDIA_FAILURE
        assert s.decision().grade=="FAIL" and "final health" in s.decision().missing
        run_session(lambda:s,submit=order.submit,transfer=order.transfer,
                    show=None,prompt=None,repaint=None,interactive=False,
                    suspend=lambda r:r.lost or r.possible or r.sequence>64 or r.attempts["post"]>1)
        assert s.choose(s.clock).method=="review" and s.stop is None,s.decision()
        assert s.surface.coverage.count("compared")==SIZE//SECTOR
        assert s.attempts["write"]==2 and s.attempts["post"]==1
        assert s.proofs["verify"]<s.proofs["post"] and SHORT_SELF_TEST not in s.proofs
        assert not s.decision().missing and not s.decision().complete
        assert control(s,Command.EXIT) and s.closed and s.decision().grade=="FAIL"
        data = report(order,s)
        assert [line for line in data.splitlines() if line.startswith(b"Result  ")]==[b"Result  FAIL"]
        assert b"Confirmed failures  short-self-test" in data and data.count(b"post  ok\n")==1
        phases = ["before","accepted","active","active","terminal"]
    elif mode=="drain":
        assert s.active is ticket and s._diagnostic.started
        assert control(s,Command.INTERRUPT)
        assert control(s,Command.END)
        for turn in range(2):
            assert s.active is ticket and s.actor is Actor.DRAINING and not s.lost
            assert not order.owner.submitted_bytes and s.decision().grade is None
            guarded(order.drive.path)
            poll(s.clock+1)
        assert s.active is None and not s.lost and not s.possible
        assert s.diagnostics[SHORT_SELF_TEST].outcome is SelfTestOutcome.PASSED
        for method in ("verify","post"):
            order.submit(launch(s,method),s.clock)
        assert s.choose(s.clock).method=="review"
        assert control(s,Command.EXIT)
        phases = ["before","accepted","active","active","terminal"]
    else:
        assert mode=="missed" and s.active is None and s.lost and s.possible
        assert SHORT_SELF_TEST not in s.diagnostics
        assert s.choose(s.clock+3600).method not in ("write","pattern",SHORT_SELF_TEST)
        phases = ["before","accepted","lost"]
    if mode!="media":
        assert s.decision().grade is None and not s.decision().complete and not order.owner.submitted_bytes
        report(order,s)
    rows = [json.loads(line) for line in (order.recorder.directory/"sas.jsonl").read_text().splitlines()]
    tests = [r for r in rows if r["method"]==SHORT_SELF_TEST]
    assert [r["phase"] for r in tests]==phases,tests
    assert [r["replies"][0][0] for r in tests if r["phase"]=="accepted"]==["1d2000000000"]
    if mode=="media":
        from disktest.sas_wire import COMMANDS
        pages = [bytes.fromhex(reply[1]) for row in tests for reply in row["replies"]
                 if reply[0]==COMMANDS["diagnostics"][0].hex()]
        assert len(pages)==4 and all(len(raw)==404 for raw in pages)
        assert pages[0][88:90]==bytes((0xe0,64))
        assert [raw[8] for raw in pages[1:]]==[0x2f,0x2f,0x27]
        for raw in pages[1:]:
            for i in range(6):
                offset = 4+20*i
                assert raw[offset+22:offset+40]==pages[0][offset+2:offset+20]
        return s.session_id,data
    print("Verified firmware report",mode,phases,"no writes",flush=True)


def relocate(folder):
    """Restore exactly the original name and inode before the next check."""
    away = folder.with_name("away")
    before = folder.lstat()
    assert not away.exists()
    folder.rename(away)
    assert not folder.exists()
    away.rename(folder)
    assert os.path.samestat(before,folder.lstat())


def restored(order,ui):
    """Move the actual ext4 evidence directory between intent and the first data request."""
    from disktest.evidence import replay, Settlement
    require_guest("restored")
    s = order.start(ui,ui.preview)
    order.submit(launch(s,"baseline"),s.clock)
    ticket = launch(s,"write")
    folder = order.recorder.directory
    with order.transfer(ticket,lambda:False) as job:
        s.check_pending_intent(ticket)
        relocate(folder)
        job.poll(s.clock)
        assert job.settled
    assert s.lost and not s.possible and not order.owner._active
    assert not order.owner.submitted_bytes and s.decision().grade is None
    saved = replay(folder,s.journal_witness)
    assert saved.verified and not saved.history.outstanding and not saved.history.unresolved
    assert saved.history.review.method=="custody" and saved.history.review.decision==s.decision()
    assert [r.effect for r in saved.synced if isinstance(r,Settlement)]==["absent"]
    print("Restored evidence directory after intent, confirmed absent write",flush=True)
    return report(order,s)


def returned(order,ui):
    """Lose custody between the final kernel return and the worker's settlement."""
    from disktest.evidence import replay
    from disktest.execution import run_session
    require_guest("returned")
    folder = order.recorder.directory
    seen = []

    def pulse(s,now):
        if not s.active or s.active.action.method!="pattern" or s.last_progress!=SIZE or seen:
            return
        assert s.active.action.span==(0,SIZE//SECTOR)
        s.check_pending_intent(s.active)
        seen.append(s.active)
        relocate(folder)

    run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                show=None,prompt=None,repaint=None,interactive=False,pulse=pulse,
                suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>16)
    s = ui.session
    assert len(seen)==1 and s.effect_ticket is seen[0] and s.lost and not s.approved
    assert s.possible==(0,SIZE//SECTOR) and s.decision().grade is None
    assert s.attempts["pattern"]==1 and s.attempts["write"]==2
    assert not any(s.surface.coverage.count(k) for k in ("written","persisted","compared"))
    assert Path(order.drive.path+"1").exists()
    saved = replay(folder,s.journal_witness)
    h = saved.history
    assert saved.verified and h.unresolved and not h.outstanding and h.review is None
    assert h.write_progress==(SIZE,SIZE) and h.principal_bytes==SIZE and h.pending_write is None
    body = report(order,s)
    assert b"Full write returns  bytes [0, 33554432)  Persistence unconfirmed" in body
    assert b"Successful readback  0 bytes" in body and b"Outstanding effect  #" in body
    print("EXPECTED",expected(s.session_id),flush=True)
    return body


def traffic(order,ui):
    """The controller reports one more block than the single issued sample."""
    from disktest.diagnostics import Trace
    from disktest.evidence import Settlement, observer, replay
    from disktest.execution import run_session
    from disktest.sas_wire import COMMANDS

    observed = []
    class Witness(Trace):
        def event(self,event,**values):
            if event == "sas" and values["batch"].get("phase") == "recheck":
                for reply in values["batch"]["replies"]:
                    if reply[0] == COMMANDS["statistics"][0].hex():
                        payload = bytes.fromhex(reply[1])
                        assert len(payload) == 72 and payload[:8] == bytes.fromhex("1900004400010240")
                        observed.append(int.from_bytes(payload[24:32],"big"))

    require_guest("traffic")
    assert order.owner.initial.received == 700
    token = observer.set(Witness())
    try:
        run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                    show=None,prompt=None,repaint=None,interactive=False,
                    suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>12)
    finally:
        observer.reset(token)
    s = ui.session
    assert observed == [700,702],observed
    assert s.lost and not s.possible and not s.approved and not order.owner._active
    assert s.attempts["write"] == 2 and order.owner.submitted_bytes == SECTOR
    assert Path(order.drive.path+"1").exists() and s.decision().grade is None
    saved = replay(order.recorder.directory,s.journal_witness)
    h = saved.history
    assert saved.verified and not h.outstanding and not h.unresolved
    assert h.sample_bytes == SECTOR and h.principal_bytes == 0 and h.review.method == "custody"
    assert [r.effect for r in saved.synced if isinstance(r,Settlement)][-1] == "absent"
    print("Excess received block prevented the second sample",flush=True)
    return report(order,s)


def protection(order,ui):
    """Require a PI change in the actual late READ CAPACITY reply, not just any refusal."""
    from disktest.diagnostics import Trace
    from disktest.evidence import observer
    from disktest.sas_wire import COMMANDS

    class Witness(Trace):
        def event(self,event,**values):
            if event=="sas-station" and values.get("reason"):
                evidence.extend(values["replies"])

    s = order.start(ui,ui.preview)
    order.submit(launch(s,"baseline"),s.clock)
    ticket = launch(s,"write")
    evidence = []
    token = observer.set(Witness())
    try:
        with order.transfer(ticket,lambda:False) as job:
            job.poll(s.clock)
            assert job.settled
    finally:
        observer.reset(token)
    capacities = [bytes.fromhex(r[1]) for r in evidence if r[0]==COMMANDS["capacity"][0].hex()]
    assert len(capacities)==1 and len(capacities[0])==32 and capacities[0][12]==3,capacities
    assert s.lost and not s.possible and not order.owner._active
    assert not order.owner.submitted_bytes and s.decision().grade is None
    report(order,s)
    print("Verified changed protection before first write and incomplete report",flush=True)


def endpoints(path):
    unit = Path("/sys/class/block",Path(path).name,"device")
    sg, = (unit/"scsi_generic").iterdir()
    bsg, = (unit/"bsg").iterdir()
    return Path(path),Path("/dev",sg.name),Path("/dev/bsg",bsg.name)


def competing(path, *, partition=False):
    """Separate opens inside the isolated guest. Never issue a command."""
    names = endpoints(path)
    if partition:
        names += (Path(str(path)+"1"),)
    for name in names:
        for access in (os.O_RDONLY,os.O_WRONLY,os.O_RDWR):
            guarded(name,access)


def same_endpoints(path, original):
    assert endpoints(path)==tuple(original)
    for node, before in original.items():
        after = node.lstat()
        assert os.path.samestat(before,after) and before.st_rdev==after.st_rdev


def released(path, original):
    """Only after the guest's owner exits may the original endpoints reopen."""
    require_guest("verify")
    same_endpoints(path,original)
    assert not Path(str(path)+"1").exists()
    for node in original:
        fd = os.open(node,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        try:
            assert os.path.samestat(os.fstat(fd),original[node])
        finally:
            os.close(fd)
    print("Original endpoints reopened read-only after release",flush=True)


def previous_openers(host,leases):
    """Test both guest names and distinct inodes for the same four device numbers."""
    import errno
    import select
    import stat
    import subprocess
    from disktest import sas_order
    require_guest("verify")
    reader = """import os,sys
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
print('held',flush=True)
assert sys.stdin.buffer.read(1)==b'x'
assert os.path.samestat(os.fstat(fd),os.lstat(sys.argv[1]))
os.close(fd)
"""
    names = ("disk","partition","sg","bsg")
    aliases = {}
    for name in names * 2:
        view = host.refresh()
        assert len(view.rows)==1,view.excluded
        row,station = host.select(view,1)
        disk = row.drive.path
        assert row.drive.target.identity==UNIT and disk in ("/dev/sda","/dev/sdb")
        _,sg,bsg = endpoints(disk)
        original = Path({"disk":disk,"partition":disk+"1","sg":sg,"bsg":bsg}[name])
        alternate = name in aliases
        if alternate:
            path = aliases[name]
            source = original.lstat()
            kind = stat.S_IFBLK if name in ("disk","partition") else stat.S_IFCHR
            assert stat.S_IFMT(source.st_mode) == kind
            os.mknod(path,kind|0o600,source.st_rdev)
            other = path.lstat()
            assert not os.path.samestat(source,other) and other.st_rdev == source.st_rdev
        else:
            path = original
            aliases[name] = Path("/dev/guest-verify-"+name)
        with subprocess.Popen([sys.executable,"-IBS","-c",reader,path],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as peer:
            assert select.select([peer.stdout],[],[],20)[0] and peer.stdout.readline()==b"held\n"
            try:
                with sas_order.acquire_native(row,leases,host.records,station=station):
                    raise AssertionError("admitted a disk with an earlier reader")
            except OSError as exc:
                busy = exc.errno in (errno.EBUSY,errno.EAGAIN) and exc.filename in (disk,str(original))
                if not busy and str(exc)!="selected disk or command endpoint is already open":
                    raise
            assert not list(host.records.iterdir()) and peer.poll() is None
            peer.communicate(b"x",timeout=10)
            assert peer.returncode==0
        print("Refused competing reader before intake",("alias-" if alternate else "")+name,flush=True)
    return {node:node.lstat() for node in aliases.values()}


def check_aliases(aliases):
    """The original child number stays in scope after its normal name disappears."""
    require_guest("verify")
    assert len(aliases)==4
    for path, original in aliases.items():
        assert os.path.samestat(path.lstat(),original)
        for access in (os.O_RDONLY,os.O_WRONLY,os.O_RDWR):
            guarded(path,access)


def delayed(order,ui,peer):
    """Deliver Ctrl+C and End through the foreground during a kernel write."""
    import signal
    from time import monotonic
    from disktest.controls import Actor, Command
    from disktest.execution import control, run_session
    from disktest.diagnostics import Trace
    from disktest.evidence import observer
    from disktest.sas_wire import COMMANDS

    rejected = []
    class Witness(Trace):
        def event(self,event,**values):
            if event=="sas-station" and values.get("reason")=="Multiple active SAS ports":
                rejected.extend(bytes.fromhex(r[1]) for r in values["replies"]
                                if r[0]==COMMANDS["ports"][0].hex())

    flags = Path("/sys/class/block",Path(order.drive.path).name,"inflight")
    observed = []
    pending = []

    def outstanding():
        return tuple(map(int,flags.read_text().split()))==(0,1)

    def pulse(s,now):
        if not s.active or s.active.action.method!="write" or not outstanding():
            return
        if not pending:
            pending.append(s.active)
            observed.append(monotonic())
            os.kill(os.getpid(),signal.SIGINT)
        elif s.actor is Actor.DRAINING and len(observed)==2:
            assert s.stop is Command.END and s.active is pending[0]
            assert not order.owner.submitted_bytes and not s.decision().grade
            competing(order.drive.path)
            assert outstanding()
            observed.append(monotonic())

    def show(s,now):
        assert len(observed)==1 and outstanding()
        assert s.actor is Actor.PAUSE_REQUESTED and s.active is pending[0]
        assert s.decision().grade is None and "write" not in s.proofs
        guarded(order.drive.path)
        observed.append(monotonic())
        assert os.write(master,b"end\n")==4

    master,slave = os.openpty()
    original = sys.stdin
    token = observer.set(Witness())
    try:
        with os.fdopen(slave,"r") as stream:
            sys.stdin = stream
            run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                        show=show,prompt=input,repaint=lambda s,now:None,interactive=True,pulse=pulse,
                        suspend=lambda s:s.lost or s.possible or s.concerns or "write" in s.proofs and not s.stop)
    finally:
        observer.reset(token)
        sys.stdin = original
        os.close(master)
    s = ui.session
    assert len(observed)==3 and not outstanding(),observed
    assert s.stop is Command.END and s.active is None and order.owner.submitted_bytes==SECTOR
    print("Nine competing block and generic opens refused while the write was pending",flush=True)
    if peer:
        assert len(rejected)==1 and len(rejected[0])==124,rejected
        assert rejected[0][76:79]==bytes.fromhex("100908")
        assert rejected[0][88:96]==bytes.fromhex("5000000000000012")
        assert s.lost and not order.owner._active and "write" not in s.proofs
        assert not s.review_binding(s.clock) and not s.review_options()
        assert s.decision().grade is None and not s.decision().complete
        report(order,s)
        print("New initiator observed after submission. No credit, no second write, verified incomplete report",flush=True)
        return
    assert not rejected and not s.lost and not s.possible
    assert s.proofs["write"]==pending[0].sequence
    assert s.proofs["write"] < s.proofs["flush"] < s.proofs["post"]
    assert s.decision().grade is None and not s.decision().complete
    guarded(order.drive.path)
    assert control(s,Command.EXIT)
    report(order,s)
    print("Ctrl+C and End observed with write pending. Panel ms",round(1000*(observed[1]-observed[0])),
          "draining ms",round(1000*(observed[2]-observed[0])),"one sample then flush and post",flush=True)


def close(order,s,late):
    """A completed comparison is not permission to keep a stale PASS."""
    from disktest.controls import Command
    from disktest.diagnostics import Trace
    from disktest.evidence import observer
    from disktest.execution import control
    from disktest.sas_wire import COMMANDS
    replies = []

    class History(Trace):
        def activity(self,witness,reply,*,station=None):
            if reply and reply[0]==COMMANDS["diagnostics"][0].hex():
                replies.append(bytes.fromhex(reply[1]))

    submitted = order.owner.submitted_bytes
    token = observer.set(History())
    try:
        accepted = control(s,Command.EXIT)
    finally:
        observer.reset(token)
    # Exit is provisional through the final diagnostic. Its return value
    # and the closed state must agree with the report checked below.
    assert accepted is (not late) and s.closed is accepted
    assert order.owner.submitted_bytes==submitted
    assert len(replies)==1 and len(replies[0])==404
    assert replies[0][8]==(0x27 if late else 0)
    if late:
        assert s.lost and not order.owner._active
        assert s.decision().grade is None and not s.decision().complete
        assert not s.review_binding(s.clock) and not s.review_options()
        print("An unsolicited failed diagnostic at Exit withdrew the earlier PASS",flush=True)
    else:
        assert not s.lost and s.decision().grade=="PASS" and s.decision().complete
    return report(order,s)


def interrupt_write(order,ui):
    """Stop this guest issuer after the principal receipt and before its barrier."""
    import signal
    from disktest.execution import run_session
    require_guest("writer")

    def cut(s,ticket,now):
        assert ticket.action.method=="pattern" and ticket.action.span==(0,SIZE//SECTOR)
        assert not s.active and not s.lost and not s.possible
        assert s.attempts["pattern"]==1 and s.attempts["write"]==2
        assert s.surface.coverage.count("written")==SIZE//SECTOR
        assert s.choose(now).method=="flush" and s.decision().grade is None
        assert Path(order.drive.path+"1").exists()
        print("EXPECTED",expected(s.session_id),flush=True)
        os.kill(os.getpid(),signal.SIGKILL)
        raise AssertionError("writer survived")

    run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                show=None,prompt=None,repaint=None,interactive=False,settled=cut,
                suspend=lambda s:s.lost or s.possible or s.sequence>16)
    raise AssertionError("principal write did not settle")


def run(host, leases, mode, *, aliases=None):
    from disktest import sas_order
    from disktest.execution import run_session
    view = host.refresh()
    assert len(view.rows)==1,view.excluded
    row, station = host.select(view,1)
    if mode in FIRMWARE:
        row, station = firmware_station(host,row,station)
    d = row.drive
    assert (d.serial,d.target.identity,d.target.blocks,d.target.logical)==("DTGUEST01",UNIT,SIZE//SECTOR,SECTOR)
    assert d.model=="QEMU HARDDISK" and d.path in ("/dev/sda","/dev/sdb")
    print("Virtual SAS controller. Kernel data path",d.path,flush=True)
    acquire = sas_order.acquire_native(row,leases,host.records,station=station)
    if mode in BEFORE_LAYOUT:
        try:
            with acquire:
                raise AssertionError("unconfirmed port reached intake")
        except PermissionError as exc:
            assert str(exc)==BEFORE_LAYOUT[mode],str(exc)
            print("Refused before layout",mode,str(exc),flush=True)
            return
    with acquire as order:
        if mode=="transient":
            evidence = station.exclusion.port_map
            assert len(evidence.physical)==104 and len(evidence.ports)==2
            assert [p.rate for p in evidence.ports]==[9,1]
            assert evidence.ports[1].address=="naa.5000000000000043"
            print("Two ports confirmed with current physical page and a closing log",flush=True)
        if mode in FIRMWARE or mode in ("delayed","peer"):
            assert order.layout.kind=="blank" and not order.layout.partitions
        else:
            assert order.layout.kind=="mbr" and order.layout.partitions==((2048,18432),)
            assert "read" not in order.workloads
        ui = order.intake(long_step="verify",tail_sample=True,short_self_test=mode in FIRMWARE)
        ui.answer("VM14")
        ui.answer("QEMU")
        if not ui.preview.transfer:
            ui.answer("none")
        if mode in ("delayed","peer"):
            return delayed(order,ui,mode=="peer")
        if mode in FIRMWARE:
            return settle(order,ui,mode)
        assert ui.preview.received_fingerprint
        print("Virtual MBR confirmed before Verify approval",flush=True)
        if mode=="writer":
            return interrupt_write(order,ui)
        if mode=="restored":
            return restored(order,ui)
        if mode=="returned":
            return returned(order,ui)
        if mode=="traffic":
            return traffic(order,ui)
        if mode=="protection":
            return protection(order,ui)
        if mode in AFTER_APPROVAL or mode=="history":
            return negative(order,ui,mode)
        if mode=="verify":
            original = {node:node.lstat() for node in endpoints(d.path)}
            competing(d.path,partition=True)
            print("Denied twelve competing opens before approval",flush=True)
            check_aliases(aliases)
            print("Denied twelve alias opens before approval",flush=True)
        run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=order.transfer,
                    show=None,prompt=None,repaint=None,interactive=False,
                    suspend=lambda s:s.lost or s.possible or s.concerns)
        s = ui.session
        print("Virtual order decision",s.decision(),flush=True)
        assert s.decision().grade=="PASS" and s.decision().complete
        assert s.surface.coverage.count("compared")==SIZE//SECTOR
        assert not s.binding.scope[0].dependants and not Path(d.path+"1").exists()
        if mode=="metered":
            assert order.owner.initial.received == 700
            assert order.owner.received == 700+2+SIZE//SECTOR and not order.owner.submitted_bytes
            print("All 65538 written blocks accounted for at review",flush=True)
        if mode=="verify":
            same_endpoints(d.path,original)
            competing(d.path)
            print("Denied nine competing opens at final review",flush=True)
            check_aliases(aliases)
            print("Denied twelve alias opens after original partition removal",flush=True)
        else:
            guarded(d.path)
        body = close(order,s,mode=="late")
        print("Kernel removed original child. Verified report and denied competing review open",flush=True)
    if mode in ("verify","metered"):
        if mode=="verify":
            released(d.path,original)
        return s.session_id,body
    print("EXPECTED",expected(s.session_id),flush=True)


def check_installed_report(records, body, grade, *, origin=b"Linux SAS"):
    """The installed verifier must decide from the saved evidence, even for a valid report checksum."""
    from installed import ENTRY
    import subprocess

    def snapshot():
        return {p.name: p.read_bytes() for p in records.iterdir()}

    def check(candidate, code, *, incomplete=False):
        option = "--verify-incomplete" if incomplete else "--verify-report"
        result = subprocess.run([ENTRY,option,str(records)],input=candidate,
                                capture_output=True,timeout=45)
        assert result.returncode==code,(result.returncode,result.stderr[-450:])
        assert b"Traceback" not in result.stderr
        if code:
            assert not result.stdout and b"Report verification failed" in result.stderr
        else:
            state = b"incomplete" if incomplete else b"closed"
            assert result.stdout.strip()==b"Saved report matches the "+state+b" "+origin+b" journal."

    original = snapshot()
    files = {"rc14-evidence.dtf","sas.jsonl"}
    if grade is None:
        files.add("diagnostic.checkpoint")
    assert set(original)==files
    base, marker, digest = body.rpartition(b"Report SHA-256  ")
    assert marker and digest==hashlib.sha256(base).hexdigest().encode()+b"\n"
    if grade is None:
        assert base.endswith(b"Result  No grade\n")
        changed = base[:-len(b"No grade\n")]+b"PASS\n"
        check(changed+marker+hashlib.sha256(changed).hexdigest().encode()+b"\n",3,incomplete=True)
        check(body,3)
        check(body,0,incomplete=True)
        assert snapshot()==original
        print("Installed verifier accepted only the original incomplete custody report",flush=True)
        return
    assert grade in (b"PASS",b"FAIL") and base.endswith(b"Result  "+grade+b"\n")
    opposite = b"FAIL" if grade==b"PASS" else b"PASS"
    changed = base[:-len(grade)-1]+opposite+b"\n"
    check(changed+marker+hashlib.sha256(changed).hexdigest().encode()+b"\n",3)
    check(body,0)
    assert snapshot()==original
    print("Installed verifier rejected the opposite grade and accepted the original",grade.decode(),flush=True)


def installed_case(mode):
    """Run custody and firmware cases from the managed installation in a private guest."""
    import ctypes
    import json
    import signal
    import subprocess
    from installed import ENTRY, manage
    from terminal import installed_source
    assert mode in INSTALLED
    require_guest(mode)
    assert os.getppid()==1 and not Path(ENTRY).exists()
    manage("install","committed","--source","/bench","--apply")
    installed_source()
    from disktest.workshop import HOST_RECORDS
    if mode=="traffic":
        check_installed_report(HOST_RECORDS,exercise(mode),None)
        return
    if mode in MOVED:
        check_installed_report(HOST_RECORDS,exercise(mode),None)
        snapshot = {p.name:p.read_bytes() for p in HOST_RECORDS.iterdir()}
        saved = subprocess.run([ENTRY,"--recover-diagnostic",str(HOST_RECORDS)],
                               capture_output=True,timeout=45)
        if mode=="restored":
            assert saved.returncode==3 and not saved.stdout
            assert b"diagnostic evidence changed since the last handoff" in saved.stderr
            print("Refused stale intent checkpoint after confirmed absence",flush=True)
        else:
            assert saved.returncode==0 and b"Interrupted write." in saved.stdout
            assert b"Persistence unconfirmed for this write." in saved.stdout
            assert b"Written principal  33554432 bytes" in saved.stdout
            assert b"Result  No grade" in saved.stdout and b"Result  PASS" not in saved.stdout
            checked = subprocess.run([ENTRY,"--verify-diagnostic",str(HOST_RECORDS)],
                                     input=saved.stdout,capture_output=True,timeout=45)
            assert checked.returncode==0
            print("Confirmed full principal return without persistence or removal credit",flush=True)
        assert snapshot=={p.name:p.read_bytes() for p in HOST_RECORDS.iterdir()}
        return
    if mode in ("media","verify","metered"):
        session,body = exercise(mode)
        check_installed_report(HOST_RECORDS,body,b"FAIL" if mode=="media" else b"PASS")
        if mode=="media":
            print("Installed FAIL verified after complete comparison and one final health check",flush=True)
        elif mode=="verify":
            print("Installed PASS verified after independent readers released the disk",flush=True)
        print("EXPECTED",expected(session),flush=True)
        return
    assert ctypes.CDLL(None).prctl(36,1,0,0,0)==0
    issuer = os.fork()
    if not issuer:
        exercise(mode)
        raise AssertionError("missing interruption")
    assert os.waitpid(issuer,0)==(issuer,signal.SIGKILL)
    assert os.waitpid(-1,0)[1]==0, "observer failed to retain the receipt"
    assert {p.name for p in HOST_RECORDS.iterdir()}=={"rc14-evidence.dtf","sas.jsonl","diagnostic.checkpoint"}

    def snapshot():
        return {p.name:p.read_bytes() for p in HOST_RECORDS.iterdir()}

    def call(option,body=b"",code=0):
        result = subprocess.run([ENTRY,option,str(HOST_RECORDS)],input=body,capture_output=True,timeout=45)
        assert result.returncode==code,(option,result.returncode,result.stderr[-450:])
        assert b"Traceback" not in result.stderr
        return result.stdout

    original = snapshot()
    rows = [json.loads(line) for line in original["sas.jsonl"].splitlines()]
    events = [r for r in rows if r["method"]=="short-self-test"]
    body = call("--recover-diagnostic")
    assert b"Direct Linux SAS order." in body and b"No authority to resume" in body
    if mode=="writer":
        assert not events and b"Interrupted write." in body
        assert b"Written principal  33554432 bytes" in body
        assert b"Persistence unconfirmed for this write." in body
        assert b"Partition removal unconfirmed." in body
        assert b"Successful readback  0 bytes" in body
    else:
        assert [r["phase"] for r in events]==["before","accepted","active"]
        assert events[1]["replies"][0][0]=="1d2000000000"
        assert b"Diagnostic observation  active" in body
        assert b"Acceptance recorded. Settlement unconfirmed." in body
    assert b"Result  No grade" in body and b"Result  PASS" not in body
    call("--verify-diagnostic",body)
    for option in ("--verify-report","--verify-incomplete"):
        assert not call(option,body,3)
    assert not call("--verify-diagnostic",body[:-1],3)
    assert snapshot()==original
    if mode=="writer":
        print("Installed recovery verified written bytes without persistence or removal credit",flush=True)
    else:
        print("Installed recovery verified one active self-test after issuer loss, no grade",flush=True)


def exercise(mode):
    require_guest(mode)
    from observation_cost import measure
    with measure() as report:
        try:
            return _exercise(mode)
        finally:
            if mode == "terminal":
                print()  # A terminal prompt can leave the cursor mid-line.
            for line in report.lines():
                print(line, flush=True)


def _exercise(mode):
    from disktest.workshop import HOST_RECORDS, LEASES, Workshop
    HOST_RECORDS.mkdir(mode=0o700)
    LEASES.mkdir(mode=0o700)
    host = Workshop(HOST_RECORDS)
    # The adverse profiles start at the first observation by the real
    # owner. No preflight requests are allowed to consume those events.
    if mode in ("terminal","verify"):
        inspect(host,LEASES)
    aliases = previous_openers(host,LEASES) if mode=="verify" else None
    if mode=="terminal":
        from disktest.workshop import supervised
        return supervised()
    return run(host,LEASES,mode,aliases=aliases)


if __name__=="__main__":
    if os.getppid()!=1 or len(sys.argv)!=2 or sys.argv[1] not in ORDERS:
        raise SystemExit("Requires the isolated Verify guest")
    sys.path.insert(0,"/bench/tools/guest")
    if sys.argv[1] in INSTALLED:
        installed_case(sys.argv[1])
    else:
        sys.path.insert(0,"/bench/source")
        exercise(sys.argv[1])
