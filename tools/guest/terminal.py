"""W14-03/06/07 · A04/A20/A23/A28. Installed code and two actual guest accounts."""
import errno
import os
from pathlib import Path
import pty
import select
import sys
import termios

sys.path.insert(0,"/bench/tools/guest")
from installed import ENTRY, HOME, invoke, manage, saved
from verify import expected, exercise, require_guest

ORDER = ["/usr/bin/python3","-IBS","/bench/tools/guest/terminal.py","order"]


def installed_source():
    version, = Path("/usr/local/share/disktest/versions").iterdir()
    sys.path.insert(0,str(version/"source"))
    import disktest
    assert Path(disktest.__file__).is_relative_to(version)


def competing_open():
    disk, = [n for n in Path("/sys/class/block").glob("sd?") if int((n/"size").read_text())==65536]
    try:
        fd = os.open("/dev/"+disk.name, os.O_RDONLY|os.O_NONBLOCK)
    except PermissionError as exc:
        assert exc.errno==errno.EPERM
    else:
        os.close(fd)
        raise AssertionError("competing reader reached the virtual disk")


def interact(account):
    pid, master = pty.fork()
    if pid == 0:
        args = account+["sudo","-n","--"]+ORDER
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
        if keys:
            assert os.write(master,keys)==len(keys)

    try:
        answer(b"Select drive",b"1\n")
        answer(b"Quality Order",b"14\n")
        answer(b"Brand on order",b"\n")
        answer(b"Start or change",None)
        answer(b"Exit",b"c\n")
        answer(b"Apply",b"\x1b[B"*4+b"\x1b[C\x1b[B\n")
        answer(b"Start or change",None)
        answer(b"Exit",b"yes\n")
        answer(b"Approved",None)
        answer(b"Review action",None)
        answer(b"Exit",b"exit\n")
        while read():
            pass
        assert os.waitpid(pid,0)==(pid,0)
        assert b"PASS" in transcript
    except BaseException:
        print(repr(transcript[-2200:]),flush=True)
        raise
    finally:
        os.close(master)
    print("Guest technician selected Verify, enabled report and approved in a PTY",flush=True)


def check_terminal():
    assert os.getppid()==1 and not Path(ENTRY).exists()
    manage("install","committed","--source","/bench","--apply")
    installed_source()
    from disktest.workshop import HOST_RECORDS
    from disktest.report import verify_saved_report
    account = ["runuser","-u","technician","--"]
    invoke(*account,ENTRY,"--settings","--json","--prefix","Guest / ","--record","verbose",
           "--long-step","verify")
    rule = Path("/etc/sudoers.d/guest")
    with rule.open("x") as output:
        rule.chmod(0o440)
        print("technician ALL=(root) NOPASSWD: "+" ".join(ORDER),file=output)
    try:
        interact(account)
    finally:
        rule.unlink()
    job, = HOST_RECORDS.iterdir()
    assert job.stat().st_uid==0
    report, = HOME.glob("*.report.txt")
    log, = HOME.glob("*.log.txt")
    trace, = (HOME/".local/state/disktest/logs").glob("*.jsonl.zst")
    assert all(job.name in p.name and saved(p) for p in (report,log,trace))
    assert b"Result  PASS" in saved(report)
    with report.open("rb") as stream:
        verify_saved_report(job,stream)
    print("Two competing readers denied. Operator files match the administrator-owned job",flush=True)
    print("EXPECTED",expected(job.name),flush=True)


if __name__=="__main__":
    require_guest("terminal")
    if len(sys.argv)==1:
        check_terminal()
    elif sys.argv==ORDER[2:] and os.environ.get("SUDO_USER")=="technician":
        installed_source()
        raise SystemExit(exercise("terminal"))
    else:
        raise SystemExit("Invalid isolated guest invocation")
