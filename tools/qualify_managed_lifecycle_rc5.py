#!/usr/bin/env python3
"""Actual RC4 -> RC5 managed lifecycle in an isolated temporary prefix.

No target devices, system default installation path, real profile or network
are used. --system is only for an explicitly authorized disposable root guest.
The current source may be the exact delivered source ZIP.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--old-source", type=Path, required=True)
    parser.add_argument("--current-source", type=Path, required=True)
    parser.add_argument("--commit", default="")
    parser.add_argument("--system", action="store_true")
    args = parser.parse_args()
    if args.system != (os.geteuid() == 0):
        parser.error("Root qualification requires explicit --system; use an isolated guest only")
    installer, old, current = (p.resolve(strict=True) for p in
                               (args.installer, args.old_source, args.current_source))
    scope = "system" if args.system else "user"
    checks, transitions = [], []
    def require(condition, label):
        if not condition:
            raise RuntimeError(label)
        checks.append(label)
    with tempfile.TemporaryDirectory(prefix="disktest-managed-qualification-") as directory:
        root = Path(directory)
        prefix, home = root / "isolated prefix", root / "home"
        home.mkdir(mode=0o700)
        # A disposable root qualification uses root-owned copies of the
        # deliberately selected input bytes. Do not relax production trust
        # checks just because the hosted checkout belongs to the runner user.
        effective_installer, effective_old, effective_current = installer, old, current
        if args.system:
            if not old.is_dir() or not current.is_file() or any(p.is_symlink() for p in old.rglob("*")):
                raise RuntimeError("System rehearsal requires an ordinary historical source and verified current archive")
            effective_old = root / "rc4-source"
            shutil.copytree(old, effective_old, symlinks=False)
            effective_installer = root / "current-installer.py"
            shutil.copyfile(installer, effective_installer)
            effective_current = root / "current-source.zip"
            shutil.copyfile(current, effective_current)
        environment = {"PATH": os.defpath, "HOME": str(home), "XDG_STATE_HOME": str(root / "state"),
                       "LC_ALL": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
        entry = prefix / "bin/disktest"
        def run(command):
            completed = subprocess.run([str(x) for x in command], env=environment,
                cwd=str(root), text=True, capture_output=True, timeout=90)
            if completed.returncode != 0:
                raise RuntimeError("Disposable lifecycle command failed: %s\n%s\n%s" %
                                   (command, completed.stderr[-3000:], completed.stdout[-3000:]))
            return completed.stdout
        def manage(tool, action, extra=()):
            return json.loads(run([sys.executable, "-I", "-S", "-B", tool, action,
                "--scope", scope, "--prefix", prefix, "--interpreter", sys.executable, "--json", *extra]))
        def install(tool, source, apply=True):
            return manage(tool, "install", ("--source", source, "--no-inventory", "--native-inventory",
                "--disktest-shell", "none") + (("--apply",) if apply else ()))
        def status(expected, schema=None):
            observation = manage(effective_installer, "status")
            product = observation["products"][0]
            require(observation["writes_performed"] is False and observation["executables_launched"] is False,
                    "Read-only installed status")
            require(product["state"] == "record-matches" and product["version"] == expected,
                    "Recorded owned version " + expected)
            if schema is not None:
                require(product["launcher_schema"] == schema, "Selected launcher schema " + str(schema))
            require(run([entry, "--version"]).strip() == "disktest " + expected, "Actual installed version " + expected)
            require(entry.stat().st_uid == os.geteuid() and not entry.stat().st_mode & 0o022,
                    "Installed entrypoint owner/mode")
            return product
        prior, candidate = "0.9.0-rc.4", "0.9.0-rc.5"
        require(install(effective_old / "install.py", effective_old, False)["status"] == "preview" and not prefix.exists(),
                "Historical installation preview made no directory")
        installed = install(effective_old / "install.py", effective_old)
        require(installed["status"] == "committed", "Install immutable RC4 using its own installer")
        status(prior)
        transitions.append({"action": "historical-install", "version": prior})
        marker = prefix / "operator-keep.json"
        marker.write_text('{"fixture":"keep"}\n')
        saved = marker.read_bytes()
        upgrade = install(effective_installer, effective_current)
        require(upgrade["status"] == "committed", "Upgrade actual older installation to RC5")
        active = status(candidate, 2)
        require(active["core_inventory"] == "none", "Explicit advisory opt-out retained")
        result = json.loads(run([entry, "config", "template", "--no-log"]))
        require(set(result) == {"schema_version", "preferences"} and result["schema_version"] == 2,
                "Installed RC5 target-free template")
        synthetic = run([entry, "--simulate", "sata-ssd", "--plan-only", "--no-log", "--inventory", "none", "--color", "never"])
        require("SYNTHETIC" in synthetic and "Procedure for this drive" in synthetic and
                "planned, not yet verified" in synthetic and "Stage 1/" not in synthetic,
                "Installed explicit synthetic plan")
        require(install(effective_installer, effective_current)["status"] == "unchanged", "Repeat current delivery is idempotent")
        transitions.append({"action": "upgrade", "version": candidate, "transaction": upgrade["transaction"]})
        preview = manage(effective_installer, "rollback", ("--transaction", upgrade["transaction"]))
        require(preview["status"] == "preview", "Rollback preview before any changes")
        rolled = manage(effective_installer, "rollback", ("--transaction", upgrade["transaction"], "--apply"))
        require(rolled["status"] == "rolled-back", "Rollback actual upgrade")
        status(prior)
        require(marker.read_bytes() == saved, "Rollback retained operator file")
        transitions.append({"action": "rollback", "version": prior})
        install(effective_installer, effective_current)
        status(candidate, 2)
        downgraded = install(effective_installer, effective_old)
        require(downgraded["status"] == "committed", "Current manager explicitly selects legacy source")
        product = status(prior, 1)
        require(product["core_inventory_supported"] is False and product["core_inventory"] == "none",
                "Legacy schema retains future core preference without claiming support")
        transitions.append({"action": "selected-downgrade", "version": prior, "launcher_schema": 1})
        install(effective_installer, effective_current)
        status(candidate, 2)
        require(manage(effective_installer, "recover")["status"] == "preview", "Recovery preview")
        require(manage(effective_installer, "uninstall")["status"] == "preview" and entry.is_file(),
                "Uninstall preview retained current entry")
        require(manage(effective_installer, "uninstall", ("--apply",))["status"] == "committed", "Uninstall managed product")
        require(not entry.exists() and marker.read_bytes() == saved, "Uninstall retained unrelated operator file")
        observation = manage(effective_installer, "status")
        require(observation["products"][0]["state"] == "not-installed", "Fresh status reports not installed")
        transitions.append({"action": "uninstall", "version": None})
        require(not list(home.iterdir()), "No real shell or home configuration changed")
    report = {"schema": 1, "commit": args.commit or None, "status": "passed", "scope": scope,
        "effective_uid": os.geteuid(), "checks": checks, "count": len(checks), "transitions": transitions,
        "historical_source": "v0.9.0-rc.4 (caller-supplied immutable source)",
        "current_archive_sha256": hashlib.sha256(current.read_bytes()).hexdigest() if current.is_file() else None,
        "installer_sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "historical_launcher_sha256": hashlib.sha256((old / "tools/disktest_launcher.py").read_bytes()).hexdigest(),
        "physical_target_operations": 0, "actual_system_default_prefix_touched": False,
        "limitations": ["Disposable prefix and isolated home only", "No physical or operator qualification"]}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
