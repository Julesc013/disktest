"""Bind completed virtual boots to the same checkout and Actions run."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from validation_lanes import RC13_COMMIT

BATCHES = ("orders","recovery","transport")
LIFECYCLE = "DISKTEST VERIFIED SYSTEM RC13 upgrade rollback reupgrade Bash dash Zsh fish"
PREFIX = "DISKTEST VERIFIED "


def schedule(root, batch):
    if batch not in BATCHES:
        raise ValueError("Unrecognised guest batch")
    return subprocess.check_output(["bash",str(root/"tools/guest/boot.sh"),"--list",batch],
                                   text=True, timeout=10).splitlines()


def header(commit, run, batch):
    return dict(schema=1,scope="disposable Debian guest",commit=commit,run=run,batch=batch,
                predecessor=RC13_COMMIT,admin=batch=="transport")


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
    lines = [line.decode("ascii") for line in raw.splitlines() if line.startswith(PREFIX.encode())]
    if lines.count(LIFECYCLE)!=int(batch=="transport"):
        raise ValueError("Missing or repeated administrator transition")
    result = dict(header(commit,run,batch),log_sha256=sha256(raw).hexdigest(),
                  boots=[line[len(PREFIX):].split() for line in lines if line!=LIFECYCLE])
    check(root,commit,run,batch,result)
    return result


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
