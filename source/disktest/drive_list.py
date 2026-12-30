"""Present the observed station. Only an index into the original snapshot can request an order."""
from dataclasses import dataclass
import re
import os

from . import linux_view
from .inventory import _bus
from .progress import amount
from .topology import mounted_objects


def requested_device(args):
    """Accept one whole-disk name, never an arbitrary path or a command."""
    if len(args)==2 and args[0]=="--device":
        word = args[1]
    elif len(args)==1:
        word = args[0].split("=",1)[1] if args[0].startswith("--device=") else args[0]
    else:
        return None
    match = re.fullmatch(r"(?:/dev/)?((?:sd|hd|vd|xvd)[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)",word.lower(),re.ASCII)
    return "/dev/"+match[1] if match else None


@dataclass(frozen=True)
class Entry:
    path: str
    bus: str
    description: str
    index: int
    status: str
    reason: str
    protected: bool
    mounts: tuple
    device: tuple
    sequence: int


def attachment(node, root, hint):
    hba = False
    if node:
        try:
            route = (node/"device").resolve(strict=True)
            for part in (route,*route.parents):
                if part==root:
                    break
                if _bus(part)=="usb" or re.fullmatch(r"usb[0-9]+",part.name):
                    return "USB"
                if re.fullmatch(r"host[0-9]+",part.name) and (root/"class/sas_host"/part.name).is_dir():
                    hba = True
                if part.name.startswith(("end_device-","expander-")):
                    hba = True
        except (OSError,RuntimeError):
            pass
    if hba:
        return "HBA"
    word = hint.split()[0].lower() if hint else ""
    if word in ("ata","sata","pata","ide","sas","usb","scsi","nvme"):
        return word.upper()
    if node and node.name.startswith("nvme"):
        return "NVMe"
    return "Disk"


def build(host,snapshot,unavailable,sysfs,proc,failed):
    """Map mountpoints through holders and partitions for display only."""
    observed = getattr(getattr(host,"picker",None),"observed",None)
    nodes,graph = observed if type(observed) is tuple and not failed else ({},None)
    by_name = {"/dev/"+node.name:(node,num) for node,num in nodes.items()}
    sequence = {b.device:b.instance for b in graph.blocks} if graph else {}
    mounts,protected = {},set()
    def mounted(dev,fs,name):
        mounts.setdefault(dev,set()).add(name)
        if name in ("/","/boot","/boot/efi","/usr","/var","/home","/run","/root","/etc","/opt","/tmp","/efi"):
            protected.add(dev)
    if graph:
        try:
            mounted_objects(linux_view._read(proc/"self/mountinfo",8<<20),visit=mounted)
        except (OSError,ValueError):
            protected.update(sequence)
        protected.update(u.device for u in graph.uses if u.kind in ("swap","records"))
        for _ in range(len(graph.edges)+1):
            before = (len(protected),sum(map(len,mounts.values())))
            for edge in graph.edges:
                if edge.dependent in protected:
                    protected.add(edge.backing)
                if edge.dependent in mounts:
                    mounts.setdefault(edge.backing,set()).update(mounts[edge.dependent])
            if before==(len(protected),sum(map(len,mounts.values()))):
                break
    rows = []
    for i,row in enumerate(snapshot.rows,1):
        drive = row.drive
        size = amount(drive.target.logical*drive.target.blocks,"B").split(" (")[0]
        rows.append(Entry(drive.path,drive.transport,"%s  %s  %s"%(size,drive.model,drive.serial),
                          i,"Ready","",False,(),drive.device,drive.target.instance))
    for path,reason in unavailable.items():
        node,num = by_name.get(path,(None,()))
        info = host.names.get(path,"")
        bus = attachment(node,sysfs,info)
        points = tuple(sorted(mounts.get(num,())))
        system = failed or num in protected or "records" in reason
        if failed:
            status = "Unknown"
        elif system:
            status = "System"
        elif points or "in use by mount" in reason:
            status = "Mounted"
        elif "initiator list is required" in reason:
            status = "Setup"
        elif "open disk" in reason or "in use" in reason:
            status = "Busy"
        else:
            status = "Inspect"
        rows.append(Entry(path,bus,info,0,status,reason,system,points,num,sequence.get(num,0)))
    def key(row):
        bus = row.bus.upper()
        hba = row.index and snapshot.rows[row.index-1].drive.controller.lower()
        if bus=="USB":
            rank = 4
        elif bus in ("HBA","SAS") or (hba and ("sas" in hba or hba in ("isci","smartpqi","hpsa","pm80xx"))):
            rank = 0
        elif bus in ("ATA","SATA","IDE","PATA","SCSI"):
            rank = 1
        elif bus=="NVME" or row.path.startswith("/dev/nvme"):
            rank = 2
        else:
            rank = 3
        return row.protected,rank,row.index or len(snapshot.rows)+1,row.path
    return sorted(rows,key=key)


def read_surface(fd,size,progress):
    """Plain sequential read, without retries, writes, or any grade."""
    done = 0
    while done<size:
        data = os.pread(fd,min(4<<20,size-done),done)
        if not data:
            raise OSError("Short device at byte %d of %d"%(done,size))
        done += len(data)
        progress(done,size)
    return done


def inspect_disk(item,trace):
    """A separate, explicitly requested diagnostic. It never enters the order engine."""
    import subprocess
    import time
    from .terminal import say
    from .console import safe_text
    from .workflow import confirmation
    say("", "  "+item.path+"   "+safe_text(item.description),role="heading")
    say("  "+safe_text(item.reason),role="warning")
    if item.mounts:
        say("  Mounted   "+safe_text(", ".join(item.mounts)))
    if (not item.device or not item.sequence or requested_device([item.path])!=item.path
            or item.status in ("Busy","Unknown")):
        return
    allow_read = item.status=="Inspect" and not item.protected and not item.mounts
    options = "H Health" + (" | R Read entire disk" if allow_read else "") + " | Enter returns"
    say("  Diagnostics only. No writes, qualification or grade.",role="note")
    word = confirmation("Diagnostic",hint=options)
    word = {"h":"health","r":"read"}.get(word,word)
    read = allow_read and word=="read"
    if not read and word!="health":
        return
    flags = os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
    fd = os.open(item.path,flags|(os.O_EXCL if read else 0))
    try:
        drive = linux_view.opened_disk(fd,item.path)
        if ((drive.device,drive.sequence)!=(item.device,item.sequence) or drive.size<=0
                or drive.logical<=0 or drive.size%drive.logical):
            raise PermissionError("Drive changed. Refresh required.")
        trace.event("diagnostic-start",device=item.path,operation=word,size=drive.size)
        if read:
            last = [0]
            def progress(done,total):
                now = time.monotonic()
                if done==total or now-last[0]>=30:
                    say("  Read   %d / %d bytes   %.1f%%"%(done,total,100*done/total))
                    last[0]=now
            count = read_surface(fd,drive.size,progress)
            if drive!=linux_view.opened_disk(fd,item.path):
                raise PermissionError("Drive changed during read")
            trace.event("diagnostic-read",device=item.path,observed_bytes=count)
            say("  Read complete. No qualification grade.",role="success")
        else:
            tool = next((x for x in ("/usr/sbin/smartctl","/usr/bin/smartctl") if os.path.isfile(x)),None)
            if not tool:
                raise OSError("smartctl unavailable. Install smartmontools for Health.")
            result = subprocess.run([tool,"-a","/proc/self/fd/%d"%fd],pass_fds=(fd,),
                                    stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                    timeout=45,env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C"})
            if drive!=linux_view.opened_disk(fd,item.path):
                raise PermissionError("Drive changed during health observation")
            for line in result.stdout.decode("utf-8","replace").splitlines():
                say(safe_text(line))
            say("  smartctl exit status %d. No qualification grade."%result.returncode)
            trace.event("diagnostic-health",device=item.path,status=result.returncode)
    except subprocess.TimeoutExpired:
        raise OSError("Health command timed out") from None
    finally:
        os.close(fd)
