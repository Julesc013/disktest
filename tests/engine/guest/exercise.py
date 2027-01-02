"""Run exclusively in the offline, file-backed guest from boot.sh."""
from pathlib import Path
import errno
import fcntl
import json
import os
import re
import zipfile
import subprocess
import sys

import pexpect
sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_guard import check, check_resume

if "disktest_synthetic=1" not in Path("/proc/cmdline").read_text().split() or os.getppid() != 1:
    raise SystemExit("Requires the dedicated virtual station")
sysfs = Path("/sys/class/block")
candidates = sorted(p.name for p in sysfs.glob("sd?")) + ["nvme0n1"]
if len(candidates) != 26 or any(not (sysfs / d / "device/model").read_text().strip().startswith("QEMU")
                                for d in candidates):
    raise SystemExit("Wrong synthetic target")

def capacity(name):
    return int(Path("/sys/class/block", name, "size").read_text()) * 512


# Assert distinct kernel drivers before preparing any disk. The device order varies by boot.
def drivers_for(unit):
    parents = (sysfs / unit).resolve().parents
    return {(p / "driver").resolve().name for p in parents if (p / "driver").is_symlink()}


extra = {}
for driver, mib in (("mptsas", 132), ("ahci", 136), ("usb-storage", 140), ("nvme", 144)):
    unit, = (d for d in candidates if capacity(d) == mib * 1048576)
    drivers = drivers_for(unit)
    print("Linux path", unit, sorted(drivers))
    if driver not in drivers:
        raise RuntimeError(f"Expected {driver} with {mib} MiB, got {drivers}")
    extra[driver] = unit
sas = sorted(d for d in candidates if "mptsas" in drivers_for(d))
if len(sas) != 8 or sorted(capacity(d) // 1048576 for d in sas) != [128]*7 + [132]:
    raise SystemExit("Expected eight file-backed disks on the same virtual HBA")
print("Eight verified SAS targets", sas)
all_units = sorted(set(candidates) - set(extra.values()) - set(sas))
if len(all_units) != 15 or any("virtio_scsi" not in drivers_for(d) for d in all_units):
    raise SystemExit("Missing synthetic SCSI station")
names = [d for d in all_units if capacity(d) == 160 * 1048576]
fault, = [d for d in all_units if capacity(d) == 32 * 1048576]
peers = [d for d in all_units if capacity(d) == 2097664]
limited, = [d for d in all_units if capacity(d) == 4194816]
if len(peers) != 10:
    raise RuntimeError("Missing peer devices")


def sector(name):
    return int(Path("/sys/class/block", name, "queue/logical_block_size").read_text())

large, = (d for d in names if sector(d) == 4096)
small, system = (d for d in names if sector(d) == 512)
print("Synthetic roles", large, small, system)
PYZ, = Path("/delivery").glob("*.pyz")
# Only use the distributed files for both CLI journeys.
archive, = Path("/delivery").glob("*-source.zip")
extracted = Path("/usr/local/Source with space")
with zipfile.ZipFile(archive) as bundle:
    bundle.extractall(extracted)
SOURCE = extracted / "run.py"
for entry in (PYZ, extracted):
    run_args = ["mount", "--bind", str(entry), str(entry)]
    subprocess.run(run_args, check=True)
    subprocess.run(["mount", "-o", "remount,ro,bind", str(entry)], check=True)



def run(*args):
    subprocess.run(args, check=True, timeout=30)


def launch(program, *args, trace=False, offsets=False, width=126):
    tracer = (["/usr/bin/strace", "-f", "-o", "/tmp/order.trace", "-e",
               "trace=sync,syncfs,ioctl,connect,execve"] if trace else [])
    if offsets:
        # Separate processes so another helper cannot complete a partial seek sequence.
        tracer = ["/usr/bin/strace", "-ff", "-y", "-o", "/tmp/resume.trace", "-e",
                  "trace=sync,syncfs,ioctl,connect,execve,lseek"]
    child = pexpect.spawn("/usr/sbin/runuser",
                          ["-u", "technician", "--", "/usr/bin/sudo", "-n", *tracer,
                           "/usr/bin/python3", "-IBS", str(program), *args],
                          encoding="utf-8", timeout=60, cwd="/tmp", dimensions=(64, width),
                          env=dict(os.environ, TERM="xterm"))
    child.logfile_read = sys.stdout
    return child


def type_device(program, name, *, trace=False, width=126):
    """Start the download exactly as a technician would, with no order arguments."""
    job = launch(program, trace=trace, width=width)
    job.expect_exact("Device > ")
    job.sendline(name)
    return job


def select_number(program, name, *args, trace=False, width=126):
    """Choose the number shown for the target, never assume kernel enumeration order."""
    job = launch(program, *args, trace=trace, width=width)
    job.expect_exact("Select drive")
    job.expect_exact("Device > ")
    initial = job.before
    assert not any(code in initial for code in ("?1049", "[2J", "[3J"))
    assert not re.search(rf"\b{system}\s", initial)
    choices = dict((disk, int(index)) for index, disk in re.findall(
        r" (\d+) +(sd[a-z]+|nvme[0-9]+n[0-9]+) +", initial))
    assert set(choices[d] for d in sas) == set(range(1, 9)), initial
    usb = extra["usb-storage"]
    mounted = Path("/media/USB").is_mount()
    if mounted:
        assert usb not in choices, initial
    else:
        assert choices[usb] == max(choices.values()), initial
    job.send("h")
    if mounted:
        job.expect_exact("/media/USB")
        appended = re.search(rf"[> ](\d+) +{usb} +", job.before)
        assert appended, job.before
        if name == usb:
            job.sendline(appended[1])
            return job
    job.expect_exact("System")
    job.send("h")
    job.expect_exact("Refresh")
    job.send("\033[B")
    job.expect_exact(">")
    job.sendline(str(choices[name]))
    return job


def finish(child, status):
    child.expect(pexpect.EOF)
    child.close()
    if child.exitstatus != status:
        raise RuntimeError((child.exitstatus, child.signalstatus, status))


def session(child):
    child.expect(r"Session   (/var/log/disktest/session-[a-z0-9_]+)")
    return Path(child.match[1])


def check_record(directory, total, *, complete=True):
    rows = [json.loads(row) for row in (directory / "debug.jsonl").read_text().splitlines()]
    record, = [r for r in rows if r["kind"] == "order-outcome"]
    assert record["grade"] == "PASS" and record["complete"] is complete
    assert record["sample_verified"] and record["final_observed"]
    assert record["long_attempts"] > 0
    start, end = record["long_confirmed"]
    assert start == 0 and end <= total
    if complete:
        assert end == total and record["long_outstanding"] is None
    else:
        assert end < total and record["long_outstanding"] == [end, total]
    expected = "verified" if total >= 128 * 1048576 else "not applicable"
    assert record["layout"] == dict.fromkeys(("create", "filesystem", "cleanup"), expected)
    history = "".join(r["text"] + "\n" for r in rows if r["kind"] == "human")
    assert history == (directory / "order.log").read_text()
    assert "\x1b" not in history and max(map(len, history.splitlines())) <= 80
    assert "Order        " + ("Complete" if complete else "Incomplete") in history


def approval(child):
    child.expect_exact("Quality Order > ")
    child.sendline("QO123456")
    child.expect_exact("Order brand > ")
    child.sendline("Example")
    child.expect_exact("/order.log")
    child.expect_exact("Save test log [Y/n] > ")
    child.sendline("")
    if child.expect_exact(["Continue without usable health [y/N] > ", "Start [y/N]"]) == 0:
        child.sendline("y")
        child.expect_exact("Start [y/N]")


# Install offline from read-only downloads on a noexec /tmp. Use the
# ordinary account for user scope and a separate explicit sudo for system.
SETUP, = Path("/delivery").glob("*-setup.zip")
INSTALLED = Path("/usr/local/bin/disktest")
technician = ["/usr/sbin/runuser", "-u", "technician", "--"]
python = ["/usr/bin/python3", "-IBS"]
run(*technician, *python, SOURCE, "install", "--user", "--apply")
run(*technician, "/home/technician/.local/bin/disktest", "doctor", "--smoke")
run(*technician, *python, PYZ, "uninstall", "--user", "--apply")
run(*technician, "sudo", "-n", "/usr/bin/strace", "-f", "-o", "/tmp/setup.trace",
    "-e", "trace=network,execve", *python, SETUP, "--system", "--apply")
assert not any("AF_INET" in line for line in Path("/tmp/setup.trace").read_text().splitlines())
run(*technician, INSTALLED, "--version")
run(*technician, INSTALLED, "doctor", "--smoke")
denial = subprocess.run([*technician, *python, PYZ, small], stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=30)
assert denial.returncode == 2 and "Quality Order" not in denial.stdout, denial.stdout
assert "administrator" in denial.stdout, denial.stdout
print("Verified offline user and system setup, independent launch and ordinary refusal.")

# Check the negative control independently, before approving a single order.
bad_byte = 8 * 1048576
with open("/dev/" + fault, "rb", buffering=0) as probe:
    assert len(os.pread(probe.fileno(), 4096, 0)) == 4096
    try:
        os.pread(probe.fileno(), 4096, bad_byte)
    except OSError as error:
        if error.errno != errno.EIO:
            raise
    else:
        raise RuntimeError("Expected Linux EIO at the injected sector")
    assert len(os.pread(probe.fileno(), 4096, capacity(fault) // 2)) == 4096
print("Verified isolated kernel EIO", fault, bad_byte)


def fault_order():
    """Even a verified write/readback sample cannot cancel a transfer error."""
    job = launch(PYZ, "--mode", "read", fault, trace=True)
    directory = session(job)
    approval(job)
    job.sendline("y")
    for delay in (1, 2):
        job.expect_exact("Incomplete transfer at")
        job.expect_exact("After failure health")
        job.expect_exact(f"Waiting {delay}s before retry")
    job.sendcontrol("c")
    job.expect_exact("End testing and assess [E]")
    job.sendline("e")
    job.expect_exact("Final health")
    job.expect_exact("Order        Incomplete")
    job.expect_exact("Drive        Insufficient evidence")
    job.expect_exact("Unresolved transfer error")
    job.expect_exact("Enter to close")
    job.sendline("")
    finish(job, 2)
    check(Path("/tmp/order.trace").read_text())
    rows = [json.loads(row) for row in (directory / "debug.jsonl").read_text().splitlines()]
    record, = [r for r in rows if r["kind"] == "order-outcome"]
    assert record["ended"] and record["grade"] is None and not record["complete"]
    assert record["sample_verified"] and record["final_observed"] and record["long_attempts"] == 2
    assert [r["phase"] for r in rows if r["kind"] == "health"] == [
        "initial", "after failure", "after failure", "final"]
    start, end = record["long_confirmed"]
    total = capacity(fault)
    assert start == 0 and 0 < end <= bad_byte
    assert record["long_outstanding"] == [end, total]
    attempts = [r for r in rows if r["kind"] == "return" and r["argv"][0] == "dd"]
    assert len(attempts) == 2
    for attempt, offset in zip(attempts, (0, end)):
        assert attempt["status"] > 0 and not attempt["cancelled"]
        assert "Input/output error" in attempt["stderr"]
        assert f"count={total - offset}" in attempt["argv"]
    history = "".join(r["text"] + "\n" for r in rows if r["kind"] == "human")
    assert history == (directory / "order.log").read_text()
    assert "\x1b" not in history and max(map(len, history.splitlines())) <= 80
    assert f"Outstanding  [{end:,}, {total:,}) bytes" in history
    print("Verified persistent read error and retry", fault, end, total)


fault_order()
run("mkfs.ext4", "-q", "-E", "nodiscard", "/dev/" + system)
run("mkdir", "-p", "/boot")
run("mount", "-o", "nodiscard", "/dev/" + system, "/boot")
for program in (SOURCE, PYZ, INSTALLED):
    protected = launch(program, system)
    protected.expect_exact("Inspection only")
    finish(protected, 0)
    inspect = launch(program, "--inspect", "--device", "/dev/" + large)
    inspect.expect_exact("4096 B sectors")
    inspect.expect_exact("Required tools found")
    inspect.expect_exact("Inspection only")
    finish(inspect, 0)
    decline = select_number(program, small)
    session(decline)
    decline.expect_exact("/dev/" + small)
    approval(decline)
    decline.send("\033[A")
    decline.expect_exact("Return here to confirm")
    decline.send("\033[D")
    if decline.expect_exact(["Long       Read", "Continue without usable health [y/N] > "]) == 1:
        decline.sendline("y")
        decline.expect_exact("Long       Read")
        decline.expect_exact("Start [y/N]")
    else:
        decline.send("s")
        decline.expect_exact("Start [y/N]")
    decline.sendline("")
    decline.expect_exact("Declined")
    finish(decline, 2)
print("Direct inspection and refusal passed.")
print("Verified picker numbers, eight HBA disks, USB last, hidden boot and refusal in three entries.")

run("mkdir", "-p", "/media/Data")
run("mkfs.ext4", "-q", "-E", "nodiscard", "/dev/" + small)
run("mount", "-o", "nodiscard", "/dev/" + small, "/media/Data")
marker = Path("/media/Data/busy")
marker.write_bytes(b"must survive")
with marker.open("rb") as busy:
    denied = launch(PYZ, small)
    approval(denied)
    denied.sendline("y")
    denied.expect_exact("Cannot release /media/Data")
    finish(denied, 2)
    assert busy.read() == b"must survive" and marker.is_file()
print("Busy ordinary mount refused without testing.")

alias = Path("/dev/alternate")
alias.symlink_to("/dev/" + small)
with alias.open("rb") as claim:
    fcntl.flock(claim.fileno(), fcntl.LOCK_EX)
    conflict = launch(SOURCE, "--device", str(alias))
    approval(conflict)
    conflict.sendline("y")
    conflict.expect_exact("Another session holds")
    finish(conflict, 2)
    assert marker.read_bytes() == b"must survive"
print("Second order through alias refused before unmount.")

# Neither an additional live writer nor a changed mount set may inherit a review.
with alias.open("r+b", buffering=0):
    check_writer = launch(PYZ, "--inspect", small)
    check_writer.expect_exact("Writer check blocked")
    check_writer.expect_exact("Competing writer on target")
    finish(check_writer, 0)
    held = launch(PYZ, small)
    approval(held)
    held.sendline("y")
    held.expect_exact("Competing writer on target")
    finish(held, 2)
    assert marker.read_bytes() == b"must survive"
print("Competing writer refused before unmount.")
run("mkdir", "-p", "/media/Extra")
replaced = launch(SOURCE, small)
approval(replaced)
run("mount", "--bind", "/media/Data", "/media/Extra")
replaced.sendline("y")
replaced.expect_exact("mounts changed")
finish(replaced, 2)
assert marker.read_bytes() == Path("/media/Extra/busy").read_bytes() == b"must survive"
run("umount", "/media/Extra")
print("Changed mount set refused before unmount.")

orders = [(SOURCE, small, "zero"), (PYZ, large, "read")]
for driver, target in extra.items():
    # A mounted USB data volume must remain selectable. Inspection cannot detach it.
    if driver == "usb-storage":
        run("mkdir", "-p", "/media/USB")
        run("mkfs.ext4", "-q", "-E", "nodiscard", "/dev/" + target)
        run("mount", "-o", "nodiscard", "/dev/" + target, "/media/USB")
    inspect = launch(PYZ, "--inspect", "--device", target)
    inspect.expect_exact("Inspection only")
    finish(inspect, 0)
    if driver == "usb-storage" and not Path("/media/USB").is_mount():
        raise RuntimeError("USB inspection detached a mounted volume")
    orders.append((INSTALLED if driver == "ahci" else PYZ, target, "read" if driver == "nvme" else "zero"))

# Run each order at the actual PTY width. Retain both streams for independent comparison.
widths = {small: 80, large: 100, extra["mptsas"]: 120, extra["ahci"]: 160,
          extra["nvme"]: 200, extra["usb-storage"]: 100}
for program, target, mode in orders:
    amount = capacity(target)
    width = widths[target]
    print("BEGIN TERMINAL", width, target, mode, flush=True)
    if program == SOURCE:
        job = type_device(program, "/dev/" + target, trace=True, width=width)
    else:
        job = select_number(program, target, "--mode", mode, trace=True, width=width)
    directory = session(job)
    approval(job)
    if program == SOURCE:
        assert "Write zeros and flush" in job.before and "/dev/" + target in job.before
    job.sendline("y")
    job.expect_exact("Verified   Both table copies")
    job.expect_exact("Compared   1,048,576 bytes after remount")
    job.expect_exact("both GPT copies and child removed")
    job.expect_exact(f"{amount:,} of {amount:,} bytes")
    job.expect_exact("Final health")
    job.expect_exact("Order        Complete")
    job.expect_exact("PASS")
    finish(job, 0)
    check_record(directory, amount)
    print("END TERMINAL", width, target)
    print("BEGIN TEST LOG", width, target)
    transcript = (directory / "order.log").read_text()
    assert transcript.count("Select drive") == 1 and "Save test log [Y/n]" in transcript
    print(transcript, end="")
    print("END TEST LOG", width, target, flush=True)
    if program == INSTALLED:
        print("Verified complete installed order and transcript.")
    if program == SOURCE:
        assert "Device > /dev/" + target in (directory / "order.log").read_text()
        print("Confirmed typed source order with default HDD mode", target)
    trace = Path("/tmp/order.trace").read_text()
    for line in trace.splitlines():
        if any(key in line for key in ("execve(", " sync(", " syncfs(", "BLKDISCARD", "AF_INET")):
            print("TRACE", line[:250])
    check(trace)
    if list(Path("/sys/class/block", target).glob("*/partition")):
        raise RuntimeError("Kernel partition remains")
    with open("/dev/" + target, "rb") as stream:
        if mode == "zero":
            for index in range(amount // 1048576):
                if stream.read(1048576) != bytes(1048576):
                    raise RuntimeError("Nonzero extent after completed zero")
        else:
            stream.seek(amount // 2)
            if stream.read(65536) == bytes(65536):
                raise RuntimeError("Missing sample after completed read")
    if target in all_units:
        print("Independent verification passed for", target, sector(target), mode)
    else:
        driver, = (name for name, disk in extra.items() if target == disk)
        if driver == "usb-storage" and Path("/media/USB").is_mount():
            raise RuntimeError("USB release incomplete")
        print("Verified controller", driver, target, mode, amount)

# A current swap entry remains active. Swap belongs to the harness, never to DiskTest.
run("umount", "/boot")
run("mkswap", "/dev/" + system)
run("swapon", "/dev/" + system)
swap = launch(PYZ, system)
swap.expect_exact("Inspection only")
swap.expect_exact("active swap")
finish(swap, 0)
assert "/dev/" + system in Path("/proc/swaps").read_text()
print("Active swap retained.")

# Ctrl+C must reach the program through a real sudo PTY and settle the correct dd.
for first_skip in (True, False):
    job = launch(PYZ, large, "--mode", "read", trace=True)
    directory = session(job)
    approval(job)
    job.sendline("y")
    job.expect_exact("Full read")
    job.expect_exact("status=progress")
    job.expect(r"[0-9]+ bytes \(")
    job.sendcontrol("c")
    job.expect_exact("Defer long pass [S]")
    if first_skip:
        job.sendline("s")
        job.expect_exact("Return health")
        job.expect_exact("Full read")
        job.expect(r"[0-9]+ bytes \(")
        job.sendcontrol("c")
        job.expect_exact("Omit remaining long pass [S]")
        job.sendline("s")
        job.expect_exact("Remaining long pass omitted")
    else:
        job.sendline("e")
    job.expect_exact("Final health")
    job.expect_exact("Assessment")
    job.expect_exact("Order        Incomplete")
    job.expect_exact("PASS")
    job.expect_exact("Limited coverage")
    job.expect_exact("Warning")
    if not first_skip:
        job.expect_exact("Enter to close")
        job.sendline("")
    finish(job, 2)
    check_record(directory, capacity(large), complete=False)
    check(Path("/tmp/order.trace").read_text())
    print("Interrupt settled and disclosed", "two skips" if first_skip else "End")

# Eleven actual orders in distinct sudo sessions, each with its own log, claim and dd.
# A four MiB device limited to 128 KiB/s needs over 30 s to write the long range.
def waiting_order(target):
    if target in sas:
        job = type_device(PYZ, target)
    else:
        job = launch(PYZ, "--mode", "zero", target)
    log_dir = session(job)
    approval(job)
    if target in sas:
        assert "Write zeros and flush" in job.before and "/dev/" + target in job.before
    return job, log_dir


def verify_zero(target, job, log_dir):
    job.expect_exact("Order        Complete", timeout=240)
    finish(job, 0)
    evidence = (log_dir / "order.log").read_text()
    assert "/dev/" + target in evidence and "Drive        PASS" in evidence
    if target in sas:
        assert "Device > " + target + "\n" in evidence
    assert (log_dir / "debug.jsonl").stat().st_size > 0
    total = capacity(target)
    check_record(log_dir, total)
    assert f"Long zero   {total:,} / {total:,} bytes" in evidence
    with open("/dev/" + target, "rb") as stream:
        for offset in range(0, total, 1048576):
            assert stream.read(1048576) == bytes(min(total-offset, 1048576))
    if total >= 128 * 1048576:
        assert "Compared   1,048,576 bytes after remount" in evidence
        assert "both GPT copies and child removed" in evidence
        assert not list((sysfs / target).glob("*/partition"))


slow, slow_dir = waiting_order(limited)
others = [(d, *waiting_order(d)) for d in peers]
assert len({log_dir for _, _, log_dir in others} | {slow_dir}) == 11
slow.sendline("y")
slow.expect_exact("Full zero")
slow.expect_exact("status=progress")
for _, job, _ in others:
    job.sendline("y")
for target, job, log_dir in others:
    verify_zero(target, job, log_dir)
if not slow.isalive() or "Order        Complete" in (slow_dir / "order.log").read_text():
    raise RuntimeError("No overlap with the slow operation")
verify_zero(limited, slow, slow_dir)
print("Ten peers completed before the throttled eleventh order. Independent bytes and logs verified.")

# All ports share the emulated SAS adapter. Keep a nonzero witness at the end
# of each synthetic image outside the sample and temporary filesystem.
for unit in sas:
    with open("/dev/" + unit, "r+b", buffering=0) as image:
        image.seek(capacity(unit) - 1048576)
        assert image.write(b"Z" * 4096) == 4096
        os.fsync(image.fileno())

batch = [(unit, *waiting_order(unit)) for unit in sas]
assert len({directory for _, _, directory in batch}) == 8
for _, job, _ in batch:
    job.sendline("y")
for _, job, _ in batch:
    job.expect_exact("Write and compare sample", timeout=90)
if not all(job.isalive() for _, job, _ in batch):
    raise RuntimeError("SAS sessions did not overlap")
for unit, job, directory in batch:
    verify_zero(unit, job, directory)
    print("Verified full SAS order", unit, capacity(unit))
print("Confirmed eight typed PYZ orders with default HDD mode")
print("Eight SAS orders overlapped on one controller. Independent bytes and logs verified.")
print("Independent assessment records matched all 27 completed and interrupted sessions.")


# Supplement the 27 release orders with a real return to the first unread byte.
job = launch(PYZ, large, "--mode", "read", offsets=True)
directory = session(job)
approval(job)
job.sendline("y")
for menu, choice in (("Defer long pass [S]", "s"), ("Omit remaining long pass [S]", "r")):
    job.expect_exact("Full read")
    job.expect_exact("status=progress")
    job.expect(r"[0-9]+ bytes \(")
    job.sendcontrol("c")
    job.expect_exact(menu)
    job.sendline(choice)
    if choice == "s":
        job.expect_exact("Return health")
job.expect_exact("Final health")
job.expect_exact("Order        Complete")
finish(job, 0)
total = capacity(large)
check_record(directory, total)
records = [json.loads(line) for line in (directory / "debug.jsonl").read_text().splitlines()]
assert [r["phase"] for r in records if r["kind"] == "health"] == ["initial", "return", "final"]
first, second = [r for r in records if r["kind"] == "return" and r["argv"][0] == "dd"]
assert first["cancelled"] and not second["cancelled"] and second["status"] == 0
assert f"count={total}" in first["argv"]
remaining, = [int(arg[6:]) for arg in second["argv"] if arg.startswith("count=")]
boundary = total - remaining
assert boundary % sector(large) == 0
traces = [p.read_text() for p in Path("/tmp").glob("resume.trace.*")]
check("\n".join(traces))
check_resume(traces, "/dev/" + large, total, boundary)
print("Verified resumed read against kernel offsets", boundary, remaining, total)


run(*technician, "sudo", "-n", *python, PYZ, "uninstall", "--system", "--apply")
assert not INSTALLED.exists()
print("Verified system removal after managed orders.")
# The checkout-only reader sees just a finished stream. Keep all private text out.
summaries = []
for path in Path("/var/log/disktest").glob("session-*/debug.jsonl"):
    with path.open("rb") as log:
        result = subprocess.run(["/usr/bin/python3", "-IBS", "tools/order_index.py"],
                                stdin=log, capture_output=True, text=True, check=True, timeout=15)
    assert not any(token in result.stdout for token in ("QO123456", "Example", "/dev/", "DEMO0"))
    summaries.append(result.stdout)
assert sum("recorded PASS, complete yes" in s for s in summaries) == 26
assert sum("recorded PASS, complete no" in s for s in summaries) == 2
assert sum("recorded no grade, complete no" in s for s in summaries) == 1
assert any("approved" in s and "stopped" in s and "No assessment recorded" in s for s in summaries)
assert any("No approval recorded" in s and "inspection" in s for s in summaries)
print("Indexed guest sessions", len(summaries), "including 29 assessments")
