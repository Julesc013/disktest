"""W14-03/06/07 · A04/A20/A23/A28. Installed code and two actual guest accounts."""
from collections import deque
import errno
import os
from pathlib import Path
import pty
import select
import sys
import termios

sys.path.insert(0,"/bench/tools/guest")
from installed import ENTRY, HOME, invoke, manage, saved
from verify import check_installed_report, designate, expected, exercise, require_guest

ORDER = ["/usr/bin/python3","-IBS","/bench/tools/guest/terminal.py","order"]


def installed_source():
    version, = Path("/usr/local/share/disktest/versions").iterdir()
    sys.path.insert(0,str(version/"source"))
    import disktest
    assert Path(disktest.__file__).is_relative_to(version)


def terminal_order():
    """Retain only code locations in the installed guest, never exception text."""
    from sys import monitoring
    events = deque(maxlen=8)
    def raised(code, offset, error):
        if "/source/disktest/" not in code.co_filename:
            return
        name = type(error).__name__
        if not isinstance(error, (OSError, ValueError)) and name not in ("BindingChanged", "_GateClosed"):
            return
        if isinstance(error, (BlockingIOError, InterruptedError)):
            return
        # A single refusal can raise a monitoring event at every caller.
        # Keep its innermost application location without retaining frames,
        # exceptions or their values in the bounded terminal transcript.
        trace = error.__traceback__
        while trace is not None:
            origin = trace.tb_frame.f_code
            if "/source/disktest/" in origin.co_filename:
                code, offset = origin, trace.tb_lasti
            trace = trace.tb_next
        module = code.co_filename.rsplit("/", 1)[-1]
        number = error.errno if isinstance(error, OSError) else None
        location = (module, code.co_name, code.co_firstlineno, offset, name, number)
        if not events or events[-1] != location:
            events.append(location)

    tool = 3
    monitoring.use_tool_id(tool, "guest terminal")
    try:
        monitoring.register_callback(tool, monitoring.events.RAISE, raised)
        monitoring.set_events(tool, monitoring.events.RAISE)
        return exercise("terminal")
    finally:
        monitoring.set_events(tool, 0)
        monitoring.register_callback(tool, monitoring.events.RAISE, None)
        monitoring.free_tool_id(tool)
        # The parent prints its bounded transcript only on a failed journey.
        print("Recent guest exceptions (module, function, first line, bytecode offset, kind, errno)",
              list(events), flush=True)


def sample_disk():
    disk, = [n for n in Path("/sys/class/block").glob("sd?") if int((n/"size").read_text())==65536]
    return "/dev/"+disk.name


def competing_open(*, write=False):
    try:
        fd = os.open(sample_disk(), (os.O_RDWR if write else os.O_RDONLY)|os.O_NONBLOCK)
    except PermissionError as exc:
        assert exc.errno==errno.EPERM
    else:
        os.close(fd)
        raise AssertionError("competing reader reached the virtual disk")


PUBLIC = {"ordersat":"read","ordersatbad":"read","orderssd":"read","orderread":"read","orderwrite":"write","orderpeer":"write",
          "ordersmart":"smart","orderfault":"smart","orderpause":"read","orderbusy":"write"}


def interact(account, mode, command):
    from observation_cost import timing_lines
    pid, master = pty.fork()
    if pid == 0:
        args = account+["sudo","-n","--"]+command
        os.environ["TERM"] = "xterm-256color"
        os.execvp(args[0],args)
    termios.tcsetwinsize(master,(50,100))
    transcript = bytearray()
    start = 0

    def read():
        if not select.select([master],[],[],150)[0]:
            raise TimeoutError("guest terminal did not advance")
        try:
            block = os.read(master,8192)
        except OSError as exc:
            if exc.errno!=errno.EIO:
                raise
            block = b""
        transcript.extend(block)
        return bool(block)

    def answer(prompt, keys):
        nonlocal start
        while transcript.find(prompt,start)<0:
            if not read():
                raise AssertionError("missing "+repr(prompt))
        start = transcript.index(prompt,start)+len(prompt)
        if prompt in (b"Approved",b"Review action"):
            competing_open()
            if mode in PUBLIC:
                competing_open(write=True)
                print("Managed order denied competing writer at",prompt.decode(),flush=True)
        if keys:
            assert os.write(master,keys)==len(keys)

    try:
        if mode=="orderbusy":
            answer(b"No drives available for testing",None)
            answer(b"Select drive",b"hidden\n")
            answer(b"open disk, partition or command endpoint",None)
            answer(b"Select drive",b"exit\n")
            while read():
                pass
            assert os.waitpid(pid,0)==(pid,0) and b"Quality Order" not in transcript
            print("Earlier writer excluded at drive selection",flush=True)
            return
        if mode == "orderread":
            answer(b"Select drive",b"setup\n")
            answer(b"Confirm adapters",b"1\n")
            answer(b"Station settings saved",None)
        if mode=="orderread":
            answer(b"Select drive",b"refresh\n")
        selection = {"orderwrite":b"\n","orderread":b"\x1b[B\x1b[A\n","ordersat":b"\x1b[C\x1b[D\n"}
        answer(b"Select drive",selection.get(mode,b"1\n"))
        if mode in ("orderpeer","ordersatbad"):
            answer(b"Select drive",b"exit\n")
            while read():
                pass
            assert os.waitpid(pid,0)==(pid,3 << 8)
            assert b"Quality Order" not in transcript
            if mode=="ordersatbad":
                assert b"unrecognised SMART return registers" in transcript
                print("Inconsistent ATA return registers excluded before order entry",flush=True)
                return
            assert b"single-port SAS target" in transcript
            print("Independent quiet port excluded before order entry",flush=True)
            return
        answer(b"Quality Order",b"14\n")
        answer(b"Brand on order",b"\n")
        answer(b"Start or change",None)
        answer(b"Exit",b"c\n")
        if mode=="orderpause":
            # Discard a real pending edit before the separate running interrupt.
            answer(b"Cancel",b"save log none\n")
            answer(b"None",b"\x03")
            answer(b"Draft cancelled.",None)
            previous = start
            answer(b"Start or change",None)
            assert b"Save log  verbose" in transcript[previous:] and b"Approved" not in transcript
            print("Managed interrupt discarded draft and required a new approval",flush=True)
            answer(b"Exit",b"c\n")
        fields = 6 if PUBLIC.get(mode)=="smart" else 4
        answer(b"Apply",b"\x1b[B"*fields+b"\x1b[C\x1b[B\n")
        answer(b"Start or change",None)
        answer(b"Exit",b"yes\n")
        answer(b"Approved",b"\x03" if mode=="orderpause" else None)
        if mode=="orderpause":
            answer(b"Resume",None)
            competing_open(write=True)
            answer(b"End run",b"r\n")
            print("Managed pause kept competing writer out through Resume",flush=True)
        answer(b"Review action",None)
        answer(b"Exit",b"exit\n")
        while read():
            pass
        code = 3 if mode=="orderfault" else 0
        assert os.waitpid(pid,0)==(pid,code << 8)
        assert (b"FAIL" if code else b"PASS") in transcript
        if mode in PUBLIC:
            assert b"Dedicated station" not in transcript and b"OFFLINE" not in transcript
            assert transcript.index(b"Select drive") < transcript.index(b"Destructive") < transcript.index(b"Start or change")
            return
        rows = list(timing_lines(transcript))
        for route in ("scan", "held"):
            assert sum(line.startswith("Observation-us "+route+" peak ") for line in rows) == 1
        for line in rows:
            print(line, flush=True)
    except BaseException:
        print(repr(transcript[-2200:]),flush=True)
        raise
    finally:
        os.close(master)
    print("Guest technician selected Verify, enabled report and approved in a PTY",flush=True)


def check_terminal(mode):
    assert os.getppid()==1 and not Path(ENTRY).exists()
    manage("install","committed","--source","/bench","--apply")
    installed_source()
    from disktest.workshop import HOST_RECORDS, LEASES
    if mode in PUBLIC:
        LEASES.mkdir(mode=0o700,exist_ok=True)
        if mode != "orderread":
            designate(LEASES)
    from disktest.report import verify_saved_report
    account = ["runuser","-u","technician","--"]
    command = [ENTRY,"--workshop"] if mode in PUBLIC else ORDER
    if mode in ("orderread", "orderwrite", "ordersmart", "ordersat"):
        command = [ENTRY]
    invoke(*account,ENTRY,"--settings","--json","--prefix","Guest / ","--record","verbose",
           "--long-step",PUBLIC.get(mode,"verify"))
    rule = Path("/etc/sudoers.d/guest")
    with rule.open("x") as output:
        rule.chmod(0o440)
        print("technician ALL=(root) NOPASSWD: "+" ".join(command),file=output)
    try:
        if mode=="orderbusy":
            prior = os.open(sample_disk(),os.O_RDWR|os.O_NONBLOCK)
            try:
                interact(account,mode,command)
            finally:
                os.close(prior)
            assert not list(HOST_RECORDS.iterdir()) and not list(HOME.glob("*.report.txt"))
            return
        interact(account,mode,command)
    finally:
        rule.unlink()
    job, = HOST_RECORDS.iterdir()
    assert job.stat().st_uid==0
    if mode in ("orderpeer","ordersatbad"):
        assert not list(HOME.glob("*.report.txt")) and not list(HOME.glob("*.log.txt"))
        return
    report, = HOME.glob("*.report.txt")
    log, = HOME.glob("*.log.txt")
    trace, = (HOME/".local/state/disktest/logs").glob("*.jsonl.zst")
    assert all(job.name in p.name and saved(p) for p in (report,log,trace))
    grade = b"FAIL" if mode=="orderfault" else b"PASS"
    assert b"Result  "+grade in saved(report)
    if mode=="ordersat":
        data = saved(report)
        assert all(x in data for x in (b"Native SAT SHA-256",b"Example HDD ABCD-V123",b"AB12E007"))
        assert b"Native SAS" not in data and data.count(b"post  ok\n")==1
        print("Managed SAT report retained the full ATA identity and final health",flush=True)
    if mode=="orderssd":
        import json
        receipts = [json.loads(line) for line in (job/"sas.jsonl").read_text().splitlines()]
        readings = [r["spare"] for r in receipts if "spare" in r]
        assert len(readings)>=3 and all(r["percentage"]==91 for r in readings)
        assert len({r["evidence"] for r in readings}) == len(readings)
        assert b"life_used=50" in saved(report) and b"spare=91" in saved(report)
        print("Managed SAS SSD measured 50 percent used and 91 percent spare",flush=True)
    if PUBLIC.get(mode)=="smart":
        assert saved(report).count(b"post  ok\n")==1
        assert b"extended-self-test" in saved(report)
        assert b"Read surface" not in saved(log) and b"Write zeros" not in saved(log)
    origin = b"Linux SAT" if mode=="ordersat" else b"Linux SAS"
    with report.open("rb") as stream:
        assert verify_saved_report(job,stream)==origin.decode()
    check_installed_report(job,saved(report),grade,origin=origin)
    print("Two competing readers denied. Operator files match the administrator-owned job",flush=True)
    if mode in PUBLIC:
        method = {"read":b"Read surface","write":b"Write zeros","smart":b"Extended SMART"}[PUBLIC[mode]]
        assert method.lower() in saved(log).lower() and b"Compare surface" not in saved(log)
        print("Verified managed order",PUBLIC[mode],flush=True)
    else:
        print("EXPECTED",expected(job.name),flush=True)


if __name__=="__main__":
    mode = sys.argv[1] if len(sys.argv)==2 and sys.argv[1] in PUBLIC else "terminal"
    require_guest(mode)
    if len(sys.argv)==1 or mode in PUBLIC:
        check_terminal(mode)
    elif sys.argv==ORDER[2:] and os.environ.get("SUDO_USER")=="technician":
        installed_source()
        raise SystemExit(terminal_order())
    else:
        raise SystemExit("Invalid isolated guest invocation")
