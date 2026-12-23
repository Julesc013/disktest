"""Exercise the committed application in an isolated Linux userspace, never a release receipt."""
import argparse
import base64
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

VERSION = "0.9.0-rc.14"
PREFIX = "DiskTest-" + VERSION
MODES = (("hdd", "verify"), ("hpe-ssd", "read"), ("sas-direct", "smart"), ("sas-direct-ssd", "auto"))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def check(assets, lane, image):
    require(os.geteuid() != 0, "run this offline check as an ordinary user")
    archive = assets/(PREFIX+"-python.zip")
    app = assets/(PREFIX+".pyz")
    descriptor = assets/"DELIVERY_MANIFEST.json"
    manifest = json.loads(descriptor.read_bytes())
    require(manifest["version"] == VERSION and manifest["physical_qualification"] is False, "unexpected scope")
    hashes = {}
    sums = (assets/"SHA256SUMS").read_text().splitlines()
    for path in (descriptor, archive, app):
        actual = sha256(path.read_bytes()).hexdigest()
        require(sums.count(actual+"  "+path.name) == 1, "unexpected download bytes")
        if path != descriptor:
            require(manifest["files"][path.name]["sha256"] == actual, "wrong delivery manifest")
            hashes[path.name] = actual
    with TemporaryDirectory() as d:
        home = Path(d)
        env = dict(HOME=d, TMPDIR=d, LC_ALL="C.UTF-8", TERM="dumb", PATH=os.defpath,
                   XDG_STATE_HOME=str(home/"state"))
        with ZipFile(archive) as z:
            z.extractall(home)
        source = home/(PREFIX+"-python")
        prefix = home/"prefix"
        interpreter = [sys.executable, "-IBS"]

        def invoke(cmd, expected=0, data=b""):
            response = subprocess.run(cmd, cwd=d, env=env, input=data, capture_output=True, timeout=90)
            require(response.returncode == expected, (cmd[-3:], response.returncode, response.stderr[-500:]))
            return response.stdout.decode()

        manager = interpreter+[str(source/"install.py")]
        install = manager+["install","--scope","custom","--prefix",str(prefix),"--json",
                           "--source",str(archive),"--expected-sha256",hashes[archive.name],
                           "--no-inventory","--native-inventory","--interpreter",sys.executable,"--apply"]
        receipt = json.loads(invoke(install))
        require(receipt["status"] == "committed" and receipt["verified"] is True, "managed installation")
        checks, refused = [], []
        # Bind the observed run to its invocation before assembling the
        # result rows. This detects mixed records, not a dishonest runner.
        python_version = sys.version.split()[0]
        invocations = sha256()
        for kind, cmd in (("source",interpreter+[str(source/"run.py")]), ("pyz",interpreter+[str(app)]),
                          ("installed",[str(prefix/"bin"/"disktest")])):
            require(invoke(cmd+["--version"]).strip() == "disktest "+VERSION, kind)
            for fixture, mode in MODES:
                evidence = str(home/(kind+"-"+fixture))
                native = ["--keep-native"] if fixture.startswith("sas-direct") else []
                body = invoke(cmd+["--fixture",fixture,"--scripted",mode,"--report",
                                   "--keep-evidence",evidence]+native)
                digests = re.findall(r"^Report SHA-256  ([0-9a-f]{64})$",body,re.M)
                require("OFFLINE" in body and "post  ok" in body and "Procedure  complete" in body
                        and body.count("Result  PASS") == 1 and len(digests) == 1
                        and (not native or "Native SAS SHA-256" in body), (kind,mode))
                reader = cmd+["--verify-report",evidence]
                require("matches" in invoke(reader,data=body.encode()), "report did not replay")
                invoke(reader,3,body.replace("Result  PASS","Result  FAIL").encode())
                files = ("rc14-evidence.dtf","sas.jsonl") if native else ("rc14-evidence.dtf",)
                data = {name:base64.b64encode((Path(evidence)/name).read_bytes()).decode("ascii")
                        for name in files}
                artifact = app if kind == "pyz" else archive
                invocation = [manifest["commit"], manifest["runtime_tree_sha256"], lane, image, python_version, kind,
                              hashes[artifact.name], fixture, mode, digests[0], data]
                invocations.update(json.dumps(invocation, sort_keys=True, separators=(",",":")).encode())
                checks.append(dict(entry=kind,fixture=fixture,mode=mode,evidence=data,
                                   report_sha256=digests[0],report=body,
                                   verified=True,edited_rejected=True))
            invoke(cmd+["--device","no-such-input"],2)
            refused.append(kind)
        return {"schema":5, "invocations_sha256":invocations.hexdigest(), "scope":"offline application", "version":VERSION, "lane":lane,
                "image":image, "source_commit":manifest["commit"], "python_version":python_version,
                "runtime_tree_sha256":manifest["runtime_tree_sha256"], "target_rejected":refused,
                "status":"passed", "physical_qualification_performed":False, "nonroot":True,
                "sha256":hashes, "checked":checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--image-identity", required=True)
    options = parser.parse_args()
    print(json.dumps(check(options.assets.resolve(), options.lane, options.image_identity), sort_keys=True))
