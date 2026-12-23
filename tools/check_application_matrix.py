"""Rebuild and check the offline receipts from one development workflow."""
import argparse
import base64
import os
import subprocess
import sys
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from assemble_validation import (ReceiptError, clean_snapshot, contained, read_json,
                                 require, validate_application_suite)
from build_formats import build_formats
from delivery_formats import payload_names
from qualify_linux import RESCUE_SHA256
import transfer_controls
from validation_lanes import linux_images, python_matrix


def unique_lane(root, name, filename):
    directory = root/name
    require(directory.is_dir() and not directory.is_symlink()
            and set(directory.iterdir()) == {directory/filename}, "Missing or ambiguous job " + name)
    report = read_json(contained(directory,filename))
    require(type(report) is dict, "Invalid receipt " + name)
    return report


def report_session(text, digest, fixture, mode):
    """Inspect retained fictional output independently of the in-image replay."""
    require(isinstance(text,str) and text.endswith("Report SHA-256  "+digest+"\n"),
            "Missing report or changed trailer")
    body = text[:text.rindex("Report SHA-256  ")]
    lines = body.splitlines()
    sessions = re.findall(r"^Session  ([a-f0-9]{32})  DiskTest 0\.9 RC14 offline$",body,re.M)
    require(sha256(body.encode("utf-8")).hexdigest()==digest and len(sessions)==1
            and lines[:2]==["DiskTest 0.9 RC14   OFFLINE   Private session report v2",
                            "Fictional target and injected provider evidence. No hardware qualification."]
            and re.findall(r"^Long step  (\S+)  Principal transfer  \d+ bytes$",body,re.M)==[mode]
            and lines.count("Approved  revision 1")==1 and lines.count("post  ok")==1
            and not any(line.startswith("Report SHA-256") for line in lines)
            and [line for line in lines if line.startswith("Result  ")]==["Result  PASS"]
            and lines[-2:]==["Procedure  complete","Result  PASS"]
            and len(re.findall(r"^Native SAS SHA-256  [a-f0-9]{64}$",body,re.M))==
                int(fixture.startswith("sas-direct")),"Inconsistent synthetic report")
    return sessions[0]


# Keep the expected jobs independent of the producer in qualify_workshop.
JOURNEYS = {"hdd":"verify", "hpe-ssd":"read", "sas-direct":"smart", "sas-direct-ssd":"auto"}


def _projection(text):
    """Only fixture-specific attributes, limits and ordered issued extents."""
    keys = ("Drive", "Model", "Geometry", "Long step", "Sample limit", "Principal write", "Policy")
    lines = text.splitlines()
    require(all(sum(line.startswith(key+"  ") for line in lines)==1 for key in keys),
            "Missing or ambiguous acquisition or approved plan")
    prefixes = tuple(key+"  " for key in keys+("Intent",))
    return tuple(line for line in lines if line.startswith(prefixes))


def _reference(reader, fixture):
    require(fixture in JOURNEYS, "Unexpected qualification fixture")
    with TemporaryDirectory() as folder:
        cmd = [sys.executable, "-IBS", str(reader.resolve()), "--fixture", fixture,
               "--scripted", JOURNEYS[fixture], "--report", "--keep-evidence", str(Path(folder)/"record")]
        if fixture.startswith("sas-direct"):
            cmd.append("--keep-native")
        env = dict(os.environ, HOME=folder, XDG_CONFIG_HOME=folder+"/config", XDG_STATE_HOME=folder+"/state")
        result = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, timeout=90)
        require(result.returncode==0, "Cannot reproduce "+fixture)
        text = result.stdout.decode("utf-8")
        digests = re.findall(r"^Report SHA-256  ([0-9a-f]{64})$", text, re.M)
        require(len(digests)==1, "Reference must contain one closed report")
        report_session(text, digests[0], fixture, JOURNEYS[fixture])
        return _projection(text)


def replay_recording(reader, fixture, text, data, *, references=None):
    """Use only the rebuilt reader. Never load code or select paths from a receipt."""
    if references is None:
        references = {}
    if fixture not in references:
        references[fixture] = _reference(reader, fixture)
    require(_projection(text)==references[fixture],
            "Acquisition, approved policy or transfer sequence differs from "+fixture)
    files = {"rc14-evidence.dtf"}
    if fixture.startswith("sas-direct"):
        files.add("sas.jsonl")
    require(isinstance(data,dict) and data.keys()==files, "Missing or unexpected replay inputs")
    with TemporaryDirectory() as folder:
        for name in files:
            try:
                require(isinstance(data[name],str), "Invalid journal encoding")
                raw = base64.b64decode(data[name],validate=True)
            except ValueError as exc:
                raise ReceiptError("Invalid journal encoding") from exc
            with (Path(folder)/name).open("xb") as stream:
                os.fchmod(stream.fileno(),0o600)
                stream.write(raw)
        result = subprocess.run([sys.executable,"-IBS",str(reader),"--verify-report",folder],
                                input=text.encode("utf-8"),capture_output=True,timeout=90)
        require(result.returncode==0 and result.stdout.strip()==b"Saved report matches the closed offline journal.",
                "Rebuilt verifier rejected the retained fictional order")


def validate_userspace(row, lane, manifest, seen, images):
    """Derive expectations from rebuilt assets and independent operator journeys."""
    version = manifest["version"]
    formats = payload_names(version)
    names = (formats["installable"],formats["pyz"])
    entries = ["source","pyz","installed"]
    expected = dict(scope="offline application",status="passed",version=version,lane=lane,
                    source_commit=manifest["commit"],runtime_tree_sha256=manifest["runtime_tree_sha256"],
                    sha256={key:manifest["files"][key]["sha256"] for key in names},target_rejected=entries)
    require(set(row)==set(expected)|{"schema","image","python_version","nonroot","invocations_sha256",
                                     "physical_qualification_performed","checked"}
            and type(row["schema"]) is int and row["schema"]==5
            and row["physical_qualification_performed"] is False and row["nonroot"] is True
            and all(row[key]==value for key,value in expected.items()),
            "Wrong Linux source, scope or package in " + lane)
    identity = row["image"]
    require(isinstance(identity,str) and identity not in images and re.fullmatch("sha256:[0-9a-f]{64}",identity)
            and (lane!="systemrescue" or identity=="sha256:"+RESCUE_SHA256)
            and isinstance(row["python_version"],str)
            and re.fullmatch(r"3\.(?:[89]|[1-9]\d+)\.\d+(?:(?:a|b|rc)\d+)?",row["python_version"]),
            "Invalid image or interpreter in " + lane)
    journeys = [(kind,fixture,mode) for kind in entries for fixture,mode in JOURNEYS.items()]
    checks = row["checked"]
    require(isinstance(checks,list) and len(checks)==len(journeys),"Missing checks in " + lane)
    observed = {}
    invocations = sha256()
    for item,(kind,fixture,mode) in zip(checks,journeys):
        digest = item.get("report_sha256") if isinstance(item,dict) else None
        require(isinstance(digest,str) and re.fullmatch("[0-9a-f]{64}",digest)
                and digest not in seen and digest not in observed
                and item.get("verified") is True and item.get("edited_rejected") is True
                and item==dict(entry=kind,fixture=fixture,mode=mode,verified=True,
                               edited_rejected=True,report_sha256=digest,report=item.get("report"),
                               evidence=item.get("evidence")),
                "Unverified, changed or repeated report in " + lane)
        session = report_session(item["report"],digest,fixture,mode)
        require(session not in seen.values() and session not in observed.values(),
                "Repeated session in " + lane)
        observed[digest] = session
        artifact = formats["pyz" if kind=="pyz" else "installable"]
        invocation = [manifest["commit"], manifest["runtime_tree_sha256"], lane, identity, row["python_version"], kind,
                      manifest["files"][artifact]["sha256"], fixture, mode, digest, item["evidence"]]
        invocations.update(json.dumps(invocation, sort_keys=True, separators=(",",":")).encode())
    require(row["invocations_sha256"]==invocations.hexdigest(), "Mixed invocation records in "+lane)
    seen.update(observed)
    images.add(identity)


def check(root, folder):
    with TemporaryDirectory() as output:
        manifest = build_formats(root,Path(output))
        reader = Path(output)/manifest["formats"]["pyz"]
        return reconcile(root,folder,manifest,reader)


def reconcile(root, folder, manifest, reader):
    version = manifest["version"]
    python = python_matrix(version)["include"]
    systems = linux_images(version)
    names = {"application-"+item["python"] for item in python}
    names.update("workshop-linux-"+lane for lane in systems)
    names.add("transfer-controls")
    require(set(p.name for p in folder.iterdir())==names,"Wrong development job set")
    transfers = transfer_controls.matrix(folder/"transfer-controls",manifest["commit"])
    methods, userspace, reports, images = {}, {}, {}, set()
    for item in python:
        name = "application-"+item["python"]
        row = unique_lane(folder,name,name+".json")
        validate_application_suite(row,root,item["reported"])
        methods[item["reported"]] = row["test_methods_run"]
    references = {}
    for lane in systems:
        row = unique_lane(folder,"workshop-linux-"+lane,lane+".json")
        validate_userspace(row,lane,manifest,reports,images)
        for case in row["checked"]:
            replay_recording(reader,case["fixture"],case["report"],case["evidence"],references=references)
        userspace[lane] = dict(image=systems[lane],identity=row["image"],python=row["python_version"],
                               invocations_sha256=row["invocations_sha256"],
                               reports=[case["report_sha256"] for case in row["checked"]])
    clean_snapshot(root,manifest["commit"])
    return dict(schema=2,scope="offline application",physical_qualification_performed=False,
                transfer_controls=transfers,
                source_commit=manifest["commit"],runtime_tree_sha256=manifest["runtime_tree_sha256"],
                version=version,python_methods=methods,linux=userspace,verified_reports=len(reports))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    args = parser.parse_args()
    print(json.dumps(check(Path(__file__).resolve().parents[1],args.folder),indent=2,sort_keys=True))
