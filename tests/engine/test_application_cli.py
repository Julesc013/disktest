"""W14-07 · A01–A04/A08/A12/A28/A30. Test real current CLI evidence on a clean private tree."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class ApplicationCLI(TestCase):
    def test_all_seven_current_fixtures_and_refusals_are_replayed_independently(self):
        with TemporaryDirectory() as name:
            folder = Path(name)
            source = folder/"project"
            source.mkdir()
            shutil.copyfile(ROOT/"run.py",source/"run.py")
            for subdir in ("source/disktest","tools"):
                shutil.copytree(ROOT/subdir,source/subdir,ignore=shutil.ignore_patterns("__pycache__"))
            env = dict(HOME=name,TMPDIR=name,LC_ALL="C.UTF-8",PATH=os.environ["PATH"],
                       GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull)
            def execute(*args,status=0):
                proc = subprocess.run(args,cwd=source,env=env,capture_output=True,timeout=120)
                self.assertEqual(proc.returncode,status,(args[:3],proc.stderr[-650:]))
                return proc.stdout
            execute("git","init","-q")
            execute("git","add",".")
            execute("git","-c","user.name=Fixture","-c","user.email=user@example.invalid",
                    "commit","-qm","Fictional orders only")
            tool = source/"tools/qualify_application_cli.py"
            self.assertTrue(tool.is_file(),"No current interpreter CLI receipt producer")
            output = folder/"cli.json"
            command = (sys.executable,"-IB",str(tool),"--output",str(output),"--expected-python")
            execute(*command,"3.5.12",status=1)
            self.assertFalse(output.exists())
            execute(*command,platform.python_version())
            script = r"""
from copy import deepcopy
from hashlib import sha256
import json,sys,platform
from pathlib import Path
sys.path.insert(0,"tools")
from build_release import clean_snapshot
from source_metadata import runtime_binding
from check_application_matrix import ReceiptError,read_json,validate_cli_lane
root=Path.cwd()
manifest=dict(commit=clean_snapshot(root),version="0.9.0-rc.14",
              runtime_tree_sha256=runtime_binding(root)["runtime_tree_sha256"])
row=read_json(Path(sys.argv[1]))
reader=root/"run.py"
seen={}
references={}
version=platform.python_version()
def check(data,seen):
    validate_cli_lane(data,version,manifest,root,reader,seen,references)
check(row,seen)
assert len(seen)==len(set(seen.values()))==7
assert set(references)=={"hdd","hpe-ssd","hdd-segmented","sas-direct","sas-direct-ssd",
                         "sas-direct-ssd-extended","sas-direct-pi2"}
def reject(data,old=None):
    before={} if old is None else dict(old)
    original=before.copy()
    try: check(data,before)
    except ReceiptError:
        assert before==original
        return
    raise AssertionError("inconsistent CLI evidence accepted")
reject(row,seen)
# Recompute the invocation digest after each edit. A matching checksum
# cannot turn an omitted case, stale refusal or foreign journal into proof.
def seal(data):
    data["invocations_sha256"]=sha256(json.dumps([data["source_commit"],data["runtime_tree_sha256"],
        data["python_version"],data["orders"],data["refusals"]],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return data
for field,value in (("source_commit","f"*40),("python_version","3.5.12"),("schema",True),
                    ("harness_sha256","0"*64),("runtime_tree_sha256","1"*64),
                    ("physical_qualification_performed",0),("orders",row["orders"][:-1]),
                    ("refusals",row["refusals"][:-1])):
    reject(seal(dict(row,**{field:value})))
# Copy the same genuine orders to a different expected interpreter. Changing
# the claimed lane and recalculating the outer digest is still insufficient.
original=version
version="3.12.16" if version!="3.12.16" else "3.13.18"
foreign=seal(dict(row,python_version=version))
reject(foreign)
# Recalculating the report trailers too may fool a text-only comparison.
# Each unchanged private journal must contradict the edited projection.
changed=deepcopy(foreign)
for item in changed["orders"]:
    entry="Interpreter  cpython "+original+"\n"
    assert item["report"].count(entry)==1
    body=item["report"].rsplit("Report SHA-256  ",1)[0].replace(entry,"Interpreter  cpython "+version+"\n")
    digest=sha256(body.encode()).hexdigest()
    item.update(report=body+"Report SHA-256  "+digest+"\n",report_sha256=digest)
reject(seal(changed))
version=original
reject(dict(row,invocations_sha256="2"*64))
for group,key,value in (("orders","exit",False),("orders","verification",1),
                        ("orders","edited_exit",0),("orders","fixture","hpe-ssd"),
                        ("orders","mode","smart"),("orders","report","PASS"),
                        ("orders","evidence",row["orders"][1]["evidence"]),
                        ("refusals","exit",4.0),("refusals","reason","STOP"),
                        ("refusals","created",0),("refusals","argv",["--help"])):
    changed=deepcopy(row)
    changed[group][0][key]=value
    reject(seal(changed))
"""
            execute(sys.executable,"-IB","-c",script,str(output))
