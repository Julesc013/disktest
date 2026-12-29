"""Bind completed virtual boots to the same checkout and Actions run."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from validation_lanes import RC15_COMMIT

BATCHES = ("orders","recovery","transport")
LIFECYCLE = "DISKTEST VERIFIED SYSTEM RC15 upgrade rollback reupgrade Bash dash Zsh fish"
PREFIX = "DISKTEST VERIFIED "


def schedule(root, batch):
    if batch not in BATCHES:
        raise ValueError("Unrecognised guest batch")
    return subprocess.check_output(["bash",str(root/"tools/guest/boot.sh"),"--list",batch],
                                   text=True, timeout=10).splitlines()


def header(commit, run, batch):
    return dict(schema=1,scope="disposable Debian guest",commit=commit,run=run,batch=batch,
                predecessor=RC15_COMMIT,admin=batch=="transport")


def check(root, commit, run, batch, record):
    expected = header(commit,run,batch)
    if (type(record) is not dict or set(record) != set(expected) | {"boots","log_sha256"}
            or any(type(record[k]) is not type(v) or record[k]!=v for k,v in expected.items())
            or not digest(record["log_sha256"]) or type(record["boots"]) is not list):
        raise ValueError("Foreign or incomplete virtual evidence for "+batch)
    order = schedule(root,batch)
    boots = record["boots"]
    if (not order or len(boots)!=len(order) or len(order)!=len(set(order))
            or any(type(row) is not list or len(row)!=2 or row[0]!=name or not digest(row[1])
                   for row,name in zip(boots,order))):
        raise ValueError("Missing, duplicate or out-of-order boot for "+batch)


def digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}",value) is not None


def validate(root, commit, run, records):
    if type(records) is not dict or set(records)!=set(BATCHES):
        raise ValueError("Incomplete guest batch set")
    for batch in BATCHES:
        check(root,commit,run,batch,records[batch])
    if len({r["log_sha256"] for r in records.values()})!=len(BATCHES):
        raise ValueError("Reused guest evidence")


def collect(root, commit, run, batch, raw):
    # The emulator emits one LF-terminated console per boot. The enclosing
    # script also produces host-side controller and image checks, outside it.
    boots = []
    mode = data = pending = None
    for line in raw.split(b"\n"):
        if line.startswith(b"DISKTEST BEGIN "):
            if data is not None or pending is not None:
                raise ValueError("Nested or unverified guest console")
            mode = line[len(b"DISKTEST BEGIN "):].decode("ascii")
            data = []
        elif line.startswith(b"DISKTEST END "):
            if (data is None or line!=("DISKTEST END "+mode).encode()
                    or data.count(b"DISKTEST GUEST PASS")!=1
                    or data.count(LIFECYCLE.encode())!=int(mode=="sas")):
                raise ValueError("Incomplete guest console or system lifecycle")
            pending = [mode,sha256(b"\n".join(data)+b"\n").hexdigest()]
            data = None
        elif line.startswith(PREFIX.encode()) and line!=LIFECYCLE.encode():
            if pending is None or line!=(PREFIX+" ".join(pending)).encode():
                raise ValueError("Guest console digest or name disagrees")
            boots.append(pending)
            pending = None
        elif data is not None:
            data.append(line)
        elif line in (LIFECYCLE.encode(),b"DISKTEST GUEST PASS"):
            raise ValueError("Detached guest result")
    if pending is not None or data is not None:
        raise ValueError("Missing guest console terminator or verification")
    result = dict(header(commit,run,batch),log_sha256=sha256(raw).hexdigest(),boots=boots)
    check(root,commit,run,batch,result)
    return result


def replay(root, evidence, commit, run, batch):
    """Rebuild a lane at assembly. Only hashes enter the public receipt."""
    from assemble_validation import contained, read_json, require
    lane = evidence/("guest-"+batch)
    name = batch+".json"
    require(lane.is_dir() and not lane.is_symlink()
            and set(lane.iterdir())=={lane/name,lane/"console"}, "Ambiguous guest evidence")
    saved = read_json(contained(lane,name))
    check(root,commit,run,batch,saved)
    fresh = collect(root,commit,run,batch,contained(lane,"console").read_bytes())
    require(saved==fresh,"Guest transcript disagrees with the submitted receipt")
    return fresh


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",choices=BATCHES)
    parser.add_argument("run")
    parser.add_argument("commit")
    parser.add_argument("log",type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    from build_release import clean_snapshot
    clean_snapshot(root,args.commit)
    print(json.dumps(collect(root,args.commit,args.run,args.batch,args.log.read_bytes()),sort_keys=True))
