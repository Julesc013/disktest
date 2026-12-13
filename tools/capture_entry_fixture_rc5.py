#!/usr/bin/env python3
"""Reviewed disposable entry fixtures: real version probes or abrupt file transaction loss."""
import argparse
import importlib.util
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("doctor-human", "doctor-json", "interrupt", "review-without-elevation"))
    parser.add_argument("root", type=Path)
    parser.add_argument("installer", type=Path, nargs="?")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Only an ordinary account may run these disposable fixtures")
    directory = args.root.resolve(strict=True)
    if directory != args.root.absolute() or directory.stat().st_uid != os.geteuid() or not directory.is_dir():
        parser.error("Expected exact ordinary-account-owned fixture directory")
    if args.mode == "review-without-elevation":
        if list(directory.iterdir()):
            parser.error("Expected an empty fixture directory")
        sys.path.insert(0, str(ROOT / "source"))
        from disktest import engine, simulation, execution_flow
        from unittest import mock
        # Actual ordinary-user Start privilege boundary with only fabricated
        # target discovery. The workload executor is forbidden independently.
        print("SYNTHETIC REVIEW FIXTURE; no physical target or workload.", flush=True)
        def factory(config, ui):
            runner = simulation.SimRunner("nvme-ssd", ui)
            return runner, simulation.SimProbe(runner)
        with mock.patch.object(engine, "new_target_runtime", side_effect=factory), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("Fixture forbids host workload")):
            return engine.main(["nvme7n1", "--yes", "--job-checked", "--allow-destructive",
                                "--no-log", "--color", "never"])
    if args.mode.startswith("doctor-"):
        if list(directory.iterdir()): parser.error("Expected an empty fixture directory")
        # Real harmless executables with controlled outputs and exit statuses.
        # SAFE_PATH is changed only inside this separately labelled fixture
        # process; the production executable resolution never uses it.
        for name, raw in (("smartctl", b'#!/bin/sh\nprintf "FIXTURE smartctl 1.0\\n"\n'),
                          ("lsblk", b'#!/bin/sh\nexit 7\n')):
            path=directory/name; path.write_bytes(raw); path.chmod(0o700)
        sys.path.insert(0, str(ROOT / "source"))
        from disktest import constants, bootstrap
        constants.SAFE_PATH=str(directory)
        options=["doctor","--no-log","--color","never"]
        return bootstrap.main(options+(["--json"] if args.mode=="doctor-json" else []))
    if args.installer is None or args.installer.resolve()!=(ROOT/"install.py").resolve():
        parser.error("Expected the exact reviewed source installer")
    path=directory/"fixture-owned-file"
    if set(directory.iterdir())!={path} or path.is_symlink() or path.read_bytes()!=b"before\n":
        parser.error("Expected only the known disposable fixture bytes")
    spec=importlib.util.spec_from_file_location("entry_fixture_installer",args.installer)
    installer=importlib.util.module_from_spec(spec); sys.modules[spec.name]=installer; spec.loader.exec_module(installer)
    action=installer.Action(path,b"after\n",0o644,installer.file_hash(path),"disktest","bounded fault fixture")
    with installer.Transaction(directory) as transaction:
        transaction.apply([action],["disktest"],fault=lambda *_:os._exit(37))
    return 1


if __name__=="__main__":
    sys.exit(main())
