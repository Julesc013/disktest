"""Rehearse the exact RC23 attachment, seven local assets and supplied-file checks.

No release client or publication operation. The reviewed register is a separate
requirement for publication. The former controller keeps its own receipt format.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from assemble_validation import digest, read_json, require, validate_archive
from build_formats import build_formats
from build_release import atomic_write, checksum_text, clean_snapshot
from delivery_formats import installable
import guest_receipt
import operator_gallery
from source_metadata import runtime_binding, verify_runtime_binding

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.9.0-rc.23"
SCOPE = "Offline application, private files and disposable virtual drives"
URL = re.compile(r"https://github\.com/Julesc013/disktest/actions/runs/([1-9][0-9]*)",re.I|re.ASCII)


def check_journeys(rows):
    """One healthy station, then healthy and disrupted groups at each concurrency."""
    expected = [(n,bad) for n in (1,8,12,16) for bad in ((False,True) if n>1 else (False,))]
    require(type(rows) is list and len(rows)==len(expected),"Missing terminal batches")
    for row,(pairs,adverse) in zip(rows,expected):
        require(type(row) is dict and set(row)=={"pairs","adverse","reports","pss_kib","max_bytes",
                "intake_s","execute_s","close_s"} and row["adverse"] is adverse
                and type(row["pairs"]) is int and row["pairs"]==pairs
                and type(row["reports"]) is int and row["reports"]==pairs-int(adverse)
                and type(row["pss_kib"]) is int and row["pss_kib"]>0
                and type(row["max_bytes"]) is dict and set(row["max_bytes"])=={"log","debug","archive"}
                and all(type(n) is int and n>0 for n in row["max_bytes"].values())
                and all(type(row[k]) in (int,float) and 0<=row[k]<math.inf
                        for k in ("intake_s","execute_s","close_s")), "Wrong foreground results")


def check_identity(root, record, version, commit, package):
    require(type(record) is dict and type(record.get("schema")) is int and record["schema"]==4
            and record.get("version")==version==VERSION and record.get("commit")==commit
            and record.get("package")==package and record.get("runtime_sha256")==digest(root/"run.py")
            and record.get("physical_qualification_performed") is False,
            "Wrong current application source, version, package or scope")
    verify_runtime_binding(record,root,require)
    link = record.get("workflow_url")
    match = URL.fullmatch(link) if type(link) is str else None
    require(match,"Expected a DiskTest qualification run")
    return match.group(1)


def validate(root, record, version, commit, package, manifest):
    from check_application_matrix import bind_matrix
    run = check_identity(root,record,version,commit,package)
    require(record.get("scope")==SCOPE and manifest["commit"]==commit and manifest["version"]==version
            and manifest["runtime_tree_sha256"]==record["runtime_tree_sha256"]
            and manifest["physical_qualification"] is False,"Inconsistent delivery manifest")
    guest_receipt.validate(root,commit,run,record.get("guests"))
    journey = record.get("foreground")
    require(type(journey) is dict and journey.get("run")==run and journey.get("commit")==commit,
            "Missing or stale operator journeys")
    require(set(journey)=={"commit","run","rows","gallery"},"Unexpected terminal attachment")
    check_journeys(journey.get("rows"))
    operator_gallery.check_gallery(journey.get("gallery"))
    bind_matrix(record.get("application_matrix"),manifest,root)


def assemble(root, evidence, archive, commit, url, matrix):
    from check_application_matrix import unique_lane
    clean_snapshot(root,commit)
    package = validate_archive(archive,root,VERSION,commit)
    match = URL.fullmatch(url)
    require(match,"Expected a DiskTest qualification run")
    foreground = unique_lane(evidence,"operator-journeys","terminal.json")
    require(operator_gallery.verify_gallery(foreground.pop("screens",None))==foreground.get("gallery"),
            "Operator transcripts disagree with the submitted gallery")
    record = dict(schema=4,**runtime_binding(root),version=VERSION,commit=commit,
                  runtime_sha256=digest(root/"run.py"),workflow_url=url,scope=SCOPE,
                  physical_qualification_performed=False,package=package,
                  application_matrix=read_json(matrix),
                  guests={name:guest_receipt.replay(root,evidence,commit,match.group(1),name)
                          for name in guest_receipt.BATCHES},
                  foreground=foreground)
    validate(root,record,VERSION,commit,package,read_json(archive.parent/"DELIVERY_MANIFEST.json"))
    return record


def rehearse(evidence, directory, commit, url):
    from publish_release import local_release
    from verify_published_release import application_entries, asset_names
    clean_snapshot(ROOT,commit)
    manifest = build_formats(ROOT,directory,VERSION)
    archive = directory/installable(manifest)
    receipt = assemble(ROOT,evidence,archive,commit,url,evidence/"offline-matrix/matrix.json")
    atomic_write(directory/"VALIDATION.json",(json.dumps(receipt,sort_keys=True,allow_nan=False)+"\n").encode())
    names = asset_names(VERSION)
    require({p.name for p in directory.iterdir()}==names,"Unexpected rehearsal outputs")
    atomic_write(directory/"SHA256SUMS",checksum_text({n:(directory/n).read_bytes() for n in names-{"SHA256SUMS"}}))
    local = local_release(ROOT,directory,commit,ROOT/"docs"/("RELEASE_"+VERSION+".md"))
    require(set(local["files"])==names,"Asset membership changed in publisher")
    checks = application_entries(directory,manifest,ROOT)
    from validation_lanes import MANAGED_UPGRADES
    require(len(checks)==4+len(MANAGED_UPGRADES),"Missing supplied-file checks")
    return dict(source=commit,scope=SCOPE,files={n:digest(directory/n) for n in sorted(names)},
                runtime_tree_sha256=manifest["runtime_tree_sha256"],verified_entries=len(checks),
                guests=sum(len(r["boots"]) for r in receipt["guests"].values()),
                terminals=sum(r["pairs"] for r in receipt["foreground"]["rows"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--workflow-url",required=True)
    parser.add_argument("--output",type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--journeys",type=Path)
    group.add_argument("--evidence-root",type=Path)
    args = parser.parse_args()
    clean_snapshot(ROOT,args.commit)
    match = URL.fullmatch(args.workflow_url)
    require(match,"Invalid Actions run")
    if args.journeys:
        rows = [json.loads(line) for line in args.journeys.read_text().splitlines()]
        check_journeys(rows)
        screens = operator_gallery.capture(ROOT)
        result = dict(commit=args.commit,run=match.group(1),rows=rows,gallery=operator_gallery.verify_gallery(screens))
        atomic_write(args.output,(json.dumps(dict(result,screens=screens),sort_keys=True)+"\n").encode())
    else:
        result = rehearse(args.evidence_root.resolve(),args.output.resolve(),args.commit,args.workflow_url)
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
