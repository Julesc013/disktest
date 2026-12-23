"""Build, reproduce and run the actual tracked DiskTest distributions."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"tools"))
sys.path.insert(0, str(ROOT))
from build_formats import build_formats
from build_release import clean_snapshot, git
from delivery_formats import BACKEND, extract_source, payload_names
from tests.engine.measure_orders import check


VERSION = "0.9.0-rc.14"


def _commands(base, output):
    names = payload_names(VERSION)
    with ZipFile(output/names["installable"]) as archive:
        archive.extractall(base/"zip")
    code = base/"zip"/("DiskTest-"+VERSION+"-python")
    source = extract_source(output/names["source_archive"], base/"source", VERSION)
    # Execute the build backend in the supplied source distribution. Merely
    # running run.py there does not demonstrate it can rebuild the wheel.
    wheel = names["wheel"]
    rebuilt = base/"rebuilt-wheel"
    backend = source/BACKEND
    if not backend.is_file():
        raise ValueError("missing source build backend")
    program = ("import sys; sys.path.insert(0,sys.argv[1]); import disktest_build; "
               "disktest_build.build_wheel(sys.argv[2])")
    subprocess.run([sys.executable, "-IBS", "-c", program, str(backend.parent), str(rebuilt)],
                   cwd=source, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=90)
    if (rebuilt/wheel).read_bytes() != (output/wheel).read_bytes():
        raise ValueError("source archive does not reproduce the wheel")
    venv = base/"environment"
    py = venv/"bin"/"python"
    subprocess.run([sys.executable, "-IB", "-m", "venv", "--without-pip", str(venv)], check=True)
    # Install only the locally built wheel into this new disposable prefix.
    subprocess.run([sys.executable, "-IB", "-m", "pip", "--isolated", "--python", str(py),
                    "--disable-pip-version-check", "install", "--no-index", "--no-deps",
                    "--no-compile", "-q", str(output/names["wheel"])], check=True)
    commands = {"zip":code/"run.py", "source":source/"run.py", "pyz":output/names["pyz"]}
    return {**{k:[sys.executable, "-IBS", str(path)] for k, path in commands.items()},
            "wheel":[str(venv/"bin"/"disktest")]}


def check_solid(body, evidence):
    """Compare the current report with the actual ordered 4Kn observations."""
    work = [b"Approved  revision 1", b"baseline  ok", b"read [0, 64)  ok", b"read [64, 128)  ok"]
    for span in (b"[0, 1)", b"[127, 128)"):
        work.extend([method+b" "+span+b"  ok" for method in (b"write",b"flush",b"compare")])
    work.extend([b"wear  ok", b"verify  blank", b"post  ok", b"exit  ok",
                 b"Written principal  0 bytes  Initial writes  0 bytes",
                 b"Successful reads  524288 bytes  Successful readback  0 bytes",
                 b"Charged samples  8192 bytes  Charged retries  0 bytes", b"Result  PASS"])
    rows = [json.loads(line) for line in (evidence/"sas.jsonl").read_bytes().splitlines()]
    if ([line for line in body.splitlines() if line in work] != work
            or [r["method"] for r in rows] != ["intake", "baseline", "wear", "post"]
            or len({r["spare"]["evidence"] for r in rows}) != 4):
        raise ValueError("incorrect solid-state sequence or missing fresh evidence")
    for row in rows:
        event = row["spare"]
        if (event["session"] != row["session"] or event["ticket"] != row["ticket"]
                or row["session"].encode() not in body or event["percentage"] != 91
                or not row["interval"][0] <= event["observed_ns"] <= row["interval"][1]):
            raise ValueError("unmatched solid-state observation")
    return "PASS"


def check_direct(cmd, cwd, *, env=None):
    """Challenge each installed entry independently of its launcher and report parser."""
    def run(args, expected=0, data=b""):
        proc = subprocess.run(cmd+args, cwd=cwd, env=env, input=data, capture_output=True, timeout=60)
        if proc.returncode != expected or (expected == 0 and proc.stderr):
            raise ValueError((proc.returncode, proc.stderr[-340:], proc.stdout[-140:]))
        return proc.stdout

    with TemporaryDirectory(dir=cwd) as tmp:
        logs, evidence = Path(tmp)/"logs", Path(tmp)/"private"
        logs.mkdir(mode=0o700)
        args = ["--fixture", "sas-direct", "--scripted", "smart", "--short-test", "--tail-sample",
                "--report", "--record", "verbose", "--log-directory", logs, "--keep-evidence", evidence]
        run(args, 2)
        if evidence.exists() or list(logs.iterdir()):
            raise ValueError("retained private bytes before consent")
        report = run(args+["--keep-native"])
        body, sep, digest = report.rpartition(b"Report SHA-256  ")
        if not sep or digest != sha256(body).hexdigest().encode()+b"\n":
            raise ValueError("direct report digest")
        path, = logs.iterdir()
        native = evidence/"sas.jsonl"
        log, raw = path.read_bytes(), native.read_bytes()
        if any(p.stat().st_mode & 0o777 != 0o600 for p in (path, native)):
            raise ValueError("private permissions")
        required = [b"Approved  revision 1", b"baseline  ok", b"short-self-test  passed"]
        for span in (b"[0, 1)", b"[127, 128)"):
            required.extend([action+b" "+span+b"  ok" for action in (b"write", b"flush", b"compare")])
        required += [b"extended-self-test  passed", b"verify  blank", b"post  ok", b"exit  ok",
                     b"Native SAS SHA-256  "+sha256(raw).hexdigest().encode(),
                     b"Charged samples  8192 bytes  Charged retries  0 bytes", b"Result  PASS"]
        if [line for line in body.splitlines() if line in required] != required:
            raise ValueError("missing, out-of-order or duplicate direct observations")
        rows = [json.loads(line) for line in raw.splitlines()]
        phases = [("intake", None), ("baseline", None)]
        for method in ("short-self-test", "extended-self-test"):
            phases.extend((method, phase) for phase in ("before", "accepted", "active", "terminal"))
        phases.append(("post", None))
        accepted = [r["replies"][0][0] for r in rows if r["phase"] == "accepted"]
        if ([(r["method"], r["phase"]) for r in rows] != phases or
                any(r["schema"] != 3 or r["session"] != rows[0]["session"] for r in rows) or
                accepted != ["1d2000000000", "1d4000000000"] or
                [reply[0] for reply in rows[-1]["replies"]].count("4d005000000000100000") != 1):
            raise ValueError("inconsistent diagnostic commands or final history")
        if (any(c.encode() in report+log for c in accepted) or
                b"Result  PASS" not in report or b"Result".ljust(22)+b"PASS" not in log or
                any(token not in report or token not in log for token in
                    (rows[0]["session"].encode(), b"Approved  revision 1"))):
            raise ValueError("leaked commands or divergent recording")
        # This order overrides the configured log directory. An explicit request
        # for the wrong folder must leave the same destination available.
        session = rows[0]["session"]
        collect = ["--collect",session,"--destination",logs,"--log-directory"]
        run(collect+[cwd], 3)
        receipt = run(collect+[logs])
        bundle = logs/("DiskTest-"+session+".zip")
        if (b"No matching report" not in receipt or bundle.stat().st_mode & 0o777 != 0o600):
            raise ValueError("support copy did not identify the missing optional output")
        with ZipFile(bundle) as archive:
            names = archive.namelist()
            if (len(names) != 2 or archive.read(path.name) != log or archive.testzip() is not None
                    or not any(n.startswith("session-"+session+".debug.jsonl") for n in names)):
                raise ValueError("support copy lost a run or mixed outputs")
        run(collect+[logs], 3)
        verify = ["--verify-report", evidence]
        if b"matches" not in run(verify, data=report):
            raise ValueError("direct record not verified")
        run(["--verify-incomplete", evidence], 3, report)
        run(verify, 3, report.replace(b"PASS", b"FAIL"))
        other = Path(tmp)/"solid"
        solid = run(["--fixture", "sas-direct-ssd", "--scripted", "auto", "--report", "--tail-sample",
                     "--keep-native", "--keep-evidence", other])
        checked = check_solid(solid, other)
        run(["--verify-report", other], data=solid)
        run(verify, 3, solid)
        run(["--verify-report", other], 3, report)
        protected = Path(tmp)/"protected"
        pi = run(["--fixture","sas-direct-pi2","--scripted","verify","--report",
                  "--tail-sample","--keep-native","--keep-evidence",protected])
        if not all(t in pi for t in (b"MG06SCA800EY", b"PI type 2", b"Result  PASS",
                                     b"Principal transfer  131072 bytes")):
            raise ValueError("packaged protected order did not cover both sweeps")
        run(["--verify-report",protected], data=pi)
        run(["--verify-report",protected], 3, solid)
        native.write_bytes(raw[:-1])
        run(verify, 3, report)
        return {"result":"PASS", "native_rows":len(rows), "report_bytes":len(report),
                "native_bytes":len(raw), "log_bytes":len(log), "refusals":9, "support_copy":"PASS", "ssd":checked, "pi2":"PASS"}


def measure(downloads=None):
    if os.geteuid() == 0:
        raise PermissionError("this trial is for ordinary users only")
    revision = clean_snapshot(ROOT)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        cwd, stage, first, second = (root/k for k in ("empty", "stage", "first", "second"))
        cwd.mkdir()
        for output in (first, second):
            build_formats(ROOT, output, VERSION)
        hashes = {p.name:sha256(p.read_bytes()).hexdigest() for p in first.iterdir()}
        if hashes != {p.name:sha256(p.read_bytes()).hexdigest() for p in second.iterdir()}:
            raise ValueError("different rebuild")
        if downloads is not None:
            # Execute a checked private copy, never a mutable caller path.
            stage.mkdir()
            for name in list(payload_names(VERSION).values()) + ["DELIVERY_MANIFEST.json"]:
                supplied = downloads/name
                if not supplied.is_file() or supplied.is_symlink():
                    raise ValueError("missing or linked download: "+name)
                shutil.copyfile(supplied, stage/name)
                if sha256((stage/name).read_bytes()).hexdigest() != hashes[name]:
                    raise ValueError("download differs from the exact build: "+name)
        commands = _commands(root, first if downloads is None else stage)
        results, problems, direct, settings = {}, [], {}, {}
        for name, cmd in commands.items():
            home = root / ("account-"+name)
            home.mkdir(mode=0o750)
            env = dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(home/"state"),
                       XDG_CONFIG_HOME=str(home/"config"))
            def inspect(*argv):
                body = subprocess.check_output(cmd+["--settings", "--json", *argv],
                                               cwd=cwd, env=env, timeout=30)
                return json.loads(body)
            if (inspect("--preview", "--record", "verbose")["recording"] != "verbose"
                    or list(home.iterdir())):
                raise ValueError("settings preview wrote to the account or ignored the edit")
            saved = inspect("--display", "normal", "--record", "verbose")
            if (inspect() != saved or saved["log_directory"] != str(home)
                    or saved["debug_directory"] != str(home/"state/disktest/logs")
                    or saved["preferences"] != str(home/"config/disktest/preferences.json")):
                raise ValueError("packaged application settings drift")
            result = subprocess.run(cmd+["--scripted", "verify"], cwd=cwd, env=env,
                                    capture_output=True, check=True, timeout=30)
            log, = home.glob("*.log.txt")
            archive, = (home/"state/disktest/logs").glob("*.debug.jsonl.*")
            if (b"SCSI commands" not in log.read_bytes() or b"SCSI commands" in result.stdout
                    or not archive.stat().st_size or inspect("--reset", "record")["recording"] != "none"):
                raise ValueError("packaged logging defaults or reset changed")
            settings[name] = "normal screen, verbose home log, private archive, reset"
            results[name] = []
            direct[name] = check_direct(cmd, cwd, env=env)
            for fixture, mode in (("hdd", "verify"), ("hpe-ssd", "read"), ("hpe-ssd", "verify")):
                attempt = subprocess.run(cmd+["--report", "--scripted", mode, "--fixture", fixture],
                                         cwd=cwd, env=env, capture_output=True, timeout=30)
                try:
                    if attempt.stderr:
                        raise ValueError(attempt.stderr.decode(errors="replace")[-260:])
                    record = check(fixture, mode, attempt.returncode, attempt.stdout)
                except ValueError as exc:
                    problems.append([name, mode, str(exc)])
                    break
                results[name].append(record["result"])
        if problems or list(cwd.iterdir()):
            raise RuntimeError(problems or "unrequested output")
        clean_snapshot(ROOT, revision)
        return {"source":revision, "rebuild":hashes, "cases":results, "direct":direct, "settings":settings,
                "scope":"Exact tracked application with offline workloads, no candidate or release authority"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.downloads), sort_keys=True, indent=2))
