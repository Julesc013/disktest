"""Exercise the authored CLI in one exact interpreter. Only new private files are eligible."""
import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_release import clean_snapshot
from source_metadata import runtime_digest

VERSION = "0.9.0-rc.14"
ORDERS = (("hdd","verify"), ("hpe-ssd","read"), ("hdd-segmented","write"),
          ("sas-direct","smart"), ("sas-direct-ssd","auto"),
          ("sas-direct-ssd-extended","verify"), ("sas-direct-pi2","verify"))
REFUSALS = (
    (4, ["--fixture","sas-direct-ssd","--scripted","verify","--report"]),
    (4, ["--fixture","sas-direct-ssd","--scripted","smart","--report"]),
    (4, ["--fixture","sas-direct-ssd","--scripted","read","--short-test","--report"]),
    (4, ["--fixture","hpe-ssd","--scripted","smart","--report"]),
    (2, ["--fixture","sas-direct","--scripted","verify","--report","--keep-evidence","record"]),
    (2, ["--device","no-such-input"]),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def measure(root, version):
    require(platform.python_implementation()=="CPython" and platform.python_version()==version,
            "Expected the exact CPython interpreter selected for this job")
    commit = clean_snapshot(root)
    runtime = runtime_digest(root)
    program = [sys.executable,"-IBS",str(root/"run.py")]
    orders, refusals = [], []
    with TemporaryDirectory() as folder:
        home = Path(folder)
        env = dict(HOME=folder,TMPDIR=folder,PATH=os.defpath,LC_ALL="C.UTF-8",TERM="dumb",
                   XDG_CONFIG_HOME=folder+"/config",XDG_STATE_HOME=folder+"/state")

        def invoke(args, expected=0, data=b""):
            proc = subprocess.run(program+args,env=env,cwd=folder,input=data,capture_output=True,timeout=90)
            require(proc.returncode==expected, (args,proc.returncode,proc.stderr[-350:]))
            return proc

        require(invoke(["--version"]).stdout==("disktest "+VERSION+"\n").encode(), "Unexpected CLI version")
        for index,(fixture,mode) in enumerate(ORDERS):
            destination = "order-%d" % index
            argv = ["--fixture",fixture,"--scripted",mode,"--report","--keep-evidence",destination]
            if fixture.startswith("sas-direct"):
                argv.append("--keep-native")
            proc = invoke(argv)
            body = proc.stdout
            digests = re.findall(rb"^Report SHA-256  ([0-9a-f]{64})$",body,re.M)
            require(len(digests)==1 and body.count(b"Result  PASS\n")==1, "Unclosed order "+fixture)
            reader = ["--verify-report",destination]
            verification = invoke(reader,data=body)
            require(verification.stdout.strip()==b"Saved report matches the closed offline journal.",
                    "Report did not verify for "+fixture)
            edited = invoke(reader,3,body.replace(b"Result  PASS\n",b"Result  FAIL\n"))
            names = ["rc14-evidence.dtf"]+(["sas.jsonl"] if "--keep-native" in argv else [])
            evidence = {name:base64.b64encode((home/destination/name).read_bytes()).decode("ascii")
                        for name in names}
            orders.append(dict(argv=argv,fixture=fixture,mode=mode,exit=proc.returncode,
                               verification=True,edited_exit=edited.returncode,report=body.decode("utf-8"),
                               report_sha256=digests[0].decode("ascii"),evidence=evidence))
        for code,argv in REFUSALS:
            proc = invoke(argv,code)
            lines = (proc.stderr if code==2 else proc.stdout).decode("utf-8").splitlines()
            require(lines and not (home/"record").exists() and b"Result  " not in proc.stdout,
                    "Unexpected result on a refused order")
            refusals.append(dict(argv=argv,exit=proc.returncode,reason=lines[-1],created=False))

    clean_snapshot(root,commit)
    require(runtime_digest(root)==runtime,"Runtime changed during the CLI check")
    digest = sha256(json.dumps([commit,runtime,version,orders,refusals],
                               sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return dict(schema=1,scope="offline CLI",status="passed",version=VERSION,source_commit=commit,
                python_version=version,python_implementation="CPython",runtime_tree_sha256=runtime,
                harness_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),invocations_sha256=digest,
                physical_qualification_performed=False,orders=orders,refusals=refusals)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-python",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    record = measure(Path(__file__).resolve().parents[1],args.expected_python)
    with args.output.open("x",encoding="utf-8") as output:
        print(json.dumps(record,sort_keys=True),file=output)
    print("Verified seven offline orders, seven edited report refusals and six CLI refusals")
