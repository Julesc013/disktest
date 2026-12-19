"""Independent RC13 archive comparison. Inputs are the frozen Git root and six-file directory."""
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile

assert len(sys.argv) == 3 and os.geteuid() != 0 and __debug__
root, artifacts = map(lambda s: Path(s).resolve(), sys.argv[1:])
commit = "f57a36cc15bc15c604267685e5ee5c15dfbd0603"
tree = "76142e794bceed194c3ec5f10482f236d6cf2e15"
runtime = "f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462"
version = "0.9.0-rc.13"
payloads = ("DiskTest-0.9.0-rc.13-python.zip", "DiskTest-0.9.0-rc.13.pyz", "disktest-0.9.0rc13-py3-none-any.whl", "disktest-0.9.0rc13.tar.zst")
files = set(payloads) | {"DELIVERY_MANIFEST.json", "SHA256SUMS"}
sha = lambda data: hashlib.sha256(data).hexdigest()
assert {f.name for f in artifacts.iterdir()} == files
original = {name: (artifacts / name).read_bytes() for name in files}
def git(*args):
    return subprocess.check_output(["git", "-C", str(root), *args], env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
assert git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines() == [commit, tree]
blobs = {}
for row in git("ls-tree", "-r", "-z", commit).split(b"\0"):
    if row:
        meta, name = row.split(b"\t")
        mode, kind, oid = meta.decode().split()
        assert kind == "blob"
        blobs[name.decode()] = (mode, oid)
def check_source(name, data):
    digest = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    assert digest == blobs[name][1], name
def check_sums(content):
    names = sorted(set(content) - {"SHA256SUMS"})
    assert content["SHA256SUMS"] == "".join(sha(content[k]) + "  " + k + "\n" for k in names).encode()
def validate_binding(m):
    assert (m["commit"],m["tree"],m["version"]) == (commit,tree,version)
def negative(call, label):
    try:
        call()
    except AssertionError:
        print("Rejected", label)
    else:
        raise RuntimeError(label)
def zipdata(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        assert all(not stat.S_ISLNK(m.external_attr >> 16) for m in z.infolist())
        assert len(z.namelist()) == len(set(z.namelist()))
        return {name:z.read(name) for name in z.namelist()}
def strip_prefix(data, prefix):
    assert all(n.startswith(prefix) for n in data)
    return {n[len(prefix):]:d for n,d in data.items()}
def unpack(data, target):
    for name, blob in data.items():
        assert not any(step in ("",".","..") for step in name.split("/"))
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(blob)
check_sums(original)
manifest = json.loads(original["DELIVERY_MANIFEST.json"])
validate_binding(manifest)
assert manifest["schema"] == 2 and manifest["physical_qualification"] is False
assert set(manifest["formats"].values()) == set(payloads)
assert manifest["files"] == {n:dict(bytes=len(original[n]),sha256=sha(original[n])) for n in payloads}
src = strip_prefix(zipdata(original[payloads[0]]), "DiskTest-0.9.0-rc.13-python/")
check_sums(src)
internal = json.loads(src["RELEASE_MANIFEST.json"])
validate_binding(internal)
assert internal["physical_qualification"] is False
tracked = sorted(set(src)-{"SHA256SUMS","RELEASE_MANIFEST.json"})
for n in tracked:
    check_source(n,src[n])
assert internal["files"] == [dict(path=n, mode=blobs[n][0], bytes=len(src[n]),sha256=sha(src[n])) for n in tracked]
expected = {n:sha(src[n]) for n in blobs if n == "run.py" or n.startswith("source/disktest/")}
assert len(expected) == 74 and expected == manifest["runtime_source_hashes"]
assert runtime == sha(json.dumps(dict(schema=1,files=expected),sort_keys=True,separators=(",",":")).encode()) == manifest["runtime_tree_sha256"]
print("Frozen ZIP tracked members", len(tracked), "runtime files", len(expected), "runtime_tree_sha256", runtime)
pyz = zipdata(original[payloads[1]])
wheel = zipdata(original[payloads[2]])
raw = subprocess.check_output(["zstd","-dqc",str(artifacts / payloads[3])])
with tarfile.open(mode="r:", fileobj=io.BytesIO(raw)) as archive:
    assert all(m.isfile() for m in archive.getmembers())
    assert len(set(archive.getnames())) == len(archive.getnames())
    project = strip_prefix({n:archive.extractfile(n).read() for n in archive.getnames()},"disktest-0.9.0rc13/")
for n in expected:
    assert project[n] == src[n]
    if n == "run.py":
        assert pyz["__main__.py"] == src[n]
    else:
        assert pyz[n[7:]] == wheel[n[7:]] == src[n]
for n in ("pyproject.toml","README.md","tools/build/disktest_build.py"):
    assert project[n] == src[n]
build = pyz["disktest/_build.json"]
assert build == wheel["disktest/_build.json"] == project["source/disktest/_build.json"]
claim = json.loads(build)
validate_binding(claim)
assert claim["runtime_tree_sha256"] == runtime and claim["runtime_source_hashes"] == expected
record, = [name for name in wheel if name.endswith(".dist-info/RECORD")]
rows = list(csv.reader(io.StringIO(wheel[record].decode())))
assert len(rows) == len(wheel) and set(r[0] for r in rows) == set(wheel)
for name, digest, size in rows:
    if name == record:
        assert not digest and not size
        continue
    actual = base64.urlsafe_b64encode(hashlib.sha256(wheel[name]).digest()).rstrip(b"=").decode()
    assert digest == "sha256=" + actual and int(size) == len(wheel[name])
assert len(pyz) == 75 and len(wheel) == 78 and len(project) == 79
print("Checked pyz",len(pyz),"wheel",len(wheel),"tar",len(project),"members and wheel RECORD")
negative(lambda:check_sums({**original,payloads[0]:original[payloads[0]]+b"!"}), "changed payload")
negative(lambda:validate_binding(dict(manifest,commit="0"*40)), "wrong source SHA")
negative(lambda:check_source("source/disktest/version.py",src["source/disktest/version.py"]+b" "), "changed authored bytes")

with tempfile.TemporaryDirectory() as work:
    temp = Path(work)
    env = dict(PATH=os.environ["PATH"],HOME=work,XDG_STATE_HOME=str(temp/"state"),XDG_CONFIG_HOME=str(temp/"config"),GIT_OPTIONAL_LOCKS="0",LC_ALL="C.UTF-8")
    def run(argv, cwd=temp):
        return subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, env=env, text=True)
    rebuild = temp/"rebuild"
    result = run([sys.executable,"-B","tools/build_formats.py","--output-dir",rebuild,"--expect-version",version],root)
    assert result.returncode == 0,result.stdout[-700:]
    assert {f.name:f.read_bytes() for f in rebuild.iterdir()} == original
    print("Six artifacts byte-identical on rebuild")
    unpack(src,temp/"zip")
    unpack(project,temp/"tar")
    venv = temp/"venv"
    assert run([sys.executable,"-Im","venv","--without-pip",venv]).returncode==0
    install = run([sys.executable,"-Im","pip","--isolated","--python",venv/"bin/python","install","--no-cache-dir","--no-index","--no-deps",artifacts/payloads[2]])
    assert install.returncode==0,install.stdout
    for kind,launch in [("zip",[sys.executable,"-ISB",temp/"zip/run.py"]),("pyz",[sys.executable,"-ISB",artifacts/payloads[1]]),("wheel",[venv/"bin/disktest"]),("tar",[sys.executable,"-ISB",temp/"tar/run.py"])]:
        ver = run(launch+["--version"])
        assert ver.returncode==0 and ver.stdout.strip()=="disktest "+version, ver.stdout
        print(kind,ver.stdout.strip())
        for scenario,code,label in [("hpe-ssd",0,"PASS"),("medium-error",2,"FAIL"),("identity-change",2,"STOP"),("emc-520",4,"STOP")]:
            result=run(launch+["--simulate",scenario,"--yes","--job-checked","--allow-destructive","--accept-optional-smart-gap","--no-log","--color","never","--progress","plain","--output","concise"])
            card=result.stdout.rpartition("\nResult\n")[2]
            assert result.returncode==code and len(card.splitlines())>1 and card.splitlines()[1].startswith(label+" — ") and "SIMULATION" in card, (kind,scenario,result.returncode,result.stdout[-1000:])
            print(kind,scenario,code,card.splitlines()[1])
assert {n:(artifacts/n).read_bytes() for n in files} == original
print("Compared exact six inputs after checks")
