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
TRIAL = ("__init__.py", "bench.py", "trial.json", "sas_trial.py", "rehearse.py")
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
    copies = [(f"rc14/{name}", package/name) for name in sources if name.endswith(".py")]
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
        results, problems = {}, []
        for name, cmd in commands.items():
            results[name] = []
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
        return {"source":revision, "temporary_tree_commit":trial, "rebuild":hashes, "cases":results,
                "scope":"Disposable file-only relocation with fixture entry, no candidate or release authority"}


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
