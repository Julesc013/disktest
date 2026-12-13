#!/usr/bin/env python3
"""Replay anonymized recorded field facts in a fully synthetic host; never access real drives."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "source"))
sys.path.insert(0, str(ROOT / "tests"))
from disktest import models, plan_model, storage_state, version
from source_metadata import runtime_binding
from support.field_replay import CATALOG, REPLAY, project_case, replay_capture
from support.completed_logs import COMPLETED, project_completed_log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = {"version": version.VERSION, "source_sha256": hashlib.sha256((ROOT / "run.py").read_bytes()).hexdigest(),
              "scope": "Five anonymized captured responses in synthetic Linux state; explicit synthetic unavailable response for an uncaptured alternate; 22 conditional planner projections; three explicitly conditional final assessments from recorded text; no hardware workload or qualification",
              "raw_replays": [replay_capture(row) for row in REPLAY["raw_discovery_replays"]],
              "conditional_projections": [], "kernel_replay": [],
              "conditional_final_assessments": [project_completed_log(row)[0] for row in COMPLETED['cases']]}
    report["missing_observation_count"] = sum(len(row["missing_observations"]) for row in report["raw_replays"])
    for row in CATALOG["cases"]:
        device, cfg, policy, steps = project_case(row)
        report["conditional_projections"].append({"serial": device.serial, "model": device.model,
            "steps": [step.key for step in steps], "profile": policy.profile,
            "required": sorted(plan_model.plan_requirements(device, cfg, policy)), "reasons": policy.reasons})
    for row in REPLAY["kernel_scope_replays"]:
        device = models.Device(row["target"], kname=Path(row["target"]).name)
        report["kernel_replay"].append({"source": row["file"], "line": row["line"], "event": row["event"],
                                        "scope": storage_state.kernel_event_scope(row["event"], device)})
    report.update(runtime_binding(ROOT))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("disktest " + version.VERSION + ": 5 anonymized response replays, 22 conditional plans, 22 scoped kernel observations")
    print("%d alternate observation(s) explicitly unavailable; no missing captured response fabricated" % report["missing_observation_count"])
    print("Three anonymized completion excerpts projected into the assessor conditionally; no retrospective hardware PASS")
    print("No physical drive accessed; complete receipt: " + str(args.output))


if __name__ == "__main__":
    main()
