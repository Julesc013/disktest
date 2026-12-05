#!/usr/bin/env python3
"""Exercise the release formats in an identified Linux userspace, with synthetic targets only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile


IMAGES = {
    "debian": "debian:13-slim",
    "ubuntu": "ubuntu:24.04",
    "arch": "archlinux:base",
    "fedora": "registry.fedoraproject.org/fedora:44",
    "rocky": "rockylinux/rockylinux:9",
    "alpine": "alpine:3.23",
    "systemrescue": "systemrescue-13.03-amd64.iso",
}
RESCUE_SHA256 = "b71b98ba6b92145524cb1a72206b9888a59861ad6fb05d127faf618ca0136891"


def command(argv):
    result = subprocess.run([str(value) for value in argv], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, text=True)
    if result.returncode:
        raise ValueError("Command failed (%s): %s\n%s\n%s" %
                         (result.returncode, argv, result.stdout[-1200:], result.stderr[-1200:]))
    return result.stdout


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify(assets, lane, image_id):
    manifest = json.loads((assets / "DELIVERY_MANIFEST.json").read_text())
    for name, info in manifest["files"].items():
        if Path(name).name != name or sha(assets / name) != info["sha256"]:
            raise ValueError("Delivery bytes differ: " + name)
    version = manifest["version"]
    # Extract to an owned directory, independent of the host bind mount's UID.
    with tempfile.TemporaryDirectory(prefix="disktest-linux-") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(assets / manifest["formats"]["source"]) as archive:
            archive.extractall(root)
        source = root / ("DiskTest-" + version + "-python")
        portable = root / "DiskTest.pyz"
        shutil.copyfile(assets / manifest["formats"]["pyz"], portable)
        python = [sys.executable, "-I", "-S", "-B"]
        prefix = root / "installed command"
        install = python + [source / "install.py", "--source", source, "--prefix", prefix]
        command(install)
        if prefix.exists():
            raise ValueError("The install preview wrote to its prefix")
        command(install + ["--apply"])
        routes = {}
        for route, entry in (("source", python + [source / "disktest.py"]),
                             ("pyz", python + [portable]), ("managed", [prefix / "bin/disktest"])):
            reported = command(entry + ["--version"]).strip()
            if reported != "disktest " + version:
                raise ValueError("Version mismatch for " + route + ": " + reported)
            inspection = command(entry + ["inspect", "--simulate", "sata-ssd", "--yes", "--no-log", "--color", "never"])
            if "No qualification workload was started" not in " ".join(inspection.split()):
                raise ValueError("Incomplete synthetic inspection for " + route)
            routes[route] = {"version": reported, "synthetic_inspection": "passed"}
        doctor = json.loads(command(python + [portable, "--doctor-json"]))
        if doctor["target_accessed"] or doctor["hardware_qualification_performed"]:
            raise ValueError("Host inventory scope changed")
        command(python + [source / "install.py", "uninstall", "--prefix", prefix, "--apply"])
        if (prefix / "bin/disktest").exists():
            raise ValueError("Uninstall retained the managed entry")
    return {"lane": lane, "image": IMAGES[lane], "image_identity": image_id,
            "commit": manifest["commit"], "runtime_tree_sha256": manifest["runtime_tree_sha256"],
            "version": version, "status": "passed", "routes": routes, "install_preview_apply_remove": True,
            "os_release": Path("/etc/os-release").read_text(), "doctor": doctor,
            "scope": "Linux userspace under the runner kernel; no physical device or boot qualification"}


def verify(matrix, manifest):
    if set(matrix) != set(IMAGES):
        raise ValueError("Incomplete named Linux environment evidence")
    for lane, row in matrix.items():
        identity = row.get("image_identity", "")
        routes = row.get("routes", {})
        doctor = row.get("doctor", {})
        required = (row.get("lane") == lane, row.get("image") == IMAGES[lane],
                    re.fullmatch(r"sha256:[0-9a-f]{64}", identity) is not None,
                    lane != "systemrescue" or identity == "sha256:" + RESCUE_SHA256,
                    all(row.get(key) == manifest[key] for key in ("commit", "runtime_tree_sha256", "version")),
                    row.get("status") == "passed", row.get("install_preview_apply_remove") is True,
                    bool(row.get("os_release")), set(routes) == {"source", "pyz", "managed"},
                    all(x == {"version": "disktest " + manifest["version"], "synthetic_inspection": "passed"}
                        for x in routes.values()), doctor.get("target_accessed") is False,
                    doctor.get("hardware_qualification_performed") is False,
                    doctor.get("operation_authorization") is False, bool(doctor.get("tools")))
        if not all(required):
            raise ValueError("Unbound or incomplete Linux environment evidence: " + lane)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--lane", choices=sorted(IMAGES), required=True)
    parser.add_argument("--image-identity", required=True)
    args = parser.parse_args()
    print(json.dumps(qualify(args.assets, args.lane, args.image_identity), sort_keys=True, indent=2))
