"""A12-20/22. Challenge the public CLI result after an isolated or recurring read fault.

Use python3 -I -S -B tests/probe_rc12_read_resolution.py from a checkout.
All jobs are simulated. Exit 1 means one or more release questions remain open.
The probe deliberately does not assert that inconclusive reads must pass or fail.
"""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "source"), str(ROOT / "tests")]
from disktest import engine, job_history, simulation
from support.read_faults import ReadFaultRunner

PROFILES = ("hpe-hdd", "sata-ssd", "nvme-ssd")
SIGNALS = ("EIO", "short")
SERIES = ("F", "FSF", "FSSSF", "*")


def child(profile, signal, series):
    hits = []

    class ScheduledRead(ReadFaultRunner):
        short = signal == "short"

        def fault_at_location(self):
            fail = series == "*" or series[len(hits):len(hits) + 1] == "F"
            hits.append("F" if fail else "S")
            return fail

    args = ["--simulate", profile, "--no-preferences", "--job-checked", "--yes", "--allow-destructive",
            "--no-log", "--color", "never", "--surface-action", "read"]
    with patch.object(simulation, "SimRunner", ScheduledRead), \
            patch.object(subprocess, "Popen", side_effect=AssertionError("No native commands in this probe")):
        code = engine.main(args)
    Path("hits").write_text("".join(hits))
    return code


def missing_bytes(records):
    # A sample comparison can overlap the missing span. Count only this traversal.
    reads = [row["payload"] for row in records if row["kind"] == "coverage.accepted"
             and row["payload"]["step"] == row["payload"]["kind"] == "read"]
    capacity, = {r["capacity"] for r in reads}
    end = total = 0
    for r in sorted(reads, key=lambda x: x["range_start"]):
        start = r["range_start"]
        stop = start + r["range_bytes"]
        assert 0 <= start < stop <= capacity
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return capacity - total


def observe(folder, profile, signal, series):
    cmd = [sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()), profile, signal, series]
    env = dict(os.environ, HOME=str(folder), XDG_STATE_HOME=str(folder / "state"), TERM="dumb")
    p = subprocess.run(cmd, env=env, cwd=folder, capture_output=True, timeout=90)
    decision, = folder.rglob("*.job.decision.json")
    history, = folder.rglob("*.job.jsonl")
    rows = [json.loads(line) for line in history.read_bytes().splitlines()]
    body = json.loads(decision.read_bytes())
    report = job_history.inspect_job(history, {"uid": os.getuid()}, simulated=True)
    assert report["status"] == "closed" and report["decision"] == body
    assert not report["unreconciled_effects"]
    result = body["result"]
    hits = (folder / "hits").read_text()
    assert hits and (set(hits) == {"F"} if series == "*" else hits.startswith(series))
    assert rows[-1]["kind"] == "job.close" and rows[-1]["sha256"] == body["job_sha256"]
    assert all(a["sha256"] == b["previous_sha256"] for a, b in zip(rows, rows[1:]))
    assert body["post"]["state"] == "current" and p.returncode == result["exit_code"]
    assert result["verdict"] == body["card"]["verdict"]
    assert result["verdict"].encode() in p.stdout and body["decision_id"].encode() in p.stdout
    last = next(r["payload"] for r in reversed(rows) if r["kind"] == "incident.transition")
    gap = missing_bytes(rows)
    # A different word on the card alone cannot clear an unresolved incident.
    if series == "F":
        assert result["verdict"] == "PASS" and last["state"] == "recovered" and not gap
    if gap or last["state"] == "unresolved":
        assert result["verdict"] not in ("PASS", "PASS · FAST", "FAIL")
    return dict(profile=profile, signal=signal, series=series, observed=hits, missing_bytes=gap,
                state=last["state"], round=last["round"], limit=last["round_limit"],
                verdict=result["verdict"], next_action=last.get("next_action", ""))


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cases = tuple(itertools.product(PROFILES, SIGNALS, SERIES))
    if len(sys.argv) > 1:
        case = tuple(sys.argv[1:])
        if case not in cases:
            raise ValueError("Unknown synthetic case")
        return child(*case)
    unresolved = 0
    for case in cases:
        with tempfile.TemporaryDirectory() as folder:
            row = observe(Path(folder), *case)
        print(json.dumps(row, sort_keys=True), flush=True)
        unresolved += int(row["missing_bytes"] > 0 or row["state"] != "recovered" or row["verdict"] != "PASS")
    print("%s of %s cases still require resolution or independent exhaustion review" %
          (unresolved, len(cases)), file=sys.stderr)
    return int(bool(unresolved))


if __name__ == "__main__":
    sys.exit(main())
