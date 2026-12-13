#!/usr/bin/env python3
"""Actual production review and incident presentation over a virtual disk only.

The independent virtual broad-CDB fixture encodes native-shaped responses;
there is no disk target argument and no native storage command executes.
"""
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "source"), str(ROOT / "tests"), str(ROOT)]
from support.local_correction import run_medium


def main():
    with tempfile.TemporaryDirectory(prefix="rc10-correction-screen-") as folder:
        outcome, runner, text, _engine = run_medium(Path(folder), fault="broad", show_plan=True)
        # Validate against explicit independent fixture quantities; print the
        # actual recorded runtime text, not constructed plan/result rows.
        if outcome.disposition != "pass" or runner.local_writes != [(1610612736, 4096)]:
            raise RuntimeError("Synthetic correction witness did not reach its exact expected result")
        print("SYNTHETIC LOCAL CORRECTION FIXTURE — no physical operations")
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
