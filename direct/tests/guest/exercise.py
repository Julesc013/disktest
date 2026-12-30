"""Run exclusively in the offline, file-backed guest from boot.sh."""
from pathlib import Path
import os
import subprocess
import sys

import pexpect

if "disktest_synthetic=1" not in Path("/proc/cmdline").read_text().split() or os.getppid() != 1:
    raise SystemExit("Requires the dedicated virtual station")
if any(not Path("/sys/class/block", d, "device/model").read_text().strip().startswith("QEMU")
       for d in ("sda", "sdb", "sdc")):
    raise SystemExit("Wrong synthetic target")

names = ["sda", "sdb", "sdc"]
def sector(name):
    return int(Path("/sys/class/block", name, "queue/logical_block_size").read_text())

large, = (d for d in names if sector(d) == 4096)
small, system = (d for d in names if sector(d) == 512)
print("Synthetic roles", large, small, system)
PYZ, = Path("/delivery").glob("*.pyz")
SOURCE = Path("/program/run.py")


def run(*args):
    subprocess.run(args, check=True, timeout=30)


def launch(program, *args):
    child = pexpect.spawn("/usr/sbin/runuser",
                          ["-u", "technician", "--", "/usr/bin/sudo", "-n",
                           "/usr/bin/python3", "-IBS", str(program), *args],
                          encoding="utf-8", timeout=60, cwd="/tmp")
    child.logfile_read = sys.stdout
    return child


def finish(child, status):
    child.expect(pexpect.EOF)
    child.close()
    if child.exitstatus != status:
        raise RuntimeError((child.exitstatus, child.signalstatus, status))


def approval(child):
    child.expect_exact("Quality Order > ")
    child.sendline("QO123456")
    child.expect_exact("Order brand > ")
    child.sendline("Example")
    child.expect_exact("Save human log [y/N] > ")
    child.sendline("y")
    if child.expect_exact(["Continue without usable health [y/N] > ", "Start [y/N]"]) == 0:
        child.sendline("y")
        child.expect_exact("Start [y/N]")


run("mkfs.ext4", "-q", "-E", "nodiscard", "/dev/" + system)
run("mkdir", "-p", "/boot")
run("mount", "-o", "nodiscard", "/dev/" + system, "/boot")
for program in (SOURCE, PYZ):
    protected = launch(program, system)
    protected.expect_exact("Inspection only")
    finish(protected, 0)
    inspect = launch(program, "--inspect", "--device", "/dev/" + large)
    inspect.expect_exact("4096 B sectors")
    inspect.expect_exact("Inspection only")
    finish(inspect, 0)
    decline = launch(program)
    decline.expect_exact("Device > ")
    decline.sendline(small)
    approval(decline)
    decline.sendline("")
    decline.expect_exact("Declined")
    finish(decline, 2)
print("Direct inspection and refusal passed.")
