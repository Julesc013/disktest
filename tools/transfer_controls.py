"""Independent expectations for the ordinary-file and symbolic transfer job."""
from hashlib import sha256
import json
import math
import re

MIB = 1 << 20
GIB = 1 << 30
# Size -> logical bytes, virtual B/s, GiB per settlement. Pin the last
# partial block and the rounded interval independently of the policy resolver.
CASES = {
    24*10**6: (512,10**6,1),
    48*10**9: (1024,40*10**6,1),
    36*10**12: (4096,200*10**6,32),  # ceil(36 TB / 1024 / GiB) reaches the preferred ceiling
    24*10**15: (8192,4*10**9,171),
    (64<<50)+4096: (4096,10**10,513),
    96*10**15: (65536,8*10**9,683),
}
LEGS = {"read":("read",), "write":("zero",), "verify":("pattern","readback")}
REQUESTS = {64:(1,8,16,32,64),1024:(8,16,32,64,128,256,512,1024)}
BLOCKS = {64:(8,16,32,64),1024:(8,64,1024)}
FILES = ("commit","filesystem","streams.json","requests.jsonl","repair.jsonl","capacity.jsonl","sparse.jsonl")
# Clean preview and closing space including the fixed non-surface records.
FIXED = {"read":27004,"write":28048,"verify":28048}
RECORD = 1044
TAIL = 64*MIB + 4096


def check(ok):
    if not ok:
        raise ValueError("Missing or inconsistent offline transfer evidence")


def exact(row, **fields):
    # Python equality alone accepts True as 1 and integral floats above 2**53.
    check(type(row) is dict and fields.keys() <= row.keys())
    for name,value in fields.items():
        if json.dumps(row[name],sort_keys=True,allow_nan=False) != json.dumps(value,sort_keys=True):
            raise ValueError("Unexpected transfer field "+name)


def duration(row, name):
    n = row.get(name)
    check(type(n) in (int,float) and math.isfinite(n) and n>=0)
    return n


def counter(row, name, minimum=1):
    n = row.get(name)
    check(type(n) is int and n>=minimum)
    return n


def sparse(row):
    unit = {24*10**6:512,48*10**9:1024}
    size = counter(row,"capacity")
    check(size in unit)
    chunk = 64*MIB
    exact(row,unit=unit[size],read=size,requests=-(-size//chunk),last=size%chunk or chunk,
          samples=[[0,unit[size]],[size-unit[size],unit[size]]],verified=True,grade="PASS")
    counter(row,"allocated_bytes")
    counter(row,"peak_kib")
    duration(row,"seconds")
    duration(row,"cpu_seconds")
    return size


def capacity(row):
    size,mode = row["capacity_bytes"],row["workload"]
    check(type(size) is int and size in CASES and mode in LEGS)
    unit,rate,window = CASES[size]
    count = -(-size//(window*GIB))
    work = size*len(LEGS[mode])
    records = count*sum(1 if leg.startswith("read") else 3 for leg in LEGS[mode])
    exact(row,logical=unit,interval_bytes=window*GIB,principal_bytes=work,result="PASS",
          calls_per_full_interval=window*(1 if mode=="write" else 16),
          checkpoints=dict.fromkeys(LEGS[mode],count),journal_estimate=FIXED[mode]+RECORD*records,
          simulated_bytes_per_second=rate,simulated_seconds=-(-work//rate)+(9 if mode=="read" else 10))
    duration(row,"elapsed_s")
    duration(row,"cpu_s")
    return size,mode


def requests(row):
    size,block,mode = row["mib"],row["request_mib"],row["workload"]
    check(type(size) is int and size in REQUESTS and type(block) is int and block in REQUESTS[size]
          and mode in LEGS and len(row["tickets"])==len(LEGS[mode]))
    exact(row,threads=1,rep=1,extra_tasks=0,principal_bytes=0 if mode=="read" else size*MIB)
    counter(row,"peak_kib")
    counter(row,"sas_commands")
    counter(row,"pulses",0)
    elapsed = 0
    for ticket,method in zip(row["tickets"],LEGS[mode]):
        count = size//block
        read = method.startswith("read")
        exact(dict({"preadv":0,"pwritev":0},**ticket),method=method,data_bytes=size*MIB,
              calls=count,max_call=block*MIB,preadv=count if read else 0,pwritev=0 if read else count)
        # Only these probes have the clean, one-command-per-call shape.
        exact(ticket,check_dispatch=count,require_idle=count)
        counter(ticket,"_inventory",count)
        counter(ticket,"verify")
        exact(ticket,fsync=counter(ticket,"off_target_flush"))
        if "target_flush" in ticket:
            exact(ticket,target_flush=0)
        wall = duration(ticket,"wall_s")
        check(duration(ticket,"longest_s")<=wall)
        duration(ticket,"cpu_s")
        elapsed += wall
    check(elapsed<=duration(row,"order_s"))
    return size,block,mode


def repair(row):
    offset = row["failure"]
    check(offset is None or (type(offset) is int and offset in (0,GIB)))
    end = GIB if offset==0 else GIB+TAIL
    fixes = [] if offset is None else [[pos,min(64*MIB,end-pos)] for pos in range(offset,end,64*MIB)]
    exact(row,window=GIB,length=GIB+TAIL,verified=True,grade="PASS",principal=[[0,GIB],[GIB,TAIL]],
          corrections=fixes,corrective_syncs=len(fixes),corrective_read_bytes=sum(n for _,n in fixes),
          comparison_bytes=GIB+TAIL if offset==GIB else 0,independent_check_bytes=GIB+TAIL)
    return offset


def stream(row):
    size,block,tool = row["size"],row["block"],row["tool"]
    check(type(size) is int and type(block) is int and tool in ("dd","fio"))
    commands = [("write",None),("read",None)]
    if size==block==64*MIB:
        commands.insert(0,("write","No such file" if tool=="dd" else "allow_file_create"))
        if tool=="fio":
            commands.extend((("compare",None),("compare","bad pattern")))
    check(len(row["commands"])==len(commands))
    for cmd,(method,failure) in zip(row["commands"],commands):
        exact(cmd,expect_error=failure,result=1 if failure else 0)
        check(re.fullmatch("[a-f0-9]{64}",cmd["output_sha256"]))
        duration(cmd,"seconds")
        args = cmd["argv"]
        if tool=="dd":
            options = (["if=blank","of=image","iflag=fullblock","oflag=direct","conv=fdatasync,notrunc,nocreat"]
                       if method=="write" else ["if=image","iflag=direct,fullblock"])
            check(args==["dd",*options,"bs="+str(block)])
        else:
            # Check the command as data. Never execute the recorded argv.
            expected = {"--filename=image","--size="+str(size),"--bs="+str(block),
                        "--allow_file_create=0","--direct=1","--numjobs=1","--ioengine=psync",
                        "--iodepth=1","--thread=1","--name=control","--eta=never",
                        "--disk_util=0","--output-format=json"}
            if method=="write":
                expected.update(("--rw=write","--zero_buffers=1","--scramble_buffers=0","--end_fsync=1"))
            elif method=="compare":
                expected.update(("--rw=read","--readonly","--verify=pattern","--verify_pattern=0x00",
                                 "--verify_fatal=1","--verify_dump=0","--verify_state_save=0"))
            else:
                expected.update(("--rw=read","--readonly","--verify=0"))
            check(args[0]=="fio" and len(args)==len(expected)+1 and set(args[1:])==expected)
    return size,block,tool


def _unique(pairs):
    check(len(dict(pairs))==len(pairs))
    return dict(pairs)


def expected_counts():
    return dict(stream=2*sum(map(len,BLOCKS.values())),
                requests=len(LEGS)*sum(map(len,REQUESTS.values())),
                repair=3,sparse=2,capacity=len(CASES)*len(LEGS))


def matrix(folder,commit):
    check(not folder.is_symlink() and folder.is_dir()
          and {p.name for p in folder.iterdir()}==set(FILES)|{"SHA256SUMS"}
          and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()))
    raw = {name:(folder/name).read_bytes() for name in FILES}
    sums = "".join(sha256(data).hexdigest()+"  "+name+"\n" for name,data in raw.items()).encode("ascii")
    check((folder/"SHA256SUMS").read_bytes()==sums and raw["commit"]==(commit+"\n").encode("ascii")
          and raw["filesystem"].strip())
    tools = json.loads(raw["streams.json"],object_pairs_hook=_unique)
    exact(tools,schema=1,scope="disposable regular files")
    check(set(tools["versions"])=={"dd","fio"} and tools["versions"]["dd"].startswith("dd ")
          and tools["versions"]["fio"].startswith("fio-"))
    def rows(name):
        return [json.loads(line,object_pairs_hook=_unique) for line in raw[name].splitlines()]
    result = {"manifest_sha256":sha256(sums).hexdigest()}
    for verify,items,needed in (
            (stream,tools["runs"],{(n*MIB,b*MIB,t) for n in BLOCKS for b in BLOCKS[n] for t in ("dd","fio")}),
            (requests,rows("requests.jsonl"),{(n,b,m) for n in REQUESTS for b in REQUESTS[n] for m in LEGS}),
            (repair,rows("repair.jsonl"),{None,0,GIB}),
            (sparse,rows("sparse.jsonl"),{24*10**6,48*10**9}),
            (capacity,rows("capacity.jsonl"),{(n,m) for n in CASES for m in LEGS})):
        check(len(items)==len(needed) and {verify(item) for item in items}==needed)
        result[verify.__name__] = len(items)
    return result
