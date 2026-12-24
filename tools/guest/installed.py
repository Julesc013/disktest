"""W14-06/07 · A24/A28/A30. System installation on a throwaway RAM root."""
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys

ENTRY = "/usr/local/bin/disktest"
HOME = Path("/home/technician")
PREFIX = "Rack / Ω "
ADMIN = ["/usr/bin/python3","-IBS","/bench/tools/guest/installed.py","files"]


def invoke(*args):
    reply = subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=90)
    if reply.returncode:
        raise RuntimeError((args,reply.returncode,reply.stderr[-960:],reply.stdout[-450:]))
    return reply.stdout


def manage(action,expected,*args):
    reply = json.loads(invoke("/usr/bin/python3","-IBS","/bench/install.py",action,
                              "--scope","system","--product","disktest","--json",*args))
    assert reply["status"]==expected,reply
    if expected=="committed":
        assert reply["verified"] is True


def saved(path):
    info = path.lstat()
    assert info.st_uid==pwd.getpwnam("technician").pw_uid
    assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o600
    return path.read_bytes()


def operator_files():
    version, = Path("/usr/local/share/disktest/versions").iterdir()
    sys.path.insert(0,str(version/"source"))
    from disktest.locations import locations
    from disktest.operator_files import operator
    from disktest import linux_owner
    assert os.environ["SUDO_USER"]=="technician" and os.geteuid()==0
    assert locations().state==Path("/var/lib/disktest/jobs")
    linux_owner.require_host(Path("/proc"))
    with operator() as (prefs,trace,files):
        assert prefs.prefix==PREFIX and prefs.state_directory is None
        assert prefs.directory("log")==HOME and prefs.directory("report")==HOME
        assert prefs.directory("debug")==HOME/".local/state/disktest/logs"
        uid = pwd.getpwnam("technician").pw_uid
        status = Path("/proc",str(files.pid),"status").read_text().splitlines()
        assert [r.split()[1:] for r in status if r.startswith("Uid:")]==[[str(uid)]*4]
        assert [r.split()[1:] for r in status if r.startswith("Groups:")]==[[]]
        trace.event("guest-role-check",subject="simulated")
        for role in ("log","report"):
            pin = files.pin(role)
            try:
                with files.open(role,None,"Virtual","Synthetic","Test",trace.identity) as (path,stream):
                    stream.write("Synthetic role check\n")
                assert Path(path).parent==HOME and saved(Path(path))==b"Synthetic role check\n"
            finally:
                os.close(pin)
        trace.code = 0
    assert not trace.failed and not trace.lost and saved(trace.path)
    print("Installed administrator worker retained host state and delegated three operator files")


def check_install():
    assert os.getppid()==1 and not Path(ENTRY).exists()
    installer = Path("/bench/install.py")
    mode = stat.S_IMODE(installer.stat().st_mode)
    assert mode==0o644
    installer.chmod(mode|0o020)
    try:
        rejected = subprocess.run(["/usr/bin/python3","-IBS",installer,"install","--scope","system",
                                   "--source","/bench","--json"],capture_output=True)
        assert rejected.returncode==2 and b"not administrator-controlled" in rejected.stderr
        assert not Path(ENTRY).exists()
    finally:
        installer.chmod(mode)
    print("Rejected group-writable installer before any changes",flush=True)
    manage("install","preview","--source","/bench")
    assert not Path(ENTRY).exists()
    manage("install","committed","--source","/bench","--apply")
    assert Path(ENTRY).stat().st_uid==0
    print("System preview, apply and launcher verification passed",flush=True)
    # Only this RAM-only guest has this account and two fixed entry points.
    rule = Path("/etc/sudoers.d/guest")
    with rule.open("x") as output:
        rule.chmod(0o440)
        print("technician ALL=(root) NOPASSWD: "+ENTRY+", "+" ".join(ADMIN),file=output)
    try:
        account = ["runuser","-u","technician","--"]
        elevated = account+["sudo","-n","--"]
        assert invoke(*account,ENTRY,"--version")==invoke(*elevated,ENTRY,"--version")
        settings = ["--settings","--json"]
        configured = invoke(*account,ENTRY,*settings,"--prefix",PREFIX,"--state-directory",HOME/"custom")
        assert json.loads(configured)["prefix"]==PREFIX
        prefs = HOME/".config/disktest/preferences.json"
        original = saved(prefs)
        assert json.loads(invoke(*elevated,ENTRY,*settings))["prefix"]==PREFIX
        inventory = json.loads(invoke(*elevated,ENTRY,"--inventory","--json"))
        sizes = sorted(r["size"] for r in inventory["devices"] if r["name"] in ("sda","sdb"))
        assert inventory["mode"]=="metadata-only" and sizes==[32<<20,48<<20],inventory
        print("Both virtual disk sizes observed by installed metadata command",flush=True)
        invoke(*elevated,ENTRY,"--scripted","read","--save-report","--record","verbose","--keep-state")
        report, = HOME.glob("*.report.txt")
        log, = HOME.glob("*.log.txt")
        assert b"Result  PASS" in saved(report) and saved(log)
        assert any((HOME/"custom").iterdir())
        debug = list((HOME/".local/state/disktest/logs").glob("*.jsonl.zst"))
        assert debug and all(saved(p) for p in debug)
        print("Sudo rehearsal saved technician-owned settings, report, log, state and diagnostics",flush=True)
        print(invoke(*elevated,*ADMIN).strip(),flush=True)
    finally:
        rule.unlink()
    manage("uninstall","committed","--apply")
    assert not Path(ENTRY).exists() and saved(prefs)==original and saved(report) and saved(log)
    print("System uninstall retained the technician's files",flush=True)


if __name__ == "__main__":
    if ("disktest_guest=1" not in Path("/proc/cmdline").read_text().split()
            or Path("/proc/1/comm").read_text().strip()!="init" or os.geteuid()!=0):
        raise SystemExit("Requires the disposable DiskTest guest")
    if len(sys.argv)==1:
        check_install()
    elif sys.argv[1:]==["files"]:
        operator_files()
    else:
        raise SystemExit("Unknown guest check")
