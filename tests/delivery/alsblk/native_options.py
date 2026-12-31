"""Compare documented long options with exact wrapper entries. Never list disks."""
import os
from pathlib import Path
import re
import subprocess
import sys

PROGRAM = Path(__file__).resolve().parents[3] / "source/alsblk/alsblk.py"
RESERVED = {"--usage", "--about", "--self-test", "--check", "--plan", "--probe", "--setup",
            "--auto", "--live", "--native", "--plain", "--color", "--config", "--timeout", "--explain"}


def main():
    env = dict(PATH="/usr/bin:/bin", LC_ALL="C", COLUMNS="100")
    backend = next(path for path in ("/usr/bin/lsblk", "/bin/lsblk") if os.access(path, os.X_OK))
    env["ALSBLK_REAL"] = backend
    program = [sys.executable, "-IBS", str(PROGRAM)]

    def output(command):
        return subprocess.check_output(command, env=env, timeout=10)

    for arg in ("--help", "--version"):
        expected = output([backend, arg])
        for prefix in ([], ["--native"]):
            if output([*program, *prefix, arg]) != expected:
                raise ValueError("Native output changed for " + arg)
    flags = set(re.findall(rb"--[a-z][a-z-]*", output([backend, "--help"]).split(b"Available output columns")[0]))
    native = {item.decode() for item in flags}
    conflicts = RESERVED & native
    if not {"--help", "--version", "--tree", "--width"} <= native or conflicts:
        sys.exit("Review native option set and any overlaps: " + repr(sorted(conflicts)))
    print(len(native), "native flags,", len(RESERVED), "wrapper entries, no overlap. Help and version match.")


if __name__ == "__main__":
    main()
