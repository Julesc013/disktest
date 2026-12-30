"""W14-07/08. Test the real runner and a separate receipt reader on disposable Git inputs."""
import json
from pathlib import Path
import os
import shutil
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class CurrentSuite(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base/"project"
        self.result = self.base/"receipt.json"
        self.env = dict(os.environ, HOME=str(self.base), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull)
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(name,None)
        for name in ("tools","examples/disktest"):
            shutil.copytree(ROOT/name,self.source/name,ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("run.py","source/disktest/engine.py","source/disktest/version.py",
                     "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json","tests/run_suite_08.py"):
            target = self.source/name
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(ROOT/name,target)
        (self.source/"tests/engine").mkdir()
        for name in ("tests","tests/engine"):
            (self.source/name/"__init__.py").touch()
        # Deliberately unimportable predecessor witnesses stay hashed.
        (self.source/"tests/test_old.py").write_text("raise RuntimeError('previous implementation')\n")
        self.command("git","init","-q")

    def command(self,*args,code=0,timeout=30):
        result = run(list(args), cwd=self.source,env=self.env,capture_output=True,timeout=timeout)
        self.assertEqual(result.returncode,code,(args,result.stdout[-400:],result.stderr[-400:]))
        return result.stdout.decode().strip()

    def record(self,body,code=0):
        path = self.source/"tests/engine/test_live.py"
        path.write_text("import unittest\nclass Live(unittest.TestCase):\n    def test_current(self):\n        "+body+"\n")
        self.command("git","add",".")
        self.command("git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                     "commit","-qm","Synthetic test inputs")
        self.command(sys.executable,"-IB","tests/run_suite_08.py","--application","--report-json",
                     self.result,code=code)
        return json.loads(self.result.read_bytes())

    def test_new_receipt_covers_the_current_tests_and_cannot_replace_legacy_qualification(self):
        result = self.record("self.assertEqual(1,1)")
        self.assertEqual(result["source_commit"],self.command("git","rev-parse","HEAD"))
        self.assertEqual(list(r["test_id"] for r in result["test_outcomes"]),
                         ["tests.engine.test_live.Live.test_current"])
        self.assertIn("tests/test_old.py",result["test_source_hashes"])
        script = """
import sys,json
from pathlib import Path
sys.path.insert(0,'tools')
import assemble_validation as check
root=Path.cwd()
data=json.loads(Path(sys.argv[1]).read_bytes())
import platform
version=platform.python_version()
check.validate_application_suite(data,root,version)
for mutate in (dict(source_commit='1'*40),dict(test_outcomes=[]),
               dict(test_outcomes=2*data['test_outcomes'],test_methods_run=2),
               dict(test_source_hashes={}),dict(physical_qualification_performed=True),
               dict(python_version='.'.join(version.split('.')[:2])+'.999'),dict(python_implementation='other')):
    try:check.validate_application_suite(dict(data,**mutate),root,version)
    except check.ReceiptError:continue
    raise AssertionError(mutate)
try:check.validate_suite(data,root,data['source_sha256'],version)
except check.ReceiptError:pass
else:raise AssertionError('current-only receipt accepted by historical reader')
"""
        self.command(sys.executable,"-IB","-c",script,self.result)

    def test_an_untracked_test_cannot_be_credited_to_the_named_commit(self):
        original = self.record("pass")
        extra = self.source/"tests/engine/test_local.py"
        extra.write_text("raise RuntimeError('untracked code was imported')\n")
        self.result.unlink()
        result = run([sys.executable,"-IB","tests/run_suite_08.py","--application","--report-json",self.result],
                     cwd=self.source,env=self.env,capture_output=True,timeout=30)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b"untracked",result.stderr.lower())
        self.assertNotIn(b"untracked code was imported",result.stderr)
        self.assertFalse(self.result.exists())
        self.assertEqual(original["source_commit"],self.command("git","rev-parse","HEAD"))

    def test_no_green_omitted_skipped_or_changed_application(self):
        for body in ("self.skipTest('unavailable')", "self.fail('injected')",
                     "from pathlib import Path; Path('run.py').write_text('changed')",
                     "pass\n    test_current = None"):
            with self.subTest(body=body):
                result = self.record(body,code=1)
                self.assertEqual(result["status"],"failed")

    def test_a_green_report_requires_explicit_consistent_nonphysical_outcomes(self):
        self.record("pass")
        script = """
import sys,json
from pathlib import Path
sys.path.insert(0,'tools')
from assemble_validation import ReceiptError,validate_application_suite
report=json.loads(Path(sys.argv[1]).read_bytes())
def read(data):
    import platform
    validate_application_suite(data,Path.cwd(),platform.python_version())
read(report)
faults=[]
for key,wrong in [('scope','physical qualification'),('schema',4.0),('test_methods_run',True),
                  ('error_entries',False),('failure_entries',0.0),('runtime_source_schema',True),
                  ('error_tests',['bad']),('failure_tests',['bad']),('changed_files',{}),
                  ('skips',False),('unexpected_successes',''),('expected_failures',None)]:
    for bad in (dict(report,**{key:wrong}),{k:v for k,v in report.items() if k!=key}):
        try:read(bad)
        except ReceiptError:continue
        faults.append((key,key in bad))
if faults:raise AssertionError(faults)
"""
        self.command(sys.executable,"-IB","-c",script,self.result)

    def test_bind_external_case_inputs_guide_text_and_drive_observations(self):
        examples = ("tests/engine/workshop.json","tests/engine/field_models.json",
                    "docs/0.9.0/rc14/cases/check_controls.py","docs/0.9.0/rc14/cases/ranges.json",
                    "docs/0.9.0/rc14/ACCEPTANCE.md","docs/0.9.0/rc12/TRACEABILITY.csv",
                    "docs/0.9.0/rc13/TRACEABILITY.csv","docs/0.9.0/rc14/TRACEABILITY.csv",
                    "docs/0.9.0/rc5/RELEASE-READINESS.json","README.md","docs/GUIDE.md")
        for name in examples:
            path = self.source/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text("1")
        result = self.record("from pathlib import Path; self.assertEqual(Path('tests/engine/workshop.json').read_text(),'1')")
        for name in examples:
            category = "fixture_and_config_hashes" if name.startswith("tests/") else "document_hashes"
            self.assertIn(name,result[category])
        local = self.source/"tests/engine/site.json"
        local.write_text("2")
        self.result.unlink()
        self.command(sys.executable,"-IB","tests/run_suite_08.py","--application","--report-json",
                     self.result,code=2)
        self.assertFalse(self.result.exists())

    def test_lane_requires_the_exact_interpreter_build_even_when_every_method_passes(self):
        import platform
        self.record("pass")
        for version, code in ((platform.python_version(),0),("3.99.0",1)):
            self.result.unlink()
            self.command(sys.executable,"-IB","tests/run_suite_08.py","--application",
                         "--expected-python",version,"--report-json",self.result,code=code)
            data = json.loads(self.result.read_bytes())
            self.assertTrue(data["suite_successful"])
            self.assertEqual(data["python_version"],platform.python_version())
            self.assertEqual(data["status"],"failed" if code else "passed")
            if code:
                self.assertIn("interpreter",data["rejection"])

    def test_userspace_rechecks_each_packaged_report_and_refuses_borrowed_results(self):
        script = r"""
from hashlib import sha256
from copy import deepcopy
import json,sys
sys.path.insert(0,'tools')
from check_application_matrix import validate_userspace, ReceiptError, unique_lane
from pathlib import Path
from tempfile import TemporaryDirectory
manifest = dict(commit="a"*40, runtime_tree_sha256="b"*64, version="0.9.0-rc.22",
    files={"DiskTest-0.9.0-rc.22-python.zip":{"sha256":"c"*64},
           "DiskTest-0.9.0-rc.22.pyz":{"sha256":"d"*64}})
checks = []
for kind in ("source","pyz","installed"):
    for fixture,mode in (("hdd","verify"), ("hpe-ssd","read"), ("sas-direct","smart"),
                         ("sas-direct-ssd","auto")):
        text = ("DiskTest 0.9 RC22   OFFLINE   Private session report v2\n"
                "Fictional target and injected provider evidence. No hardware qualification.\n"
                f"Session  {len(checks)+1:032x}  DiskTest 0.9 RC22 offline\n"
                "Interpreter  cpython 3.13.5\n"
                f"Long step  {mode}  Principal transfer  0 bytes\n"
                "Approved  revision 1\npost  ok\n")
        if fixture.startswith("sas-direct"):
            text += "Native SAS SHA-256  "+"a"*64+"\n"
        text += "Procedure  complete\nResult  PASS\n"
        digest = sha256(text.encode()).hexdigest()
        checks.append(dict(entry=kind,fixture=fixture,mode=mode,evidence={},report=text+"Report SHA-256  "+digest+"\n",
            report_sha256=digest,verified=True,edited_rejected=True))
trace = sha256()
for r in checks:
    row = ["a"*40,"b"*64,"debian","sha256:"+"e"*64,"3.13.5",r["entry"],("d" if r["entry"]=="pyz" else "c")*64,
           r["fixture"],r["mode"],r["report_sha256"],{}]
    trace.update(json.dumps(row,separators=(",",":")).encode())
good = dict(schema=5,invocations_sha256=trace.hexdigest(),scope="offline application",status="passed",version=manifest["version"],
    source_commit=manifest["commit"],runtime_tree_sha256=manifest["runtime_tree_sha256"],
    sha256={k:v["sha256"] for k,v in manifest["files"].items()},lane="debian",
    image="sha256:"+"e"*64,python_version="3.13.5",nonroot=True,
    checked=checks,physical_qualification_performed=False,
    target_rejected=["source","pyz","installed"])
seen,images = {},set()
validate_userspace(good,"debian",manifest,seen,images)
assert len(seen)==12 and len(images)==1
def reject(data,lane="debian",old=None,taken=None):
    try: validate_userspace(data,lane,manifest,{} if old is None else old,set() if taken is None else taken)
    except ReceiptError: return
    raise AssertionError(("Inconsistent userspace receipt accepted",lane,data.get("python_version")))
# A complete fresh-looking report can be wrong for its producing entry.
swapped = deepcopy(good)
for a,b in ((0,8),(5,9)):
    left,right = swapped["checked"][a],swapped["checked"][b]
    for name in ("report","report_sha256","evidence"):
        left[name],right[name] = right[name],left[name]
reject(swapped)
reject(dict(good,invocations_sha256="f"*64))
reject(dict(good,image="sha256:"+"7"*64))
reject(dict(good,python_version="3.13.6"))
def reseal(row):
    witness = sha256()
    for entry in row["checked"]:
        call = [row["source_commit"],row["runtime_tree_sha256"],row["lane"],row["image"],row["python_version"],
                entry["entry"],("d" if entry["entry"]=="pyz" else "c")*64,
                entry["fixture"],entry["mode"],entry["report_sha256"],entry["evidence"]]
        witness.update(json.dumps(call,sort_keys=True,separators=(",",":")).encode())
    return dict(row,invocations_sha256=witness.hexdigest())
assert reseal(good)==good
reject(reseal(dict(good,python_version="3.12.16")))
# A single substituted order must disagree even under a freshly recalculated
# invocation list. Exercise every entry kind, including the installed program.
for index in (0,6,11):
    for label in ("", "pypy 3.13.5", "cpython 3.12.16", "cpython 3.13.5\nInterpreter  cpython 3.13.5"):
        mixed = deepcopy(good)
        part = mixed["checked"][index]
        body = part["report"].rsplit("Report SHA-256  ",1)[0]
        body = body.replace("Interpreter  cpython 3.13.5\n",("Interpreter  "+label+"\n") if label else "")
        h = sha256(body.encode()).hexdigest()
        part.update(report_sha256=h,report=body+"Report SHA-256  "+h+"\n")
        reject(reseal(mixed))
reject(dict(good,schema=4))
altered = deepcopy(good)
altered["checked"][0]["evidence"]["extra"] = "AAAA"
reject(altered)
older = deepcopy(good)
item = older["checked"][0]
replacement = item["report"].split("Report SHA-256")[0].replace(f"{1:032x}",f"{42:032x}")
item["report_sha256"] = sha256(replacement.encode()).hexdigest()
item["report"] = replacement+"Report SHA-256  "+item["report_sha256"]+"\n"
reject(older)
reject(good,old=seen)
reject(dict(good,lane="ubuntu"),lane="ubuntu",taken=images)
reject(good,old={"0"*64:next(iter(seen.values()))})
for bad in (dict(lane="alpine"), dict(image="sha256:deadbeef"), dict(source_commit="e"*40),
            dict(python_version="3.7.4"), dict(scope="candidate"), dict(sha256={}),
            dict(physical_qualification_performed=True),dict(nonroot=1),dict(schema=True),
            dict(status="failed"),dict(checked=checks[:-1]),dict(target_rejected=["source"]),
            dict(runtime_tree_sha256="a"*64)):
    reject(dict(good,**bad))
for bad in (dict(verified=1),dict(edited_rejected=False),dict(fixture="other"),dict(mode="read"),
            dict(report_sha256=checks[1]["report_sha256"]),dict(report_sha256="broken"),
            dict(report_sha256="f"*64),dict(report=checks[1]["report"]),
            dict(report=checks[0]["report"].replace("PASS","FAIL"))):
    row = deepcopy(good)
    row["checked"][0].update(bad)
    reject(row)
for original,changed in (("PASS","FAIL"),("step  verify","step  write"),("post  ok","post  skipped")):
    stale = deepcopy(good)
    item = stale["checked"][0]
    text = item["report"].split("Report SHA-256")[0].replace(original,changed)
    item["report_sha256"] = sha256(text.encode()).hexdigest()
    item["report"] = text+"Report SHA-256  "+item["report_sha256"]+"\n"
    reject(stale)
reject(dict(good,lane="systemrescue"),lane="systemrescue")
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    directory = root/"application-3.8"
    directory.mkdir()
    path = directory/"application-3.8.json"
    path.write_text('{"ok":1}')
    assert unique_lane(root,directory.name,path.name)=={"ok":1}
    for altered in ("duplicate", "extra", "linked", "missing"):
        if altered=="duplicate": path.write_text('{"ok":0,"ok":1}')
        if altered=="extra":
            path.write_text('{"ok":1}')
            (directory/"other").touch()
        if altered=="linked":
            (directory/"other").unlink()
            path.rename(root/"other")
            path.symlink_to(root/"other")
        if altered=="missing": path.unlink()
        try: unique_lane(root,directory.name,path.name)
        except ReceiptError: continue
        raise AssertionError(altered)
"""
        self.command(sys.executable,"-IB","-c",script)

    def test_rebuilt_entry_replays_the_report_and_refuses_edits_with_new_checksums(self):
        script = r"""
import base64
from hashlib import sha256
import json,sys,subprocess
from pathlib import Path
sys.path.insert(0,"tools")
from check_application_matrix import ReceiptError, replay_recording
main = Path(sys.argv[1])
# Match production reconciliation. Sibling alterations use the same
# independently rebuilt reference, never another altered recording.
references = {}
for fixture,mode in (("hdd","verify"),("sas-direct","smart")):
    store = Path(fixture)
    args = [sys.executable,"-IBS",str(main),"--fixture",fixture,"--scripted",mode,
            "--keep-evidence",str(store),"--report"]
    if mode=="smart": args.append("--keep-native")
    text = subprocess.check_output(args).decode()
    files = {p.name:base64.b64encode(p.read_bytes()).decode() for p in store.iterdir()}
    replay_recording(main,fixture,text,files,references=references)
    def reject(body,inputs):
        try: replay_recording(main,fixture,body,inputs,references=references)
        except ReceiptError: return
        raise AssertionError("changed operation accepted")
    payload = text.split("Report SHA-256  ")[0]
    session = next(line.split()[1] for line in payload.splitlines() if line.startswith("Session  "))
    for key,bad in (("baseline  ok","baseline  failed"),(session,"f"*32),
                    ("write [0, 1)  ok","read [0, 1)  ok")):
        if key not in payload and mode=="smart" and key.startswith("write"): continue
        assert key in payload
        edited = payload.replace(key,bad)
        reject(edited+"Report SHA-256  "+sha256(edited.encode()).hexdigest()+"\n",files)
    for filename in files:
        reject(text,{k:v for k,v in files.items() if k!=filename})
        reject(text,{**files,filename:"@invalid@"})
        reject(text,{**files,filename:files[filename][4:]})
    reject(text,{**files,"../foreign":"AAAA"})
    assert not Path("foreign").exists()
assert set(references)=={"hdd","sas-direct"}
"""
        self.command(sys.executable,"-IB","-c",script,ROOT/"run.py",timeout=180)

    def test_valid_foreign_journals_cannot_satisfy_the_required_fixture(self):
        script = r"""
import base64
from pathlib import Path
import sys,subprocess
sys.path.insert(0,"tools")
from check_application_matrix import ReceiptError, replay_recording
main = Path(sys.argv[1])
accepted = []
references = {}
for actual,claimed,mode in (
        ("sas-direct","sas-direct-ssd","auto"),
        ("sas-direct-pi2","sas-direct","smart"),
        ("hdd-segmented","hdd","verify"),
        ("sas-direct-ssd-extended","sas-direct-ssd","auto"),
        ("sas-direct-ssd","sas-direct-ssd","auto"),
        ("hpe-ssd","hpe-ssd","read")):
    store = Path(actual)
    cmd = [sys.executable,"-IBS",str(main),"--fixture",actual,"--scripted",mode,
           "--report","--keep-evidence",str(store)]
    if actual.startswith("sas-direct"):
        cmd.append("--keep-native")
    text = subprocess.check_output(cmd).decode()
    files = {p.name:base64.b64encode(p.read_bytes()).decode() for p in store.iterdir()}
    try: replay_recording(main,claimed,text,files,references=references)
    except ReceiptError:
        if actual==claimed: raise
    else: accepted.append(actual)
assert accepted==["sas-direct-ssd","hpe-ssd"],accepted
"""
        self.command(sys.executable,"-IB","-c",script,ROOT/"run.py",timeout=180)

    def test_current_delivery_rejects_foreign_assets_missing_transitions_and_stale_source(self):
        script = r"""
from copy import deepcopy
import sys
sys.path.insert(0,"tools")
from check_application_matrix import check_delivery, ReceiptError
from validation_lanes import RC4_COMMIT, RC15_COMMIT, RC16_COMMIT, RC17_COMMIT, RC18_COMMIT, RC19_COMMIT
from delivery_formats import payload_names
version = "0.9.0-rc.22"
formats = payload_names(version)
files = {name:dict(bytes=9,sha256=str(n)*64) for n,name in enumerate(formats.values(),1)}
manifest = dict(commit="a"*40,version=version,runtime_tree_sha256="b"*64,formats=formats,files=files)
direct = dict(result="PASS",ssd="PASS",pi2="PASS",support_copy="PASS",refusals=9)
checks = [dict(check="Downloaded application",entry=kind,exit=0,stdout_sha256="c"*64,
               direct=direct,cases=["PASS","PASS","STOP"]) for kind in ("zip","pyz","source","wheel")]
moves = [["install","preview"],["install","committed"],["upgrade","preview"],["upgrade","committed"],
         ["upgrade","unchanged"],["rollback","preview"],["rollback","rolled-back"],["upgrade","committed"],
         ["recover","unchanged"],["doctor","observed"],["uninstall","preview"],["uninstall","committed"],
         ["uninstall","unchanged"]]
for prev,pin in (("0.9.0-rc.4",RC4_COMMIT),("0.9.0-rc.15",RC15_COMMIT),("0.9.0-rc.16",RC16_COMMIT),("0.9.0-rc.17",RC17_COMMIT),("0.9.0-rc.18",RC18_COMMIT),("0.9.0-rc.19",RC19_COMMIT)):
    life = dict(source=manifest["commit"],predecessor=prev,predecessor_commit=pin,install_scope="user",
                matched_reports=8,archive_sha256=files[formats["installable"]]["sha256"],transitions=moves,
                results=["PASS"]*8,shells=["bash","zsh","dash"],preferences_preserved=True,
                saved_destinations=4,refused_cross_read=True,refused_wrong_archive=True,operator_files=8,direct=direct)
    checks.append(dict(check="Downloaded managed lifecycle",predecessor=prev,exit=0,stdout_sha256="d"*64,
                       workshop_transition=life))
good = dict(source=manifest["commit"],version=version,runtime_tree_sha256="b"*64,files=files,
            scope="Private build. No downloads or physical testing.",entries=checks,
            rejected=["installable","pyz","source_archive","wheel"])
check_delivery(good,manifest)
accepted = []
for path,val in ((("source",),"f"*40),(("entries",),checks[:-1]),(("rejected",),list(formats)[:-1]),
                 (("files",formats["wheel"],"sha256"),"c"*64),(("entries",2,"entry"),"zip"),
                 (("entries",1,"direct","pi2"),"FAIL"),(("entries",4,"workshop_transition","transitions"),moves[:-1]),
                 (("entries",5,"workshop_transition","preferences_preserved"),1),
                 (("entries",3,"direct","refusals"),9.0),
                 (("entries",4,"workshop_transition","operator_files"),8.0),
                 (("entries",4,"workshop_transition","matched_reports"),8.0),
                 (("entries",4,"workshop_transition","saved_destinations"),4.0),
                 (("files",formats["wheel"],"bytes"),9.0),
                 (("entries",5,"workshop_transition","predecessor_commit"),RC4_COMMIT)):
    bad=deepcopy(good)
    target=bad
    for key in path[:-1]:
        target=target[key]
    target[path[-1]]=val
    try: check_delivery(bad,manifest)
    except ReceiptError: continue
    accepted.append(path)
from check_application_matrix import _check_summary, bind_matrix
from qualify_linux import RESCUE_SHA256
from validation_lanes import linux_images,python_matrix
from qualify_software083 import test_catalog
from pathlib import Path
root = Path(sys.argv[1])
count = len(test_catalog(root,application=True))
systems = linux_images(version)
linux = {lane:dict(image=image,identity="sha256:%064x" % (i+1),python="3.12.16",
            invocations_sha256="%064x" % (i+1),reports=["%064x" % (12*i+j) for j in range(12)],
            sessions=["%032x" % (12*i+j) for j in range(12)])
         for i,(lane,image) in enumerate(systems.items())}
linux["systemrescue"]["identity"] = "sha256:"+RESCUE_SHA256
whole = dict(schema=3,scope="offline application",physical_qualification_performed=False,
             version=version,source_commit=good["source"],runtime_tree_sha256="b"*64,delivery=good,
             python_methods={r["reported"]:count for r in python_matrix(version)["include"]},
             linux=linux,verified_reports=12*len(linux),
             transfer_controls=dict(stream=14,requests=39,repair=3,sparse=2,capacity=18,manifest_sha256="c"*64))
assert len(_check_summary(whole,manifest,root))==len(systems)*12
try: bind_matrix(whole,manifest,root)
except ReceiptError: pass
else: raise AssertionError("method counts accepted without current CLI receipts")
first,second = [lane for lane in systems if lane!="systemrescue"][:2]
for group,key,val in (("python_methods",next(iter(whole["python_methods"])),count-1),
                      ("transfer_controls","repair",0),("transfer_controls","manifest_sha256","invalid"),
                      ("transfer_controls","stream",14.0),("transfer_controls","sparse",True),
                      ("linux",first,dict(linux[first],reports=["c"*64]*12))):
    bad = deepcopy(whole)
    bad[group][key] = val
    try: _check_summary(bad,manifest,root)
    except ReceiptError: continue
    accepted.append(key)
for field,value in (("identity",linux[second]["identity"]),("python","3.7.9"),("invocations_sha256","bad"),
                    ("invocations_sha256",linux[second]["invocations_sha256"]),("reports",[None]*12),
                    ("rescue","sha256:"+"0"*64),("schema",3.0),("sessions",linux[second]["sessions"]),
                    ("sessions",["0"*32]*12),("sessions",[None]*12)):
    for omit in (True,False):
        bad = deepcopy(whole)
        target = bad["linux"][first]
        key = field
        if field=="rescue":
            target,key = bad["linux"]["systemrescue"],"identity"
        elif field=="schema":
            target = bad
        if omit:
            del target[key]
        else:
            target[key]=value
        try: _check_summary(bad,manifest,root)
        except ReceiptError: continue
        except TypeError: accepted.append(("uncaught",field,omit))
        else: accepted.append((field,omit))
assert not accepted,accepted
"""
        self.command(sys.executable,"-IB","-c",script,ROOT)
