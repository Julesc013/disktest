"""Rebuild and check the offline receipts from one development workflow."""
import argparse
import base64
import os
import platform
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


def report_session(text, digest, fixture, mode, python):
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
    # Compare with the expected job independently of the invocation digest.
    # The rebuilt reader must reproduce this field from the journal too.
    require([line for line in lines if line.startswith("Interpreter  ")]==["Interpreter  cpython "+python],
            "Wrong originating interpreter for "+python)
    return sessions[0]


# Keep the expected jobs independent of the producer in qualify_workshop.
JOURNEYS = {"hdd":"verify", "hpe-ssd":"read", "sas-direct":"smart", "sas-direct-ssd":"auto"}


# The application CLI additionally covers segmented writes, spare-aware
# extended SSD testing and a protected PI2 target. The Linux job set stays
# independent of the per-interpreter expectations and their producer.
CLI_JOURNEYS = {"hdd":"verify", "hpe-ssd":"read", "hdd-segmented":"write", "sas-direct":"smart",
                "sas-direct-ssd":"auto", "sas-direct-ssd-extended":"verify", "sas-direct-pi2":"verify"}


def validate_cli_lane(row, python, manifest, root, reader, seen, references):
    """Reconstruct the expected invocations. Never execute arguments or a path from the receipt."""
    expected = dict(scope="offline CLI",status="passed",version=manifest["version"],
                    source_commit=manifest["commit"],runtime_tree_sha256=manifest["runtime_tree_sha256"],
                    python_version=python,python_implementation="CPython",
                    harness_sha256=sha256((root/"tools/qualify_application_cli.py").read_bytes()).hexdigest())
    require(type(row) is dict and set(row)==set(expected)|{"schema","physical_qualification_performed",
                "invocations_sha256","orders","refusals"} and exact_counts(row,schema=1)
            and row["physical_qualification_performed"] is False and all(row[k]==v for k,v in expected.items())
            and type(row["orders"]) is list and len(row["orders"])==len(CLI_JOURNEYS)
            and type(row["refusals"]) is list and len(row["refusals"])==6,
            "Wrong CLI input, interpreter or scope for "+python)
    raw = [manifest["commit"],manifest["runtime_tree_sha256"],python,row["orders"],row["refusals"]]
    digest = sha256(json.dumps(raw,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    require(row["invocations_sha256"]==digest,"Mixed CLI evidence for "+python)

    stop = "STOP  This SAS SSD trial supports Auto or Read without a short test."
    controls = (
        ("--fixture sas-direct-ssd --scripted verify --report",4,stop),
        ("--fixture sas-direct-ssd --scripted smart --report",4,stop),
        ("--fixture sas-direct-ssd --scripted read --short-test --report",4,stop),
        ("--fixture hpe-ssd --scripted smart --report",4,"STOP  This profile requires a full host workload"),
        ("--fixture sas-direct --scripted verify --report --keep-evidence record",2,
         "run.py: error: retaining a direct order requires --keep-native"),
        ("--device no-such-input",2,"run.py: error: unrecognized arguments: --device no-such-input"))
    for item,(args,code,reason) in zip(row["refusals"],controls):
        require(type(item) is dict and exact_counts(item,exit=code) and item.get("created") is False
                and item==dict(argv=args.split(),exit=code,reason=reason,created=False),
                "Wrong CLI refusal for "+python)

    observed = {}
    for index,(fixture,mode) in enumerate(CLI_JOURNEYS.items()):
        item = row["orders"][index]
        args = ["--fixture",fixture,"--scripted",mode,"--report","--keep-evidence","order-%d"%index]
        if fixture.startswith("sas-direct"):
            args.append("--keep-native")
        require(type(item) is dict and exact_counts(item,exit=0,edited_exit=3)
                and item.get("verification") is True and valid_digest(item.get("report_sha256"))
                and item==dict(argv=args,fixture=fixture,mode=mode,exit=0,verification=True,edited_exit=3,
                               report_sha256=item["report_sha256"],report=item.get("report"),
                               evidence=item.get("evidence")), "Wrong CLI order for "+python)
        digest = item["report_sha256"]
        session = report_session(item["report"],digest,fixture,mode,python)
        require(digest not in seen and digest not in observed
                and session not in observed.values() and session not in seen.values(),
                "Reused CLI transcript for "+python)
        observed[digest] = session
    # Reject an incomplete or contradictory lane before accepting any of it.
    for item in row["orders"]:
        replay_recording(reader,item["fixture"],item["report"],item["evidence"],references=references)
    seen.update(observed)


def _projection(text):
    """Only fixture-specific attributes, limits and ordered issued extents."""
    keys = ("Drive", "Model", "Geometry", "Long step", "Sample limit", "Principal write", "Policy")
    lines = text.splitlines()
    require(all(sum(line.startswith(key+"  ") for line in lines)==1 for key in keys),
            "Missing or ambiguous acquisition or approved plan")
    prefixes = tuple(key+"  " for key in keys+("Intent",))
    return tuple(line for line in lines if line.startswith(prefixes))


def _reference(reader, fixture):
    require(fixture in CLI_JOURNEYS, "Unexpected qualification fixture")
    with TemporaryDirectory() as folder:
        cmd = [sys.executable, "-IBS", str(reader.resolve()), "--fixture", fixture,
               "--scripted", CLI_JOURNEYS[fixture], "--report", "--keep-evidence", str(Path(folder)/"record")]
        if fixture.startswith("sas-direct"):
            cmd.append("--keep-native")
        env = dict(os.environ, HOME=folder, XDG_CONFIG_HOME=folder+"/config", XDG_STATE_HOME=folder+"/state")
        result = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, timeout=90)
        require(result.returncode==0, "Cannot reproduce "+fixture)
        text = result.stdout.decode("utf-8")
        digests = re.findall(r"^Report SHA-256  ([0-9a-f]{64})$", text, re.M)
        require(len(digests)==1, "Reference must contain one closed report")
        report_session(text, digests[0], fixture, CLI_JOURNEYS[fixture], platform.python_version())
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


def valid_digest(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-f]{64}",value) is not None


def validate_image(lane, identity, version, images):
    require(isinstance(identity,str) and identity not in images and re.fullmatch("sha256:[0-9a-f]{64}",identity)
            and (lane!="systemrescue" or identity=="sha256:"+RESCUE_SHA256)
            and isinstance(version,str)
            and re.fullmatch(r"3\.(?:[89]|[1-9]\d+)\.\d+(?:(?:a|b|rc)\d+)?",version),
            "Invalid image or interpreter in " + lane)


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
    validate_image(lane,identity,row["python_version"],images)
    journeys = [(kind,fixture,mode) for kind in entries for fixture,mode in JOURNEYS.items()]
    checks = row["checked"]
    require(isinstance(checks,list) and len(checks)==len(journeys),"Missing checks in " + lane)
    observed = {}
    invocations = sha256()
    for item,(kind,fixture,mode) in zip(checks,journeys):
        digest = item.get("report_sha256") if isinstance(item,dict) else None
        require(valid_digest(digest)
                and digest not in seen and digest not in observed
                and item.get("verified") is True and item.get("edited_rejected") is True
                and item==dict(entry=kind,fixture=fixture,mode=mode,verified=True,
                               edited_rejected=True,report_sha256=digest,report=item.get("report"),
                               evidence=item.get("evidence")),
                "Unverified, changed or repeated report in " + lane)
        session = report_session(item["report"],digest,fixture,mode,row["python_version"])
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


def exact_counts(row, **expected):
    return all(type(row.get(key)) is int and row[key]==n for key,n in expected.items())


def check_delivery(row, manifest):
    """Cross-check the retained application and upgrade rehearsal against this rebuild."""
    from validation_lanes import RC4_COMMIT, RC13_COMMIT
    names = payload_names(manifest["version"])
    entries = row.get("entries")
    require(row.get("scope")=="Private build. No downloads or physical testing."
            and row.get("source")==manifest["commit"] and row.get("version")==manifest["version"]
            and row.get("runtime_tree_sha256")==manifest["runtime_tree_sha256"]
            and row.get("files")==manifest["files"] and set(row["files"])==set(names.values())
            and all(type(f.get("bytes")) is int for f in row["files"].values())
            and row.get("rejected")==["installable","pyz","source_archive","wheel"]
            and type(entries) is list and len(entries)==6, "Missing or foreign distribution evidence")
    moves = [["install","preview"],["install","committed"],["upgrade","preview"],["upgrade","committed"],
             ["upgrade","unchanged"],["rollback","preview"],["rollback","rolled-back"],["upgrade","committed"],
             ["recover","unchanged"],["doctor","observed"],["uninstall","preview"],["uninstall","committed"],
             ["uninstall","unchanged"]]
    for case in entries:
        require(type(case) is dict and type(case.get("exit")) is int and case["exit"]==0
                and valid_digest(case.get("stdout_sha256")), "Incomplete entry check")
        source = case.get("workshop_transition",case)
        direct = source.get("direct",{})
        require(all(direct.get(key)=="PASS" for key in ("result","ssd","pi2","support_copy"))
                and exact_counts(direct, refusals=9),"Missing direct application checks")
    for case,kind in zip(entries,("zip","pyz","source","wheel")):
        require(case.get("check")=="Downloaded application" and case.get("entry")==kind
                and "workshop_transition" not in case and case.get("cases")==["PASS","PASS","STOP"]
                and case["stdout_sha256"]==entries[0]["stdout_sha256"], "Wrong distribution journey")
    for case,(prev,pin) in zip(entries[4:],(("0.9.0-rc.4",RC4_COMMIT),("0.9.0-rc.13",RC13_COMMIT))):
        life = case.get("workshop_transition",{})
        require(case.get("check")=="Downloaded managed lifecycle" and case.get("predecessor")==prev
                and life.get("predecessor")==prev and life.get("predecessor_commit")==pin
                and life.get("source")==manifest["commit"] and life.get("install_scope")=="user"
                and life.get("archive_sha256")==manifest["files"][names["installable"]]["sha256"]
                and life.get("transitions")==moves and life.get("results")==["PASS"]*8
                and exact_counts(life, operator_files=8, matched_reports=8, saved_destinations=4)
                and life.get("shells")==["bash","zsh","dash"]
                and all(life.get(k) is True for k in ("preferences_preserved","refused_cross_read",
                                                       "refused_wrong_archive")), "Wrong installed transition")


def bind_matrix(matrix, manifest, root, *, reader=None):
    """Require the complete CLI reports in addition to the other development proofs."""
    seen = _check_summary(matrix,manifest,root)
    lanes = matrix.get("python_cli")
    versions = set(matrix["python_methods"])
    expected = len(versions)*len(CLI_JOURNEYS)
    require(type(lanes) is dict and set(lanes)==versions and exact_counts(matrix,verified_cli_reports=expected),
            "Missing current CLI receipts or wrong interpreter set")
    references = {}
    for python in sorted(versions):
        validate_cli_lane(lanes[python],python,manifest,root,reader or root/"run.py",seen,references)


def _check_summary(matrix, manifest, root):
    """Check each independently generated delivery, method, Linux and transfer result."""
    version = manifest["version"]
    pythons = {lane["reported"] for lane in python_matrix(version)["include"]}
    from qualify_software083 import test_catalog
    systems = linux_images(version)
    require(type(matrix) is dict and matrix.get("scope")=="offline application" and exact_counts(matrix, schema=3)
            and matrix.get("physical_qualification_performed") is False and matrix.get("version")==version
            and matrix.get("source_commit")==manifest["commit"]
            and matrix.get("runtime_tree_sha256")==manifest["runtime_tree_sha256"]
            and type(matrix.get("python_methods")) is dict and set(matrix["python_methods"])==pythons
            and type(matrix.get("linux")) is dict and set(matrix["linux"])==set(systems)
            and type(matrix.get("delivery")) is dict, "Current application qualification is absent or stale")
    check_delivery(matrix["delivery"],manifest)
    per_system = 3*len(JOURNEYS)
    images, invocations, reports = set(), set(), {}
    for name,image in systems.items():
        lane = matrix["linux"][name]
        require(type(lane) is dict and lane.get("image")==image, "Missing Linux lane "+name)
        validate_image(name,lane.get("identity"),lane.get("python"),images)
        images.add(lane["identity"])
        trace = lane.get("invocations_sha256")
        require(valid_digest(trace) and trace not in invocations,"Missing or repeated invocation record in "+name)
        invocations.add(trace)
        values = lane.get("reports")
        require(type(values) is list and len(values)==per_system and all(map(valid_digest,values)),
                "Missing Linux report identities")
        sessions = lane.get("sessions")
        require(type(sessions) is list and len(sessions)==per_system
                and all(type(s) is str and re.fullmatch("[0-9a-f]{32}",s) for s in sessions),
                "Invalid Linux sessions")
        reports.update(zip(values,sessions))
    require(type(matrix.get("verified_reports")) is int and len(set(reports.values()))==len(reports) and
            matrix["verified_reports"]==len(reports)==len(systems)*per_system,
            "Missing or repeated Linux reports")
    controls = matrix.get("transfer_controls",{})
    require(type(controls) is dict and valid_digest(controls.get("manifest_sha256"))
            and exact_counts(controls, **transfer_controls.expected_counts()), "Transfer controls are incomplete")
    count = len(test_catalog(root,application=True))
    require(count>0 and all(type(n) is int and n==count for n in matrix["python_methods"].values()),
            "Interpreter totals differ from the application catalog")
    return reports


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
    names.update("application-cli-"+item["python"] for item in python)
    names.update("workshop-linux-"+lane for lane in systems)
    names.update(("transfer-controls","delivery-controls"))
    require(set(p.name for p in folder.iterdir())==names,"Wrong development job set")
    transfers = transfer_controls.matrix(folder/"transfer-controls",manifest["commit"])
    delivery = unique_lane(folder,"delivery-controls","delivery.json")
    check_delivery(delivery,manifest)
    methods, cli, userspace, reports, images = {}, {}, {}, {}, set()
    for item in python:
        name = "application-"+item["python"]
        row = unique_lane(folder,name,name+".json")
        validate_application_suite(row,root,item["reported"])
        methods[item["reported"]] = row["test_methods_run"]
        cli_name = "application-cli-"+item["python"]
        cli[item["reported"]] = unique_lane(folder,cli_name,cli_name+".json")
    references = {}
    for lane in systems:
        row = unique_lane(folder,"workshop-linux-"+lane,lane+".json")
        validate_userspace(row,lane,manifest,reports,images)
        for case in row["checked"]:
            replay_recording(reader,case["fixture"],case["report"],case["evidence"],references=references)
        userspace[lane] = dict(image=systems[lane],identity=row["image"],python=row["python_version"],
                               invocations_sha256=row["invocations_sha256"],
                               reports=[case["report_sha256"] for case in row["checked"]],
                               sessions=[reports[case["report_sha256"]] for case in row["checked"]])
    clean_snapshot(root,manifest["commit"])
    matrix = dict(schema=3,scope="offline application",physical_qualification_performed=False,
                python_cli=cli,verified_cli_reports=len(cli)*len(CLI_JOURNEYS),
                transfer_controls=transfers,delivery=delivery,
                source_commit=manifest["commit"],runtime_tree_sha256=manifest["runtime_tree_sha256"],
                version=version,python_methods=methods,linux=userspace,verified_reports=len(reports))
    bind_matrix(matrix,manifest,root,reader=reader)
    return matrix


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    args = parser.parse_args()
    print(json.dumps(check(Path(__file__).resolve().parents[1],args.folder),indent=2,sort_keys=True))
