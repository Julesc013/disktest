"""Observe recovery scheduling without executing native tools or changing the test oracle.

Run with python3 -B tests/probe_rc10_continuation.py from a checkout. Output
is deterministic JSON Lines for comparison between implementations. Each
letter controls one read intersecting LOCATION. Unspecified later hits succeed.
An asterisk repeats the failure indefinitely. Successful native operations
outside the injected location still come from the existing simulator.
"""
import argparse
import itertools
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from support.read_faults import LOCATION, ReadFaultRunner
from support.workflow import session
from disktest import result_model

SCENARIOS = ("hpe-hdd", "sata-ssd", "nvme-ssd")
SCHEDULES = ("", "F", "FF", "FFF", "FFFF", "FSF", "FSSF", "FSSSF", "FFSSF", "*")
CONTROLS = ({"recovery": "stop"}, {"recovery": "ask"}, {"fault_rounds": 0},
            {"fault_rounds": 1}, {"fault_total_seconds": 0}, {"preserve_data": True})


def observe(scenario, schedule, signal, **options):
    hits = []

    class ScheduledRead(ReadFaultRunner):
        short = signal == "short"

        def fault_at_location(self):
            index = len(hits)
            fault = schedule == "*" or (index < len(schedule) and schedule[index] == "F")
            hits.append("F" if fault else "S")
            return fault

    with patch("subprocess.Popen", side_effect=AssertionError("No native processes in this probe")):
        outcome, runner, _, engine = session(scenario, runner_class=ScheduledRead, **options)
    if not runner.simulated or outcome.internal_errors:
        raise RuntimeError("Unexpected execution state in synthetic probe")
    ranges = engine.evidence.stage_current_ranges("read", "read")
    return {
        "scenario": scenario, "signal": signal, "schedule": schedule or "clean", "options": options,
        "observed_hits": "".join(hits), "read_attempts": runner.read_attempts,
        "read_stage_ranges": ranges,
        "missing_read_bytes": engine.device.size - sum(hi - lo for lo, hi in ranges),
        "incidents": [{"rounds": item.rounds, "subrequests": item.subrequests,
                       "writes": item.writes, "state": item.state} for item in engine.fault_budget.regions],
        "post_completed": "post" in outcome.completed, "missing_steps": outcome.required_missing,
        "media_failed": outcome.media_failed, "disposition": outcome.disposition,
        "exit": result_model.outcome_exit(outcome),
    }


def observations():
    for scenario in SCENARIOS:
        for signal in ("EIO", "short"):
            for schedule in SCHEDULES:
                yield observe(scenario, schedule, signal)
        for settings in CONTROLS:
            yield observe(scenario, "F", "EIO", **settings)


def sweep():
    """Enumerate inputs in stable order, including any suffix never reached."""
    for scenario in SCENARIOS:
        for signal in ("EIO", "short"):
            for schedule in itertools.product("SF", repeat=8):
                yield observe(scenario, "".join(schedule), signal)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sweep", action="store_true", help="Run 1,536 eight-hit schedules")
    for row in sweep() if parser.parse_args().sweep else observations():
        print(json.dumps(row, sort_keys=True, separators=(",", ":")))
