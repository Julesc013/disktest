#!/usr/bin/env python3
"""Verify complete RC7+ raw text evidence and re-execute terminal-cell replay.

This gate is a separate actual-execution prerequisite to publication, not an
image-shaped placeholder. It never renders screenshots or executes recorded
commands. Source hashes, case identities, expected exits, actual raw buffers,
frame offsets, semantic witnesses and the normal/verbose/debug projection are
checked independently of the capture's claimed success.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from source_metadata import runtime_binding, runtime_declarations, verify_runtime_binding
from terminal_cells_evidence import replay_viewport

ROOT = Path(__file__).resolve().parents[1]


def require(condition, description):
    if not condition:
        raise ValueError(description)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_artifact(directory, record):
    filename = record["file"]
    path = directory / filename
    require(Path(filename).name == filename and path.is_file() and not path.is_symlink()
            and path.stat().st_size == record["bytes"] and sha(path) == record["sha256"],
            "Missing/changed text artifact: " + filename)
    return path.read_bytes()


def verify_startup(root, directory):
    from capture_startup import cases, frame_offsets, capture, require_decision_viewport, require_review_viewport
    from screen_prompts_rc5 import prompt_frames
    manifest = json.loads((directory / "startup-manifest.json").read_text(encoding="utf-8"))
    version = runtime_declarations(root / "disktest.py")["VERSION"]
    verify_runtime_binding(manifest, root, require)
    require(manifest["schema_version"] == 3 and manifest["program_version"] == version
            and manifest["complete_matrix"] is True and not manifest.get("failures")
            and manifest["summary"]["images"] == 0,
            "Complete image-free current startup matrix required")
    expected_inputs = ("tools/capture_startup.py", "tools/screen_prompts_rc5.py",
        "tests/generate_previews_07.py", "tests/generate_previews_06.py",
        "tests/generate_mock_buffers.py", "tests/journal_fault_entry_rc5.py")
    require(manifest["generator_inputs"] == {name: sha(root / name) for name in expected_inputs},
            "Startup generators changed after capture")
    catalog = {row["name"]: row for row in cases()}
    rows = manifest["cases"]
    require(len(rows) == len(catalog) and {r["name"] for r in rows} == set(catalog),
            "Text startup case identities differ from the complete catalog")
    files = set()
    count = 0
    for row in rows:
        name = row["name"]
        case = catalog[name]
        require((row["scenario"], row["columns"], row["rows"], row["exit_status"]) ==
                (case["scenario"], case["columns"], case["rows"], case["expected"]) and
                "--simulate" in row["command"], "Wrong scenario, dimensions or exit: " + name)
        require(row["source_sha256"] == sha(root / "disktest.py") and row["program_version"] == version,
                "Wrong executable source for " + name)
        if case.get("journal_fault"):
            fixture = row.get("fault_fixture", {})
            require(fixture == {"kind": case["journal_fault"], "entry": "tests/journal_fault_entry_rc5.py",
                                "entry_sha256": sha(root / "tests/journal_fault_entry_rc5.py"),
                                "synthetic": True, "physical_work": False}
                    and "--journal-fixture" in row["command"],
                    "Fault fixture does not bind its actual entry and runtime: " + name)
        actual = {}
        for item in row["files"]:
            require(item["file"] not in files, "Duplicate startup evidence member")
            files.add(item["file"])
            actual[item["file"]] = read_artifact(directory, item)
        if case.get("history_recovery"):
            history = actual[name + "-input.job.jsonl"]
            digest = hashlib.sha256(history).hexdigest()
            require(row.get("history_fixture") == {"synthetic": True, "sha256": digest,
                "selection": case["history_recovery"], "original_unchanged": True, "fresh_order_verified": True},
                "Historical fixture is not the exact generated job")
            previous = "0" * 64
            records = [json.loads(line) for line in history.splitlines()]
            header = records[0]["payload"]
            require(records[0]["kind"] == "job.open" and records[-1]["kind"] == "job.close" and
                    header["simulated"] is True and header["authority_reusable"] is False and header["coverage_reusable"] is False,
                    "Expected a settled, non-reusable actual synthetic historical job")
            selected = row["command"][row["command"].index("--recover")+1]
            require((selected == header["job_id"] if case["history_recovery"] == "id" else
                     Path(selected).name == "job-" + header["job_id"] + ".job.jsonl") and
                    "--recovery-state-dir" in row["command"], "Historical capture does not bind its selected job ID/path")
            for index, member in enumerate(records, 1):
                member = dict(member)
                claimed = member.pop("sha256")
                encoded = json.dumps(member, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
                require(member["sequence"] == index and member["previous_sha256"] == previous and
                        claimed == hashlib.sha256(encoded).hexdigest(), "Historical fixture hash chain changed")
                previous = claimed
            prompts = row["prompts"]
            reuse = next(i for i,p in enumerate(prompts) if p["prompt"].startswith("Reuse these settings"))
            order = next(i for i,p in enumerate(prompts) if p["prompt"].startswith("Are all these work-order"))
            start = next(i for i,p in enumerate(prompts) if p["prompt"].startswith("Start this procedure"))
            require(reuse < order < start and prompts[reuse]["answer"] == ("yes" if case["history_recovery"] == "id" else "no")
                    and prompts[start]["answer"] == "no", "Historical settings reused approval or missed fresh review")
        raw = actual[name + ".ansi.txt"]
        plain = capture.old_gallery.printable_terminal(raw.decode("utf-8"))
        require(actual[name + ".txt"] == plain.encode("utf-8") and
                "Traceback (most recent call last)" not in plain,
                "Printable transcript differs from actual terminal bytes: " + name)
        normalize = capture.old_gallery.normalize
        require(all(normalize(token) in normalize(plain) for token in case.get("required", ())),
                "Startup case branch witness missing: " + name)
        if name.startswith("output-debug"):
            records = [json.loads(line) for line in raw.splitlines()]
            require([r["sequence"] for r in records] == list(range(1, len(records)+1)) and
                    any("result_guidance" in r["payload"] for r in records), "Debug startup framing/result")
        else:
            require(bool(re.search(r"\nResult\n-+\n", plain)) and "Why:" in plain and "Next:" in plain,
                    "Missing terminal result: " + name)
        offsets = frame_offsets(raw, row["prompts"])
        bindings = row.get("prompt_frames", {})
        if bindings:
            require(prompt_frames(row["prompts"], {key: value["selector"] for key, value in bindings.items()}) == bindings
                    and set(bindings) == set(case.get("prompt_selectors", {})),
                    "Captured prompt selection/preceding action is not current: " + name)
            offsets.update({key: value["byte_offset"] for key, value in bindings.items()})
        names = {("startup-80x24", "settings"): "settings-80x24",
                 ("startup-40x24", "settings"): "settings-40x24",
                 ("startup-80x24", "plan"): "plan-80x24",
                 ("startup-80x24", "work-order"): "work-order-80x24"}
        expected = {names.get((name, role), name + "-" + role) + ".viewport.txt": role for role in case["images"]}
        require(len(row["images"]) == len(expected) and {f["file"] for f in row["images"]} == set(expected),
                "Wrong text viewport set for " + name)
        for frame in row["images"]:
            role = expected[frame["file"]]
            end = frame["source_end_byte"]
            content = actual[frame["file"]]
            require(end == offsets[role] and frame["source_sha256"] == hashlib.sha256(raw).hexdigest() and
                    frame["viewport_sha256"] == hashlib.sha256(content).hexdigest() and
                    content == replay_viewport(root, raw, row["columns"], row["rows"], end, row["resize_events"]),
                    "Viewport does not match the original terminal bytes and frame boundary: " + frame["file"])
            if name in ("diagnostic-exception-narrow", "diagnostic-exception-60x30") and role == "exception":
                require_decision_viewport(content.decode())
            if case.get("input_mode") == "keyboard" and role == "start":
                require_review_viewport(content.decode())
            count += 1
        # Actual initial recording choices, protected path rejection, and
        # successful/failed closing segments retain distinct file evidence.
        for log in case.get("retained_logs", ()):
            data = actual[name + "-" + log]
            require(bool(data), "Empty requested log: " + name + "/" + log)
            if log.endswith(".jsonl"):
                events = [json.loads(line) for line in data.splitlines()]
                require(events[-1]["kind"] == "journal.close" and any(e["kind"] == "journal.open" for e in events),
                        "Missing actual debug log closure: " + name)
        if case.get("absent_logs"):
            require(row.get("uncreated_logs") == list(case["absent_logs"]) and
                    all(name + "-" + log not in actual for log in case["absent_logs"]),
                    "Draft recording materialized an unapproved segment: " + name)
        for log in case.get("partial_logs", ()):
            data = actual[name + "-partial-" + log]
            events = [json.loads(line) for line in data.splitlines()]
            require(events[-1]["kind"] == "journal.close" and "synchronization follows" in events[-1]["payload"]["status"]
                    and "Log saved and synchronized" not in plain and "Evidence incomplete" in plain,
                    "Failed log was falsely described as saved: " + name)
        if name.startswith("journal-choice-"):
            level = name[len("journal-choice-"):]
            expected_answers = ["?", "" if level == "default" else level]
            require([p["answer"] for p in row["prompts"] if p["prompt"].startswith("Log level")] == expected_answers,
                    "Wrong initial log choice/default interaction")
    require(count == manifest["summary"]["text_viewports"]
            and sum(len(row["prompts"]) for row in rows) == manifest["summary"]["prompts"],
            "Startup summary counts do not reconcile")
    read_artifact(directory, manifest["gallery"])
    require(not any(p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") for p in directory.rglob("*")), "Startup contains image artifacts")
    return {"cases": len(rows), "viewports": count, "prompts": manifest["summary"]["prompts"],
            "manifest_sha256": sha(directory / "startup-manifest.json")}


def verify_all(root, evidence):
    from capture_transcripts_rc7 import verify as verify_transcripts
    from verify_control_rc5 import verify_control_gallery
    from verify_route_gallery_rc5 import verify_route_gallery
    from check_screen_coverage_rc5 import verify as verify_screens
    root, evidence = Path(root).resolve(), Path(evidence).resolve()
    version = runtime_declarations(root / "disktest.py")["VERSION"]
    matrix = verify_transcripts(evidence / "transcripts", root)
    startup = verify_startup(root, evidence / "startup")
    control_path = evidence / "control/control-manifest.json"
    route_path = evidence / "route/route-manifest.json"
    require(json.loads(control_path.read_text())["schema_version"] == 2 and
            json.loads(route_path.read_text())["schema"] == 2, "Control and route catalogs must be text-only")
    control = verify_control_gallery(root, version, evidence / "control")
    route = verify_route_gallery(root, version, evidence / "route")
    screens = verify_screens(root, require_complete=True, text_evidence=evidence)
    require(not any(p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") for p in evidence.rglob("*")),
            "Text acceptance evidence contains raster images")
    return {"schema": 1, **runtime_binding(root), "version": version, "status": "passed",
            "physical_hardware_qualified": False, "operator_qualified": False,
            "harness_sha256": sha(root / "tools/verify_rc7_text.py"),
            "transcripts": {"cases": len(matrix["cases"]), "manifest_sha256": sha(evidence / "transcripts/transcripts.json")},
            "startup": startup, "control": {**control, "manifest_sha256": sha(control_path)},
            "route": {**route, "manifest_sha256": sha(route_path)}, "screens": screens}



def verify_summary(root, version, record, require=require):
    """Publication check of the assembled text acceptance receipt.

    The assembler has already verified every raw byte against each manifest;
    the publication attachment carries their hashes, scope and counts. It
    cannot substitute historical PNGs or an incomplete raw-evidence run.
    """
    from capture_startup import cases
    from capture_transcripts_rc7 import LEVELS, REPRESENTATIVE
    from validate_cli08 import runtime_metadata
    from verify_control_rc5 import CASES, PLAIN_CASES, EXTRA_CASES
    from verify_route_gallery_rc5 import route_rules
    import csv
    require(isinstance(record, dict) and record.get("schema") == 1 and record.get("version") == version
            and record.get("status") == "passed" and record.get("physical_hardware_qualified") is False
            and record.get("operator_qualified") is False and
            record.get("harness_sha256") == sha(root / "tools/verify_rc7_text.py"), "Missing/stale mandatory text acceptance")
    verify_runtime_binding(record, root, require)
    declared, scenarios = runtime_metadata(root / "disktest.py")
    expected = {"transcripts": len(scenarios)*len(LEVELS) + len(LEVELS)*(len(LEVELS)-1),
                "startup": len(cases()), "route": len(route_rules(version))}
    for name, total in expected.items():
        require(record.get(name, {}).get("cases") == total, "Incomplete text acceptance: " + name)
    control = dict(CASES, **PLAIN_CASES, **EXTRA_CASES)
    require(record["control"]["sessions"] == len(control) and record["control"]["current_runtime_bound"] is True
            and record["control"]["physical_hardware_qualified"] is False, "Incomplete native-control catalog")
    require(record["startup"]["viewports"] == sum(len(c["images"]) for c in cases()), "Incomplete startup viewport catalog")
    for name in ("transcripts", "startup", "control", "route"):
        require(re.fullmatch(r"[0-9a-f]{64}", record[name].get("manifest_sha256", "")) is not None,
                "Missing manifest hash: " + name)
    with (root / "docs/0.9.0/rc5/screens.csv").open(encoding="utf-8", newline="") as source:
        screens = len(list(csv.DictReader(source)))
    require(record["screens"]["registered_screens"] == screens and record["screens"]["closed_screen_contracts"] == screens
            and not record["screens"]["remaining"], "Incomplete registered text-screen coverage")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--startup-only", action="store_true", help="Check standalone startup catalog, not publication")
    args = parser.parse_args()
    result = verify_startup(args.root.resolve(), args.evidence.resolve()) if args.startup_only else verify_all(args.root, args.evidence)
    data = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(data, encoding="utf-8")
    print(data, end="")


if __name__ == "__main__":
    main()
