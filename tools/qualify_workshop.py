"""Exercise the committed application in an isolated Linux userspace, never a release receipt."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

VERSION = "0.9.0-rc.14"
PREFIX = "DiskTest-" + VERSION
MODES = (("hdd", "verify"), ("hpe-ssd", "read"))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def check(assets, lane, image):
    require(os.geteuid() != 0, "run this offline check as an ordinary user")
    archive = assets/(PREFIX+"-python.zip")
    app = assets/(PREFIX+".pyz")
    hashes = {}
    for path in (archive, app):
        hashes[path.name] = sha256(path.read_bytes()).hexdigest()
        require(hashes[path.name]+"  "+path.name in (assets/"SHA256SUMS").read_text().splitlines(),
                "unexpected download bytes")
    with TemporaryDirectory() as d:
        home = Path(d)
        env = dict(HOME=d, TMPDIR=d, LC_ALL="C.UTF-8", TERM="dumb", PATH=os.defpath,
                   XDG_STATE_HOME=str(home/"state"))
        with ZipFile(archive) as z:
            z.extractall(home)
        source = home/(PREFIX+"-python")
        prefix = home/"prefix"
        interpreter = [sys.executable, "-IBS"]

        def invoke(cmd, expected=0):
            response = subprocess.run(cmd, cwd=d, env=env, input=b"", capture_output=True, timeout=90)
            require(response.returncode == expected, (cmd[-3:], response.returncode, response.stderr[-500:]))
            return response.stdout.decode()

        manager = interpreter+[str(source/"install.py")]
        install = manager+["install","--scope","custom","--prefix",str(prefix),"--json",
                           "--source",str(archive),"--expected-sha256",hashes[archive.name],
                           "--no-inventory","--native-inventory","--interpreter",sys.executable,"--apply"]
        receipt = json.loads(invoke(install))
        require(receipt["status"] == "committed" and receipt["verified"] is True, "managed installation")
        checks = []
        for kind, cmd in (("source",interpreter+[str(source/"run.py")]), ("pyz",interpreter+[str(app)]),
                          ("installed",[str(prefix/"bin"/"disktest")])):
            require(invoke(cmd+["--version"]).strip() == "disktest "+VERSION, kind)
            for fixture, mode in MODES:
                body = invoke(cmd+["--fixture",fixture,"--scripted",mode,"--report"])
                require("OFFLINE" in body and "post  ok" in body and "Procedure  complete" in body
                        and body.count("Result  PASS") == 1 and "Report SHA-256" in body, (kind,mode))
                checks.append([kind,fixture,mode])
            invoke(cmd+["--device","no-such-input"],2)
        return {"scope":"offline application", "version":VERSION, "lane":lane, "image":image,
                "sha256":hashes, "checked":checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--image-identity", required=True)
    options = parser.parse_args()
    print(json.dumps(check(options.assets.resolve(), options.lane, options.image_identity), sort_keys=True))
