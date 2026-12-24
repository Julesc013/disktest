"""Passive namespace checks inside the four-image Debian guest."""
import json
import os
from pathlib import Path
import subprocess
import sys


def check(report):
    assert report["mode"]=="metadata-only" and report["observed_at"] and not report["warnings"]
    peers = [r for r in report["devices"] if r["name"] in ("sda","sdb")]
    assert sorted(r["size"] for r in peers)==[32<<20,48<<20],peers
    assert all(r["namespace_id"] is None for r in peers)
    records = [r for r in report["devices"] if r["protocol"]=="nvme"]
    assert len(records)==2 and len({r["name"] for r in records})==2,records
    parents = {r["namespace_parent"] for r in records}
    assert len(parents)==1 and None not in parents,records
    actual = {r["namespace_id"]:(r["logical"],r["size"],r["sectors_512"]) for r in records}
    assert actual=={7:(512,8<<20,16384),19:(4096,12<<20,24576)},actual
    assert all(r["source"]=="class/block/"+r["name"] for r in records)
    print("Unprivileged inventory matched both SCSI peers and two NVMe namespaces",actual,flush=True)


if __name__=="__main__":
    if (not __debug__ or os.geteuid()==0 or Path.cwd()!=Path("/bench")
            or "disktest_guest=namespaces" not in Path("/proc/cmdline").read_text().split()):
        raise SystemExit("Requires the isolated inventory guest")
    data = subprocess.check_output([sys.executable,"-IBS","run.py","--inventory","--json"],timeout=45)
    check(json.loads(data))
