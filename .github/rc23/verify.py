"""One named prerelease. No substitution for the stable qualification process."""
from pathlib import Path
import hashlib, json, os, subprocess, sys, tempfile, urllib.request, zipfile
sys.path.insert(0,str(Path.cwd()/"tools"))
from delivery_formats import title_and_labels
from build_release import checksum_text

anchor = Path(__file__).parent
source = "5df66f09d365156a9ed477f4ae1c5781af185b35"
version = "0.9.0-rc.23"
tag = "v"+version
repo = "Julesc013/disktest"
action, directory = sys.argv[1:]
root = Path(directory).resolve()
title, labels = title_and_labels(version)
notes = Path("docs/RELEASE_"+version+".md")
pyz = "DiskTest-"+version+".pyz"
archive = "DiskTest-"+version+"-python"
def check(condition, why):
    if not condition:
        raise ValueError(why)

def run(*args, **kw):
    return subprocess.check_output(args,text=True,timeout=120,**kw).strip()

def api(path,*args):
    return json.loads(run("gh","api","repos/"+repo+"/"+path,*args))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def smoke(folder):
    with tempfile.TemporaryDirectory() as name:
        private = Path(name)
        env = dict(os.environ,HOME=name,XDG_CONFIG_HOME=name+"/config",XDG_STATE_HOME=name+"/state")
        with zipfile.ZipFile(folder/(archive+".zip")) as z:
            z.extractall(name)
        for path in (folder/pyz,private/archive/"run.py",Path.cwd()/"run.py"):
            cmd = [sys.executable,"-IBS",str(path)]
            check(run(*cmd,"--version",env=env).endswith(version),"wrong version")
            report = run(*cmd,"--scripted","verify","--report",env=env)
            check("Procedure  complete" in report and "Result  PASS" in report and
                  "Successful readback  16384 bytes" in report,"incomplete simulated order")
            print("Fictional Verify passed",path.name)
        prefix = private/".local"
        run(sys.executable,"-IBS",folder/pyz,"setup","--scope","user","--prefix",prefix,"--apply",env=env)
        check(run(prefix/"bin/disktest","--version",env=env).endswith(version),"wrong managed version")
        print("Managed user installation verified")

def prepare():
    data = json.loads((root/"DELIVERY_MANIFEST.json").read_text())
    check(data["commit"]==source and data["version"]==version and not data["physical_qualification"],"wrong source")
    for name,meta in data["files"].items():
        check(digest(root/name)==meta["sha256"],"bad payload")
    smoke(root)
    reviews = []
    for area in ("station","operator","delivery"):
        path = anchor/(area+"-review.json")
        review = json.loads(path.read_text())
        binding = review["independent_review"]
        check(binding["kind"]=="subagent" and binding["id"]=="/root/"+area+"23" and
              binding["source_commit"]==source and binding["independent"] is True and
              review["decision"]=="pass","review missing or blocked")
        reviews.append(dict(sha256=digest(path),record=review))
    report = dict(scope="RC23 focused hotfix, supervised workshop trial only",commit=source,
        version=version,physical_qualification_performed=False,full_matrix=False,
        workflow_url="https://github.com/"+repo+"/actions/runs/"+os.environ["GITHUB_RUN_ID"],
        publication_commit=os.environ["GITHUB_SHA"],reviews=reviews,
        checks=["SAS live peer, fixed sense and inactive port controls","drive visibility, nomination and station refusals","device nomination and terminal picker",
                "source, PYZ and installer ZIP fictional Verify","user install and version","delivery digests"],
        deferred=["technician sudo and hardware","full guest and upgrade suites","multi-platform matrix","performance"])
    (root/"VALIDATION.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    (root/"SHA256SUMS").write_bytes(checksum_text({name:(root/name).read_bytes() for name in labels if name!="SHA256SUMS"}))
    check(set(p.name for p in root.iterdir())==set(labels),"unexpected assets")
    subprocess.run(["sha256sum","-c","SHA256SUMS"],cwd=root,check=True)

def guard():
    check(api("branches/main")["commit"]["sha"]==source,"main changed")
    check(api("releases/latest")["tag_name"]=="v0.8.5","stable changed")
    check(api("git/ref/tags/v0.9.0-rc.22")["object"]["sha"]=="f71adeed805b02870449c6a2a81d02ce8d0f0daa","RC22 changed")

def confirm(row,draft):
    check(row["target_commitish"]==source and row["tag_name"]==tag and row["draft"] is draft and
          row["prerelease"] is True and row["body"].strip()==notes.read_text().strip(),"wrong release")
    expected = {n:("sha256:"+digest(root/n),v) for n,v in labels.items()}
    check(len(row["assets"])==7 and {x["name"]:(x["digest"],x["label"]) for x in row["assets"]}==expected,"wrong assets")

def publish():
    guard()
    check(not run("git","tag","--list",tag),"tag exists")
    print(run("gh","release","create",tag,"--draft","--prerelease","--target",source,"--title",title,
              "--notes-file",notes,*[str(root/n)+"#"+v for n,v in labels.items()]))
    ident, = [str(r["id"]) for r in api("releases?per_page=30") if r["tag_name"]==tag and r["draft"]]
    check(ident.isdecimal(),"invalid draft")
    path = "releases/"+ident
    confirm(api(path),True)
    guard()
    result = api(path,"-X","PATCH","-F","draft=false","-F","prerelease=true","-f","make_latest=false")
    confirm(result,False)
    check(api("git/ref/tags/"+tag)["object"]["sha"]==source,"wrong tag")
    guard()
    print(result["html_url"])

def public():
    with tempfile.TemporaryDirectory() as tmp:
        for name in labels:
            url = "https://github.com/"+repo+"/releases/download/"+tag+"/"+name
            out = Path(tmp)/name
            run("curl","-fsSL","--retry","5","--retry-all-errors","-o",out,url)
            check(out.read_bytes()==(root/name).read_bytes(),"download mismatch "+name)
            print("Verified",name)
        smoke(Path(tmp))

check(run("git","rev-parse","HEAD")==source,"wrong checkout")
{"prepare":prepare,"publish":publish,"public":public}[action]()
