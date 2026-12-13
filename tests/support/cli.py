"""Shared cli fixtures. Test cases own the expected outcomes."""
import subprocess
import sys
from support.paths import ROOT


def cli(*args, input_text=None, cwd=None, supervised=False):
    arguments = list(args)
    if not any(arg.split("=", 1)[0] in ("--log", "--log-level", "--no-log", "--help", "--version") for arg in arguments):
        arguments.append("--no-log")
    if supervised:
        from validate_cli08 import supervise_case
        result, evidence = supervise_case([sys.executable, str(ROOT / "run.py")] + arguments)
        if evidence["timed_out"]:
            raise AssertionError("Simulation exceeded the independent hard deadline: " + str(evidence))
        return result
    return subprocess.run([sys.executable, str(ROOT / "run.py")] + arguments,
                          input=input_text, text=True, capture_output=True, cwd=cwd or str(ROOT), timeout=15)
