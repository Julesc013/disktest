"""A23/A28/A30/A31. Private managed installation of a fictional trial only."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from stat import S_IMODE
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.engine.measure_delivery import VERSION, check_direct, check_solid, clean_snapshot
from tests.engine.measure_orders import check
from build_release import build_release, git
from validation_lanes import RC4_COMMIT, RC14_COMMIT


def require(condition, detail):
    if not condition:
        raise RuntimeError(str(detail))


def measure(*, predecessor="0.9.0-rc.14", downloaded=None):
    pins = {"0.9.0-rc.4":RC4_COMMIT, "0.9.0-rc.14":RC14_COMMIT}
    old = pins[predecessor]
    scope = "user" if downloaded is not None else "custom"
    require(os.geteuid() != 0, "ordinary-user temporary prefixes only")
    revision = clean_snapshot(ROOT)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        home, prefix, logs, stage = (root / x for x in ("home", "Test Copy", "logs", "build"))
        home.mkdir(mode=0o700)
        logs.mkdir(mode=0o700)
        env = dict(HOME=str(home), PATH=str(prefix/"bin")+":"+os.defpath, XDG_STATE_HOME=str(root/"state"),
                   LC_ALL="C.UTF-8", TERM="dumb", PYTHONDONTWRITEBYTECODE="1", TMPDIR=folder)
        entry = prefix/"bin"/"disktest"
        profiles = [home/".bashrc", home/".zshrc"]
        for p in profiles:
            p.write_bytes(b"# preserve local settings\n")
        manager = [sys.executable, "-IBS", ROOT/"install.py"]
        transitions = []

        def invoke(args, *, data=b"", code=0):
            result = subprocess.run(args, cwd=home, env=env, input=data, capture_output=True, timeout=90)
            require(result.returncode == code, (args[1:4], result.returncode, result.stderr[-480:], result.stdout[-280:]))
            return result.stdout

        def manage(action, status, *args):
            result = json.loads(invoke(manager+[action, "--scope", scope, "--prefix", prefix,
                        "--interpreter", sys.executable, "--json", *args]))
            require(result["status"] == status, (action, result["status"]))
            # RC4 did not produce a verification flag. Its actual installed
            # entry must still run and identify itself, below and on rollback.
            if status in ("committed", "rolled-back") and not (
                    old == RC4_COMMIT and action == "install" and manager[-1] == stage/"install.py"):
                require(result.get("verified") is True, action+" did not verify")
            transitions.append((action, status))
            return result

        stage.mkdir()
        # Use the actual immutable historical application as predecessor.
        runtime = ("source/disktest","run.py","tools/inventory_custody.py") if old == RC14_COMMIT else ("disktest_core","disktest.py")
        if downloaded is not None:
            require(git(ROOT, "rev-parse", "v"+predecessor+"^{commit}").decode().strip() == old,
                    "predecessor tag changed")
        listing = git(ROOT, "archive", old, "--", *runtime, "install.py","tools/disktest_launcher.py")
        subprocess.run(["tar","-xf","-","-C",stage],input=listing,check=True)
        archive, _ = build_release(ROOT, root/"output", VERSION)
        digest = sha256(archive.read_bytes()).hexdigest()
        if downloaded is not None:
            require(downloaded.is_file() and not downloaded.is_symlink() and downloaded.name == archive.name,
                    "wrong current archive")
            # Work on a private copy. The test deliberately removes this file
            # before checking the installed program and its support files.
            shutil.copyfile(downloaded, archive)
            require(sha256(archive.read_bytes()).hexdigest() == digest, "downloaded ZIP differs from rebuild")
            manager[-1] = stage/"install.py"
        source = ("--source", archive, "--expected-sha256", digest)
        options = ("--no-inventory", "--native-inventory", "--disktest-shell", "both",
                   "--bashrc", profiles[0], "--zshrc", profiles[1])
        manage("install", "preview", "--source", stage, *options)
        require(not entry.exists(), "installation preview changed the active command")
        manage("install", "committed", "--source", stage, *options, "--apply")
        previous = invoke([entry, "--version"])
        require(previous == ("disktest "+predecessor+"\n").encode(), "unexpected predecessor")
        manager[-1] = ROOT/"install.py"
        if old == RC14_COMMIT:
            # Check the installed predecessor can read the actual next ZIP using
            # the documented one-command setup path, including on public download.
            plan = json.loads(invoke([prefix/"bin/disktest-manage","setup","--scope",scope,
                                      "--interpreter", sys.executable, "--json", *source]))
            require(plan["status"] == "preview" and not plan["writes_performed"] and
                    plan["selected_products"][0]["selected_version"] == VERSION and
                    plan["selected_products"][0]["storage_scope"] == scope, "installed setup chose wrong version or scope")
        marker = prefix/"operator.log"
        marker.write_bytes(b"operator-owned\n")
        invoke(manager+["upgrade", "--scope", scope, "--prefix", prefix, "--source", archive,
                        "--expected-sha256", "0"*64, "--apply"], code=2)
        require(invoke([entry, "--version"]) == previous, "rejected archive changed active version")
        preview = manage("upgrade", "preview", *source)
        if scope == "user":
            require(preview["selected_products"] == [dict(product="disktest", recorded_version=predecessor,
                    selected_version=VERSION, storage_scope="user")] and not preview["writes_performed"],
                    "wrong upgrade source, version or storage scope")
        require(invoke([entry, "--version"]) == previous, "upgrade preview changed version")
        changed = manage("upgrade", "committed", *source, "--apply")
        current = ("disktest "+VERSION+"\n").encode()
        require(invoke([entry, "--version"]) == current, "installed version mismatch")
        manage("upgrade", "unchanged", *source, "--apply")
        settings = home/".config"/"disktest"/"preferences.json"
        settings_args = [entry, "--settings", "--json"]
        destinations = [home/("custom "+name) for name in ("reports","logs","debug","jobs")]
        fields = dict(prefix="Rack [B]/零-", order_format="text", order_empty="required",
                      brand_prefill="blank", brand_empty="required")
        field_args = [v for name, value in fields.items() for v in ("--"+name.replace("_","-"),value)]
        defaults = invoke(settings_args + field_args + ["--display", "normal", "--record", "none",
                          "--report-directory", destinations[0], "--log-directory", destinations[1],
                          "--debug-directory", destinations[2], "--state-directory", destinations[3]])
        stored = settings.read_bytes()
        for actual in (json.loads(stored), json.loads(defaults)):
            require(fields.items() <= actual.items(), "installed preferences lost literal operator defaults")
        rollback = ("--transaction", changed["transaction"])
        manage("rollback", "preview", *rollback)
        manage("rollback", "rolled-back", *rollback, "--apply")
        require(invoke([entry, "--version"]) == previous, "rollback did not restore old version")
        manage("upgrade", "committed", *source, "--apply")
        manage("recover", "unchanged", "--apply")
        require(invoke(settings_args) == defaults and settings.read_bytes() == stored,
                "rollback or upgrade lost compatible preferences")
        invoke([entry, "--scripted", "read", "--save-report", "--record", "verbose", "--keep-state"])
        require(all(len(list(folder.iterdir())) == 1 for folder in destinations),
                "upgraded application ignored an output folder")
        report, = destinations[0].iterdir()
        report_body = report.read_bytes()
        require(b"Result  PASS" in report_body, "installed application ignored report location")
        archive.unlink()
        doctor = manage("doctor", "observed", "--smoke")
        require(doctor["executables_launched"], "the installed program was not checked")
        shell_results = []
        for shell, flags, profile in (("bash", ["--noprofile","--norc"], profiles[0]), ("zsh", ["-f"], profiles[1])):
            command = [shell, *flags, "-ic", '. "$1" && typeset -f disktest >/dev/null && disktest --version', "trial", profile]
            require(invoke(command) == current, shell+" startup did not forward version")
            order = command[:]
            order[-3] = '. "$1" && typeset -f disktest >/dev/null && disktest --scripted verify --report'
            check("hdd", "verify", 0, invoke(order))
            shell_results.append(shell)
        require(invoke(["dash", "-c", "disktest --version"]) == current, "PATH resolution")
        invoke([entry, "--device", "fictional"], code=2)
        require(b"--scripted" in invoke([entry, "--help"]), "offline help unavailable")
        direct = check_direct([entry], home, env=env)
        gate = Barrier(8, timeout=30)

        def order(index):
            fixture, mode = ("hdd", "verify") if index%2 else ("hpe-ssd", "read")
            directory = root/("evidence-%d" % index)
            gate.wait()
            if index in (2, 6):
                body = invoke([entry, "--fixture", "sas-direct-ssd", "--scripted", "auto", "--report",
                               "--tail-sample", "--record", "verbose", "--log-directory", logs,
                               "--keep-evidence", directory, "--keep-native"])
                require(b"matches" in invoke([entry, "--verify-report", directory], data=body), "solid replay")
                return check_solid(body, directory), body
            body = invoke([entry, "--scripted", mode, "--fixture", fixture, "--report",
                           "--record", "verbose", "--log-directory", logs, "--keep-evidence", directory])
            row = check(fixture, mode, 0, body)
            require(b"matches" in invoke([entry, "--verify-report", directory], data=body), "replay")
            return row["result"], body

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(order, range(8)))
        require(len({body for _, body in results}) == 8, "reused journal")
        invoke([entry, "--verify-report", root/"evidence-1"], data=results[0][1], code=3)
        saved = {p:p.read_bytes() for p in logs.iterdir()}
        require(len(saved) == 8 and all(S_IMODE(p.stat().st_mode) == 0o600 and b"PASS" in b
                                        for p,b in saved.items()), "operator file collision or exposure")
        manage("uninstall", "preview")
        require(invoke([entry, "--version"]) == current, "uninstall preview changed command")
        manage("uninstall", "committed", "--apply")
        manage("uninstall", "unchanged", "--apply")
        require(not entry.exists() and all(p.read_bytes() == b for p,b in saved.items()), "uninstall residue")
        require(marker.read_bytes() == b"operator-owned\n", "changed unrelated operator data")
        require(all(any(folder.iterdir()) for folder in destinations), "uninstall removed user data")
        require(settings.read_bytes() == stored and report.read_bytes() == report_body,
                "uninstall changed operator preferences or report")
        require(all(p.read_bytes() == b"# preserve local settings\n" for p in profiles), "profile drift")
        clean_snapshot(ROOT, revision)
        return dict(source=revision, predecessor=predecessor, predecessor_commit=old, install_scope=scope,
                    preferences_preserved=True, saved_destinations=len(destinations), archive_sha256=digest, transitions=transitions, direct=direct,
                    shells=shell_results+["dash"], results=[r for r,_ in results], operator_files=len(saved),
                    matched_reports=8, refused_cross_read=True, refused_wrong_archive=True, scope="Private prefix, fictional orders only")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predecessor", default="0.9.0-rc.14")
    parser.add_argument("--downloaded", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(predecessor=args.predecessor, downloaded=args.downloaded),
                     indent=2, sort_keys=True))
