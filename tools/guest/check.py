"""W14-03 · A04/A08. Read-only probes of the two disks inside our initramfs."""
from contextlib import ExitStack
import errno
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

PROC = Path("/proc")
SYS = Path("/sys")


def opened(name, mode=os.O_RDONLY):
    return os.open(name,mode | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)


def denied(name, mode=os.O_RDONLY):
    try:
        fd = opened(name,mode)
    except PermissionError as exc:
        if exc.errno != errno.EPERM:
            raise
    else:
        os.close(fd)
        raise AssertionError("unblocked endpoint " + str(name))


def require_busy(linux_owner, endpoints, owned):
    try:
        linux_owner._visible(PROC,endpoints,owned)
    except PermissionError as exc:
        if "already open" not in str(exc):
            raise
    else:
        raise AssertionError("missed earlier device reader")


def earlier_opener(names, endpoints, disk, generic):
    """The process that opened a command endpoint has already exited."""
    from disktest import linux_owner, linux_station
    opener = ("import os,socket,sys\n"
              "channel=socket.socket(fileno=int(sys.argv[1]))\n"
              "fd=os.open(sys.argv[2],os.O_RDONLY|os.O_NONBLOCK)\n"
              "assert socket.send_fds(channel,[b'R'],[fd])==1\n")
    with ExitStack() as held:
        block,sg = opened(disk),opened(generic)
        held.callback(os.close,block)
        held.callback(os.close,sg)
        for name in names:
            reader,writer = socket.socketpair()
            with reader,writer:
                subprocess.run([sys.executable,"-IBS","-c",opener,str(writer.fileno()),name],
                               check=True,pass_fds=(writer.fileno(),),timeout=15)
                message,fds,flags,_ = socket.recv_fds(reader,1,1)
                fd, = fds
            try:
                assert message==b"R" and not flags and os.path.samestat(os.fstat(fd),name.stat())
                with ExitStack() as claim:
                    link = linux_station._protect_devices(claim,block,sg,endpoints)
                    link.check()
                    denied(name)
                    require_busy(linux_owner,endpoints,(block,sg))
                    os.close(fd)
                    fd = None
                    linux_owner._visible(PROC,endpoints,(block,sg))
                    denied(name)
                    link.check()
            finally:
                if fd is not None:
                    os.close(fd)
            os.close(opened(name))
    print("Opener exited. All five transferred descriptors independently blocked admission until close",flush=True)


def monitor(held, block, generic, scope, child, bsg, records):
    """Include the original child, second command node and private guest folder."""
    from disktest import linux_station
    number, = scope.dependants
    peers = {}
    for path, partition in ((child,number), (bsg,None)):
        info = path.lstat()
        peers[linux_station._pin_path(held,path)] = path, info, partition
    folder = linux_station._pin_path(held,records)
    watch = linux_station._WriterWatch(held,block,generic,peers,folder)
    linux_station._check_peers(peers,scope)
    # Only our two original opens and two identity pins belong to this reader.
    return watch, (block,generic,*peers)


def check_access(sample, neighbour):
    from disktest import device_access, linux_owner, linux_station
    linux_owner.require_host(PROC)
    disk, other = Path("/dev",sample.name), Path("/dev",neighbour.name)
    child = Path(str(disk)+"1")
    assert (sample/child.name/"size").read_text().strip() == "16384"
    number = lambda path: linux_owner._raw_device(path)[1]
    scope = SimpleNamespace(device=number(disk),dependants=(number(child),))
    endpoints, details = linux_owner._endpoints(SYS,scope,"lun-0")
    paths = {kind: Path("/dev", "bsg" if kind=="bsg" else "", name)
             for kind,name,_,_ in details[-1]}
    generic = paths["scsi_generic"]
    alias = Path("/dev/guest-alias")
    os.mknod(alias,stat.S_IFBLK|0o600,disk.stat().st_rdev)
    names = [disk,child,generic,paths["bsg"],alias]
    assert {linux_owner._raw_device(name) for name in names} == endpoints and len(endpoints)==4
    for path in names+[other]:
        os.close(opened(path))
    print("Before acquisition all five names and the neighbour open",flush=True)

    earlier_opener(names,endpoints,disk,generic)
    # An unrelated process keeps a read-only description from before acquisition.
    # Its previous open must be visible even while fresh opens are denied.
    code = ("import os,sys\n"
            "fd=os.open(sys.argv[1],os.O_RDONLY)\n"
            "print('ready',flush=True)\n"
            "assert input()=='read'\n"
            "assert len(os.pread(fd,512,0))==512\n")
    with subprocess.Popen([sys.executable,"-IBS","-c",code,alias],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,text=True) as reader, ExitStack() as held:
        assert reader.stdout.readline().strip()=="ready"
        block,sg = opened(disk),opened(generic)
        held.callback(os.close,block)
        held.callback(os.close,sg)
        records = held.enter_context(TemporaryDirectory(dir="/run"))
        watch, owned = monitor(held,block,sg,scope,child,paths["bsg"],records)
        link = linux_station._protect_devices(held,block,sg,endpoints)
        link.check()
        assert os.pread(block,512,0)[510:]==bytes((85,170))
        for path in names:
            for mode in (os.O_RDONLY,os.O_WRONLY,os.O_RDWR):
                denied(path,mode)
        os.close(opened(other))
        print("Denied read, write and combined opens of disk, partition, sg, bsg and alias",flush=True)
        with ExitStack() as second:
            adjacent = device_access.protect(second,frozenset({linux_owner._raw_device(other)}))
            adjacent.check()
            link.check()
            denied(other)
            denied(disk)
        os.close(opened(other))
        denied(disk)
        watch.check()
        print("Independent second link came and went without disturbing the first",flush=True)
        require_busy(linux_owner,endpoints,owned)
        reader.communicate("read\n",timeout=10)
        assert reader.returncode == 0
        linux_owner._visible(PROC,endpoints,owned)
        link.check()
        watch.check()
        denied(disk)
        print("Earlier descriptor remained usable and blocked admission until closed",flush=True)
    for path in names+[other]:
        os.close(opened(path))
    print("All opens restored after release",flush=True)


def main():
    if os.getppid() != 1 or "disktest_guest=1" not in (PROC/"cmdline").read_text().split():
        raise SystemExit("Requires the disposable DiskTest guest")
    sys.path.insert(0,"/bench/source")
    from disktest import device_access
    drives = sorted((SYS/"class/block").glob("sd?"),key=lambda p:int((p/"size").read_text()))
    assert [int((d/"size").read_text()) for d in drives]==[65536,98304]
    assert {p.name for p in drives}=={"sda","sdb"}
    print("Two virtual disks and SCSI generic nodes present",flush=True)
    root = device_access._root()
    os.close(root)
    device_access._library()
    print("Initial cgroup v2 hierarchy and libbpf available",flush=True)
    check_access(*drives)


if __name__ == "__main__":
    main()
