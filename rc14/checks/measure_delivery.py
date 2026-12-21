"""W14-07. Relocate the offline engine only in a private throwaway build.

Uses the actual launcher, ZIP, pyz, wheel and source builders. Entry wiring
and version are local fixture inputs. No released program is installed or
replaced. This command exposes neither a device option nor an output path.
"""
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
from delivery_formats import extract_source, payload_names
from rc14.checks.measure_orders import check


VERSION = "0.9.0-rc.14"
TRIAL = ("__init__.py", "bench.py", "trial.json", "sas_trial.py", "rehearse.py",
         "host_fixture.py", "direct_fixture.py")
BOOT = """from .engine import main
console_main = main
"""
ENGINE = """def main():
    import runpy
    import sys
    from .version import VERSION
    if sys.argv[1:] == ["--version"]:
        print("disktest " + VERSION)
        return 0
    runpy.run_module("disktest.checks.rehearse", run_name="__main__")
"""


def _prepare(stage, revision):
    """Use tracked bytes. No rewrite of an engine, worker or CLI module."""
    package = stage/"source"/"disktest"
    (package/"checks").mkdir(parents=True)
    sources = git(ROOT, "ls-tree", "--name-only", revision+":rc14").decode().splitlines()
    copies = [(f"rc14/{name}", package/name) for name in sources if name.endswith((".py",".json"))]
    copies += [("rc14/checks/"+name, package/"checks"/name) for name in TRIAL]
    copies += [(name, stage/name) for name in ("tools/build/disktest_build.py", "run.py", "pyproject.toml",
                                              "install.py", "tools/disktest_launcher.py")]
    # The installed launcher loads this sidecar even for --version.
    # Inventory is disabled. The offline engine never imports the old controller.
    copies.append(("source/disktest/inventory_custody.py", stage/"tools"/"inventory_custody.py"))
    for name, destination in copies:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(git(ROOT, "show", revision+":"+name))
    (package/"bootstrap.py").write_text(BOOT)
    (package/"engine.py").write_text(ENGINE)
    (package/"version.py").write_text('VERSION = "' + VERSION + '"\n')
    (stage/"README.md").write_text("# Private offline delivery test\n")
    env = {key:value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_AUTHOR_DATE="2000-01-01T00:00:00Z", GIT_COMMITTER_DATE="2000-01-01T00:00:00Z")
    for args in (("init", "-q"), ("add", "--", "."), ("commit", "-qm", "Ephemeral delivery trial")):
        subprocess.run(["git", "-c", "user.name=Offline trial", "-c", "user.email=offline@example.invalid",
                        "-c", "commit.gpgsign=false", *args], env=env, cwd=stage, check=True)
    return clean_snapshot(stage)


def _commands(base, output):
    names = payload_names(VERSION)
    with ZipFile(output/names["installable"]) as archive:
        archive.extractall(base/"zip")
    code = base/"zip"/("DiskTest-"+VERSION+"-python")
    source = extract_source(output/names["source_archive"], base/"source", VERSION)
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
                "--report", "--record", "debug", "--log-directory", logs, "--keep-evidence", evidence]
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
                any(token not in report or token not in log for token in
                    (rows[0]["session"].encode(), b"Approved  revision 1", b"Result  PASS"))):
            raise ValueError("leaked commands or divergent recording")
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
        native.write_bytes(raw[:-1])
        run(verify, 3, report)
        return {"result":"PASS", "native_rows":len(rows), "report_bytes":len(report),
                "native_bytes":len(raw), "log_bytes":len(log), "refusals":6, "ssd":checked}


def measure():
    if os.geteuid() == 0:
        raise PermissionError("this trial is for ordinary users only")
    revision = clean_snapshot(ROOT)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        cwd, stage, first, second = (root/k for k in ("empty", "stage", "first", "second"))
        cwd.mkdir()
        trial = _prepare(stage, revision)
        for output in (first, second):
            build_formats(stage, output, VERSION)
        hashes = {p.name:sha256(p.read_bytes()).hexdigest() for p in first.iterdir()}
        if hashes != {p.name:sha256(p.read_bytes()).hexdigest() for p in second.iterdir()}:
            raise ValueError("different rebuild")
        commands = _commands(root, first)
        # Ensure an installed or portable run cannot import from the temporary
        # build input after the workspace has been removed.
        shutil.rmtree(stage)
        results, problems, direct = {}, [], {}
        for name, cmd in commands.items():
            results[name] = []
            direct[name] = check_direct(cmd, cwd)
            for fixture, mode in (("hdd", "verify"), ("hpe-ssd", "read"), ("hpe-ssd", "verify")):
                attempt = subprocess.run(cmd+["--report", "--scripted", mode, "--fixture", fixture],
                                         cwd=cwd, capture_output=True, timeout=30)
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
        return {"source":revision, "temporary_tree_commit":trial, "rebuild":hashes, "cases":results, "direct":direct,
                "scope":"Disposable file-only relocation with fixture entry, no candidate or release authority"}


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
