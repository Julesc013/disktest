"""Present the observed station. Only an index into the original snapshot can request an order."""
from dataclasses import dataclass
import re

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
