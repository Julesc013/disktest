"""Witness elapsed synthetic CLI runs in a new private directory on Linux."""
import argparse
import concurrent.futures
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import shutil
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "source"), str(ROOT / "tools")]
from disktest import job_history, journal_setup, runtime_errors, value_parsing
from source_metadata import runtime_binding
from verify.handover import reconcile

# The roster owns the expected results, independently of the CLI and the
# runtime registry. None of the arguments can supply a target or a command.
CASES = (("sata-ssd", 0, "PASS"), ("ata-pending", 2, "FAIL"),
         ("nvme-4kn", 0, "PASS"), ("hpe-hdd", 0, "PASS"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(path, record):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)


def private(directory):
    info = directory.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077, "Expected a private owned directory")


def bounded_bytes(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
            and 0 < info.st_size <= 16 * 1024 ** 2, "Invalid receipt file")
    return path.read_bytes()


def read(path):
    return value_parsing.strict_json_loads(bounded_bytes(path).decode("utf-8"))


def roster(number, width, registered, token):
    require(isinstance(token, str) and len(token) == 16 and
            all(c in "0123456789abcdef" for c in token), "Invalid run identifier")
    return [dict(id="QO%s%06d%02d" % (token, number, i), registered=registered,
                 scenario=CASES[((number-1) * width + i) % len(CASES)][0]) for i in range(width)]


def exercise(wave, request):
    work = wave / request["id"]
    work.mkdir(mode=0o700)
    argv = [sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"),
            "--simulate", request["scenario"], "--inventory", "none", "--no-preferences",
            "--job-checked", "--yes", "--allow-destructive", "--no-log", "--color", "never",
            "--order-ref", request["id"], "--report", str(work / "qualification.json")]
    env = dict(os.environ, XDG_STATE_HOME=str(work / "state"), XDG_CONFIG_HOME=str(work / "config"))
    with (work / "console.txt").open("xb") as stream, subprocess.Popen(
            argv, cwd=work, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
            env=env, start_new_session=True) as proc:
        start = time.monotonic()
        save(work / "started.json", dict(pid=proc.pid, monotonic=start))
        try:
            status = proc.wait(timeout=600)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise ValueError("Synthetic supervisor deadline exceeded. Inspect outstanding custody.")
        os.fsync(stream.fileno())
        save(work / "exited.json", dict(pid=proc.pid, status=status, monotonic=time.monotonic()))


def timestamp(value):
    require(type(value) in (int, float) and 0 <= value < math.inf, "Invalid monotonic observation")
    return value


def verify_wave(wave, number, meta, earliest):
    private(wave)
    requests = read(wave / "requests.json")
    require(isinstance(requests, list) and requests, "Missing launch roster")
    registered = timestamp(requests[0]["registered"])
    require(registered >= earliest and requests == roster(number, meta["width"], registered, meta["token"]),
            "Overlapping wave or changed launch roster")
    require({p.name for p in wave.iterdir()} == {"requests.json"} | {r["id"] for r in requests},
            "Unregistered or missing worker")
    jobs, witnesses, receipts = {}, [], []
    last_exit = registered
    for request in requests:
        work = wave / request["id"]
        private(work)
        started, exited = read(work / "started.json"), read(work / "exited.json")
        scenario, code, verdict = next(row for row in CASES if row[0] == request["scenario"])
        require(registered <= timestamp(started["monotonic"]) < timestamp(exited["monotonic"])
                and type(started["pid"]) is type(exited["pid"]) is int
                and started["pid"] == exited["pid"] > 0
                and type(exited["status"]) is int and exited["status"] == code,
                "Unsettled or unexpected exit for " + request["id"] + ". Inspect its console.txt.")
        last_exit = max(last_exit, exited["monotonic"])
        private(work / "state")
        private(work / "state/disktest")
        private(work / "state/disktest/jobs")
        private(work / "state/disktest/logs")
        job, = (work / "state/disktest/jobs").glob("*.job.jsonl")
        report = job_history.inspect_job(job, journal_setup.log_operator_identity(),
                                         simulated=True, include_sample=False)
        decision = report["decision"]
        raw = bounded_bytes(work / "qualification.json")
        export = value_parsing.strict_json_loads(raw.decode("utf-8"))
        console = b" ".join(bounded_bytes(work / "console.txt").split())
        require(decision and console.count(b"Decision ID: ") == 1 and
                b"Decision ID: " + decision["decision_id"].encode("ascii") in console and
                b"| SHA256 " + hashlib.sha256(raw).hexdigest().encode("ascii") in console,
                "Displayed decision or delivered document digest differs")
        require(decision and report["header"]["simulated"] is True and export["simulated"] is True
                and report["header"]["source"]["runtime_tree_sha256"] == meta["runtime"]
                and export["runtime"]["source_at_export"]["runtime_tree_sha256"] == meta["runtime"]
                and export["procedure"]["work_order_reference"] == request["id"]
                and export["decision_id"] == decision["decision_id"]
                and export["final_observation"] == decision["post"] and decision["post"]["state"] == "current"
                and decision["result"]["verdict"] == export["assessment"]["public_verdict"] == verdict
                and decision["result"]["exit_code"] == export["session"]["exit_code"] == code,
                "Request, source, final health, assessment or decision mismatch")
        if verdict == "PASS":
            size = export["target"]["size"]
            require(export["coverage"]["counts"]["read_bytes"] == size and
                    export["coverage"]["current_intervals"]["read"] == [[0, size]], "Incomplete logical read")
        debug, = (work / "state/disktest/logs").glob("session-*.jsonl")
        journal, = decision["journals"]
        info = debug.lstat()
        digest = hashlib.sha256()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
                and info.st_size == journal["bytes"], "Invalid Debug receipt")
        with debug.open("rb") as stream:
            for chunk in iter(lambda: stream.read(131072), b""):
                digest.update(chunk)
        require(journal["role"] == "internal-debug" and digest.hexdigest() == journal["sha256"],
                "Debug digest mismatch")
        key = report["job_id"]
        jobs[key] = report
        witnesses.append(dict(id=request["id"], job_id=key, custody="settled", witness="pid-%d" % started["pid"]))
        receipts.append(dict(scenario=scenario, job=key, decision=decision["decision_id"], result=verdict,
                             elapsed=exited["monotonic"] - started["monotonic"],
                             retained_bytes=report["bytes_verified"] + info.st_size))
    audit = reconcile(requests, witnesses, {}, jobs.__getitem__)
    require(not audit["investigation_gaps"] and not audit["open_errors"], "Unresolved handover")
    return receipts, registered, last_exit


def collect(root, seconds, width, interval):
    root.mkdir(mode=0o700)
    sync_dir(root.parent)
    meta = dict(token=os.urandom(8).hex(), started=time.monotonic(), seconds=seconds, width=width, interval=interval,
                runtime=runtime_binding(ROOT)["runtime_tree_sha256"])
    save(root / "shift.json", meta)
    number = 0
    last_exit = meta["started"]
    while True:
        number += 1
        wave = root / ("%06d" % number)
        wave.mkdir(mode=0o700)
        requests = roster(number, width, time.monotonic(), meta["token"])
        save(wave / "requests.json", requests)
        sync_dir(root)
        require(shutil.disk_usage(root).free >= (width * 16 + 64) * 1024 ** 2,
                "Insufficient free space for another synthetic wave")
        with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
            list(pool.map(lambda request: exercise(wave, request), requests))
        _, registered, last_exit = verify_wave(wave, number, meta, last_exit)
        if number == 1:
            stop = registered + seconds
        if last_exit >= stop:
            break
        time.sleep(max(0, min(interval, stop - time.monotonic())))
    save(root / "closed.json", dict(waves=number, finished=time.monotonic(),
         max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))


def inspect(root):
    private(root)
    meta, closed = read(root / "shift.json"), read(root / "closed.json")
    last_exit = timestamp(meta["started"])
    finished = timestamp(closed["finished"])
    count = closed["waves"]
    require(type(count) is int and 1 <= count <= 999999
            and type(meta["width"]) is int and 1 <= meta["width"] <= 16
            and type(meta["seconds"]) is int and 0 <= meta["seconds"] <= 604800
            and type(meta["interval"]) is int and meta["interval"] >= 1
            and type(closed["max_child_rss_kib"]) is int and closed["max_child_rss_kib"] >= 0
            and meta["runtime"] == runtime_binding(ROOT)["runtime_tree_sha256"],
            "Wrong runtime or incomplete elapsed shift")
    expected = {"shift.json", "closed.json"} | {"%06d" % n for n in range(1, count + 1)}
    require({p.name for p in root.iterdir()} == expected, "Unexpected or missing wave")
    seen, ids, totals = set(), set(), {}
    retained, slowest = 0, 0
    for number in range(1, count + 1):
        rows, registered, last_exit = verify_wave(root / ("%06d" % number), number, meta, last_exit)
        if number == 1:
            first_registration = registered
        for row in rows:
            require(row["job"] not in seen and row["decision"] not in ids, "Duplicate job or decision")
            seen.add(row["job"])
            ids.add(row["decision"])
            totals[row["result"]] = totals.get(row["result"], 0) + 1
            retained += row["retained_bytes"]
            slowest = max(slowest, row["elapsed"])
    # Closing or inspecting a directory hours later cannot extend the exercise.
    require(first_registration + meta["seconds"] <= last_exit <= finished,
            "Last observed worker exit must reach the deadline and precede closure")
    return dict(complete=True, waves=count, jobs=len(seen), elapsed_seconds=last_exit - first_registration,
                slowest_seconds=slowest, history_and_debug_bytes=retained, results=totals,
                runtime=meta["runtime"], max_child_rss_kib=closed["max_child_rss_kib"],
                physical_qualification=False, promotion_ready=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inspect", action="store_true")
    mode.add_argument("--seconds", type=int)
    parser.add_argument("--interval", type=int, default=1800, help="Seconds between completed waves")
    parser.add_argument("--width", type=int, default=1, help="Concurrent simulated jobs, 1 to 16")
    args = parser.parse_args()
    os.umask(0o077)
    require(os.geteuid() != 0, "Use an ordinary account")
    require(args.directory.name not in ("", ".", ".."), "Choose a named output directory")
    # Resolve the caller's parent only. Creation stays exclusive and an
    # existing final symlink cannot redirect an inspection.
    root = args.directory.parent.resolve(strict=True) / args.directory.name
    if not args.inspect:
        require(1 <= args.width <= 16 and 0 <= args.seconds <= 604800 and args.interval >= 1,
                "Invalid shift width, duration or interval")
        collect(root, args.seconds, args.width, args.interval)
    print(json.dumps(inspect(root), sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, IndexError, runtime_errors.CheckError) as error:
        sys.exit("Shift evidence incomplete: " + str(error))
